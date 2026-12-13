// Facade openings (windows + one street door) derived from the building walls.
//
// Rules (same at every zoom level — the district and street tiers both use the full set):
//  - walls are taken per building (triangle owner), grouped into planar wall faces;
//  - a wall shared with a neighbouring building (opposite normal, same line, overlapping
//    height) is skipped; pieces shorter than MIN_LEN (~2 m) get nothing;
//  - floors: first 3.5 m, then 3 m each; window 1.0 m wide, 1.4 m tall, sill 0.95 m above floor;
//  - windows spaced ~1.75 m along the wall, at least EDGE (0.6 m) from the wall ends;
//  - one door per building on the ground floor, on its longest wall face;
//  - nothing above the cornice (building top) and nothing where the wall is not present
//    (coverage test at the bottom and top of every opening);
//  - openings sit PROUD of the wall by 6 cm (outward normal).
import { wallFaceNormals } from './geo.js';

const GROUND_H = 3.5, FLOOR_H = 3.0;
const WIN_W = 1.0, WIN_H = 1.4, SILL = 0.95;
// ?nowin in the URL drops the window and door units (plain facades): used only by the repaint tile export (export.html?nowin=1).
const NOWIN_MODE = typeof location !== 'undefined' ? new URLSearchParams(location.search).get('nowin') : null;
// ?nowin=pale keeps the windows and doors as pale hints (drawn in buildings.js); any other ?nowin drops them.
const NO_WINDOWS = NOWIN_MODE !== null && NOWIN_MODE !== 'pale';   // sill raised from 0.6 m: ground-floor windows no longer sit at street level
const STEP = 1.75, EDGE = 0.6, MIN_LEN = 2.0;
const DOOR_W = 1.1, DOOR_H = 2.2, MIN_DOOR_LEN = 3.0;
const CORNICE_GAP = 0.5, PROUD = 0.06;
const SHARED_OFF = 0.3;      // max offset between two coincident wall lines (m)
const SHARED_DY = 3.0;       // min vertical overlap for a shared wall (m)

// 24 residential buildings on named streets with too few windows (review/facade-sample/loose_coverage_ids.json)
const LOOSE_IDS = new Set([
  'NL.IMBAG.Pand.0344100000070353',  // Janskerkhof 3 (Faculteit Rechten), gabled pink front
  'NL.IMBAG.Pand.0344100000054260',  // neighbour on Janskerkhof
  // Nicolaaskerkhof square, small houses on the south-west side (base windows 51-61% of expected; 150 m2 threshold dropped)
  'NL.IMBAG.Pand.0344100000040876',
  'NL.IMBAG.Pand.0344100000034120',
  'NL.IMBAG.Pand.0344100000076162',
  'NL.IMBAG.Pand.0344100000042586',
  'NL.IMBAG.Pand.0344100000012015',
  'NL.IMBAG.Pand.0344100000001245',
  'NL.IMBAG.Pand.0344100000010612',
  'NL.IMBAG.Pand.0344100000011146',
  'NL.IMBAG.Pand.0344100000012471',
  'NL.IMBAG.Pand.0344100000013961',
  'NL.IMBAG.Pand.0344100000015809',
  'NL.IMBAG.Pand.0344100000022358',
  'NL.IMBAG.Pand.0344100000022925',
  'NL.IMBAG.Pand.0344100000026007',
  'NL.IMBAG.Pand.0344100000026639',
  'NL.IMBAG.Pand.0344100000026666',
  'NL.IMBAG.Pand.0344100000027632',
  'NL.IMBAG.Pand.0344100000028756',
  'NL.IMBAG.Pand.0344100000029226',
  'NL.IMBAG.Pand.0344100000030710',
  'NL.IMBAG.Pand.0344100000030803',
  'NL.IMBAG.Pand.0344100000031277',
  'NL.IMBAG.Pand.0344100000039750',
  'NL.IMBAG.Pand.0344100000040956',
  'NL.IMBAG.Pand.0344100000044566',
  'NL.IMBAG.Pand.0344100000047377',
  'NL.IMBAG.Pand.0344100000068704',
  'NL.IMBAG.Pand.0344100000069829',
  'NL.IMBAG.Pand.0344100000137802',
  'NL.IMBAG.Pand.0344100000018367',  // Van Asch van Wijckskade 20 (owner 2026-12-09: half the windows missing)
]);

// Blank wall patches of Nijntje (Centraal block, 0344100000154560): faces with windows at ~0-25% of their floors.
// Only these faces skip the coverage test; matched by wall normal and offset.
const FILL_FACES = [
  { id: 'NL.IMBAG.Pand.0344100000154560', nx: -0.82, nz: 0.58, off: -24.4 },
  { id: 'NL.IMBAG.Pand.0344100000154560', nx: -0.82, nz: 0.58, off: -24.7 },
  { id: 'NL.IMBAG.Pand.0344100000154560', nx: -0.84, nz: 0.55, off: -48.0 },
];
function isFillFace(face, meta) {
  if (!meta) return false;
  return FILL_FACES.some((g) => g.id === meta.id && Math.abs(g.nx - face.nx) < 0.03 && Math.abs(g.nz - face.nz) < 0.03 && Math.abs(g.off - face.off) < 0.3);
}

// Build planar wall faces per building. A face keeps the triangles' vertices (x,y,z) so it
// can be measured in any horizontal basis later.
function collectFaces(pos, nor, idx, owner, triCount, fn) {
  const vi = (t, k) => (idx ? idx[t * 3 + k] : t * 3 + k) * 3;
  const buckets = new Map();
  for (let t = 0; t < triCount; t++) {
    const bi = owner[t];
    if (bi < 0) continue;
    let nx = fn[t * 3], ny = fn[t * 3 + 1], nz = fn[t * 3 + 2];
    if (Math.abs(ny) > 0.35) continue;          // roofs / ground
    const nl = Math.hypot(nx, nz);
    if (nl < 0.5) continue;
    nx /= nl; nz /= nl;
    const a = vi(t, 0), b = vi(t, 1), c = vi(t, 2);
    const px = (pos[a] + pos[b] + pos[c]) / 3, pz = (pos[a + 2] + pos[b + 2] + pos[c + 2]) / 3;
    const key = bi + '|' + Math.round(Math.atan2(nx, nz) / 0.03) + '_' + Math.round((nx * px + nz * pz) / 0.08);
    let f = buckets.get(key);
    if (!f) { f = { bi, sx: 0, sz: 0, n: 0, tris: [] }; buckets.set(key, f); }
    f.sx += nx; f.sz += nz; f.n++;
    f.tris.push({ x: [pos[a], pos[b], pos[c]], y: [pos[a + 1], pos[b + 1], pos[c + 1]], z: [pos[a + 2], pos[b + 2], pos[c + 2]] });
  }
  const faces = [];
  for (const f of buckets.values()) {
    let nx = f.sx / f.n, nz = f.sz / f.n;
    const nl = Math.hypot(nx, nz) || 1; nx /= nl; nz /= nl;
    let off = 0, ymin = Infinity, ymax = -Infinity;
    for (const tr of f.tris) {
      off += nx * (tr.x[0] + tr.x[1] + tr.x[2]) / 3 + nz * (tr.z[0] + tr.z[1] + tr.z[2]) / 3;
      for (let k = 0; k < 3; k++) { ymin = Math.min(ymin, tr.y[k]); ymax = Math.max(ymax, tr.y[k]); }
    }
    off /= f.tris.length;
    faces.push({ bi: f.bi, nx, nz, off, dx: -nz, dz: nx, ymin, ymax, tris: f.tris, s0: 0, s1: 0 });
  }
  for (const fc of faces) {
    let s0 = Infinity, s1 = -Infinity;
    for (const tr of fc.tris) for (let k = 0; k < 3; k++) {
      const s = fc.dx * tr.x[k] + fc.dz * tr.z[k];
      s0 = Math.min(s0, s); s1 = Math.max(s1, s);
    }
    fc.s0 = s0; fc.s1 = s1;
  }
  return faces;
}

// s-interval of face q, measured on the basis of face p.
function sRangeIn(p, q) {
  let s0 = Infinity, s1 = -Infinity;
  for (const tr of q.tris) for (let k = 0; k < 3; k++) {
    const s = p.dx * tr.x[k] + p.dz * tr.z[k];
    s0 = Math.min(s0, s); s1 = Math.max(s1, s);
  }
  return [s0, s1];
}

// Parts of [a,b] not covered by a shared wall of another building (same line, opposite normal).
function freeIntervals(p, a, b, faces) {
  let free = [[a, b]];
  for (const q of faces) {
    if (q.bi === p.bi) continue;
    if (p.nx * q.nx + p.nz * q.nz > -0.95) continue;          // not facing back-to-back
    if (Math.abs(p.off + q.off) > SHARED_OFF) continue;       // not the same line
    if (Math.min(p.ymax, q.ymax) - Math.max(p.ymin, q.ymin) < SHARED_DY) continue;
    const [qa, qb] = sRangeIn(p, q);
    const next = [];
    for (const [x0, x1] of free) {
      if (qb <= x0 || qa >= x1) { next.push([x0, x1]); continue; }
      if (qa > x0) next.push([x0, qa]);
      if (qb < x1) next.push([qb, x1]);
    }
    free = next;
  }
  return free.filter(([x0, x1]) => x1 - x0 >= MIN_LEN);
}

// Exact union of s-intervals where the face's wall exists at height h.
function coverageAt(face, h) {
  const ivs = [];
  for (const tr of face.tris) {
    const xs = [];
    for (let e = 0; e < 3; e++) {
      const i = e, j = (e + 1) % 3;
      const yi = tr.y[i], yj = tr.y[j];
      if ((yi <= h && yj > h) || (yj <= h && yi > h)) {
        const tt = (h - yi) / (yj - yi);
        const si = face.dx * tr.x[i] + face.dz * tr.z[i], sj = face.dx * tr.x[j] + face.dz * tr.z[j];
        xs.push(si + (sj - si) * tt);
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
}

const inCov = (cov, p) => cov.some(([a, b]) => a <= p + 1e-6 && b >= p - 1e-6);

// An opening [s0,s1] x [y0,y1] is kept only if its bottom and top edges are backed by wall.
// Loose coverage (preview sample only): for the buildings in LOOSE_IDS the coverage test is skipped.
function supportedOpening(face, s0, s1, y0, y1, loose = false) {
  if (loose) return true;
  const cl = coverageAt(face, y0 + 0.02), ch = coverageAt(face, y1 - 0.02);
  for (const p of [s0 + 0.02, (s0 + s1) / 2, s1 - 0.02]) {
    if (!inCov(cl, p) || !inCov(ch, p)) return false;
  }
  return true;
}

// distance from point (px,pz) to segment g = [x1,z1,x2,z2,nx,nz] in the plane
function distToSeg(px, pz, g) {
  const [x1, z1, x2, z2] = g;
  const dx = x2 - x1, dz = z2 - z1;
  const L2 = dx * dx + dz * dz;
  const t = L2 > 0 ? Math.max(0, Math.min(1, ((px - x1) * dx + (pz - z1) * dz) / L2)) : 0;
  return Math.hypot(px - (x1 + t * dx), pz - (z1 + t * dz));
}
const BLIND_GAP = 1.5;   // openings within this distance of a blind segment, facing the same way, are dropped

function emit(out, face, s, yc, w, h, kind) {
  const x = face.nx * (face.off + PROUD) + face.dx * s;
  const z = face.nz * (face.off + PROUD) + face.dz * s;
  out.push({ x, y: yc, z, ry: Math.atan2(face.nx, face.nz), w, h, kind, seed: Math.round((x * 73 + z * 131 + yc * 17) * 100) });
}

// pos/nor: interleaved stride-3 vertex arrays; idx: optional index array;
// owner: building index per triangle (-1 = not a facade); buildings: meta per index with base/top.
export function facadeUnitsFootprint(pos, nor, idx, owner, buildings) {
  const triCount = idx ? idx.length / 3 : pos.length / 9;
  if (!triCount) return [];
  const fn = wallFaceNormals(pos, nor, idx);
  const faces = collectFaces(pos, nor, idx, owner, triCount, fn);
  // group the usable wall segments per building, so the door goes on its longest facade
  const perBuilding = new Map();
  for (const face of faces) {
    const meta = buildings[face.bi] || {};
    const base = meta.base !== undefined ? meta.base : face.ymin;
    const cap = (meta.top !== undefined ? Math.min(meta.top, face.ymax) : face.ymax) - CORNICE_GAP;
    if (cap - base < WIN_H + SILL) continue;
    for (const [a, b] of freeIntervals(face, face.s0, face.s1, faces)) {
      let list = perBuilding.get(face.bi);
      if (!list) { list = []; perBuilding.set(face.bi, list); }
      list.push({ face, a, b, base, cap });
    }
  }
  const out = [];
  for (const [bi, segs] of perBuilding) {
    const start = out.length;
    const loose = !!(buildings[bi] && LOOSE_IDS.has(buildings[bi].id));
    let door = null;
    for (const sg of segs) {
      if (sg.b - sg.a < MIN_DOOR_LEN) continue;
      if (!door || sg.b - sg.a > door.b - door.a) door = sg;
    }
    let doorS = null;
    if (door && door.base < 4.0) {
      const s = (door.a + door.b) / 2;
      if (supportedOpening(door.face, s - DOOR_W / 2, s + DOOR_W / 2, door.base + 0.05, door.base + DOOR_H)) {
        doorS = s;
        if (!NO_WINDOWS) emit(out, door.face, s, door.base + DOOR_H / 2, DOOR_W, DOOR_H, 'door');
      }
    }
    for (const sg of segs) {
      const { face, a, b, base, cap } = sg;
      const avail = b - a - 2 * EDGE;
      if (avail < 0) continue;
      const k = Math.round(avail / STEP);
      const positions = [];
      if (k === 0) positions.push((a + b) / 2);
      else for (let i = 0; i <= k; i++) positions.push(a + EDGE + (i * avail) / k);
      // floor bottoms: ground floor, then every FLOOR_H above GROUND_H
      for (let f = 0; ; f++) {
        const fb = f === 0 ? base : base + GROUND_H + (f - 1) * FLOOR_H;
        const yc = fb + SILL + WIN_H / 2;
        if (yc + WIN_H / 2 > cap) break;
        for (const s of positions) {
          if (f === 0 && doorS !== null && face === door.face && Math.abs(s - doorS) < DOOR_W / 2 + WIN_W / 2 + 0.2) continue;
          if (!supportedOpening(face, s - WIN_W / 2, s + WIN_W / 2, yc - WIN_H / 2, yc + WIN_H / 2, loose || isFillFace(face, buildings[bi]))) continue;
          if (!NO_WINDOWS) emit(out, face, s, yc, WIN_W, WIN_H, 'window');
        }
      }
    }
    // blind walls (meta.blind, e.g. prison walls facing the canals): drop openings on them
    const blind = buildings[bi] && buildings[bi].blind;
    if (blind && blind.length) {
      let w = start;
      for (let i = start; i < out.length; i++) {
        const u = out[i];
        const nx = Math.sin(u.ry), nz = Math.cos(u.ry);   // unit normal of the opening's face
        if (!blind.some((g) => g[4] * nx + g[5] * nz > 0.8 && distToSeg(u.x, u.z, g) < BLIND_GAP)) out[w++] = u;
      }
      out.length = w;
    }
  }
  return out;
}
