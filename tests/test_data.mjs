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

test('pilot canal geometry sane; boat route follows centerline', () => {
  assert.ok(pilot.canal_halfwidth > 0);
  assert.ok(pilot.wharf_width > 0);
  assert.ok(pilot.centerline.length >= 2);
  assert.deepEqual(pilot.boat_route, pilot.centerline);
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

test('manifest building count equals LoD sum (8306; Domtoren box + 3 height artifacts suppressed)', () => {
  const sum = Object.values(manifest.counts.lod).reduce((a, b) => a + b, 0);
  assert.equal(manifest.counts.buildings, sum);
  assert.equal(sum, 8306);
  assert.equal(manifest.counts.lod['2.2'], 8066);
  assert.equal(manifest.counts.lod['1.3'], 240);
});

test('manifest cell count matches cells dict (69)', () => {
  assert.equal(manifest.counts.cells, Object.keys(manifest.cells).length);
  assert.equal(manifest.counts.cells, 69);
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
