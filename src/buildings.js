import * as THREE from 'three';
import { loadCell } from './loader.js';
import { facadeUnitsFromWalls, hash01 } from './geo.js';
import { facadeUnitsFootprint } from './facades.js';
import { PALETTE, LOD, CELL } from './config.js';

// Wall shells have MIXED baked winding (most outward, ~20% inward); DoubleSide renders
// both faces so every facade is visible and correctly lit regardless of winding.
const wallMat = new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide });
// DoubleSide as well: facade units are oriented outward by wallFaceNormals, but this
// keeps any residual open-patch unit visible instead of silently back-face culled.
const winMat = new THREE.MeshLambertMaterial({ side: THREE.DoubleSide });
// Windows are spread across the WHOLE visible city, not concentrated near the camera.
// r10: three LOD tiers so no eligible building reads as blank at district zoom:
//   street  (vh <= 210): near cells (< facadeRadius) show FULL detail, far cells decimated;
//   district(210 < vh <= 600): every cell shows a DECIMATED set (>= 1 window per facade);
//   overview(vh > 600): massing + roofs only, no windows.
// All tiers share ONE InstancedMesh -> +0 draw calls. Idle renders stay 0 (on-demand).
// ?nowin=pale (repaint export only): windows and doors are pale cream hints instead of dark glass.
const PALE_HINTS = typeof location !== 'undefined' && new URLSearchParams(location.search).get('nowin') === 'pale';
const PALE_COL = [0.93, 0.91, 0.86];
const WIN_CAP = 240000;     // r14: footprint facades give ~25 openings per building; the old 110k cap cut the city
const MAX_PER_CELL = 8000;    // cached full-detail facade units per cell
const DECIM_SPACING = 4;      // decimated tier: ~1 window per 4 m of facade (was 8) (>= 1 per facade)
const DECIM_QUOTA = 1500;     // district tier: decimated windows per visible cell
const FAR_DECIM_QUOTA = 1200; // street tier: decimated windows per FAR cell
const STREET_VH = 210;        // <= street full detail; above -> decimated
const OVERVIEW_VH = 600;      // above -> no windows

// Decimated facade subset: group units by coarse facade plane (angle 0.06 rad / offset
// 1 m) and keep >= 1 evenly-spaced window per facade, ~1 per DECIM_SPACING metres. This
// guarantees every facade run >= 4 m keeps a window at district zoom (no blank buildings).
export function decimateFacadeUnits(all) {
  const groups = new Map();
  for (const u of all) {
    const nx = Math.sin(u.ry), nz = Math.cos(u.ry);
    const off = nx * u.x + nz * u.z;
    const s = -nz * u.x + nx * u.z;
    const k = Math.round(u.ry / 0.06) + '_' + Math.round(off / 1.0);
    let g = groups.get(k); if (!g) { g = []; groups.set(k, g); }
    g.push({ u, s });
  }
  const out = [];
  for (const g of groups.values()) {
    g.sort((a, b) => a.s - b.s);
    const span = g[g.length - 1].s - g[0].s;
    const keep = Math.max(1, Math.min(g.length, Math.ceil(span / DECIM_SPACING)));
    for (let j = 0; j < keep; j++) out.push(g[Math.floor(j * g.length / keep)].u);
  }
  return out;
}

// Extract a tight stride-3 Float32Array from a (possibly interleaved) buffer attribute.
function tight3(attr) {
  const src = attr.data ? attr.data.array : attr.array;
  const stride = attr.data ? attr.data.stride : attr.itemSize;
  const off = attr.offset || 0;
  const n = attr.count;
  const out = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    out[i * 3] = src[i * stride + off];
    out[i * 3 + 1] = src[i * stride + off + 1];
    out[i * 3 + 2] = src[i * stride + off + 2];
  }
  return out;
}

// ---------------------------------------------------------------------------
// Runtime roof repair — OPTIONAL FALLBACK (disabled by default, see roofRepair flag).
// Historically some baked roofs were defective: the scripts/process.py b3_val3dity_lod22
// gate (~line 148) rejected usable lod2.2 pitched-roof models with minor validation flags,
// forcing the inferior lod1.3 fallback (disconnected stepped plates with holes — Domkerk /
// station Hoog Catharijne). That root cause is now FIXED in the pipeline: the gate accepts
// minor val3dity codes, rings are healed (dedup / self-intersection / degenerate tris) and
// per-face roof normals are baked, so every building bakes its real roof seated on its walls.
// These pure functions reconstruct a closed pitched (hip) roof over a footprint and are kept
// for truly hopeless models + exported for tests/test_roofs.mjs; they are NOT used by default.
// ---------------------------------------------------------------------------
const ROOF_PAD = 0.35;
const bboxArea = (b) => (b.maxx - b.minx) * (b.maxz - b.minz);

// Attribute stride-9 roof vertices to buildings (centroid in bbox; tie-break smallest
// bbox area then closest centre). Returns Map id -> {maxY,minY,area,n,tris:[index]}.
export function attributeRoofs(f32, buildings) {
  const n = f32.length / 27; // triangles (3 verts x stride 9)
  const stats = new Map();
  for (const b of buildings) stats.set(b.id, { maxY: -1e9, minY: 1e9, area: 0, n: 0, tris: [] });
  const m = buildings.length;
  const bx0 = new Float64Array(m), bx1 = new Float64Array(m), bz0 = new Float64Array(m), bz1 = new Float64Array(m);
  const bcx = new Float64Array(m), bcz = new Float64Array(m), ba = new Float64Array(m);
  for (let j = 0; j < m; j++) {
    const b = buildings[j];
    bx0[j] = b.minx - ROOF_PAD; bx1[j] = b.maxx + ROOF_PAD;
    bz0[j] = b.minz - ROOF_PAD; bz1[j] = b.maxz + ROOF_PAD;
    bcx[j] = b.cx; bcz[j] = b.cz; ba[j] = bboxArea(b);
  }
  for (let i = 0; i < n; i++) {
    const o = i * 27;
    const ax = f32[o], ay = f32[o + 1], az = f32[o + 2];
    const bx = f32[o + 9], by = f32[o + 10], bz = f32[o + 11];
    const cx = f32[o + 18], cy = f32[o + 19], cz = f32[o + 20];
    const mx = (ax + bx + cx) / 3, mz = (az + bz + cz) / 3;
    let best = -1, bestA = Infinity, bestD = Infinity;
    for (let j = 0; j < m; j++) {
      if (mx >= bx0[j] && mx <= bx1[j] && mz >= bz0[j] && mz <= bz1[j]) {
        const d = (bcx[j] - mx) ** 2 + (bcz[j] - mz) ** 2;
        if (ba[j] < bestA || (ba[j] === bestA && d < bestD)) { best = j; bestA = ba[j]; bestD = d; }
      }
    }
    if (best < 0) continue;
    const s = stats.get(buildings[best].id);
    s.n++; s.tris.push(i);
    s.maxY = Math.max(s.maxY, ay, by, cy);
    s.minY = Math.min(s.minY, ay, by, cy);
    const e1x = bx - ax, e1y = by - ay, e1z = bz - az;
    const e2x = cx - ax, e2y = cy - ay, e2z = cz - az;
    const crx = e1y * e2z - e1z * e2y, cry = e1z * e2x - e1x * e2z, crz = e1x * e2y - e1y * e2x;
    s.area += 0.5 * Math.hypot(crx, cry, crz);
  }
  return stats;
}

// A slanted building's roof is defective if it has no roof, is flat-only, or comes
// from the lod1.3 simplified model (disconnected stepped plates with holes).
export function roofDefect(b, s) {
  if (b.roof !== 'slanted') return false;
  if (!s || s.n === 0 || s.area < 1e-6) return true;
  if (s.maxY - s.minY < 0.5) return true;
  if (b.lod === '1.3') return true;
  return false;
}

// Extract the real (concave) footprint from a building's roof triangles by welding XY
// vertices and tracing the boundary edges (odd edge count) into loops; the largest-area
// loop is the outer footprint. Respects courtyards/notches (no convex-hull overhang).
export function roofFootprint(f32, triIdx) {
  const verts = new Map(); const vlist = []; const tris = [];
  for (const i of triIdx) {
    const o = i * 27; const ti = [];
    for (let v = 0; v < 3; v++) {
      const x = f32[o + v * 9], z = f32[o + v * 9 + 2];
      const k = Math.round(x * 100) + ',' + Math.round(z * 100);
      let id = verts.get(k);
      if (id === undefined) { id = vlist.length; verts.set(k, id); vlist.push([x, z]); }
      ti.push(id);
    }
    tris.push(ti);
  }
  const ec = new Map();
  const ek = (u, v) => (u < v ? u * 1000000 + v : v * 1000000 + u);
  for (const [a, b, c] of tris) {
    for (const [u, v] of [[a, b], [b, c], [c, a]]) { const k = ek(u, v); ec.set(k, (ec.get(k) || 0) + 1); }
  }
  const adj = new Map();
  for (const [k, cnt] of ec) {
    if (cnt % 2 === 1) {
      const u = Math.floor(k / 1000000), v = k % 1000000;
      if (!adj.has(u)) adj.set(u, []); if (!adj.has(v)) adj.set(v, []);
      adj.get(u).push(v); adj.get(v).push(u);
    }
  }
  const edgeUsed = new Set(); const loops = [];
  for (const [u, nbrs] of adj) {
    for (const v of nbrs) {
      const k0 = ek(u, v);
      if (edgeUsed.has(k0)) continue;
      const loop = [u]; edgeUsed.add(k0);
      let prev = u, cur = v;
      while (cur !== u) {
        loop.push(cur);
        const ns = adj.get(cur) || [];
        let nxt = -1;
        for (const w of ns) { const kk = ek(cur, w); if (w !== prev && !edgeUsed.has(kk)) { nxt = w; edgeUsed.add(kk); break; } }
        if (nxt < 0) break;
        prev = cur; cur = nxt;
      }
      if (cur === u && loop.length >= 3) loops.push(loop);
    }
  }
  let best = null, bestA = 0;
  for (const lp of loops) {
    let a = 0;
    for (let i = 0; i < lp.length; i++) {
      const p = vlist[lp[i]], q = vlist[lp[(i + 1) % lp.length]];
      a += p[0] * q[1] - q[0] * p[1];
    }
    a = Math.abs(a) / 2;
    if (a > bestA) { bestA = a; best = lp; }
  }
  if (!best) return null;
  return best.map((i) => vlist[i]);
}

// Closed pitched roof over an XY polygon. Convex footprint -> a single hip roof (ridge
// along the longer bbox axis, each boundary edge fanned to the ridge). Concave footprint
// (cruciform church, L-shaped station massing) -> earcut into triangles and raise a closed
// tent over each; a single straight ridge would fold into spikes/overlaps at concavities.
export function hipRoof(poly, eaves, rise) {
  let x0 = Infinity, x1 = -Infinity, z0 = Infinity, z1 = -Infinity;
  for (const [x, z] of poly) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); z0 = Math.min(z0, z); z1 = Math.max(z1, z); }
  const cx = (x0 + x1) / 2, cz = (z0 + z1) / 2, dx = x1 - x0, dz = z1 - z0;
  const ay = eaves + rise;
  // convexity: all boundary turns share a sign (collinear allowed)
  let pos = 0, neg = 0; const m = poly.length;
  for (let i = 0; i < m; i++) {
    const a = poly[i], b = poly[(i + 1) % m], c = poly[(i + 2) % m];
    const cr = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]);
    if (cr > 1e-9) pos++; else if (cr < -1e-9) neg++;
  }
  const convex = !(pos && neg);
  if (!convex) {
    const contour = poly.map((p) => new THREE.Vector2(p[0], p[1]));
    const idx = THREE.ShapeUtils.triangulateShape(contour, []);
    const tris = [];
    for (const [ia, ib, ic] of idx) {
      const a = poly[ia], b = poly[ib], c = poly[ic];
      const area2 = Math.abs((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1]));
      const per = Math.hypot(b[0] - a[0], b[1] - a[1]) + Math.hypot(c[0] - b[0], c[1] - b[1]) + Math.hypot(a[0] - c[0], a[1] - c[1]);
      const inr = per > 0 ? area2 / per : 0; // inradius = 2*area/perimeter
      const rt = Math.min(rise, Math.max(0.6, 1.3 * inr));
      const G = [(a[0] + b[0] + c[0]) / 3, eaves + rt, (a[1] + b[1] + c[1]) / 3];
      const A = [a[0], eaves, a[1]], B = [b[0], eaves, b[1]], C = [c[0], eaves, c[1]];
      tris.push([A, B, G]); tris.push([B, C, G]); tris.push([C, A, G]);
    }
    return tris;
  }
  let r0, r1, axis;
  if (dx >= dz) { const h = Math.max(0, (dx - dz) / 2); r0 = [cx - h, cz]; r1 = [cx + h, cz]; axis = 0; }
  else { const h = Math.max(0, (dz - dx) / 2); r0 = [cx, cz - h]; r1 = [cx, cz + h]; axis = 1; }
  const ridgePt = (p) => {
    const denom = (axis === 0 ? r1[0] - r0[0] : r1[1] - r0[1]) || 1e-9;
    const t = Math.max(0, Math.min(1, (axis === 0 ? p[0] - r0[0] : p[1] - r0[1]) / denom));
    return [r0[0] + (r1[0] - r0[0]) * t, r0[1] + (r1[1] - r0[1]) * t];
  };
  const tris = [];
  for (let i = 0; i < m; i++) {
    const a = poly[i], b = poly[(i + 1) % m];
    const ra = ridgePt(a), rb = ridgePt(b);
    const A = [a[0], eaves, a[1]], B = [b[0], eaves, b[1]];
    const RA = [ra[0], ay, ra[1]], RB = [rb[0], ay, rb[1]];
    tris.push([A, B, RB]); tris.push([A, RB, RA]);
  }
  return tris;
}

// Clip an XY polygon to an axis-aligned rect (Sutherland–Hodgman). Keeps reconstructed
// roofs within the building footprint + a normal eaves margin, so mis-attributed edge
// triangles can never make a roof float far beyond its walls.
export function clipPolyToRect(poly, x0, x1, z0, z1) {
  let out = poly;
  const edges = [
    (p) => p[0] >= x0, (p) => p[0] <= x1, (p) => p[1] >= z0, (p) => p[1] <= z1,
  ];
  const inter = (a, b, axis, val) => {
    const t = (val - a[axis]) / ((b[axis] - a[axis]) || 1e-12);
    return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
  };
  for (let e = 0; e < 4; e++) {
    const inside = edges[e]; const axis = e < 2 ? 0 : 1;
    const val = e === 0 ? x0 : e === 1 ? x1 : e === 2 ? z0 : z1;
    const inp = out; out = [];
    if (!inp.length) break;
    for (let i = 0; i < inp.length; i++) {
      const cur = inp[i], prev = inp[(i + inp.length - 1) % inp.length];
      const ci = inside(cur), pi = inside(prev);
      if (ci) { if (!pi) out.push(inter(prev, cur, axis, val)); out.push(cur); }
      else if (pi) out.push(inter(prev, cur, axis, val));
    }
  }
  return out;
}

// Simplify a closed XY ring (Douglas–Peucker, tolerance in metres) + drop collinear
// points. The edge-parity footprint of baked lod1.3 plates is jagged (hundreds of tiny
// edges); earcutting it raw yields hundreds of sliver tents that read as spikes/teeth.
// Simplifying to the real corners gives a few large clean slopes.
export function simplifyRing(poly, tol) {
  let pts = poly.filter((p, i) => { const q = poly[(i + 1) % poly.length]; return Math.hypot(p[0] - q[0], p[1] - q[1]) > 1e-6; });
  if (pts.length < 4) return pts;
  let far = 0, fd = -1;
  for (let i = 1; i < pts.length; i++) { const d = (pts[i][0] - pts[0][0]) ** 2 + (pts[i][1] - pts[0][1]) ** 2; if (d > fd) { fd = d; far = i; } }
  const dp = (arr) => {
    if (arr.length < 3) return arr;
    const a = arr[0], b = arr[arr.length - 1];
    const dx = b[0] - a[0], dz = b[1] - a[1], len = Math.hypot(dx, dz) || 1e-12;
    let idx = -1, maxd = tol;
    for (let i = 1; i < arr.length - 1; i++) {
      const d = Math.abs((arr[i][0] - a[0]) * dz - (arr[i][1] - a[1]) * dx) / len;
      if (d > maxd) { maxd = d; idx = i; }
    }
    if (idx < 0) return [a, b];
    return dp(arr.slice(0, idx + 1)).slice(0, -1).concat(dp(arr.slice(idx)));
  };
  const chainA = pts.slice(0, far + 1);
  const chainB = pts.slice(far).concat([pts[0]]);
  let ring = dp(chainA).slice(0, -1).concat(dp(chainB).slice(0, -1));
  const n = ring.length, out = [];
  for (let i = 0; i < n; i++) {
    const a = ring[(i - 1 + n) % n], b = ring[i], c = ring[(i + 1) % n];
    const cr = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]);
    if (Math.abs(cr) > 1e-4) out.push(b);
  }
  return out.length >= 3 ? out : pts;
}

// Reconstruct closed pitched roofs for every defective slanted building in a cell.
// Returns [{id,tris,color,eaves,rise}]. `f32` is the cell's stride-9 roof buffer.
export function computeRoofRepairs(f32, buildings, out) {
  const stats = attributeRoofs(f32, buildings);
  const repairs = [];
  const removeTris = out ? new Set() : null;
  for (const b of buildings) {
    const s = stats.get(b.id);
    if (!roofDefect(b, s)) continue;
    if (removeTris && s) for (const ti of s.tris) removeTris.add(ti);
    let poly = (s && s.n > 0) ? roofFootprint(f32, s.tris) : null;
    if (poly && poly.length >= 3) {
      poly = clipPolyToRect(poly, b.minx - 0.6, b.maxx + 0.6, b.minz - 0.6, b.maxz + 0.6);
      poly = poly.filter((p, i) => { const q = poly[(i + poly.length - 1) % poly.length]; return Math.abs(p[0] - q[0]) > 1e-6 || Math.abs(p[1] - q[1]) > 1e-6; });
      poly = simplifyRing(poly, 2.5);
    }
    if (!poly || poly.length < 3) poly = [[b.minx, b.minz], [b.maxx, b.minz], [b.maxx, b.maxz], [b.minx, b.maxz]];
    let x0 = Infinity, x1 = -Infinity, z0 = Infinity, z1 = -Infinity;
    for (const [x, z] of poly) { x0 = Math.min(x0, x); x1 = Math.max(x1, x); z0 = Math.min(z0, z); z1 = Math.max(z1, z); }
    const rise = Math.max(1.5, Math.min(4, 0.3 * Math.min(x1 - x0, z1 - z0)));
    const eaves = b.top + 0.05;
    const tris = hipRoof(poly, eaves, rise);
    let color = [0.42, 0.419, 0.433];
    if (s && s.n > 0) { const o = s.tris[0] * 27; color = [f32[o + 6], f32[o + 7], f32[o + 8]]; }
    repairs.push({ id: b.id, tris, color, eaves, rise });
  }
  if (out) out.removeTris = removeTris;
  return repairs;
}

// Rebuild a roof geometry from the interleaved buffer MINUS the given triangle indices
// (the defective plates). Colors/normals are already baked+recoloured in `f32`.
export function roofGeometryWithout(f32, removeTris) {
  const ntri = f32.length / 27;
  let kept = 0;
  for (let i = 0; i < ntri; i++) if (!removeTris.has(i)) kept++;
  const sub = new Float32Array(kept * 27);
  let w = 0;
  for (let i = 0; i < ntri; i++) {
    if (removeTris.has(i)) continue;
    sub.set(f32.subarray(i * 27, i * 27 + 27), w); w += 27;
  }
  const ib = new THREE.InterleavedBuffer(sub, 9);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.InterleavedBufferAttribute(ib, 3, 0));
  g.setAttribute('normal', new THREE.InterleavedBufferAttribute(ib, 3, 3));
  g.setAttribute('color', new THREE.InterleavedBufferAttribute(ib, 3, 6));
  g.computeBoundingSphere();
  return g;
}

// Cell roof geometry MINUS defective plates PLUS reconstructed shells, in ONE
// interleaved buffer => repairs cost ZERO extra draw calls (525 separate meshes
// previously pushed overview to ~1167 calls and woke the fans).
export function roofGeometryWithRepairs(f32, removeTris, repairs) {
  const ntri = f32.length / 27;
  let kept = 0;
  for (let i = 0; i < ntri; i++) if (!removeTris.has(i)) kept++;
  let extra = 0;
  for (const rp of repairs) extra += rp.tris.length;
  const sub = new Float32Array((kept + extra) * 27);
  let w = 0;
  for (let i = 0; i < ntri; i++) {
    if (removeTris.has(i)) continue;
    sub.set(f32.subarray(i * 27, i * 27 + 27), w); w += 27;
  }
  for (const rp of repairs) {
    for (const [a, b, c] of rp.tris) {
      const e1x = b[0] - a[0], e1y = b[1] - a[1], e1z = b[2] - a[2];
      const e2x = c[0] - a[0], e2y = c[1] - a[1], e2z = c[2] - a[2];
      let nx = e1y * e2z - e1z * e2y, ny = e1z * e2x - e1x * e2z, nz = e1x * e2y - e1y * e2x;
      const l = Math.hypot(nx, ny, nz) || 1; nx /= l; ny /= l; nz /= l;
      if (ny < 0) { nx = -nx; ny = -ny; nz = -nz; }
      for (const p of [a, b, c]) {
        sub[w] = p[0]; sub[w + 1] = p[1]; sub[w + 2] = p[2];
        sub[w + 3] = nx; sub[w + 4] = ny; sub[w + 5] = nz;
        sub[w + 6] = rp.color[0]; sub[w + 7] = rp.color[1]; sub[w + 8] = rp.color[2];
        w += 9;
      }
    }
  }
  const ib = new THREE.InterleavedBuffer(sub, 9);
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.InterleavedBufferAttribute(ib, 3, 0));
  g.setAttribute('normal', new THREE.InterleavedBufferAttribute(ib, 3, 3));
  g.setAttribute('color', new THREE.InterleavedBufferAttribute(ib, 3, 6));
  g.computeBoundingSphere();
  return g;
}

// Build a renderable geometry (position+normal+color) for a reconstructed roof.
export function repairGeometry(rp) {
  const m = rp.tris.length;
  const pos = new Float32Array(m * 9), nor = new Float32Array(m * 9), col = new Float32Array(m * 9);
  for (let i = 0; i < m; i++) {
    const [a, b, c] = rp.tris[i];
    const e1x = b[0] - a[0], e1y = b[1] - a[1], e1z = b[2] - a[2];
    const e2x = c[0] - a[0], e2y = c[1] - a[1], e2z = c[2] - a[2];
    let nx = e1y * e2z - e1z * e2y, ny = e1z * e2x - e1x * e2z, nz = e1x * e2y - e1y * e2x;
    const l = Math.hypot(nx, ny, nz) || 1; nx /= l; ny /= l; nz /= l;
    if (ny < 0) { nx = -nx; ny = -ny; nz = -nz; }
    for (let v = 0; v < 3; v++) {
      const p = rp.tris[i][v]; const o = i * 9 + v * 3;
      pos[o] = p[0]; pos[o + 1] = p[1]; pos[o + 2] = p[2];
      nor[o] = nx; nor[o + 1] = ny; nor[o + 2] = nz;
      col[o] = rp.color[0]; col[o + 1] = rp.color[1]; col[o + 2] = rp.color[2];
    }
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3));
  g.setAttribute('color', new THREE.Float32BufferAttribute(col, 3));
  g.computeBoundingSphere();
  return g;
}

export class BuildingLayer {
  constructor(scene, manifest, meta) {
    this.scene = scene;
    this.manifest = manifest;
    this.meta = meta;
    this.cellList = Object.entries(manifest.cells).map(([key, v]) => {
      const [cx, cy] = key.split('_').map(Number);
      return { key, cx, cy, w: v.w, r: v.r };
    });
    this.group = new THREE.Group();
    this.group.name = 'buildings';
    scene.add(this.group);
    this.cells = new Map();      // key -> {group, center, loaded}
    this.loading = new Set();
    this.queue = [];
    // facade instancing
    const winGeo = new THREE.PlaneGeometry(1, 1);
    this.windows = new THREE.InstancedMesh(winGeo, winMat, WIN_CAP);
    this.windows.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.windows.frustumCulled = false;
    this.windows.name = 'facades';
    this.group.add(this.windows);
    this._lastFacadeTarget = new THREE.Vector3(1e9, 0, 1e9);
    this._lastFacadeZoom = 0;
    this._lastFacadeCells = 0;
    this._lastFacadeVisible = 0;
    this._lastFacadeTier = -1;
    this._m = new THREE.Matrix4();
    this._q = new THREE.Quaternion();
    this._s = new THREE.Vector3();
    this._p = new THREE.Vector3();
    this._c = new THREE.Color();
    this._euler = new THREE.Euler();
    this.stats = { cellsLoaded: 0, windows: 0, roofRepairs: 0 };
    // Runtime roof repair is now DISABLED by default. The root cause was fixed in
    // scripts/process.py (val3dity minor-code gate relaxed + rings healed + per-face
    // roof normals baked), so every building bakes its real lod2.2 roof seated on its
    // walls and covering its footprint. The repair machinery below is kept only as an
    // optional fallback for truly hopeless models; QA can flip this on to compare.
    this.roofRepair = false;
  }

  cellCenter(c) {
    return new THREE.Vector3((c.cx + 0.5) * CELL, 0, (c.cy + 0.5) * CELL);
  }

  // Request cells near a target, prioritized by distance; returns when nearest batch ready.
  async ensureAround(target, radius = LOD.cellRadius, budget = 6) {
    const cand = [];
    for (const c of this.cellList) {
      const ctr = this.cellCenter(c);
      const d = Math.hypot(ctr.x - target.x, ctr.z - target.z);
      if (d < radius && !this.cells.has(c.key) && !this.loading.has(c.key)) cand.push({ c, d });
    }
    cand.sort((a, b) => a.d - b.d);
    const batch = cand.slice(0, budget);
    await Promise.all(batch.map(({ c }) => this._load(c)));
  }

  async _load(c) {
    this.loading.add(c.key);
    try {
      const { walls, roofs } = await loadCell(c.key);
      const g = new THREE.Group();
      const wm = new THREE.Mesh(walls, wallMat); wm.name = 'walls';
      const rm = new THREE.Mesh(roofs, wallMat); rm.name = 'roofs';
      wm.castShadow = true; wm.receiveShadow = true;
      rm.castShadow = true; rm.receiveShadow = true;
      g.add(wm, rm);
      if (this.roofRepair) {
        // Reconstruct closed pitched roofs over defective slanted buildings (lod1.3
        // shattered plates, flat-only / missing roofs). The defective plates are REMOVED
        // from the cell roof mesh and replaced by the closed shell — no torn edges,
        // white gaps or floating scraps left underneath.
        const f32 = roofs.attributes.position.data.array;
        const cellBuildings = this.meta.filter((b) => b.cell === c.key);
        const plan = {};
        const repairs = computeRoofRepairs(f32, cellBuildings, plan);
        if (repairs.length) {
          const old = rm.geometry;
          rm.geometry = roofGeometryWithRepairs(f32, plan.removeTris, repairs);
          old.dispose();
        }
        this.stats.roofRepairs += repairs.length;
      }
      this.group.add(g);
      // r13: a cell can be empty after out-of-boundary buildings were dropped (2_-5, -4_2);
      // an empty geometry has no interleaved buffer, so skip facade extraction for it.
      // r13: buildings outside the old centre (beyond the Singel line) are outline only:
      // their wall triangles never feed the facade-unit (window/door) pass.
      const cellGhost = this.meta.filter((b) => b.cell === c.key && (b.ghost || b.nofacade));   // nofacade: no window pass, colour untouched
      // r13 church style: buildings with meta.style === 'church' get their own window pass.
      const cellChurch = this.meta.filter((b) => b.cell === c.key && !b.ghost && b.style);   // church / glass / big
      const cellAll = this.meta.filter((b) => b.cell === c.key);
      const units = wm.geometry.attributes.position.count ? this._cellFacadeUnits(wm.geometry, cellGhost, cellChurch, cellAll) : { full: [], decim: [] };
      this.cells.set(c.key, { group: g, center: this.cellCenter(c), units: units.full, unitsDecim: units.decim });
      this.stats.cellsLoaded++;
    } catch (e) {
      console.warn('cell load failed', c.key, e);
    } finally {
      this.loading.delete(c.key);
    }
  }

  // Full-detail facade units (bounded) plus a decimated subset that keeps >= 1 window
  // per facade plane, cached at load time. The decimated set drives the district tier so
  // every building reads as glazed at medium zoom; the full set drives street-level detail.
  _cellFacadeUnits(g, ghost = [], church = [], cellAll = []) {
    let P = tight3(g.attributes.position), N = tight3(g.attributes.normal);
    let idx = g.index ? g.index.array : null;
    // church walls: copy each church's wall triangles out before the main pass drops them
    const churchUnits = [];
    for (const b of church) {
      const nTri = idx ? idx.length / 3 : P.length / 9;
      const t1 = Math.min(b.w0 + b.wn, nTri);
      if (t1 <= b.w0) continue;
      const Pc = new Float32Array((t1 - b.w0) * 9), Nc = new Float32Array((t1 - b.w0) * 9);
      for (let t = b.w0; t < t1; t++) for (let k = 0; k < 3; k++) {
        const v = idx ? idx[t * 3 + k] : t * 3 + k, o = ((t - b.w0) * 3 + k) * 3;
        Pc.set(P.subarray(v * 3, v * 3 + 3), o); Nc.set(N.subarray(v * 3, v * 3 + 3), o);
      }
      for (const u of facadeUnitsFromWalls(Pc, Nc, null, { style: b.style })) churchUnits.push(u);
    }
    ghost = ghost.concat(church);
    // pin fixes (houses): owning building per wall triangle, so every house front is its own run
    const nTri0 = idx ? idx.length / 3 : P.length / 9;
    let owner = new Int32Array(nTri0).fill(-1);
    cellAll.forEach((b, i) => { for (let t = b.w0; t < b.w0 + b.wn && t < nTri0; t++) owner[t] = i; });
    // pin fixes (houses): skirt walls under floating buildings are appended after every building
    // range; they are not facades, so they never take windows
    const lastOwned = cellAll.reduce((mx, b) => Math.max(mx, b.w0 + b.wn), 0);
    if (lastOwned > 0 && lastOwned < nTri0) ghost = ghost.concat([{ w0: lastOwned, wn: nTri0 - lastOwned }]);
    if (ghost.length) {
      // drop the wall triangles of ghost buildings (w0 .. w0+wn, triangle indices)
      const nTri = idx ? idx.length / 3 : P.length / 9, drop = new Uint8Array(nTri);
      for (const b of ghost) for (let t = b.w0; t < b.w0 + b.wn && t < nTri; t++) drop[t] = 1;
      if (idx) {
        const k = [], ow = []; for (let t = 0; t < nTri; t++) if (!drop[t]) { k.push(idx[t * 3], idx[t * 3 + 1], idx[t * 3 + 2]); ow.push(owner[t]); }
        idx = Uint32Array.from(k); owner = Int32Array.from(ow);
      } else {
        const keep = []; for (let t = 0; t < nTri; t++) if (!drop[t]) keep.push(t);
        const P2 = new Float32Array(keep.length * 9), N2 = new Float32Array(keep.length * 9);
        keep.forEach((t, i) => { P2.set(P.subarray(t * 9, t * 9 + 9), i * 9); N2.set(N.subarray(t * 9, t * 9 + 9), i * 9); });
        P = P2; N = N2; owner = Int32Array.from(keep.map((t) => owner[t]));
      }
    }
    // Footprint rules (src/facades.js): one window set per building wall, identical at every
    // zoom, so the district and street tiers both draw the full set (see rebuildFacades).
    const all = facadeUnitsFootprint(P, N, idx, owner, cellAll);
    let full = all;
    if (all.length > MAX_PER_CELL) {
      full = new Array(MAX_PER_CELL);
      for (let j = 0; j < MAX_PER_CELL; j++) full[j] = all[Math.floor(j * all.length / MAX_PER_CELL)];
    }
    return { full: full.concat(churchUnits), decim: full.concat(churchUnits) };
  }

  updateVisibility(target) {
    for (const [key, cell] of this.cells) {
      const d = Math.hypot(cell.center.x - target.x, cell.center.z - target.z);
      cell.group.visible = d < LOD.farCellRadius;
    }
  }

  rebuildFacades(target, viewHeight = 300) {
    let visibleCells = 0;
    for (const [, cell] of this.cells) if (cell.group.visible) visibleCells++;
    // LOD tier: 0 street (full near / decimated far), 1 district (decimated), 2 overview (none).
    const tier = viewHeight > OVERVIEW_VH ? 2 : viewHeight > STREET_VH ? 1 : 0;
    const moved = this._lastFacadeTarget.distanceTo(target) >= 25;
    const zoomed = Math.abs(viewHeight - this._lastFacadeZoom) > this._lastFacadeZoom * 0.15 + 1;
    const cellsChanged = this.cells.size !== this._lastFacadeCells || visibleCells !== this._lastFacadeVisible;
    const tierChanged = tier !== this._lastFacadeTier;
    if (!moved && !zoomed && !cellsChanged && !tierChanged) return;
    this._lastFacadeTarget.copy(target);
    this._lastFacadeZoom = viewHeight;
    this._lastFacadeCells = this.cells.size;
    this._lastFacadeVisible = visibleCells;
    this._lastFacadeTier = tier;
    const win = PALETTE.window, lit = PALETTE.windowLit, door = PALETTE.door, shop = PALETTE.shop;
    // Overview: massing + roofs only — no window dashes float over roofs at city scale.
    if (tier === 2) {
      this.windows.count = 0;
      this.windows.instanceMatrix.needsUpdate = true;
      this.stats.windows = 0;
      return;
    }
    // Visible cells, nearest first, so full street detail wins under the instance cap.
    const list = [];
    for (const [, cell] of this.cells) {
      if (!cell.group.visible) continue;
      const d = Math.hypot(cell.center.x - target.x, cell.center.z - target.z);
      if (d > LOD.farCellRadius) continue;
      list.push({ cell, d });
    }
    list.sort((a, b) => a.d - b.d);
    let n = 0;
    const emit = (u) => {
      this._p.set(u.x, u.y, u.z);
      this._euler.set(0, u.ry, u.rz || 0);
      this._q.setFromEuler(this._euler);
      this._s.set(u.w, u.h, 1);
      this._m.compose(this._p, this._q, this._s);
      this.windows.setMatrixAt(n, this._m);
      const col = PALE_HINTS ? PALE_COL : u.kind === 'door' ? door : u.kind === 'shop' ? shop : u.kind === 'church' ? win : (hash01(u.seed) < 0.14 ? lit : win);
      this._c.setRGB(col[0], col[1], col[2]);
      this.windows.setColorAt(n, this._c);
      n++;
    };
    for (const { cell, d } of list) {
      let units, quota;
      if (tier === 1) {
        // District: same window set as street level (identical at every zoom).
        units = cell.unitsDecim; quota = units.length;
      } else if (d < LOD.facadeRadius) {
        // Street, near: FULL detail so focused buildings never read as a "couple" of windows.
        units = cell.units; quota = units.length;
      } else {
        // Street, far: decimated sprinkle to bound instance count.
        units = cell.unitsDecim; quota = units.length;
      }
      if (!units || !units.length) continue;
      for (let j = 0; j < quota; j++) {
        if (n >= WIN_CAP) break;
        emit(units[Math.floor(j * units.length / quota)]);
      }
      if (n >= WIN_CAP) break;
    }
    this.windows.count = n;
    this.windows.instanceMatrix.needsUpdate = true;
    if (this.windows.instanceColor) this.windows.instanceColor.needsUpdate = true;
    this.stats.windows = n;
  }

  update(target, viewHeight = 300) {
    this.updateVisibility(target);
    this.rebuildFacades(target, viewHeight);
  }
}