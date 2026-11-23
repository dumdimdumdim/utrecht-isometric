import { test } from 'node:test';
import assert from 'node:assert/strict';
import { facadeUnitsFromWalls, wallFaceNormals } from '../src/geo.js';

// ---- synthetic geometry helpers ----------------------------------------------

// Quad with corners given around its perimeter; triangles are wound so the geometric
// normal matches nOut. Returns {pos, nor} pieces (stride-3, non-indexed).
function quad(c0, c1, c2, c3, nOut) {
  const tris = [[c0, c1, c2], [c0, c2, c3]];
  const [a, b, c] = tris[0];
  const e1 = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
  const e2 = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
  const g = [e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]];
  const dot = g[0] * nOut[0] + g[1] * nOut[1] + g[2] * nOut[2];
  if (dot < 0) for (const t of tris) { const tmp = t[1]; t[1] = t[2]; t[2] = tmp; }
  const pos = [], nor = [];
  for (const t of tris) for (const v of t) { pos.push(...v); nor.push(...nOut); }
  return { pos, nor };
}

// Closed box shell. inward=true reverses every triangle AND negates the baked normals,
// reproducing the ~20% of 3DBAG shells that are baked with inward winding.
function makeBox(x0, x1, y0, y1, z0, z1, inward = false) {
  const faces = [
    quad([x1, y0, z0], [x1, y0, z1], [x1, y1, z1], [x1, y1, z0], [1, 0, 0]),
    quad([x0, y0, z0], [x0, y0, z1], [x0, y1, z1], [x0, y1, z0], [-1, 0, 0]),
    quad([x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1], [0, 0, 1]),
    quad([x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [0, 0, -1]),
    quad([x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1], [0, 1, 0]),
    quad([x0, y0, z0], [x1, y0, z0], [x1, y0, z1], [x0, y0, z1], [0, -1, 0]),
  ];
  const pos = [], nor = [];
  for (const f of faces) {
    if (inward) {
      for (let t = 0; t < f.pos.length; t += 9) {
        // reverse each triangle (v2, v1, v0) and negate baked normals -> inward shell
        for (const off of [6, 3, 0]) {
          pos.push(f.pos[t + off], f.pos[t + off + 1], f.pos[t + off + 2]);
          nor.push(-f.nor[t + off], -f.nor[t + off + 1], -f.nor[t + off + 2]);
        }
      }
    } else { pos.push(...f.pos); nor.push(...f.nor); }
  }
  return { pos: new Float32Array(pos), nor: new Float32Array(nor) };
}

function concat(...parts) {
  const pos = [], nor = [];
  for (const p of parts) { pos.push(...p.pos); nor.push(...p.nor); }
  return { pos: new Float32Array(pos), nor: new Float32Array(nor) };
}

const dirOf = (u) => [Math.sin(u.ry), 0, Math.cos(u.ry)];
const dot3 = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

// ---- orientation ---------------------------------------------------------------

test('wallFaceNormals: outward box stays outward, inward box is flipped outward', () => {
  for (const inward of [false, true]) {
    const { pos, nor } = makeBox(0, 10, 0, 12, 0, 8, inward);
    const fn = wallFaceNormals(pos, nor, null);
    const triCount = pos.length / 9;
    assert.equal(fn.length, triCount * 3);
    for (let t = 0; t < triCount; t++) {
      const a = t * 9;
      const cx = (pos[a] + pos[a + 3] + pos[a + 6]) / 3;
      const cy = (pos[a + 1] + pos[a + 4] + pos[a + 7]) / 3;
      const cz = (pos[a + 2] + pos[a + 5] + pos[a + 8]) / 3;
      // expected outward normal of the face this triangle belongs to
      let exp;
      if (Math.abs(cx - 10) < 1e-3) exp = [1, 0, 0];
      else if (Math.abs(cx) < 1e-3) exp = [-1, 0, 0];
      else if (Math.abs(cz - 8) < 1e-3) exp = [0, 0, 1];
      else if (Math.abs(cz) < 1e-3) exp = [0, 0, -1];
      else if (Math.abs(cy - 12) < 1e-3) exp = [0, 1, 0];
      else exp = [0, -1, 0];
      const n = [fn[t * 3], fn[t * 3 + 1], fn[t * 3 + 2]];
      assert.ok(dot3(n, exp) > 0.99, `tri ${t} (inward=${inward}) normal ${n} must face ${exp}`);
      assert.ok(Math.abs(Math.hypot(...n) - 1) < 1e-5, 'unit normal');
    }
  }
});

test('wallFaceNormals: open patch keeps the baked normal (no volume to trust)', () => {
  // single quad at x=10 whose WINDING points -X but baked normal is +X (open surface)
  const pos = new Float32Array([10, 0, 0, 10, 0, 12, 10, 9, 12, 10, 0, 0, 10, 9, 12, 10, 9, 0]);
  const nor = new Float32Array([1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0, 1, 0, 0]);
  const fn = wallFaceNormals(pos, nor, null);
  for (let t = 0; t < 2; t++) assert.ok(fn[t * 3] > 0.99, 'open patch uses baked +X');
});

// ---- placement invariants --------------------------------------------------------

test('windows on an INWARD-wound closed box face outward and sit 0.06 off the wall', () => {
  const { pos, nor } = makeBox(0, 10, 0, 12, 0, 8, true);
  const u = facadeUnitsFromWalls(pos, nor, null);
  assert.ok(u.length > 10, `expected a glazed box, got ${u.length} units`);
  for (const w of u) {
    const d = dirOf(w);
    let exp, plane;
    if (Math.abs(w.x - 10.06) < 0.05) { exp = [1, 0, 0]; plane = w.x - 10; }
    else if (Math.abs(w.x + 0.06) < 0.05) { exp = [-1, 0, 0]; plane = -w.x; }
    else if (Math.abs(w.z - 8.06) < 0.05) { exp = [0, 0, 1]; plane = w.z - 8; }
    else if (Math.abs(w.z + 0.06) < 0.05) { exp = [0, 0, -1]; plane = -w.z; }
    else assert.fail(`unit at (${w.x},${w.z}) is not on any box face`);
    assert.ok(dot3(d, exp) > 0.99, 'window must face OUTWARD despite inward baked winding');
    assert.ok(Math.abs(plane - 0.06) < 0.02, 'window offset 0.06 m proud of the wall');
    assert.ok(w.y - w.h / 2 >= 2.99, 'no glazing below street level');
    assert.ok(w.y + w.h / 2 <= 12.0, 'no glazing above the roofline');
  }
  assert.ok(u.some(w => w.kind === 'door'));
});

test('no window bridges the gap between two separate buildings on one plane line', () => {
  // two coplanar wall segments at x=10 with a 6 m alley between them
  const wall = (z0, z1) => quad([10, 0, z0], [10, 0, z1], [10, 9, z1], [10, 9, z0], [1, 0, 0]);
  const { pos, nor } = concat(wall(0, 10), wall(16, 26));
  const u = facadeUnitsFromWalls(pos, nor, null);
  assert.ok(u.length > 0);
  for (const w of u) {
    const s0 = w.z - w.w / 2, s1 = w.z + w.w / 2;
    assert.ok(s1 <= 10 + 1e-6 || s0 >= 16 - 1e-6,
      `window rect [${s0.toFixed(2)},${s1.toFixed(2)}] floats inside the 10..16 alley`);
  }
});

test('even a 1 m gap (merged run) gets no window — full-rectangle coverage is enforced', () => {
  const wall = (z0, z1) => quad([10, 0, z0], [10, 0, z1], [10, 9, z1], [10, 9, z0], [1, 0, 0]);
  const { pos, nor } = concat(wall(0, 10), wall(11, 21));
  const u = facadeUnitsFromWalls(pos, nor, null);
  assert.ok(u.length > 0);
  for (const w of u) {
    const s0 = w.z - w.w / 2, s1 = w.z + w.w / 2;
    assert.ok(s1 <= 10 + 1e-6 || s0 >= 11 - 1e-6, 'window straddles the 1 m gap');
  }
});

test('tower merged with a low wall: no windows hover above the low roofline', () => {
  // low wall z 0..20 up to y=6, tower z 20..26 up to y=24, same plane x=10 (one run)
  const low = quad([10, 0, 0], [10, 0, 20], [10, 6, 20], [10, 6, 0], [1, 0, 0]);
  const tower = quad([10, 0, 20], [10, 0, 26], [10, 24, 26], [10, 24, 20], [1, 0, 0]);
  const { pos, nor } = concat(low, tower);
  const u = facadeUnitsFromWalls(pos, nor, null);
  assert.ok(u.length > 0);
  let high = 0;
  for (const w of u) {
    if (w.y - w.h / 2 > 6.3) {
      high++;
      assert.ok(w.z - w.w / 2 >= 20 - 1e-6 && w.z + w.w / 2 <= 26 + 1e-6,
        `high window at z=${w.z} hangs above the 6 m low wall (outside the tower)`);
    } else {
      assert.ok(w.y + w.h / 2 <= 6.0 + 1e-6 || w.z - w.w / 2 >= 20 - 1e-6,
        'window above low wall must belong to the tower footprint');
    }
  }
  assert.ok(high > 0, 'tower itself must still be glazed');
});

test('wall with a notch: no glazing inside the missing surface', () => {
  // full-height sides z 0..4 and 8..12; centre z 4..8 exists only above y=6
  const left = quad([10, 0, 0], [10, 0, 4], [10, 9, 4], [10, 9, 0], [1, 0, 0]);
  const right = quad([10, 0, 8], [10, 0, 12], [10, 9, 12], [10, 9, 8], [1, 0, 0]);
  const top = quad([10, 6, 4], [10, 6, 8], [10, 9, 8], [10, 9, 4], [1, 0, 0]);
  const { pos, nor } = concat(left, right, top);
  const u = facadeUnitsFromWalls(pos, nor, null);
  assert.ok(u.length > 0);
  for (const w of u) {
    const inNotchS = w.z + w.w / 2 > 4 + 1e-6 && w.z - w.w / 2 < 8 - 1e-6;
    if (inNotchS) assert.ok(w.y - w.h / 2 >= 6 - 0.05,
      `window at y=${w.y} z=${w.z} floats inside the notch (wall absent below y=6)`);
  }
});

test('parallel walls 0.3 m apart are NOT merged into one averaged plane', () => {
  // two parallel facades 0.3 m apart (old 0.4 m buckets merged them; windows ended up
  // 0.15 m inside one wall / proud of the other). Each must keep its own plane.
  const a = quad([10, 0, 0], [10, 0, 12], [10, 9, 12], [10, 9, 0], [1, 0, 0]);
  const b = quad([10.3, 0, 0], [10.3, 0, 12], [10.3, 9, 12], [10.3, 9, 0], [1, 0, 0]);
  const { pos, nor } = concat(a, b);
  const u = facadeUnitsFromWalls(pos, nor, null);
  assert.ok(u.length > 0);
  for (const w of u) {
    const dA = Math.abs(w.x - 10.06), dB = Math.abs(w.x - 10.36);
    assert.ok(Math.min(dA, dB) < 0.02, `window x=${w.x} on neither real plane (averaged?)`);
  }
});

test('slightly curved facade at city coordinates: windows stay on the real surface', () => {
  // Arc of radius 10000 m centred at (-9700, 400): normals rotate by 0.005 rad over the
  // 50 m facade while the along-wall coordinate s ~ 400 m. Averaging per-triangle n·p
  // offsets (old bug) shifts the plane by s·δ ~ 1 m; projecting on the averaged normal
  // must keep every window within 0.2 m of its wall segment.
  const R = 10000, Cx = -9700, Cz = 400, N = 10, thMax = 0.005;
  const parts = [], planes = [];
  for (let i = 0; i < N; i++) {
    const t0 = thMax * i / N, t1 = thMax * (i + 1) / N;
    const p0 = [Cx + R * Math.cos(t0), 0, Cz + R * Math.sin(t0)];
    const p1 = [Cx + R * Math.cos(t1), 0, Cz + R * Math.sin(t1)];
    const n = [Math.cos((t0 + t1) / 2), 0, Math.sin((t0 + t1) / 2)];
    parts.push(quad([p0[0], 0, p0[2]], [p1[0], 0, p1[2]], [p1[0], 9, p1[2]], [p0[0], 9, p0[2]], n));
    planes.push({ n, c: [(p0[0] + p1[0]) / 2, 4.5, (p0[2] + p1[2]) / 2] });
  }
  const { pos, nor } = concat(...parts);
  const u = facadeUnitsFromWalls(pos, nor, null);
  assert.ok(u.length >= 10, `curved facade must be glazed, got ${u.length}`);
  for (const w of u) {
    let best = 1e9;
    for (const pl of planes) {
      const d = Math.abs(pl.n[0] * (w.x - pl.c[0]) + pl.n[2] * (w.z - pl.c[2]));
      if (d < best) best = d;
    }
    assert.ok(best <= 0.2, `window (${w.x.toFixed(2)},${w.z.toFixed(2)}) is ${best.toFixed(2)} m off the curved wall`);
    assert.ok(w.y - w.h / 2 >= 2.99 && w.y + w.h / 2 <= 9.0);
  }
});

test('facadeUnitsFromWalls is deterministic and empty-safe', () => {
  const { pos, nor } = makeBox(0, 10, 0, 12, 0, 8, true);
  const a = facadeUnitsFromWalls(pos, nor, null);
  const b = facadeUnitsFromWalls(pos, nor, null);
  assert.deepEqual(a, b);
  assert.deepEqual(facadeUnitsFromWalls(new Float32Array(0), new Float32Array(0), null), []);
});
