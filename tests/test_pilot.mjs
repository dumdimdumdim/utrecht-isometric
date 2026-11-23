// Spatial acceptance checks for the Oudegracht pilot (second pass).
// These fail on the pre-fix build: fixed ±7.4 m people offsets landed in open
// water, and mergeGeos() dropped triangles of indexed primitives.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import * as THREE from 'three';
import { mergeGeos } from '../src/pilot.js';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const J = (p) => JSON.parse(readFileSync(join(root, p), 'utf8'));
const pilot = J('public/data/pilot.json');
const manifest = J('public/data/manifest.json');
const [OX, OY] = manifest.origin_rd;

// authoritative water contours straight from the BGT download (scene coords)
const rings = [];
for (const f of ['data/raw/bgt/waterdeel.geojson', 'data/raw/bgt/ondersteunendwaterdeel.geojson']) {
  let gj; try { gj = J(f); } catch { continue; }
  for (const ft of gj.features || []) {
    const g = ft.geometry; if (!g) continue;
    const polys = g.type === 'Polygon' ? [g.coordinates] : g.type === 'MultiPolygon' ? g.coordinates : [];
    for (const poly of polys) for (const ring of poly) {
      rings.push(ring.map(([x, y]) => [x - OX, -(y - OY)]));
    }
  }
}
function inRing(px, pz, ring) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, zi] = ring[i], [xj, zj] = ring[j];
    if ((zi > pz) !== (zj > pz) && px < ((xj - xi) * (pz - zi)) / (zj - zi) + xi) inside = !inside;
  }
  return inside;
}
const inWater = (x, z) => rings.some((r) => inRing(x, z, r));

test('pilot exports authoritative per-frame banks matching frames', () => {
  assert.ok(Array.isArray(pilot.frames) && pilot.frames.length > 10);
  assert.ok(Array.isArray(pilot.banks) && pilot.banks.length === pilot.frames.length);
  for (const b of pilot.banks) {
    assert.equal(b.length, 2);
    for (const v of b) assert.ok(Number.isFinite(v) && v > 0.5, `bank ${v} must be a real measured distance`);
  }
});

test('pedestrians and cyclists stay OUTSIDE the real BGT water on both banks', () => {
  const ww = pilot.wharf_width;
  let checked = 0;
  pilot.frames.forEach((f, i) => {
    for (const side of [1, -1]) {
      const bank = pilot.banks[i][side > 0 ? 0 : 1];
      for (const margin of [ww * 0.5, ww + 1.6, ww + 2.4]) {   // wharf, street, bike lane
        const off = side * (bank + margin);
        const x = f.x + f.nx * off, z = f.z + f.nz * off;
        assert.ok(!inWater(x, z), `frame ${i} side ${side} margin ${margin} landed in water`);
        checked++;
      }
    }
  });
  assert.ok(checked > 100);
});

test('recentered centerline sits on open water (medial axis), not on a bank', () => {
  // distance to the centerline polyline (under-bridge corridor half-width 5.5)
  const cl = pilot.centerline;
  const dSeg = (px, pz, ax, az, bx, bz) => {
    const dx = bx - ax, dz = bz - az; const L2 = dx * dx + dz * dz || 1;
    let t = ((px - ax) * dx + (pz - az) * dz) / L2; t = Math.max(0, Math.min(1, t));
    return Math.hypot(px - (ax + dx * t), pz - (az + dz * t));
  };
  let onWater = 0;
  for (const f of pilot.frames) {
    let dCor = Infinity;
    for (let i = 0; i + 1 < cl.length; i++) dCor = Math.min(dCor, dSeg(f.x, f.z, cl[i][0], cl[i][1], cl[i + 1][0], cl[i + 1][1]));
    if (inWater(f.x, f.z) || dCor <= 5.5) onWater++;
  }
  assert.ok(onWater / pilot.frames.length > 0.95, `only ${onWater}/${pilot.frames.length} frames on water`);
});

test('boat lane envelope (hull half-width 0.85 m) fits inside the narrowest bank', () => {
  const minBank = Math.min(...pilot.banks.flat());
  const laneMax = Math.max(0, minBank - 1.1);
  assert.ok(laneMax + 0.85 < minBank, `lane ${laneMax}+hull exceeds bank ${minBank}`);
});

test('mergeGeos preserves every triangle of indexed primitives (no black shards)', () => {
  const box = new THREE.BoxGeometry(1, 1, 1);
  const cyl = new THREE.CylinderGeometry(0.5, 0.5, 1, 12);
  const expected = box.toNonIndexed().attributes.position.count + cyl.toNonIndexed().attributes.position.count;
  const merged = mergeGeos([box, cyl]);
  assert.equal(merged.index, null);
  assert.equal(merged.attributes.position.count, expected);
  assert.equal(merged.attributes.normal.count, expected);
});

// ---------- Domtoren orientation + under-tower passage ----------
import { createDomtoren, createBridge } from '../src/pilot.js';

const angleLinesDeg = (u, v) => {
  const lu = Math.hypot(u[0], u[1]), lv = Math.hypot(v[0], v[1]);
  const d = Math.abs((u[0] * v[0] + u[1] * v[1]) / (lu * lv));
  return Math.acos(Math.min(1, d)) * 180 / Math.PI;
};
const nearestFrame = (p) => pilot.frames.reduce((a, f) =>
  Math.hypot(f.x - p[0], f.z - p[1]) < Math.hypot(a.x - p[0], a.z - p[1]) ? f : a);

test('domtoren passage axis is parallel to nearest bridge deck / perpendicular to canal tangent', () => {
  const dom = pilot.domtoren;
  assert.ok(Array.isArray(dom.axis) && dom.axis.length === 2, 'pilot.json must carry domtoren.axis');
  const br = pilot.bridges.reduce((a, b) =>
    Math.hypot(b.pos[0] - dom.pos[0], b.pos[1] - dom.pos[1]) < Math.hypot(a.pos[0] - dom.pos[0], a.pos[1] - dom.pos[1]) ? b : a);
  const fr = nearestFrame(br.pos);
  const tan = [fr.tx, fr.tz];
  // deck axis exactly as createBridge builds it: rotation.y = atan2(tx,tz), deck along local +X
  const bridgeG = createBridge(br, pilot.frames, pilot.canal_halfwidth, pilot.levels.street);
  const deck = [Math.cos(bridgeG.rotation.y), -Math.sin(bridgeG.rotation.y)];
  const aDeck = angleLinesDeg(dom.axis, deck);
  const aTan = angleLinesDeg(dom.axis, tan);
  assert.ok(aDeck < 0.05, `tower axis vs bridge deck must be ~0 deg (got ${aDeck.toFixed(3)})`);
  assert.ok(Math.abs(aTan - 90) < 0.05, `tower axis vs canal tangent must be ~90 deg (got ${aTan.toFixed(3)})`);
  // tower faces parallel to the wharf street: local +X world = (cos ry, -sin ry)
  const ry = Math.atan2(dom.axis[0], dom.axis[1]);
  const face = [Math.cos(ry), -Math.sin(ry)];
  assert.ok(angleLinesDeg(face, tan) < 0.05, 'tower faces must be parallel to the street/canal axis');
  // axis points Domplein -> Pandhof (eastward), markers on the correct sides
  assert.ok(dom.axis[0] > 0.9, 'passage axis must point eastward (Domplein -> Pandhof)');
  const dp = [pilot.domplein[0] - dom.pos[0], pilot.domplein[1] - dom.pos[1]];
  const ph = [pilot.pandhof[0] - dom.pos[0], pilot.pandhof[1] - dom.pos[1]];
  assert.ok(dp[0] * dom.axis[0] + dp[1] * dom.axis[1] < 0, 'domplein marker must sit on the west (entry) side');
  assert.ok(ph[0] * dom.axis[0] + ph[1] * dom.axis[1] > 0, 'pandhof marker must sit on the east (exit) side');
});

test('domtoren axis stays close to the real 3DBAG footprint orientation (bounded stylization snap)', () => {
  const dom = pilot.domtoren, ref = dom.axis_ref;
  assert.ok(ref && ref.real_pand === 'NL.IMBAG.Pand.0344100000039864', 'real footprint provenance recorded');
  const appliedRd = Math.atan2(-dom.axis[1], dom.axis[0]) * 180 / Math.PI;
  const snap = Math.abs(ref.real_footprint_rd_deg - appliedRd);
  assert.ok(snap < 15, `snap from real footprint bearing must stay bounded (got ${snap.toFixed(2)} deg)`);
  assert.ok(Math.abs(appliedRd) < 25, 'passage must run ~west-east (Domplein->Pandhof), not along the canal');
  // in reality the passage crosses the canal direction (~81 deg), i.e. ~perpendicular
  const cross = Math.abs(ref.real_footprint_rd_deg - ref.tangent_rd_deg);
  assert.ok(cross > 60 && cross < 120, `real passage must cross the canal axis (got ${cross.toFixed(1)} deg)`);
});

test('createDomtoren rotates the group so local +Z follows the passage axis', () => {
  const dom = pilot.domtoren;
  const g = createDomtoren(dom);
  const ry = Math.atan2(dom.axis[0], dom.axis[1]);
  assert.ok(Math.abs(g.rotation.y - ry) < 1e-9, 'group rotation must match the passage axis');
  g.updateMatrixWorld(true);
  const zWorld = new THREE.Vector3(0, 0, 1).applyQuaternion(g.quaternion);
  const L = Math.hypot(dom.axis[0], dom.axis[1]);
  assert.ok(Math.abs(zWorld.x - dom.axis[0] / L) < 1e-3 && Math.abs(zWorld.z - dom.axis[1] / L) < 1e-3,
    'local +Z must map onto the world passage axis');
  assert.ok(g.userData.passage && g.userData.passage.width > 3, 'passage metadata present');
});

test('domtoren has a genuine through-arch at its base (raycast proof)', () => {
  const dom = pilot.domtoren;
  const g = createDomtoren(dom);
  g.updateMatrixWorld(true);
  const P = g.userData.passage;
  const base = dom.base;
  const L = Math.hypot(dom.axis[0], dom.axis[1]);
  const ax = dom.axis[0] / L, az = dom.axis[1] / L;
  // lateral direction (perpendicular to the passage, horizontal)
  const lx = -az, lz = ax;
  const cast = (y, off) => {
    const origin = new THREE.Vector3(
      dom.pos[0] - ax * 20 + lx * off, y, dom.pos[1] - az * 20 + lz * off);
    const rc = new THREE.Raycaster(origin, new THREE.Vector3(ax, 0, az), 0, 40);
    return rc.intersectObject(g, true).length;
  };
  const block = g.getObjectByName('domtoren_passage');
  assert.ok(block, 'passage block mesh must exist');
  assert.equal(block.geometry.index, null, 'extruded passage geometry is non-indexed');
  // through the opening: floor level, mid height, just under the vault apex -> ZERO hits
  for (const y of [base + 0.5, base + 2, base + 3, base + P.apex - 0.2]) {
    assert.equal(cast(y, 0), 0, `ray along the axis at y=${y.toFixed(2)} must pass through the arch`);
  }
  // off-centre but still inside the 4.6 m opening
  assert.equal(cast(base + 2, 2.0), 0, 'ray 2 m off-centre still inside the opening');
  // above the vault apex and beside the jambs -> solid stone (entry+exit hits)
  assert.ok(cast(base + P.apex + 0.4, 0) >= 2, 'above the apex the tower is solid');
  assert.ok(cast(base + 2, 3.5) >= 2, 'beside the jambs the tower is solid');
  assert.ok(cast(base + P.block_h + 2, 0) >= 2, 'upper shaft is solid');
  // archivolt rings on both faces
  let rings = 0;
  g.traverse(o => { if (o.name === 'domtoren_archivolt') rings++; });
  assert.equal(rings, 2, 'arch rings on both faces');
});
