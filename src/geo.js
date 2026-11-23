// Pure geometry/math helpers. ZERO three imports -> node-testable.
export const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
export const lerp = (a, b, t) => a + (b - a) * t;
export function hash01(seed) {
  let h = (seed | 0) * 2654435761 % 4294967296;
  h = (h ^ (h >>> 13)) * 1274126177 % 4294967296;
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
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
  const floors = clamp(b.floors || Math.round((b.top - b.base) / floorH), 1, 8);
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

// Window/door placements derived from ACTUAL vertical wall triangles (not a bbox).
// pos/nor: interleaved vertex arrays (stride 3); idx: optional index array.
// Groups coplanar wall triangles into plane buckets, then lays a window grid on each
// real wall face. Windows therefore sit on walls only — never float over courtyards.
export function facadeUnitsFromWalls(pos, nor, idx, opts = {}) {
  const floorH = opts.floorH || 2.9, winW = opts.winW || 1.1, winH = opts.winH || 1.5;
  const spacing = opts.spacing || 2.4;
  const triCount = idx ? idx.length / 3 : pos.length / 9;
  const buckets = new Map();
  const vi = (t, k) => (idx ? idx[t * 3 + k] : t * 3 + k) * 3;
  for (let t = 0; t < triCount; t++) {
    const a = vi(t, 0), b = vi(t, 1), c = vi(t, 2);
    let nx = (nor[a] + nor[b] + nor[c]) / 3;
    const ny = (nor[a + 1] + nor[b + 1] + nor[c + 1]) / 3;
    let nz = (nor[a + 2] + nor[b + 2] + nor[c + 2]) / 3;
    if (Math.abs(ny) > 0.35) continue;            // skip roofs / ground
    const nl = Math.hypot(nx, nz);
    if (nl < 0.5) continue;
    nx /= nl; nz /= nl;
    const px = (pos[a] + pos[b] + pos[c]) / 3, pz = (pos[a + 2] + pos[b + 2] + pos[c + 2]) / 3;
    const off = nx * px + nz * pz;
    const key = Math.round(Math.atan2(nx, nz) / 0.0873) + '_' + Math.round(off / 0.4);
    let bk = buckets.get(key);
    if (!bk) { bk = { nxS: 0, nzS: 0, offS: 0, n: 0, smin: 1e9, smax: -1e9, ymin: 1e9, ymax: -1e9 }; buckets.set(key, bk); }
    bk.nxS += nx; bk.nzS += nz; bk.offS += off; bk.n++;
    const dx = -nz, dz = nx;
    for (const v of [a, b, c]) {
      const s = pos[v] * dx + pos[v + 2] * dz;
      if (s < bk.smin) bk.smin = s; if (s > bk.smax) bk.smax = s;
      const y = pos[v + 1];
      if (y < bk.ymin) bk.ymin = y; if (y > bk.ymax) bk.ymax = y;
    }
  }
  const units = [];
  for (const bk of buckets.values()) {
    let nx = bk.nxS / bk.n, nz = bk.nzS / bk.n;
    const nl = Math.hypot(nx, nz) || 1; nx /= nl; nz /= nl;
    const off = bk.offS / bk.n, dx = -nz, dz = nx;
    const len = bk.smax - bk.smin, height = bk.ymax - bk.ymin;
    if (len < 3 || height < 2) continue;
    // Never place glazing below street level: retaining walls (werfmuur) run down to the
    // water, and windows there project onto the canal surface ("windows in the river").
    const minY = opts.minY !== undefined ? opts.minY : 3.0;
    const base = Math.max(bk.ymin, minY);
    const usable = bk.ymax - base;
    if (usable < 2) continue;
    const count = Math.max(1, Math.floor((len - 1.5) / spacing));
    const floors = clamp(Math.round(usable / floorH), 1, 8);
    const ry = Math.atan2(nx, nz);
    for (let f = 0; f < floors; f++) {
      const y = base + 1.0 + f * floorH + winH * 0.5;
      if (y + winH * 0.5 > bk.ymax - 0.3) continue;
      for (let c = 0; c < count; c++) {
        const s = lerp(bk.smin + 0.8, bk.smax - 0.8, (c + 0.5) / count);
        const x = nx * off + dx * s + nx * 0.06;
        const z = nz * off + dz * s + nz * 0.06;
        const isDoor = (f === 0 && c === Math.floor(count / 2) && base < 4.0);
        units.push({
          x, y: isDoor ? base + 1.1 : y, z, ry,
          w: isDoor ? 1.2 : winW, h: isDoor ? 2.2 : winH,
          kind: isDoor ? 'door' : 'window',
          seed: Math.round((x * 73 + z * 131 + y * 17) * 100),
        });
      }
    }
  }
  return units;
}

// RD New -> scene coords (single documented transform).
export function rdToScene(x, y, z, origin = TRANSFORM_DEFAULT) {
  return [x - origin[0], z, -(y - origin[1])];
}
const TRANSFORM_DEFAULT = [136680, 455680];