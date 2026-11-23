import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { facadeUnitsFromWalls, wallFaceNormals } from '../src/geo.js';
import { decimateFacadeUnits } from '../src/buildings.js';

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

// ---- r10 per-building guarantee ------------------------------------------------

// A facade fragmented into narrow piers across TWO offset buckets (a stepped/pilastered
// wall). Within each bucket the piers are > 2 m apart so the per-run pass keeps them as
// short runs (< 1.5 m) and places ZERO windows. The coarse-plane fallback must merge the
// coplanar piers (offset within 0.25 m, s-gap < 2 m) into one eligible facade and glaze it.
function pierChain() {
  const pier = (x, z0, z1) => quad([x, 0, z0], [x, 0, z1], [x, 9, z1], [x, 9, z0], [1, 0, 0]);
  return concat(
    pier(10.00, 0.0, 1.2), pier(10.08, 1.5, 2.7), pier(10.00, 3.5, 4.7),
    pier(10.08, 5.0, 6.2), pier(10.00, 7.0, 8.2),
  );
}

test('r10 fallback: fragmented eligible facade (per-run blank) gets >= 1 window', () => {
  const { pos, nor } = pierChain();
  const audit = { runs: [], placed: 0, kills: { shortRun: 0, lowUsable: 0, rooflineSlots: 0, coverageSlots: 0 }, coverageFail: { b: 0, t: 0 } };
  const u = facadeUnitsFromWalls(pos, nor, null, { audit });
  assert.ok(u.length >= 1, `fragmented eligible facade must be glazed, got ${u.length}`);
  const fb = audit.runs.filter(r => r.fallback);
  assert.ok(fb.some(r => r.placed >= 1), 'fallback pass must place the guarantee window');
  // per-run pass alone placed nothing on these short runs
  assert.ok(audit.kills.shortRun >= 5, 'piers must die as short runs in the per-run pass');
});

test('r10 fallback windows keep invariants: minY, roofline, onWall <= 0.15 m', () => {
  const { pos, nor } = pierChain();
  const u = facadeUnitsFromWalls(pos, nor, null);
  const planes = [10.00, 10.08];
  for (const w of u) {
    assert.ok(w.y - w.h / 2 >= 2.99, 'no glazing below street level (minY)');
    assert.ok(w.y + w.h / 2 <= 9.0 + 1e-6, 'no glazing above the roofline');
    const d = dirOf(w);
    assert.ok(d[0] > 0.99, 'window faces outward (+X)');
    const onWall = Math.min(...planes.map(p => Math.abs(w.x - p)));
    assert.ok(onWall <= 0.15 + 1e-6, `window x=${w.x} is ${onWall.toFixed(3)} m off the nearest wall`);
    // window rect must sit over a real pier, not bridge a gap
    const s0 = w.z - w.w / 2, s1 = w.z + w.w / 2;
    const piers = [[0, 1.2], [1.5, 2.7], [3.5, 4.7], [5.0, 6.2], [7.0, 8.2]];
    assert.ok(piers.some(([a, b]) => s0 >= a - 1e-6 && s1 <= b + 1e-6),
      `window [${s0.toFixed(2)},${s1.toFixed(2)}] floats over a gap between piers`);
  }
});

test('r10 guarantee: every eligible street facade of a glazed box has >= 1 window', () => {
  // 10 x 8 footprint, 12 m tall -> four street facades (len 10 / 8, usable 9 >= 5.5).
  const { pos, nor } = makeBox(0, 10, 0, 12, 0, 8, false);
  const u = facadeUnitsFromWalls(pos, nor, null);
  const faces = [
    { test: w => Math.abs(w.x - 10.06) < 0.05, name: '+X' },
    { test: w => Math.abs(w.x + 0.06) < 0.05, name: '-X' },
    { test: w => Math.abs(w.z - 8.06) < 0.05, name: '+Z' },
    { test: w => Math.abs(w.z + 0.06) < 0.05, name: '-Z' },
  ];
  for (const f of faces) {
    const n = u.filter(f.test).length;
    assert.ok(n >= 1, `eligible facade ${f.name} is blank (0 windows)`);
    assert.ok(n >= 3, `eligible facade ${f.name} has only a "couple" (${n}) of windows`);
  }
});

// ---- r10 LOD decimation --------------------------------------------------------

test('r10 decimation: >= 1 window per facade plane, subset of full, fewer instances', () => {
  const { pos, nor } = makeBox(0, 10, 0, 12, 0, 8, false);
  const full = facadeUnitsFromWalls(pos, nor, null);
  const decim = decimateFacadeUnits(full);
  assert.ok(decim.length > 0 && decim.length < full.length, 'decimated set is a strict, non-empty subset');
  const key = u => Math.round(u.ry / 0.06) + '_' + Math.round((Math.sin(u.ry) * u.x + Math.cos(u.ry) * u.z) / 1.0);
  const fullBy = new Map(), decBy = new Map();
  for (const u of full) { const k = key(u); fullBy.set(k, (fullBy.get(k) || 0) + 1); }
  for (const u of decim) { const k = key(u); decBy.set(k, (decBy.get(k) || 0) + 1); }
  for (const [k, n] of fullBy) {
    assert.ok(decBy.get(k) >= 1, `facade plane ${k} lost all windows in decimation (reads blank)`);
    assert.ok(decBy.get(k) <= n, 'decimation cannot add windows');
  }
  // every decimated unit must be a real generated unit (no synthetic placement)
  const fullSet = new Set(full.map(u => `${u.x.toFixed(3)},${u.y.toFixed(3)},${u.z.toFixed(3)}`));
  for (const u of decim) assert.ok(fullSet.has(`${u.x.toFixed(3)},${u.y.toFixed(3)},${u.z.toFixed(3)}`), 'decimated unit not in full set');
});

test('r10 decimation: a long facade run (>= 4 m) keeps a window at district zoom', () => {
  // single 20 m wall, 9 m tall -> one long facade plane
  const { pos, nor } = quad([10, 0, 0], [10, 0, 20], [10, 9, 20], [10, 9, 0], [1, 0, 0]);
  const full = facadeUnitsFromWalls(pos, nor, null);
  const decim = decimateFacadeUnits(full);
  assert.ok(full.length >= 4, 'long facade should generate several windows');
  assert.ok(decim.length >= 1, 'long facade must keep >= 1 window after decimation');
  assert.ok(decim.length <= Math.ceil(20 / 8) + 1, 'decimation thins to ~1 per 8 m');
});

// ---- r11 narrow-facet guarantees ----------------------------------------------

// A tall building's full-height pilaster strip is only ~0.9 m wide (below the normal
// 1.5 m run gate). The tall narrow pass must glaze it with a 0.7 m window per floor.
test('r11 tall narrow facet: a 0.9 m full-height strip on a tall building gets windows', () => {
  const { pos, nor } = quad([10, 0, 0], [10, 0, 0.9], [10, 30, 0.9], [10, 30, 0], [1, 0, 0]);
  const units = facadeUnitsFromWalls(pos, nor, null);
  assert.ok(units.length >= 3, `tall narrow strip must be glazed, got ${units.length}`);
  for (const u of units) {
    assert.ok(u.w <= 0.9, `narrow window width <= 0.9, got ${u.w}`);
    assert.ok(u.y - u.h / 2 >= 3.0 - 1e-6, 'minY respected');
    assert.ok(u.y + u.h / 2 <= 30 - 0.12 + 1e-6, 'below roofline');
    assert.ok(dirOf(u)[0] > 0.99, 'faces +X');
  }
});

// A small house (h >= 6 m) whose facades are split into bands with usable 1.5-1.8 m
// (below the normal 1.8 m gate) would be left with a "couple". The narrow pass must
// glaze each >= 3 m facade band so the building reaches >= 3 windows.
test('r11 narrow house: h>=6 m building with low usable bands reaches >= 3 windows', () => {
  const band = (z0, z1) => quad([10, 3, z0], [10, 3, z1], [10, 4.6, z1], [10, 4.6, z0], [1, 0, 0]);
  const strip = quad([10, 0, 25], [10, 0, 25.9], [10, 7, 25.9], [10, 7, 25], [1, 0, 0]);
  const { pos, nor } = concat(band(0, 4), band(7, 11), band(14, 18), strip);
  const units = facadeUnitsFromWalls(pos, nor, null);
  assert.ok(units.length >= 3, `small house must reach >= 3 windows, got ${units.length}`);
  for (const u of units) {
    assert.ok(u.w <= 0.8 + 1e-6, `narrow window width <= 0.8, got ${u.w}`);
    assert.ok(u.y - u.h / 2 >= 3.0 - 1e-6, 'minY respected');
  }
});

// ---- r11b full-height high-rise bands -----------------------------------------

// A high-rise facet TAPERS toward the roofline (0.9 m wide at the base, 0.55 m at the
// top). The old 8-floor cap left every band above ~27 m blank. Rows must now run to the
// roofline, fitting a smaller window (>=0.45 m) to the narrowing wall at each height.
test('r11b tapering high-rise: windows fill every 3 m band up to the roofline', () => {
  const { pos, nor } = quad([10, 3, -0.45], [10, 3, 0.45], [10, 39, 0.275], [10, 39, -0.275], [1, 0, 0]);
  const units = facadeUnitsFromWalls(pos, nor, null);
  assert.ok(units.length >= 10, `tapering tower facet must carry full-height rows, got ${units.length}`);
  assert.ok(units.some(u => u.y > 30), 'must have windows in the upper half (y > 30 m)');
  // no empty 3 m band above 6 m up to the roofline (39 m)
  for (let lo = 6; lo < 39; lo += 3) {
    assert.ok(units.some(u => u.y >= lo && u.y < lo + 3), `band ${lo}-${lo + 3} m must not be blank`);
  }
  for (const u of units) {
    assert.ok(u.w >= 0.45 - 1e-6 && u.w <= 0.9 + 1e-6, `tapered window width 0.45-0.9, got ${u.w}`);
    assert.ok(u.y - u.h / 2 >= 3.0 - 1e-6, 'minY respected');
    assert.ok(u.y + u.h / 2 <= 39 - 0.12 + 1e-6, 'below roofline');
    assert.ok(dirOf(u)[0] > 0.99, 'faces +X');
  }
});

// ---- r10 real-data per-building regression (all 64 cells) ---------------------
// Fixed eligibility: a building is eligible if it has >=1 STREET facade with
// len>=6 m and floors>=2 (height/3). On that population the defect classes must be
// zero: (a) blank big facade, (b) "couple" on a >=30 m² facade, (c) windows on only
// one facade despite >=3 street facades. No eligible building may be blank or carry
// only a couple (<3) of windows, and no window may sit below minY=3.0.
test('r10 real-data: per-building classes a/b/c = 0 on the eligible population', () => {
  const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
  const J = (p) => JSON.parse(readFileSync(join(ROOT, p), 'utf8'));
  const manifest = J('public/data/manifest.json');
  const meta = J('public/data/buildings_meta.json');
  const cells = Object.keys(manifest.cells);
  const minY = 3.0;
  const loadF32 = (p) => { const b = readFileSync(join(ROOT, p)); return new Float32Array(b.buffer, b.byteOffset, b.length / 4); };
  const loadWall = (key) => {
    const f = loadF32(`public/data/cell_${key}_w.bin`); const n = f.length / 9;
    const pos = new Float32Array(n * 3), nor = new Float32Array(n * 3);
    for (let i = 0; i < n; i++) { pos[i*3]=f[i*9]; pos[i*3+1]=f[i*9+1]; pos[i*3+2]=f[i*9+2]; nor[i*3]=f[i*9+3]; nor[i*3+1]=f[i*9+4]; nor[i*3+2]=f[i*9+5]; }
    return { pos, nor };
  };
  const waterGrid = new Set();
  { const f = loadF32('public/data/water.bin'); const n = f.length / 27;
    for (let t = 0; t < n; t++) { const o = t * 27;
      const xs = [f[o], f[o+9], f[o+18]], zs = [f[o+2], f[o+11], f[o+20]];
      const x0 = Math.floor(Math.min(...xs)), x1 = Math.ceil(Math.max(...xs));
      const z0 = Math.floor(Math.min(...zs)), z1 = Math.ceil(Math.max(...zs));
      for (let ix = x0; ix <= x1; ix++) for (let iz = z0; iz <= z1; iz++) {
        const px = ix + 0.5, pz = iz + 0.5;
        const d1 = (px-xs[1])*(zs[0]-zs[1])-(xs[0]-xs[1])*(pz-zs[1]);
        const d2 = (px-xs[2])*(zs[1]-zs[2])-(xs[1]-xs[2])*(pz-zs[2]);
        const d3 = (px-xs[0])*(zs[2]-zs[0])-(xs[2]-xs[0])*(pz-zs[0]);
        const neg = (d1<0)||(d2<0)||(d3<0), pos = (d1>0)||(d2>0)||(d3>0);
        if (!(neg && pos)) waterGrid.add(ix + ',' + iz);
      } } }
  const overWater = (x, z) => waterGrid.has(Math.floor(x) + ',' + Math.floor(z));
  const bboxGrid = new Map(); const BG = 25;
  for (const b of meta) for (let ix = Math.floor(b.minx/BG); ix <= Math.floor(b.maxx/BG); ix++) for (let iz = Math.floor(b.minz/BG); iz <= Math.floor(b.maxz/BG); iz++) { const k = ix+','+iz; let a = bboxGrid.get(k); if (!a) { a = []; bboxGrid.set(k, a); } a.push(b); }
  const inOtherBBox = (x, z, id) => { const a = bboxGrid.get(Math.floor(x/BG)+','+Math.floor(z/BG)); if (!a) return false; for (const b of a) { if (b.id === id) continue; if (x>=b.minx-0.3&&x<=b.maxx+0.3&&z>=b.minz-0.3&&z<=b.maxz+0.3) return true; } return false; };
  const inOwnBBox = (b, x, z) => x>=b.minx+0.5&&x<=b.maxx-0.5&&z>=b.minz+0.5&&z<=b.maxz-0.5;
  const planeArea = (pos, fn, nx, nz, off, smin, smax) => {
    const tc = pos.length / 9; const dx = -nz, dz = nx; let area = 0;
    for (let t = 0; t < tc; t++) {
      let tnx = fn[t*3], tny = fn[t*3+1], tnz = fn[t*3+2];
      if (Math.abs(tny) > 0.35) continue; const nl = Math.hypot(tnx, tnz); if (nl < 0.5) continue; tnx/=nl; tnz/=nl;
      if (tnx*nx + tnz*nz < 0.95) continue; const a = t*9;
      const px = (pos[a]+pos[a+3]+pos[a+6])/3, pz = (pos[a+2]+pos[a+5]+pos[a+8])/3;
      if (Math.abs(tnx*px + tnz*pz - off) > 0.3) continue;
      const s = px*dx + pz*dz; if (s < smin-0.5 || s > smax+0.5) continue;
      const e1x=pos[a+3]-pos[a], e1y=pos[a+4]-pos[a+1], e1z=pos[a+5]-pos[a+2];
      const e2x=pos[a+6]-pos[a], e2y=pos[a+7]-pos[a+1], e2z=pos[a+8]-pos[a+2];
      area += 0.5*Math.hypot(e1y*e2z-e1z*e2y, e1z*e2x-e1x*e2z, e1x*e2y-e1y*e2x);
    } return area;
  };
  let eligible = 0, cA = 0, cB = 0, cC = 0, blankElig = 0, coupleElig = 0, belowMinY = 0, totalBuildings = 0, tallZero = 0, narrowCouple = 0;
  for (const key of cells) {
    const { pos, nor } = loadWall(key);
    for (const b of meta.filter((bb) => bb.cell === key)) {
      totalBuildings++;
      const bp = pos.subarray(b.w0*9, (b.w0+b.wn)*9), bn = nor.subarray(b.w0*9, (b.w0+b.wn)*9);
      const audit = { runs: [], kills: { shortRun:0, lowUsable:0, rooflineSlots:0, coverageSlots:0 }, coverageFail:{b:0,t:0}, triDropped:0, emptyBuckets:0, placed:0 };
      const units = facadeUnitsFromWalls(bp, bn, null, { audit });
      const fn = wallFaceNormals(bp, bn, null);
      for (const u of units) if (u.y - u.h/2 < minY - 1e-6) belowMinY++;
      const groups = new Map();
      for (const r of audit.runs) { const gk = Math.round(Math.atan2(r.nx, r.nz)/0.03) + '_' + Math.round(r.off/0.25); let g = groups.get(gk); if (!g) { g = []; groups.set(gk, g); } g.push(r); }
      const facades = [];
      for (const g of groups.values()) {
        g.sort((a, b) => a.smin - b.smin); const merged = [];
        for (const r of g) { const last = merged[merged.length-1];
          if (last && r.smin <= last.smax + 2.0 && Math.abs(r.off - last.off) < 0.3) { last.smax = Math.max(last.smax, r.smax); last.ymax = Math.max(last.ymax, r.ymax); last.ymin = Math.min(last.ymin, r.ymin); last.placed += r.placed; }
          else merged.push({ smin:r.smin, smax:r.smax, ymin:r.ymin, ymax:r.ymax, off:r.off, nx:r.nx, nz:r.nz, placed:r.placed }); }
        for (const m of merged) {
          const len = m.smax - m.smin; const dx = -m.nz, dz = m.nx, smid = (m.smin+m.smax)/2;
          const wx = m.nx*m.off + dx*smid, wz = m.nz*m.off + dz*smid;
          const prx = wx + m.nx*5, prz = wz + m.nz*5;
          const street = !inOwnBBox(b, prx, prz) && !inOtherBBox(prx, prz, b.id) && !overWater(prx, prz);
          const area = planeArea(bp, fn, m.nx, m.nz, m.off, m.smin, m.smax);
          facades.push({ len, area, street, placed: m.placed });
        }
      }
      const floors = (b.top - b.base)/3, nWin = units.length;
      if (b.h >= 9 && nWin === 0) tallZero++;
      if (b.h >= 6 && nWin < 3) narrowCouple++;
      const streetF = facades.filter((f) => f.street);
      const maxArea = streetF.length ? Math.max(...streetF.map((f) => f.area)) : 0;
      const streetLong = streetF.filter((f) => f.len >= 3);
      const winFacades = facades.filter((f) => f.placed > 0).length;
      const guaranteeF = streetF.filter((f) => f.len >= 6 && floors >= 2);
      if (guaranteeF.length > 0) {
        eligible++;
        if (maxArea >= 20 && floors >= 2 && nWin === 0) cA++;
        if (maxArea >= 30 && nWin < 3) cB++;
        if (streetLong.length >= 3 && nWin > 0 && winFacades === 1) cC++;
        if (nWin === 0) blankElig++;
        if (nWin < 3) coupleElig++;
      }
    }
  }
  assert.ok(totalBuildings >= 7000, `expected ~7717 buildings, got ${totalBuildings}`);
  assert.ok(eligible >= 2000, `expected >=2000 eligible buildings, got ${eligible}`);
  assert.equal(cA, 0, `class A (blank eligible building) must be 0, got ${cA}`);
  assert.equal(cB, 0, `class B (couple on >=30 m² facade) must be 0, got ${cB}`);
  assert.equal(cC, 0, `class C (single glazed facade) must be 0, got ${cC}`);
  assert.equal(blankElig, 0, `no eligible building may be blank, got ${blankElig}`);
  assert.equal(coupleElig, 0, `no eligible building may have a couple (<3), got ${coupleElig}`);
  assert.equal(belowMinY, 0, `no window may sit below minY=3.0, got ${belowMinY}`);
  assert.equal(tallZero, 0, `r11: no tall (h>=9 m) building may have 0 windows, got ${tallZero}`);
  assert.equal(narrowCouple, 0, `r11: no h>=6 m building may have <3 windows, got ${narrowCouple}`);
});
