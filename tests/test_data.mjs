import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const J = (p) => JSON.parse(readFileSync(join(root, p), 'utf8'));
const pilot = J('public/data/pilot.json');
const manifest = J('public/data/manifest.json');

test('pilot levels ordered water < wharf < street', () => {
  const { water, wharf, street } = pilot.levels;
  assert.ok(water < wharf && wharf < street);
  assert.equal(water, 0.5);
  assert.equal(wharf, 1.3);
  assert.equal(street, 3.0);
});

test('pilot canal geometry sane; boat route stays in the pilot corridor', () => {
  assert.ok(pilot.canal_halfwidth > 0);
  assert.ok(pilot.wharf_width > 0);
  assert.ok(pilot.centerline.length >= 2);
  assert.ok(pilot.boat_route.length >= 2);
  const xs = pilot.centerline.map((p) => p[0]), zs = pilot.centerline.map((p) => p[1]);
  const x0 = Math.min(...xs) - 15, x1 = Math.max(...xs) + 15;
  const z0 = Math.min(...zs) - 15, z1 = Math.max(...zs) + 15;
  for (const p of pilot.boat_route) assert.ok(p[0] >= x0 && p[0] <= x1 && p[1] >= z0 && p[1] <= z1);
});

test('pilot bridges span Maartensbrug..Stadhuisbrug', () => {
  const names = pilot.bridges.map((b) => b.name);
  assert.ok(names.includes('Maartensbrug'));
  assert.ok(names.includes('Stadhuisbrug'));
  assert.equal(pilot.bridges.length, 3);
});

test('Domtoren height matches real tower (~112.5 m)', () => {
  assert.ok(Math.abs(pilot.domtoren.height - 112.5) < 0.01);
});

test('pilot documents procedural wharf reconstruction (not raw data)', () => {
  assert.match(pilot.note, /procedural reconstruction/i);
});

test('manifest building count equals LoD sum and emitted building records (source-derived)', () => {
  const sum = Object.values(manifest.counts.lod).reduce((a, b) => a + b, 0);
  assert.equal(manifest.counts.buildings, sum);
  const meta = J('public/data/buildings_meta.json');
  assert.equal(manifest.counts.buildings, meta.length);
  assert.ok(manifest.counts.lod['2.2'] > 0);
  // val3dity minor-code gate: every flagged-but-usable lod2.2 model now bakes
  // (healed at bake time), so no lod1.3 fallbacks remain in this dataset.
  assert.equal(manifest.counts.lod['1.3'], 0);
});

test('manifest cell count matches cells dict and every cell file exists (source-derived)', () => {
  assert.equal(manifest.counts.cells, Object.keys(manifest.cells).length);
  for (const key of Object.keys(manifest.cells)) {
    for (const s of ['w', 'r']) {
      const p = join(root, 'public', 'data', `cell_${key}_${s}.bin`);
      // r13: a cell may be legitimately empty after out-of-boundary buildings were dropped
      // (cell 2_-5); its file must still exist and match the manifest vertex count.
      assert.equal(readFileSync(p).length / 36, manifest.cells[key][s], `cell ${key}_${s} present and matches manifest`);
    }
  }
});

test('manifest records RD origin, NAP datum and axis transform', () => {
  assert.deepEqual(manifest.origin_rd, [136680.0, 455680.0]);
  assert.equal(manifest.crs_xy, 'EPSG:28992');
  assert.equal(manifest.vertical, 'NAP');
  assert.match(manifest.transform, /sceneX=rd_x-OX/);
  assert.match(manifest.transform, /sceneZ=-\(rd_y-OY\)/);
});

test('scene boundary saved as a separate polygon geofile', () => {
  const b = J('data/processed/boundary.geojson');
  const geom = b.type === 'FeatureCollection' ? b.features[0].geometry
    : b.type === 'Feature' ? b.geometry : b;
  assert.match(geom.type, /Polygon/);
  assert.ok(geom.coordinates.length >= 1);
});
