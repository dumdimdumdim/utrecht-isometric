import { test } from 'node:test';
import assert from 'node:assert/strict';
import { clamp, lerp, hash01, catmullRom, sampleCurve, curveLength, smoothCurve, facadeUnits, facadeUnitsFromWalls, rdToScene } from '../src/geo.js';
import { PALETTE, LEVELS, VIEWS } from '../src/config.js';

test('clamp/lerp', () => {
  assert.equal(clamp(5, 0, 3), 3);
  assert.equal(clamp(-1, 0, 3), 0);
  assert.equal(lerp(0, 10, 0.5), 5);
});

test('hash01 deterministic in [0,1)', () => {
  for (let s = 0; s < 50; s++) {
    const a = hash01(s), b = hash01(s);
    assert.equal(a, b);
    assert.ok(a >= 0 && a < 1);
  }
  assert.notEqual(hash01(1), hash01(2));
});

test('catmullRom passes through control points', () => {
  const p = catmullRom([0,0],[1,0],[2,1],[3,1], 0);
  assert.ok(Math.abs(p[0]-1)<1e-6 && Math.abs(p[1]-0)<1e-6);
});

test('sampleCurve frames: tangent unit, normal perpendicular, spacing', () => {
  const pts = [[0,0],[0,-100]];
  const fr = sampleCurve(pts, 5);
  assert.ok(fr.length >= 20);
  for (const f of fr) {
    assert.ok(Math.abs(Math.hypot(f.tx,f.tz)-1) < 1e-6);
    assert.ok(Math.abs(f.tx*f.nx + f.tz*f.nz) < 1e-6); // perpendicular
  }
  assert.ok(Math.abs(fr.total - 100) < 1e-6);
  // straight line heading -Z => tangent (0,-1), left-normal (1,0)
  assert.ok(Math.abs(fr[0].tx) < 1e-6 && Math.abs(fr[0].tz+1) < 1e-6);
});

test('curveLength', () => {
  assert.equal(curveLength([[0,0],[3,4]]), 5);
});

test('smoothCurve densifies and keeps endpoints', () => {
  const pts = [[0,0],[10,-10],[20,0]];
  const sm = smoothCurve(pts, 8);
  assert.ok(sm.length > pts.length);
  assert.deepEqual(sm[0], pts[0]);
  assert.deepEqual(sm[sm.length-1], pts[pts.length-1]);
});

test('facadeUnits within bbox footprint, floors respected', () => {
  const b = { minx:0, maxx:12, minz:0, maxz:8, base:3, top:12, floors:3, seed:42 };
  const u = facadeUnits(b);
  assert.ok(u.length > 0);
  for (const w of u) {
    assert.ok(w.x >= b.minx-0.2 && w.x <= b.maxx+0.2);
    assert.ok(w.z >= b.minz-0.2 && w.z <= b.maxz+0.2);
    assert.ok(w.y >= b.base && w.y <= b.top);
    assert.ok(['window','door','shop'].includes(w.kind));
  }
  assert.ok(u.some(w => w.kind === 'door'));
  // taller building -> more windows
  const tall = facadeUnits({ ...b, top:24, floors:7 });
  assert.ok(tall.length > u.length);
});

test('facadeUnitsFromWalls places windows on the real wall plane, ignores roofs', () => {
  // vertical wall at x=10, normal +X, z in [0,12], y in [0,9] (two triangles)
  const pos = new Float32Array([10,0,0, 10,0,12, 10,9,12, 10,0,0, 10,9,12, 10,9,0]);
  const nor = new Float32Array([1,0,0, 1,0,0, 1,0,0, 1,0,0, 1,0,0, 1,0,0]);
  const u = facadeUnitsFromWalls(pos, nor, null);
  assert.ok(u.length > 0);
  for (const w of u) {
    assert.ok(w.x >= 10.0 && w.x <= 10.2, 'window sits on wall plane x=10 (+0.06 offset)');
    assert.ok(w.z >= 0.7 && w.z <= 11.3);
    assert.ok(w.y >= 0 && w.y <= 9);
    assert.ok(['window','door','shop'].includes(w.kind));
  }
  assert.ok(u.some(w => w.kind === 'door'));
  // a horizontal roof triangle (normal +Y) must yield no windows
  const roofPos = new Float32Array([0,9,0, 12,9,0, 12,9,12]);
  const roofNor = new Float32Array([0,1,0, 0,1,0, 0,1,0]);
  assert.equal(facadeUnitsFromWalls(roofPos, roofNor, null).length, 0);
});

test('facadeUnitsFromWalls never glazes below street level (no windows in the river)', () => {
  // retaining wall (werfmuur) running from below water (-2) up to 12 m
  const pos = new Float32Array([10,-2,0, 10,-2,12, 10,12,12, 10,-2,0, 10,12,12, 10,12,0]);
  const nor = new Float32Array([1,0,0, 1,0,0, 1,0,0, 1,0,0, 1,0,0, 1,0,0]);
  const u = facadeUnitsFromWalls(pos, nor, null);
  assert.ok(u.length > 0);
  for (const w of u) assert.ok(w.y >= 3.0, `glazing at y=${w.y} must stay above street level`);
  // explicit minY honoured
  const u2 = facadeUnitsFromWalls(pos, nor, null, { minY: 5 });
  for (const w of u2) assert.ok(w.y >= 5.0);
});

test('rdToScene documented transform', () => {
  const [x,y,z] = rdToScene(136680, 455680, 5);
  assert.equal(x,0); assert.equal(y,5); assert.ok(Math.abs(z)<1e-9);
  const [x2,,z2] = rdToScene(136780, 455780, 0);
  assert.equal(x2,100); assert.equal(z2,-100);
});

test('config palette + views sane', () => {
  assert.ok(PALETTE.walls.length >= 8);
  assert.equal(PALETTE.roofs.length, 6);
  assert.ok(PALETTE.crown.length >= 6, 'autumn crowns present');
  assert.ok(LEVELS.water < LEVELS.wharf && LEVELS.wharf < LEVELS.street);
  for (const v of Object.values(VIEWS)) {
    assert.equal(v.position.length,3); assert.equal(v.target.length,3); assert.ok(v.zoom>0);
  }
});