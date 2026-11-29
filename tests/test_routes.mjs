// T1b routes: every vertex seats on its OWN surface (raycast down, ±0.1 m), the
// boat route runs >=150 m before AND after Maartensbrug, and passes under the
// deck with >=0.5 m clearance for the boat sprite height.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import * as THREE from 'three';
import { buildRouteScene, surfaceY } from '../scripts/build_routes.mjs';

const doc = JSON.parse(fs.readFileSync(new URL('../public/routes.json', import.meta.url)));
const { pilot, water, werf, bridge, deck } = buildRouteScene();
const byId = Object.fromEntries(doc.routes.map(r => [r.id, r]));
const meshFor = { water, street: deck, werf };
const down = new THREE.Raycaster(new THREE.Vector3(0, 60, 0), new THREE.Vector3(0, -1, 0), 0, 200);
const hitY = (mesh, x, z) => {
  down.ray.origin.set(x, 60, z);
  const h = down.intersectObject(mesh, false);
  return h.length ? h[0].point.y : null;
};
const cum = (pts) => {
  const c = [0];
  for (let i = 1; i < pts.length; i++) c.push(c[i - 1] + Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][2] - pts[i - 1][2]));
  return c;
};

test('routes: boat/cyclist/pedestrian present with surface types', () => {
  assert.ok(byId.boat && byId.boat.surface === 'water');
  assert.ok(byId.cyclist && byId.cyclist.surface === 'street');
  assert.ok(byId.pedestrian && byId.pedestrian.surface === 'werf');
  for (const r of doc.routes) assert.ok(r.points.length >= 20);
});

test('routes: every vertex on its own surface within 0.1 m', () => {
  for (const r of doc.routes) {
    const mesh = meshFor[r.surface];
    for (const [x, y, z] of r.points) {
      const sy = hitY(mesh, x, z);
      assert.ok(sy !== null, `${r.id} no surface at ${x},${z}`);
      assert.ok(Math.abs(sy - y) <= 0.1, `${r.id} vertex y ${y} vs surface ${sy}`);
    }
  }
});

test('routes: boat extends >=150 m before and after Maartensbrug', () => {
  const pts = byId.boat.points;
  const c = cum(pts);
  let bi = 0, bd = Infinity;
  pts.forEach((p, i) => {
    const d = Math.hypot(p[0] - 34, p[2] + 146);
    if (d < bd) { bd = d; bi = i; }
  });
  assert.ok(bd < 6, 'route passes at the bridge');
  assert.ok(c[bi] >= 150, `before ${c[bi]}`);
  assert.ok(c[c.length - 1] - c[bi] >= 150, `after ${c[c.length - 1] - c[bi]}`);
});

test('routes: boat passes under the deck with >=0.5 m clearance', () => {
  const inv = new THREE.Matrix4().copy(bridge.matrixWorld).invert();
  const v = new THREE.Vector3();
  let under = 0;
  for (const [x, y, z] of byId.boat.points) {
    v.set(x, y, z).applyMatrix4(inv);
    if (Math.abs(v.x) <= 7.5 && Math.abs(v.z) <= 3.5) {
      under++;
      const deckTop = surfaceY(deck, x, z);
      const deckBottom = deckTop - 0.5; // deck box thickness
      const clearance = deckBottom - (y + byId.boat.height);
      assert.ok(clearance >= 0.5, `clearance ${clearance}`);
    }
  }
  assert.ok(under >= 3, 'boat route actually crosses under the deck');
});

test('routes: cyclist stays on the Maartensbrug deck top', () => {
  const inv = new THREE.Matrix4().copy(bridge.matrixWorld).invert();
  const v = new THREE.Vector3();
  for (const [x, y, z] of byId.cyclist.points) {
    v.set(x, y, z).applyMatrix4(inv);
    assert.ok(Math.abs(v.x) <= 7.5 && Math.abs(v.z) <= 3.5, 'on deck footprint');
    assert.ok(Math.abs(y - 3.5) <= 0.1, `deck top ${y}`);
  }
});

test('routes: pedestrian stays on the werf terrace level', () => {
  for (const [, y] of byId.pedestrian.points) assert.ok(Math.abs(y - 1.3) <= 0.1);
});
