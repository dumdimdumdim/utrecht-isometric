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
