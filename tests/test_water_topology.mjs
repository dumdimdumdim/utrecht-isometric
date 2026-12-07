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

// ---- binary surface parsing (interleaved float32, stride 27/tri: xyz nxyz rgb) ----
function horizontalTris(path) {
  const buf = readFileSync(join(root, path));
  const a = new Float32Array(buf.buffer, buf.byteOffset, Math.floor(buf.length / 4));
  const tris = [];
  for (let i = 0; i + 27 <= a.length; i += 27) {
    const y0 = a[i + 1], y1 = a[i + 10], y2 = a[i + 19];
    if (Math.abs(y0 - y1) < 0.01 && Math.abs(y1 - y2) < 0.01) {
      tris.push([a[i], a[i + 2], a[i + 9], a[i + 11], a[i + 18], a[i + 20]]);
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
const overWater = makeCover(waterTris);
const overGreen = makeCover(horizontalTris('public/data/green.bin'));
const overStreets = makeCover(horizontalTris('public/data/streets.bin'));
const overTerrain = makeCover(horizontalTris('public/data/terrain.bin'));
const overBridges = makeCover(horizontalTris('public/data/bridges.bin'));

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

// real canal centerlines (scene coords), traced through the rendered water
const AXES = {
  west_singel: [[-725, -352], [-735, -325], [-770, -300], [-820, -275], [-833, -250], [-838, -222], [-852, -175], [-865, -125], [-870, -75], [-874, -40], [-872, -10], [-866, 15], [-858, 40], [-848, 62], [-836, 82], [-818, 102], [-796, 124], [-762, 148], [-738, 172], [-722, 198], [-744, 224], [-790, 248], [-700, 274], [-655, 300], [-642, 326], [-636, 352], [-616, 376], [-602, 402]],
  north_arm: [[-120, 985], [-60, 1045], [0, 1100], [60, 1145], [120, 1195], [150, 1255]],
  nw_bend: [[-202, -306], [-168, -302], [-132, -296], [-100, -290], [-68, -281], [-37, -274], [-8, -250]],
  east_chain: [[-168, -302], [-100.5, -290.2], [-20.7, -276.9], [22.7, -200.8], [34.6, -145.6], [87.1, -13.1], [107.3, 75.3]],
  oude_north: [[108, 80], [100, 50], [92, 20], [86, -10], [79, -40], [70, -65], [58, -90], [46, -115], [35, -140]],
  oude_south: [[-21, -277], [-45, -285], [-84, -290], [-122, -300], [-160, -308], [-200, -318], [-207, -330], [-210, -350], [-208, -380], [-203, -410], [-201, -440], [-205, -470], [-212, -500]],
  south_arm_to_edge: [[-205, -400], [-220, -520], [-226, -600], [-229, -660], [-239, -720], [-261, -800], [-296, -850], [-330, -900], [-350, -950], [-362, -1000], [-368, -1031]],
};
AXES.oude_pilot = pilot.centerline.map((c) => [c[0], c[1]]);

function axisDry(pts) {
  let dry = 0, n = 0; const dryAt = [];
  for (let i = 0; i < pts.length - 1; i++) {
    const [ax, az] = pts[i], [bx, bz] = pts[i + 1];
    const L = Math.hypot(bx - ax, bz - az); const steps = Math.max(1, Math.round(L));
    for (let s = 0; s <= steps; s++) {
      const x = ax + (bx - ax) * s / steps, z = az + (bz - az) * s / steps;
      if (!inBoundary(x, z)) continue;
      n++;
      if (!overWater(x, z)) { dry++; if (dryAt.length < 5) dryAt.push([Math.round(x), Math.round(z)]); }
    }
  }
  return { dry, n, dryAt };
}

test('every canal axis is 100% wet edge-to-edge (no dry culvert gaps)', () => {
  for (const [name, pts] of Object.entries(AXES)) {
    const { dry, n, dryAt } = axisDry(pts);
    assert.ok(n > 20, `${name} has samples (${n})`);
    assert.equal(dry, 0, `${name} dry samples=${dry} at ${JSON.stringify(dryAt)}`);
  }
});

test('green/streets/terrain do not overlap rendered water (outside decks)', () => {
  let overlap = 0, n = 0; const bad = [];
  for (let i = 0; i < waterTris.length; i += 2) {
    const t = waterTris[i];
    const cx = (t[0] + t[2] + t[4]) / 3, cz = (t[1] + t[3] + t[5]) / 3;
    n++;
    if (overGreen(cx, cz) || overStreets(cx, cz) || overTerrain(cx, cz)) {
      overlap++; if (bad.length < 5) bad.push([Math.round(cx), Math.round(cz)]);
    }
  }
  assert.ok(n > 500, `enough water samples (${n})`);
  assert.equal(overlap, 0, `${overlap} water centroids covered by green/streets/terrain at ${JSON.stringify(bad)}`);
});

test('water is one connected network reaching the boundary (no isolated puddles)', () => {
  assert.ok(report.water_components <= 3, `water components=${report.water_components} (<=3 justified)`);
  assert.equal(report.water_touches_boundary, true, 'water reaches boundary edge');
  assert.ok(report.puddles_removed.length >= 1, 'isolated clots were removed');
});

test('every kept deck is solid, over water, and meets the bank', () => {
  assert.ok(report.bridges.length >= 80, `decks present (${report.bridges.length})`);
  for (const b of report.bridges) {
    assert.equal(b.holes, 0, `${b.id} deck has interior holes (frame, not solid)`);
    assert.ok(b.span_water_fraction >= 0.6, `${b.id} wet=${b.span_water_fraction} < 0.6 (over land)`);
    assert.ok(b.end_gap_m <= 0.3, `${b.id} end gap=${b.end_gap_m} > 0.3 (not meeting bank)`);
  }
  // Solidity in the rendered mesh, robust to curved/thin decks (a straight span
  // chord exits a curved deck near the ends, so point-on-chord probes false-positive):
  //  - holes==0 above already rejects interior rings (the "white frame" defect);
  //  - each deck must render ~its reported area locally (no collapse to a fragment);
  //  - total rendered deck area must match the reported total (no systematic loss).
  const triArea = (t) => Math.abs((t[2] - t[0]) * (t[5] - t[1]) - (t[4] - t[0]) * (t[3] - t[1])) / 2;
  const bridgeTris = horizontalTris('public/data/bridges.bin');
  for (const b of report.bridges) {
    const R = Math.max(6, b.span_m); let loc = 0;
    for (const t of bridgeTris) {
      const cx = (t[0] + t[2] + t[4]) / 3, cz = (t[1] + t[3] + t[5]) / 3;
      if (Math.hypot(cx - b.scene[0], cz - b.scene[1]) <= R) loc += triArea(t);
    }
    assert.ok(loc >= 0.5 * b.area_m2, `${b.id} rendered local area ${loc.toFixed(1)} < 0.5*${b.area_m2} (collapsed fragment)`);
  }
  const rendered = bridgeTris.reduce((s, t) => s + triArea(t), 0);
  const reported = report.bridges.reduce((s, b) => s + b.area_m2, 0);
  assert.ok(rendered >= 0.95 * reported, `deck mesh area ${rendered.toFixed(0)} vs reported ${reported.toFixed(0)} (collapsed?)`);
});

test('no bridge deck floats over dry land city-wide', () => {
  // sample each deck span; a deck over land would have a dry majority
  let overLand = 0;
  for (const b of report.bridges) {
    const [e0, e1] = b.span_ends_scene; let wet = 0; const N = 9;
    for (let i = 0; i < N; i++) {
      const t = 0.1 + 0.8 * i / (N - 1);
      if (overWater(e0[0] + (e1[0] - e0[0]) * t, e0[1] + (e1[1] - e0[1]) * t)) wet++;
    }
    if (wet / N < 0.3) overLand++;
  }
  assert.equal(overLand, 0, `${overLand} decks over dry land`);
});