// Pure geometry/math helpers. ZERO three imports -> node-testable.
export const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
export const lerp = (a, b, t) => a + (b - a) * t;
export function hash01(seed) {
  let h = (seed | 0) * 2654435761 % 4294967296;
  h = (h ^ (h >>> 13)) * 1274126177 % 4294967296;
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

// Squared distance from point P to triangle (A,B,C) given as flat pos[] indices (Ericson).
export function ptTriDist2(px, py, pz, pos, a, b, c) {
  const ax = pos[a], ay = pos[a + 1], az = pos[a + 2];
  const bx = pos[b], by = pos[b + 1], bz = pos[b + 2];
  const cx = pos[c], cy = pos[c + 1], cz = pos[c + 2];
  const abx = bx - ax, aby = by - ay, abz = bz - az;
  const acx = cx - ax, acy = cy - ay, acz = cz - az;
  const apx = px - ax, apy = py - ay, apz = pz - az;
  const d1 = abx * apx + aby * apy + abz * apz;
  const d2 = acx * apx + acy * apy + acz * apz;
  if (d1 <= 0 && d2 <= 0) return apx * apx + apy * apy + apz * apz;
  const bpx = px - bx, bpy = py - by, bpz = pz - bz;
  const d3 = abx * bpx + aby * bpy + abz * bpz;
  const d4 = acx * bpx + acy * bpy + acz * bpz;
  if (d3 >= 0 && d4 <= d3) return bpx * bpx + bpy * bpy + bpz * bpz;
  const vc = d1 * d4 - d3 * d2;
  if (vc <= 0 && d1 >= 0 && d3 <= 0) {
    const v = d1 / (d1 - d3);
    const qx = apx - v * abx, qy = apy - v * aby, qz = apz - v * abz;
    return qx * qx + qy * qy + qz * qz;
  }
  const cpx = px - cx, cpy = py - cy, cpz = pz - cz;
  const d5 = abx * cpx + aby * cpy + abz * cpz;
  const d6 = acx * cpx + acy * cpy + acz * cpz;
  if (d6 >= 0 && d5 <= d6) return cpx * cpx + cpy * cpy + cpz * cpz;
  const vb = d5 * d2 - d1 * d6;
  if (vb <= 0 && d2 >= 0 && d6 <= 0) {
    const w = d2 / (d2 - d6);
    const qx = apx - w * acx, qy = apy - w * acy, qz = apz - w * acz;
    return qx * qx + qy * qy + qz * qz;
  }
  const va = d3 * d6 - d5 * d4;
  if (va <= 0 && (d4 - d3) >= 0 && (d5 - d6) >= 0) {
    const w = (d4 - d3) / ((d4 - d3) + (d5 - d6));
    const qx = bpx - w * (cx - bx), qy = bpy - w * (cy - by), qz = bpz - w * (cz - bz);
    return qx * qx + qy * qy + qz * qz;
  }
  const denom = 1 / (va + vb + vc);
  const v = vb * denom, w = vc * denom;
  const qx = apx - (abx * v + acx * w), qy = apy - (aby * v + acy * w), qz = apz - (abz * v + acz * w);
  return qx * qx + qy * qy + qz * qz;
}

// Catmull-Rom spline through 2D control points [x,z].
export function catmullRom(p0, p1, p2, p3, t) {
  const t2 = t * t, t3 = t2 * t;
  const f = (a, b, c, d) => 0.5 * ((2 * b) + (-a + c) * t + (2 * a - 5 * b + 4 * c - d) * t2 + (-a + 3 * b - 3 * c + d) * t3);
  return [f(p0[0], p1[0], p2[0], p3[0]), f(p0[1], p1[1], p2[1], p3[1])];
}

// Sample a polyline (array of [x,z]) into evenly-spaced frames with tangent + left-normal.
export function sampleCurve(points, spacing = 2) {
  if (points.length < 2) return [];
  const P = points;
  const segs = [];
  let total = 0;
  for (let i = 0; i < P.length - 1; i++) {
    const a = P[i], b = P[i + 1];
    const L = Math.hypot(b[0] - a[0], b[1] - a[1]);
    segs.push({ a, b, L, start: total });
    total += L;
  }
  const n = Math.max(2, Math.floor(total / spacing));
  const out = [];
  const get = (s) => {
    s = clamp(s, 0, total);
    let seg = segs[segs.length - 1];
    for (const g of segs) { if (s <= g.start + g.L) { seg = g; break; } }
    const t = seg.L > 0 ? (s - seg.start) / seg.L : 0;
    const x = lerp(seg.a[0], seg.b[0], t), z = lerp(seg.a[1], seg.b[1], t);
    let tx = seg.b[0] - seg.a[0], tz = seg.b[1] - seg.a[1];
    const tl = Math.hypot(tx, tz) || 1; tx /= tl; tz /= tl;
    return { x, z, tx, tz, nx: -tz, nz: tx, s };
  };
  for (let i = 0; i <= n; i++) out.push(get(total * i / n));
  out.total = total;
  return out;
}

export function curveLength(points) {
  let L = 0;
  for (let i = 0; i < points.length - 1; i++) L += Math.hypot(points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1]);
  return L;
}

// Smooth a polyline via Catmull-Rom into dense points.
export function smoothCurve(points, perSeg = 12) {
  if (points.length < 3) return points.slice();
  const out = [];
  const ext = [points[0], ...points, points[points.length - 1]];
  for (let i = 0; i < ext.length - 3; i++) {
    for (let j = 0; j < perSeg; j++) {
      out.push(catmullRom(ext[i], ext[i + 1], ext[i + 2], ext[i + 3], j / perSeg));
    }
  }
  out.push(points[points.length - 1]);
  return out;
}

// Facade window/door placements for a building bbox. Returns world-space units.
// b: {minx,maxx,minz,maxz,base,top,floors,seed}. Each unit: {x,y,z,ry,w,h,kind}.
export function facadeUnits(b, opts = {}) {
  const floorH = opts.floorH || 2.9;
  const winW = opts.winW || 1.1, winH = opts.winH || 1.5;
  const spacing = opts.spacing || 2.4;
  const units = [];
  const floors = clamp(b.floors || Math.round((b.top - b.base) / floorH), 1, 20);
  const sides = [
    { nx: 0, nz: -1, x0: b.minx, x1: b.maxx, z: b.minz, axis: 'x' }, // south face
    { nx: 0, nz: 1, x0: b.minx, x1: b.maxx, z: b.maxz, axis: 'x' },  // north face
    { nx: -1, nz: 0, z0: b.minz, z1: b.maxz, x: b.minx, axis: 'z' }, // west face
    { nx: 1, nz: 0, z0: b.minz, z1: b.maxz, x: b.maxx, axis: 'z' },  // east face
  ];
  for (let si = 0; si < sides.length; si++) {
    const s = sides[si];
    const len = s.axis === 'x' ? (s.x1 - s.x0) : (s.z1 - s.z0);
    if (len < 3) continue;
    const count = Math.max(1, Math.floor((len - 1.5) / spacing));
    const ry = Math.atan2(s.nx, s.nz);
    const off = 0.06;
    for (let f = 0; f < floors; f++) {
      const y = b.base + 1.0 + f * floorH + winH * 0.5;
      if (y + winH * 0.5 > b.top - 0.4) continue;
      for (let c = 0; c < count; c++) {
        const t = (c + 0.5) / count;
        let x, z;
        if (s.axis === 'x') { x = lerp(s.x0 + 0.8, s.x1 - 0.8, t); z = s.z + s.nz * off; }
        else { z = lerp(s.z0 + 0.8, s.z1 - 0.8, t); x = s.x + s.nx * off; }
        const isDoor = (f === 0 && c === Math.floor(count / 2) && si === 0);
        units.push({ x, y: isDoor ? b.base + 1.1 : y, z, ry, w: isDoor ? 1.2 : winW, h: isDoor ? 2.2 : winH, kind: isDoor ? 'door' : 'window', seed: b.seed + si * 31 + f * 7 + c });
      }
    }
  }
  return units;
}

// Outward-facing unit normal per wall triangle.
// The baked shells have MIXED winding (~20% of buildings are wound inward), so neither
// the baked normals nor the raw cross product can be trusted alone. Closed (or nearly
// closed, e.g. cell-clipped) components are oriented by signed volume: positive volume
// means outward winding, negative means every face normal must be flipped. Open patches
// (single quads such as retaining walls) have no meaningful volume — there we keep the
// baked normal. Returns a stride-3 Float32Array, one normal per triangle.
export function wallFaceNormals(pos, nor, idx) {
  const triCount = idx ? idx.length / 3 : pos.length / 9;
  const vi = (t, k) => (idx ? idx[t * 3 + k] : t * 3 + k) * 3;
  const keyOf = (o) => Math.round(pos[o] * 1000) + ',' + Math.round(pos[o + 1] * 1000) + ',' + Math.round(pos[o + 2] * 1000);
  const parent = new Map();
  const find = (k) => {
    let r = k; while (parent.get(r) !== r) r = parent.get(r);
    let c = k; while (parent.get(c) !== c) { const n = parent.get(c); parent.set(c, r); c = n; }
    return r;
  };
  const union = (a, b) => { const ra = find(a), rb = find(b); if (ra !== rb) parent.set(ra, rb); };
  const triKeys = new Array(triCount);
  for (let t = 0; t < triCount; t++) {
    const ks = [keyOf(vi(t, 0)), keyOf(vi(t, 1)), keyOf(vi(t, 2))];
    triKeys[t] = ks;
    for (const k of ks) if (!parent.has(k)) parent.set(k, k);
    union(ks[0], ks[1]); union(ks[1], ks[2]);
  }
  const comp = new Map();
  for (let t = 0; t < triCount; t++) {
    const a = vi(t, 0), b = vi(t, 1), c = vi(t, 2);
    const root = find(triKeys[t][0]);
    let cm = comp.get(root);
    if (!cm) { cm = { vol: 0, edges: new Map(), total: 0 }; comp.set(root, cm); }
    const ax = pos[a], ay = pos[a + 1], az = pos[a + 2];
    const bx = pos[b], by = pos[b + 1], bz = pos[b + 2];
    const cx = pos[c], cy = pos[c + 1], cz = pos[c + 2];
    cm.vol += (ax * (by * cz - bz * cy) + ay * (bz * cx - bx * cz) + az * (bx * cy - by * cx)) / 6;
    const ks = triKeys[t];
    for (const [p, q] of [[0, 1], [1, 2], [2, 0]]) {
      const ek = ks[p] < ks[q] ? ks[p] + '|' + ks[q] : ks[q] + '|' + ks[p];
      cm.edges.set(ek, (cm.edges.get(ek) || 0) + 1);
      cm.total++;
    }
  }
  const compSign = new Map();
  for (const [root, cm] of comp) {
    let boundary = 0;
    for (const cnt of cm.edges.values()) if (cnt === 1) boundary++;
    // <20% boundary edges: a closed shell, possibly clipped by the cell border.
    const closedish = cm.total > 0 && boundary / cm.total < 0.2 && Math.abs(cm.vol) > 1e-6;
    compSign.set(root, closedish ? (cm.vol > 0 ? 1 : -1) : 0);
  }
  const out = new Float32Array(triCount * 3);
  for (let t = 0; t < triCount; t++) {
    const a = vi(t, 0), b = vi(t, 1), c = vi(t, 2);
    const e1x = pos[b] - pos[a], e1y = pos[b + 1] - pos[a + 1], e1z = pos[b + 2] - pos[a + 2];
    const e2x = pos[c] - pos[a], e2y = pos[c + 1] - pos[a + 1], e2z = pos[c + 2] - pos[a + 2];
    let gx = e1y * e2z - e1z * e2y, gy = e1z * e2x - e1x * e2z, gz = e1x * e2y - e1y * e2x;
    const gl = Math.hypot(gx, gy, gz) || 1; gx /= gl; gy /= gl; gz /= gl;
    const sign = compSign.get(find(triKeys[t][0]));
    let nx, ny, nz;
    if (sign !== 0) { nx = gx * sign; ny = gy * sign; nz = gz * sign; }
    else {
      nx = (nor[a] + nor[b] + nor[c]) / 3; ny = (nor[a + 1] + nor[b + 1] + nor[c + 1]) / 3; nz = (nor[a + 2] + nor[b + 2] + nor[c + 2]) / 3;
      const nl = Math.hypot(nx, ny, nz);
      if (nl < 1e-6) { nx = gx; ny = gy; nz = gz; } else { nx /= nl; ny /= nl; nz /= nl; }
    }
    out[t * 3] = nx; out[t * 3 + 1] = ny; out[t * 3 + 2] = nz;
  }
  return out;
}

// Window/door placements derived from ACTUAL vertical wall triangles (not a bbox).
// pos/nor: interleaved vertex arrays (stride 3); idx: optional index array.
// Invariants (regression-tested):
//  - every unit's full rectangle is supported by real wall surface (centre + corners
//    lie inside the union of wall triangles at bottom/mid/top height) — no windows
//    over gaps between buildings, courtyards, water or above a lower roofline;
//  - units face OUTWARD (mixed baked winding is corrected per connected component);
//  - tight plane buckets (1.15 deg / 5 cm) never merge distinct parallel walls;
//  - nothing is glazed below street level (minY, default 3.0).
export function facadeUnitsFromWalls(pos, nor, idx, opts = {}) {
  // pin fixes (houses): 'glass' = modern panoramic glazing, 'big' = tall institutional windows
  const ST = { glass: { winW: 2.4, winH: 2.3, spacing: 2.8, floorH: 3.3 }, big: { winW: 1.7, winH: 2.4, spacing: 2.5, floorH: 3.6 } }[opts.style] || {};
  const floorH = opts.floorH || ST.floorH || 2.9, winW = opts.winW || ST.winW || 1.1, winH = opts.winH || ST.winH || 1.5;
  const spacing = opts.spacing || ST.spacing || (opts.style === 'church' ? 3.5 : 2.4);
  const owner = opts.triOwner || null;   // pin fixes (houses): building index per triangle -> runs per house
  const minY = opts.minY !== undefined ? opts.minY : 3.0;
  const triCount = idx ? idx.length / 3 : pos.length / 9;
  if (!triCount) return [];
  const vi = (t, k) => (idx ? idx[t * 3 + k] : t * 3 + k) * 3;
  const fn = wallFaceNormals(pos, nor, idx);
  const buckets = new Map();
  for (let t = 0; t < triCount; t++) {
    let nx = fn[t * 3], ny = fn[t * 3 + 1], nz = fn[t * 3 + 2];
    if (Math.abs(ny) > 0.35) continue;            // skip roofs / ground
    const nl = Math.hypot(nx, nz);
    if (nl < 0.5) continue;
    nx /= nl; nz /= nl;
    const a = vi(t, 0), b = vi(t, 1), c = vi(t, 2);
    const px = (pos[a] + pos[b] + pos[c]) / 3, pz = (pos[a + 2] + pos[b + 2] + pos[c + 2]) / 3;
    const off = nx * px + nz * pz;
    const key = Math.round(Math.atan2(nx, nz) / 0.03) + '_' + Math.round(off / 0.08);
    let bk = buckets.get(key);
    if (!bk) { bk = { nxS: 0, nzS: 0, n: 0, tris: [] }; buckets.set(key, bk); }
    bk.nxS += nx; bk.nzS += nz; bk.n++;
    bk.tris.push({ a, b, c, px, pz, t });
  }
  // Glaze one wall plane (a run, or a merged coarse facade in the fallback pass).
  // Lays a proportional grid (spacing × floors) and keeps only slots whose centre +
  // corners are backed by real wall at BOTH the bottom and top edge (no floating over
  // voids/recesses), below the roofline and above minY. `forceOne` guarantees >=1 window
  // on an eligible facade by scanning for any fully-supported slot when the grid misses.
  const glazePlane = (tris, smin, smax, ymin, ymax, nx, nz, off, rec, forceOne, snap, narrow = false) => {
    const dx = -nz, dz = nx;
    const len = smax - smin;
    const base = Math.max(ymin, minY);
    const usable = ymax - base;
    const wWin = narrow ? (typeof narrow === 'number' ? narrow : 0.8) : winW;
    // High-rise narrow facets (floors>=6, usable>=17 m) taper toward the roofline: allow a
    // >=0.55 m facet and fit the window to the wall present at each height (down to 0.45 m).
    const tallNarrow = narrow && usable >= 17;
    // r13 rule 3: a wall under ~2.4 m long (one window bay) gets no windows at all.
    // houses (v3): r13 rule 3 undone — pre-r13 minimum lengths (ghosts get no windows upstream).
    const minLen = narrow ? (tallNarrow ? 0.55 : wWin + 0.1) : 1.5;
    rec.candidates = 0; rec.rejCoverage = 0; rec.rejRoofline = 0; rec.placed = 0;
    if (len < minLen || usable < (narrow ? 1.5 : 1.8)) { rec.killed = len < minLen ? 'shortRun' : 'lowUsable'; return 0; }
    // pin fixes (houses): a single house front (runs split per building) keeps the Dutch rhythm of
    // ~2 windows per floor on a 5 m front instead of 1
    const houseRun = owner && !opts.style && !narrow;
    const count = narrow ? 1 : Math.max(1, Math.floor((len - (houseRun ? 0.8 : 1.5)) / (houseRun ? 2.1 : spacing)));
    // r11b: no artificial 8-floor cap on narrow high-rise strips — rows run to the roofline.
    // r11c: no artificial floor cap on ANY facade — rows run to the roofline gate.
    const floors = clamp(Math.round(usable / floorH), 1, 20);
    const wh = Math.min(winH, usable - 1.02);
    const ry = Math.atan2(nx, nz);
    // Exact union of s-intervals where the wall surface exists at height h (edge crossings).
    const coverage = (h) => {
      const ivs = [];
      for (const tr of tris) {
        const s = tr.s, y = tr.y, xs = [];
        for (let e = 0; e < 3; e++) {
          const i = e, j = (e + 1) % 3;
          if ((y[i] <= h && y[j] > h) || (y[j] <= h && y[i] > h)) {
            const tt = (h - y[i]) / (y[j] - y[i]);
            xs.push(s[i] + (s[j] - s[i]) * tt);
          }
        }
        if (xs.length >= 2) ivs.push([Math.min(xs[0], xs[1]), Math.max(xs[0], xs[1])]);
      }
      ivs.sort((p, q) => p[0] - q[0]);
      const merged = [];
      for (const iv of ivs) {
        const last = merged[merged.length - 1];
        if (last && iv[0] <= last[1] + 1e-6) last[1] = Math.max(last[1], iv[1]);
        else merged.push([iv[0], iv[1]]);
      }
      return merged;
    };
    const pointCov = (cov, p) => { for (const iv of cov) if (iv[0] <= p + 1e-6 && iv[1] >= p - 1e-6) return true; return false; };
    const supported = (covLo, covHi, s, w) => {
      for (const p of [s - w / 2 + 0.02, s, s + w / 2 - 0.02]) {
        if (!pointCov(covLo, p) || !pointCov(covHi, p)) return false;
      }
      return true;
    };
    const place = (s, yc, w, h, kind) => {
      // Fallback merged planes span slightly stepped walls (offset spread up to 0.25 m).
      // Snap each window to the constituent wall segment under it so it sits 0.06 m proud
      // of the REAL surface (onWall <= 0.15), not the averaged plane.
      let o = off;
      if (snap) {
        // Snap to the geometrically nearest wall triangle across ALL buckets (true 3D
        // distance), then project its centroid onto this plane's normal. The window sits
        // 0.06 m proud of the REAL surface even when the merged plane spans stepped walls.
        const cx = nx * off + dx * s, cz = nz * off + dz * s;
        let bd = 1e9, bpx = 0, bpz = 0;
        for (const tr of allTris) {
          const d2 = ptTriDist2(cx, yc, cz, pos, tr.a, tr.b, tr.c);
          if (d2 < bd) { bd = d2; bpx = tr.px; bpz = tr.pz; }
        }
        if (bd < 1e9) o = nx * bpx + nz * bpz;
      }
      const x = nx * o + dx * s + nx * 0.06, z = nz * o + dz * s + nz * 0.06;
      rec.placed++; if (opts.audit) opts.audit.placed++;
      units.push({ x, y: yc, z, ry, w, h, kind, seed: Math.round((x * 73 + z * 131 + yc * 17) * 100) });
    };
    // r13 rule 4: gables and hip triangles get no windows. A window is only placed where the
    // wall is fully present across its width at its bottom AND top edge (coverage test below),
    // so the sloped apex of a gable never receives a window.
    const roofCap = ymax;
    const margin = Math.min(0.8, len * 0.25);
    if (opts.style === 'church') {
      // r13 church style (v2): tall pointed-arch windows ~60 % of the wall height; walls over
      // 20 m get two tiers (each window ~60 % of its tier). Runs of one plane are merged across
      // buttresses (see run split below), so the grid spans the whole plane; each bay slides
      // up to half a bay to find wall that is present over the window's full height, which
      // skips buttress faces and gaps. The head is a square rotated 45 deg in the wall plane.
      const CW = 1.6, HEAD = CW / 2;
      if (len < CW + 0.4 || usable < 3.0) { rec.killed = 'shortRun'; return 0; }
      const tiers = usable > 20 ? 2 : 1, tierH = usable / tiers;
      const fits = (sc, bottom, H) => {
        if (bottom + H > roofCap - 0.12) return false;
        const cl = coverage(bottom + 0.02), ch = coverage(bottom + H - 0.02), cm = coverage(bottom + H / 2);
        return supported(cl, ch, sc, CW) && supported(cm, cm, sc, CW);
      };
      const tryAt = (sc, t, fracs) => {
        for (const fr of fracs) {
          const H = Math.max(2.4, tierH * fr), bottom = base + t * tierH + (tierH - H) / 2;
          rec.candidates++;
          if (!fits(sc, bottom, H)) continue;
          const shaft = H - HEAD;
          place(sc, bottom + shaft / 2, CW, shaft, 'church');
          const u = units[units.length - 1];
          units.push({ ...u, y: bottom + shaft, w: CW / Math.SQRT2, h: CW / Math.SQRT2, rz: Math.PI / 4 });
          return true;
        }
        rec.rejCoverage++;
        return false;
      };
      const n = Math.max(1, Math.floor((len - 1.0) / spacing));
      for (let t = 0; t < tiers; t++) {
        let lastS = -1e9;
        for (let c = 0; c < n; c++) {
          const s0 = lerp(smin + margin, smax - margin, (c + 0.5) / n);
          for (let k = 0; k <= Math.floor(spacing / 0.5); k++) {
            const sc = s0 + (k % 2 ? 1 : -1) * Math.ceil(k / 2) * 0.25;
            if (sc - CW / 2 < smin || sc + CW / 2 > smax || sc - lastS < CW + 0.6) continue;
            if (tryAt(sc, t, [0.6, 0.5, 0.4])) { lastS = sc; break; }
          }
        }
      }
      // one-window rule: a wall >= 6 m long and >= 5.5 m high gets at least one window
      if (rec.placed === 0 && len >= 6 && usable >= 5.5) {
        for (let sc = smin + CW / 2; sc <= smax - CW / 2; sc += 0.25) if (tryAt(sc, 0, [0.6, 0.5, 0.4, 0.3])) break;
      }
      return rec.placed;
    }
    for (let f = 0; f < floors; f++) {
      const y = base + 0.9 + f * floorH + wh * 0.5;
      if (y + wh * 0.5 > roofCap - 0.12) { rec.rejRoofline++; if (opts.audit) opts.audit.kills.rooflineSlots++; continue; }
      if (narrow) {
        // One window per floor sized to the wall actually present at this height. High-rise
        // facets taper, so the supported interval narrows toward the roofline: fit the window
        // to it (down to 0.45 m on a >=0.55 m facet when floors>=6) instead of rejecting it.
        const cl = coverage(y - wh / 2 + 0.02), ch = coverage(y + wh / 2 - 0.02);
        const ivs = [];
        for (const a of cl) for (const bb of ch) {
          const lo = Math.max(a[0], bb[0], smin), hi = Math.min(a[1], bb[1], smax);
          if (hi > lo) ivs.push([lo, hi]);
        }
        let best = null;
        for (const iv of ivs) if (!best || iv[1] - iv[0] > best[1] - best[0]) best = iv;
        rec.candidates++;
        const minW = tallNarrow ? 0.45 : wWin;
        if (best) {
          const avail = best[1] - best[0];
          const w = Math.min(wWin, avail - 0.06);
          if (w >= minW && supported(cl, ch, (best[0] + best[1]) / 2, w)) {
            place((best[0] + best[1]) / 2, y, w, wh, 'window'); continue;
          }
        }
        rec.rejCoverage++; if (opts.audit) opts.audit.kills.coverageSlots++;
        continue;
      }
      // r13 rule 5: a ground-floor shopfront needs a wall >= 4 m; only one door per wall >= 11.5 m (12 m with triangulation tolerance).
      // houses (v3): r13 rule 5 (shopfront only on walls >= 4 m) undone.
      // pin fixes (houses): a narrow private house front (3-8 m, at street level) gets an
      // entrance: ground floor = door + one window, first floor = two windows.
      if (!opts.style && base < 4.0 && len >= 3.0 && len < 8.0 && (f === 0 || f === 1)) {
        const tryPlace = (s, yc, w, h, kind) => {
          rec.candidates++;
          const cl = coverage(yc - h / 2 + 0.02), ch = coverage(yc + h / 2 - 0.02);
          if (s - w / 2 < smin || s + w / 2 > smax || !supported(cl, ch, s, w)) { rec.rejCoverage++; return false; }
          place(s, yc, w, h, kind); return true;
        };
        if (f === 0) {
          if (usable >= 2.35) tryPlace(smin + margin + 0.6, base + 1.1, 1.1, 2.2, 'door');
          if (len >= 3.4) tryPlace(smax - margin - winW / 2, y, winW, wh, 'window');
        } else {
          if (len >= 2 * winW + 1.4) { tryPlace(smin + len / 3, y, winW, wh, 'window'); tryPlace(smin + 2 * len / 3, y, winW, wh, 'window'); }
          else tryPlace((smin + smax) / 2, y, winW, wh, 'window');
        }
        continue;
      }
      for (let c = 0; c < count; c++) {
        const s = lerp(smin + margin, smax - margin, (c + 0.5) / count);
        const isDoor = !opts.style && (f === 0 && c === Math.floor(count / 2) && base < 4.0 && usable >= 2.35);
        const w = isDoor ? 1.2 : winW, h = isDoor ? 2.2 : wh;
        const yc = isDoor ? base + 1.1 : y;
        rec.candidates++;
        const cl = coverage(yc - h / 2 + 0.02), ch = coverage(yc + h / 2 - 0.02);
        if (!supported(cl, ch, s, w)) {
          rec.rejCoverage++;
          if (opts.audit) { opts.audit.kills.coverageSlots++; if (!pointCov(cl, s)) opts.audit.coverageFail.b++; if (!pointCov(ch, s)) opts.audit.coverageFail.t++; }
          continue;
        }
        // T2: ground-floor units on low-based facades are shopfronts (own colour), so
        // the street level reads differently from the upper windows.
        place(s, yc, w, h, isDoor ? 'door' : (!opts.style && f === 0 && base < 4.0 ? 'shop' : 'window'));
      }
    }
    // Guarantee >=1 window on an eligible facade: scan for any fully-supported slot.
    // r13 rule 6 (no window in an empty wall) now applies only below 6 m x 5.5 m: a wall at
    // least 6 m long and 5.5 m high gets at least one window if any fully-supported slot exists.
    if (forceOne && rec.placed === 0) { // houses (v3): r13 rule 6 undone (pre-r13 forceOne)
      outer:
      for (let f = 0; f < floors; f++) {
        const y = base + 0.9 + f * floorH + wh * 0.5;
        if (y + wh * 0.5 > ymax - 0.12 || y - wh * 0.5 < base) continue;
        const cl = coverage(y - wh / 2 + 0.02), ch = coverage(y + wh / 2 - 0.02);
        for (let s = smin + winW / 2; s <= smax - winW / 2; s += 0.25) {
          if (supported(cl, ch, s, winW)) { place(s, y, winW, wh, 'window'); break outer; }
        }
      }
    }
    return rec.placed;
  };

  const units = [];
  const allRuns = [];   // for the coarse-plane fallback pass
  const allTris = [];   // every kept wall tri, for fallback on-wall snapping
  for (const bk of buckets.values()) {
    let nx = bk.nxS / bk.n, nz = bk.nzS / bk.n;
    const nl = Math.hypot(nx, nz) || 1; nx /= nl; nz /= nl;
    // Plane offset MUST be projected on the averaged normal, not averaged from each
    // triangle's own n·p: for slightly non-coplanar groups n·p drifts by δ·s with the
    // absolute along-wall coordinate s (hundreds of metres here), shifting the "average"
    // plane metres away from the real wall. N·centroid is translation-invariant.
    let off = 0;
    for (const tr of bk.tris) off += nx * tr.px + nz * tr.pz;
    off /= bk.tris.length;
    // Drop key-collision members that are not actually on this plane (>15 cm away).
    let kept = bk.tris.filter((tr) => Math.abs(nx * tr.px + nz * tr.pz - off) <= 0.15);
    if (opts.audit) opts.audit.triDropped += bk.tris.length - kept.length;
    if (!kept.length) { if (opts.audit) opts.audit.emptyBuckets++; continue; }
    off = 0;
    for (const tr of kept) off += nx * tr.px + nz * tr.pz;
    off /= kept.length;
    const dx = -nz, dz = nx;
    const tris = kept.map((tr) => {
      allTris.push(tr);
      const s = [pos[tr.a] * dx + pos[tr.a + 2] * dz, pos[tr.b] * dx + pos[tr.b + 2] * dz, pos[tr.c] * dx + pos[tr.c + 2] * dz];
      const y = [pos[tr.a + 1], pos[tr.b + 1], pos[tr.c + 1]];
      return { s, y, smin: Math.min(s[0], s[1], s[2]), smax: Math.max(s[0], s[1], s[2]), ymin: Math.min(y[0], y[1], y[2]), ymax: Math.max(y[0], y[1], y[2]), off: nx * tr.px + nz * tr.pz, a: tr.a, b: tr.b, c: tr.c, own: owner ? owner[tr.t] : -1 };
    });
    // Split into contiguous wall runs; a gap between buildings ends a run. Windows are
    // still coverage-tested, so even inside a run nothing is placed where wall is absent.
    tris.sort((p, q) => p.smin - q.smin);
    const runs = [];
    for (const tr of tris) {
      const last = runs[runs.length - 1];
      // church style: merge the pieces of one plane across buttresses (gap up to 12 m)
      // pin fixes (houses): a new building starts a new run, so each house front is glazed on its own
      if (last && tr.smin <= last.smax + (opts.style === 'church' ? 12.0 : 2.0) && (!owner || last.own === tr.own || last.own < 0 || tr.own < 0)) {
        last.tris.push(tr); if (last.own < 0) last.own = tr.own;
        last.smax = Math.max(last.smax, tr.smax);
        last.ymin = Math.min(last.ymin, tr.ymin);
        last.ymax = Math.max(last.ymax, tr.ymax);
      } else runs.push({ tris: [tr], smin: tr.smin, smax: tr.smax, ymin: tr.ymin, ymax: tr.ymax, own: tr.own });
    }
    for (const run of runs) {
      const len = run.smax - run.smin;
      const base = Math.max(run.ymin, minY);
      const usable = run.ymax - base;
      const rec = opts.audit ? {
        nx, nz, off, smin: run.smin, smax: run.smax, ymin: run.ymin, ymax: run.ymax,
        len, usable, base, killed: null, candidates: 0, rejRoofline: 0, rejCoverage: 0, placed: 0,
      } : { killed: null, candidates: 0, rejRoofline: 0, rejCoverage: 0, placed: 0 };
      if (opts.audit) opts.audit.runs.push(rec);
      glazePlane(run.tris, run.smin, run.smax, run.ymin, run.ymax, nx, nz, off, rec, false);
      if (opts.audit && rec.killed) opts.audit.kills[rec.killed]++;
      allRuns.push({ nx, nz, off, smin: run.smin, smax: run.smax, ymin: run.ymin, ymax: run.ymax, tris: run.tris, placed: rec.placed });
    }
  }
  // Per-facade-plane fallback (r10): merge coplanar runs (angle 0.03 rad / offset 0.25 m,
  // s-gap 2 m) so pilasters / stepped fragments / erkers glaze as ONE facade instead of
  // dying as short runs. Only planes that got ZERO windows from the per-run pass and are
  // eligible (street-scale length >= 6 m and usable height >= 5.5 m ≈ 2 floors) are glazed
  // here, with a >= 1-window guarantee. Coverage still rejects real voids (arcades, glass).
  const coarse = new Map();
  for (const r of allRuns) {
    const k = Math.round(Math.atan2(r.nx, r.nz) / 0.03) + '_' + Math.round(r.off / 0.25);
    let g = coarse.get(k); if (!g) { g = []; coarse.set(k, g); } g.push(r);
  }
  for (const g of coarse.values()) {
    g.sort((a, b) => a.smin - b.smin);
    const merged = [];
    for (const r of g) {
      const last = merged[merged.length - 1];
      if (last && r.smin <= last.smax + 2.0 && Math.abs(r.off - last.off) < 0.3) {
        last.smax = Math.max(last.smax, r.smax);
        last.ymin = Math.min(last.ymin, r.ymin); last.ymax = Math.max(last.ymax, r.ymax);
        last.placed += r.placed;
        last.tris = last.tris.concat(r.tris);
        last.nxS += r.nx; last.nzS += r.nz; last.n++;
        last.offS += r.off * r.tris.length; last.ntri += r.tris.length;
        last.off = last.offS / last.ntri;
        last.segs.push({ smin: r.smin, smax: r.smax, off: r.off });
      } else merged.push({
        smin: r.smin, smax: r.smax, ymin: r.ymin, ymax: r.ymax, placed: r.placed, tris: r.tris.slice(),
        nxS: r.nx, nzS: r.nz, n: 1, offS: r.off * r.tris.length, ntri: r.tris.length, off: r.off,
        segs: [{ smin: r.smin, smax: r.smax, off: r.off }],
      });
    }
    for (const m of merged) {
      const len = m.smax - m.smin;
      const usable = m.ymax - Math.max(m.ymin, minY);
      if (m.placed > 0 || len < 6 || usable < 5.5) continue;
      let nx = m.nxS / m.n, nz = m.nzS / m.n;
      const nl = Math.hypot(nx, nz) || 1; nx /= nl; nz /= nl;
      const off = m.offS / m.ntri;
      const rec = opts.audit ? {
        nx, nz, off, smin: m.smin, smax: m.smax, ymin: m.ymin, ymax: m.ymax,
        len, usable, base: Math.max(m.ymin, minY), killed: null, candidates: 0, rejRoofline: 0, rejCoverage: 0, placed: 0, fallback: true,
      } : { killed: null, candidates: 0, rejRoofline: 0, rejCoverage: 0, placed: 0 };
      if (opts.audit) opts.audit.runs.push(rec);
      glazePlane(m.tris, m.smin, m.smax, m.ymin, m.ymax, nx, nz, off, rec, true, true);
      if (opts.audit && rec.killed) opts.audit.kills[rec.killed]++;
    }
  }
  // r11 narrow-facet guarantees. Operate on individual runs (NOT the coarse merge) so
  // non-coplanar facets of a tower stay separate and each gets its own window. Windows
  // snap to the nearest real wall triangle (onWall <= 0.15) and respect minY / roofline.
  let bldgTop = -1e9, bldgBot = 1e9;
  for (const r of allRuns) { if (r.ymax > bldgTop) bldgTop = r.ymax; if (r.ymin < bldgBot) bldgBot = r.ymin; }
  const bldgH = bldgTop - bldgBot;
  const narrowRetry = (r, w) => {
    const len = r.smax - r.smin, usable = r.ymax - Math.max(r.ymin, minY);
    if (len < w + 0.1 || usable < 1.5) return 0;
    const rec = opts.audit ? {
      nx: r.nx, nz: r.nz, off: r.off, smin: r.smin, smax: r.smax, ymin: r.ymin, ymax: r.ymax,
      len, usable, base: Math.max(r.ymin, minY), killed: null, candidates: 0, rejRoofline: 0, rejCoverage: 0, placed: 0, narrow: true,
    } : { killed: null, candidates: 0, rejRoofline: 0, rejCoverage: 0, placed: 0 };
    if (opts.audit) opts.audit.runs.push(rec);
    const p = glazePlane(r.tris, r.smin, r.smax, r.ymin, r.ymax, r.nx, r.nz, r.off, rec, false, true, w);
    if (opts.audit && rec.killed) opts.audit.kills[rec.killed]++;
    r.placed += p;
    return p;
  };
  // (1) Tall buildings (h >= 9 m, >= 3 floors): a 0.7 m window on every unglazed facet
  //     >= 0.8 m (tower pilaster strips are ~0.8-1.0 m wide), one per floor. Goal: no
  //     tall building left with zero windows. Non-coplanar facets stay separate.
  // r13 rule 6: the forced retry passes (tall-building and small-building "at least N windows")
  // are disabled. They put windows on pilasters and blank walls; a bare wall is correct.
  if (bldgH >= 9) for (const r of allRuns) if (r.placed === 0) narrowRetry(r, 0.7);
  // (2) Small buildings (h >= 6 m) still carrying only a "couple" (< 3 windows): glaze
  //     each unglazed facade >= 3 m with a 0.8 m window, one per floor (usable >= 1.5 m
  //     catches ground-floor bands split by a horizontal course). Goal: no h >= 6 m
  //     building with < 3 windows unless its facades are genuinely too short / low.
  if (bldgH >= 6 && units.length < 3) for (const r of allRuns) if (r.placed === 0 && (r.smax - r.smin) >= 3) narrowRetry(r, 0.8);
  return units;
}

// RD New -> scene coords (single documented transform).
export function rdToScene(x, y, z, origin = TRANSFORM_DEFAULT) {
  return [x - origin[0], z, -(y - origin[1])];
}
const TRANSFORM_DEFAULT = [136680, 455680];