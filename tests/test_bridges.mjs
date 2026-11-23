import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const J = (p) => JSON.parse(readFileSync(join(root, p), 'utf8'));
const OX = 136680.0, OY = 455680.0;
const report = J('public/data/bridge_report.json');
const pilot = J('public/data/pilot.json');

// ---- binary surface parsing (interleaved float32, stride 9: xyz nxyz rgb) ----
function horizontalTris(path) {
  const buf = readFileSync(join(root, path));
  const a = new Float32Array(buf.buffer, buf.byteOffset, Math.floor(buf.length / 4));
  const tris = [];
  for (let i = 0; i + 27 <= a.length; i += 27) {
    const y0 = a[i + 1], y1 = a[i + 10], y2 = a[i + 19];
    if (Math.abs(y0 - y1) < 0.01 && Math.abs(y1 - y2) < 0.01) {
      tris.push([a[i], a[i + 2], a[i + 9], a[i + 11], a[i + 18], a[i + 20]]); // x0,z0,x1,z1,x2,z2
    }
  }
  return tris;
}
function ptInTri(px, pz, t) {
  const [x0, z0, x1, z1, x2, z2] = t;
  const d1 = (px - x1) * (z0 - z1) - (x0 - x1) * (pz - z1);
  const d2 = (px - x2) * (z1 - z2) - (x1 - x2) * (pz - z2);
  const d3 = (px - x0) * (z2 - z0) - (x2 - x0) * (pz - z0);
  const neg = (d1 < 0) || (d2 < 0) || (d3 < 0);
  const pos = (d1 > 0) || (d2 > 0) || (d3 > 0);
  return !(neg && pos);
}
function makeCover(tris) {
  // bucket by every 40 m grid cell the triangle's BBOX overlaps (earcut can emit
  // very long triangles; a centroid-only bucket misses points far from centroid)
  const grid = new Map();
  for (const t of tris) {
    const xs = [t[0], t[2], t[4]], zs = [t[1], t[3], t[5]];
    const x0 = Math.floor(Math.min(...xs) / 40), x1 = Math.floor(Math.max(...xs) / 40);
    const z0 = Math.floor(Math.min(...zs) / 40), z1 = Math.floor(Math.max(...zs) / 40);
    for (let gx = x0; gx <= x1; gx++) for (let gz = z0; gz <= z1; gz++) {
      const key = gx + ',' + gz;
      if (!grid.has(key)) grid.set(key, []);
      grid.get(key).push(t);
    }
  }
  return (x, z) => {
    const cell = grid.get(Math.floor(x / 40) + ',' + Math.floor(z / 40));
    if (cell) for (const t of cell) if (ptInTri(x, z, t)) return true;
    return false;
  };
}
const waterTris = horizontalTris('public/data/water.bin');
const bridgeTris = horizontalTris('public/data/bridges.bin');
const overWater = makeCover(waterTris);

// boundary polygon in scene coords (RD -> scene)
const bgeo = J('data/processed/boundary.geojson');
const bgeom = bgeo.type === 'FeatureCollection' ? bgeo.features[0].geometry
  : bgeo.type === 'Feature' ? bgeo.geometry : bgeo;
const ring = bgeom.coordinates[0].map(([x, y]) => [x - OX, -(y - OY)]);
function inBoundary(x, z) {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, zi] = ring[i], [xj, zj] = ring[j];
    if (((zi > z) !== (zj > z)) && (x < (xj - xi) * (z - zi) / (zj - zi) + xi)) inside = !inside;
  }
  return inside;
}

const WEST_BRIDGE = 'G0344.84731ed8338348ebbdb6b520dff4f50a';   // extra deck over dry land, west of station
const WEST_GHOST = 'G0344.3b51cf1906a54db695a58cbfcb55bc06';    // terminated historical version of it
const station = report.bridges.filter((b) => b.scene[0] >= -360 && b.scene[0] <= 130 && b.scene[1] >= -400 && b.scene[1] <= 100);

test('station canal west of Hoog Catharijne restored; 84731ed is a real crossing over water', () => {
  // r9: the formerly dry station-canal gap (x~-334) is continuous BGT water again,
  // so the deck spanning it is a legitimate bridge — not the water2 "phantom over
  // dry land" (that verdict assumed the canal was still rendered dry).
  const b = report.bridges.find((x) => x.id === WEST_BRIDGE);
  assert.ok(b, '84731ed kept as a valid crossing over the restored canal');
  assert.ok(b.span_water_fraction >= 0.6, `84731ed over water (wet=${b.span_water_fraction})`);
  assert.ok(b.end_gap_m <= 0.3, `84731ed meets banks (gap=${b.end_gap_m})`);
  assert.equal(b.holes, 0, '84731ed solid');
  const [e0, e1] = b.span_ends_scene;
  for (const t of [0.3, 0.5, 0.7]) {
    assert.ok(overWater(e0[0] + (e1[0] - e0[0]) * t, e0[1] + (e1[1] - e0[1]) * t), 'canal wet under 84731ed span');
  }
});

test('BGT bridge versions deduped; ended/ghost registrations dropped', () => {
  assert.ok(report.raw_bridge_features > report.alive_dedup_bridge_features, 'dedup reduced feature count');
  assert.ok(report.kept_decks < report.alive_dedup_bridge_features, 'supports/viaducts filtered out');
  assert.ok(!report.bridges.some((b) => b.id === WEST_GHOST), 'terminated ghost deck not rendered');
  const ids = report.bridges.map((b) => b.id);
  assert.equal(new Set(ids).size, ids.length, 'no duplicate bridge ids');
});

test('no bridge fragments outside the city boundary (outer islands cleaned)', () => {
  let outside = 0;
  for (const t of bridgeTris) {
    const cx = (t[0] + t[2] + t[4]) / 3, cz = (t[1] + t[3] + t[5]) / 3;
    if (!inBoundary(cx, cz)) outside++;
  }
  assert.equal(outside, 0, `${outside} bridge triangles outside boundary`);
});

test('every station-area bridge has water under its span (no dry gap)', () => {
  assert.ok(station.length >= 6, 'station bridges present');
  for (const b of station) {
    const [e0, e1] = b.span_ends_scene;
    let wet = 0; const N = 19;
    for (let i = 0; i < N; i++) {
      const t = 0.05 + 0.9 * i / (N - 1);
      if (overWater(e0[0] + (e1[0] - e0[0]) * t, e0[1] + (e1[1] - e0[1]) * t)) wet++;
    }
    assert.ok(wet / N > 0.3, `${b.id} span over water (wet=${(wet / N).toFixed(2)})`);
  }
});

test('canal segment at Hoog Catharijne is continuous water between bridges', () => {
  const chain = [[-168, -302], [-100.5, -290.2], [-20.7, -276.9], [22.7, -200.8], [34.6, -145.6], [87.1, -13.1], [107.3, 75.3]];
  for (let i = 0; i < chain.length - 1; i++) {
    const [ax, az] = chain[i], [bx, bz] = chain[i + 1];
    for (const t of [0.25, 0.5, 0.75]) {
      const x = ax + (bx - ax) * t, z = az + (bz - az) * t;
      assert.ok(overWater(x, z), `canal wet at (${x.toFixed(0)},${z.toFixed(0)}) between bridges ${i}/${i + 1}`);
    }
  }
});

test('water polygon area grew after re-flooding the dry segment', () => {
  assert.ok(report.water_area_after_m2 > report.water_area_before_m2, 'water area increased');
  assert.ok(report.water_area_after_m2 - report.water_area_before_m2 > 5000, 'meaningful re-flood (>5000 m2)');
  // the formerly dry NW bend crossing is now water
  assert.ok(overWater(-100.5, -290.2), 'NW bend bridge crossing wet');
  assert.ok(overWater(-150, -300), 'north singel approach wet');
});

test('Domtoren passage opening widened for the dom preset', () => {
  assert.ok(pilot.domtoren.passage.width >= 6.5, `opening widened (width=${pilot.domtoren.passage.width})`);
  assert.ok(pilot.domtoren.passage.width > 4.6, 'wider than the original 4.6 m');
  const apex = pilot.domtoren.passage.spring + pilot.domtoren.passage.width / 2;
  assert.ok(Math.abs(apex - pilot.domtoren.passage.apex) < 0.01, 'apex consistent with spring+width/2');
});

// ---- water2 regression: floating decks, wide deck trim, terrain/water separation ----
const ids = new Set(report.bridges.map((b) => b.id));

test('floating quay/road decks misregistered as dek are removed city-wide', () => {
  // e537 (NW station bend), 6401 (west singel), da6c (east) all lay 100% over open
  // water with no pier/abutment and reached neither bank -> not spanning bridges.
  for (const tail of ['e537d9a6a126', '6401c9c4a20d', 'da6caeb7c56c']) {
    assert.ok(![...ids].some((id) => id.endsWith(tail)), `floating deck ${tail} removed`);
  }
  assert.ok(report.kept_decks <= 102, `kept decks reduced (${report.kept_decks})`);
});

test('wide station deck 40207 trimmed to its water core (BGT landhoofd approaches)', () => {
  const b = report.bridges.find((x) => x.id.endsWith('40207a539f35'));
  assert.ok(b, '40207 still present (a real crossing, not removed)');
  assert.ok(b.span_m <= 23, `span trimmed to water core (${b.span_m} m, was 25.9; real canal ~22 m)`);
  assert.ok(b.area_m2 < 300, `deck area trimmed (${b.area_m2} m2, was 328)`);
  assert.ok(b.span_water_fraction >= 0.85, `span mostly over water (${b.span_water_fraction})`);
});

test('terrain does not overlap water (ground receded from rendered water edge)', () => {
  const overTerrain = makeCover(horizontalTris('public/data/terrain.bin'));
  // every canal-axis sample that is water must NOT also be ground
  const chain = [[-168, -302], [-100.5, -290.2], [-20.7, -276.9], [22.7, -200.8], [34.6, -145.6], [87.1, -13.1], [107.3, 75.3]];
  let checked = 0;
  for (let i = 0; i < chain.length - 1; i++) {
    const [ax, az] = chain[i], [bx, bz] = chain[i + 1];
    for (const t of [0.25, 0.5, 0.75]) {
      const x = ax + (bx - ax) * t, z = az + (bz - az) * t;
      if (overWater(x, z)) { checked++; assert.ok(!overTerrain(x, z), `ground overlaps water at (${x.toFixed(0)},${z.toFixed(0)})`); }
    }
  }
  const ol = pilot.centerline;
  for (let i = 0; i < ol.length - 1; i++) {
    const [ax, az] = ol[i], [bx, bz] = ol[i + 1];
    for (const t of [0.25, 0.5, 0.75]) {
      const x = ax + (bx - ax) * t, z = az + (bz - az) * t;
      if (overWater(x, z)) { checked++; assert.ok(!overTerrain(x, z), `ground overlaps Oudegracht at (${x.toFixed(0)},${z.toFixed(0)})`); }
    }
  }
  assert.ok(checked >= 20, `enough water axis samples checked (${checked})`);
});
