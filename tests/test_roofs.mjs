// Roof audit + repair regression test (fix/roofs).
// Acceptance: every loaded building with dak_type=slanted must have a NONZERO roof
// ABOVE its walls (roof area > 0, roof apex above the eaves/wall top), across all 64
// cells. The baked data contains defective roofs (lod1.3 shattered plates with holes —
// Domkerk / station Hoog Catharijne; flat-only or missing roofs on slanted buildings);
// computeRoofRepairs() reconstructs closed pitched roofs over the real footprints.
// This test audits BEFORE (raw baked roofs) and AFTER (baked + runtime repair).
//
// Semantics note: meta `top` is the max height of the baked model. For proper lod2.2
// pitched roofs the gable walls reach the ridge, so roof apex == top (NOT above it).
// For defective buildings (flat-topped lod1.3 boxes / flat-only / no roof) the repair
// puts eaves at top+0.05 and the apex rise above it — apex strictly above the eaves.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import {
  attributeRoofs, roofDefect, computeRoofRepairs, hipRoof, roofGeometryWithout,
  roofGeometryWithRepairs,
} from '../src/buildings.js';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const J = (p) => JSON.parse(readFileSync(join(root, p), 'utf8'));
const meta = J('public/data/buildings_meta.json');
const manifest = J('public/data/manifest.json');
const cells = Object.keys(manifest.cells);

function loadRoofF32(key) {
  const buf = readFileSync(join(root, `public/data/cell_${key}_r.bin`));
  return new Float32Array(buf.buffer, buf.byteOffset, buf.length / 4);
}
const byCell = new Map();
for (const b of meta) {
  if (!byCell.has(b.cell)) byCell.set(b.cell, []);
  byCell.get(b.cell).push(b);
}
const triArea = (t) => {
  const [a, b, c] = t;
  const e1 = [b[0] - a[0], b[1] - a[1], b[2] - a[2]];
  const e2 = [c[0] - a[0], c[1] - a[1], c[2] - a[2]];
  const cr = [e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]];
  return 0.5 * Math.hypot(...cr);
};

// ---- full 64-cell audit, computed once ----
const before = { slanted: 0, noRoof: 0, flatOnly: 0, lod13: 0, defects: [] };
const after = { violations: [], repaired: 0, repairTris: 0, repairArea: 0 };
const allRepairs = [];               // every per-cell repair
const repAgg = new Map();            // id -> aggregated {area,maxY} (cross-cell buildings)
const bakedAgg = new Map();          // id -> aggregated baked roof {area,maxY} for landmark targets
const targetSuf = new Set(['069167', '139916', '139914', '012587', '139912', '139910', '011708']);
const overhang = [];

for (const key of cells) {
  const f32 = loadRoofF32(key);
  const bs = byCell.get(key) || [];
  const stats = attributeRoofs(f32, bs);
  for (const b of bs) {
    if (b.roof !== 'slanted') continue;
    before.slanted++;
    const s = stats.get(b.id);
    if (targetSuf.has(b.id.slice(-6)) && s && s.n) {
      const g = bakedAgg.get(b.id) || { area: 0, maxY: -1e9 };
      g.area += s.area; g.maxY = Math.max(g.maxY, s.maxY);
      bakedAgg.set(b.id, g);
    }
    const noRoof = !s || s.n === 0 || s.area < 1e-6;
    const flatOnly = !noRoof && (s.maxY - s.minY) < 0.5;
    if (noRoof) before.noRoof++;
    if (flatOnly) before.flatOnly++;
    if (b.lod === '1.3') before.lod13++;
    if (roofDefect(b, s)) before.defects.push({ id: b.id, cell: key, noRoof, flatOnly, lod13: b.lod === '1.3' });
  }
  const repairs = computeRoofRepairs(f32, bs);
  const rpHere = new Map();
  for (const rp of repairs) {
    rpHere.set(rp.id, rp);
    allRepairs.push(rp);
    after.repaired++;
    after.repairTris += rp.tris.length;
    let area = 0, maxY = -1e9;
    for (const t of rp.tris) { area += triArea(t); for (const p of t) maxY = Math.max(maxY, p[1]); }
    after.repairArea += area;
    rp._area = area; rp._maxY = maxY;
    const agg = repAgg.get(rp.id) || { area: 0, maxY: -1e9 };
    agg.area += area; agg.maxY = Math.max(agg.maxY, maxY);
    repAgg.set(rp.id, agg);
  }
  // AFTER invariant, per cell: every slanted building has a nonzero pitched roof.
  for (const b of bs) {
    if (b.roof !== 'slanted') continue;
    const s = stats.get(b.id);
    const rp = rpHere.get(b.id);
    // Subtractive repair: a repaired building's defective plates are removed, so its
    // roof is exactly the reconstructed shell; otherwise it keeps the baked roof.
    const area = rp ? rp._area : (s ? s.area : 0);
    const maxY = rp ? rp._maxY : (s && s.n ? s.maxY : -1e9);
    const minY = rp ? rp.eaves : (s && s.n ? s.minY : 1e9);
    if (!(area > 0)) after.violations.push({ id: b.id, cell: key, why: 'zero roof area' });
    else if (!(maxY - minY >= 0.5)) after.violations.push({ id: b.id, cell: key, why: 'roof not pitched' });
    else if (rp) {
      // repaired: apex strictly above the eaves (= wall top of the defective model)
      if (!(rp._maxY > rp.eaves + 0.5)) after.violations.push({ id: b.id, cell: key, why: 'repair apex not above eaves' });
      if (!(rp.eaves >= b.top)) after.violations.push({ id: b.id, cell: key, why: 'repair eaves below wall top' });
    }
    if (rp) {
      for (const t of rp.tris) for (const p of t) {
        if (p[0] < b.minx - 0.61 || p[0] > b.maxx + 0.61 || p[2] < b.minz - 0.61 || p[2] > b.maxz + 0.61) {
          overhang.push({ id: b.id, x: p[0], z: p[2] });
        }
      }
    }
  }
}

test('audit BEFORE: all 64 cells scanned; defective slanted roofs enumerated', () => {
  assert.equal(cells.length, 64);
  assert.equal(before.slanted, 6656);   // r13: 15 out-of-boundary buildings dropped (was 6671)
  // Known baked-data baseline (val3dity minor-code gate, rings healed at bake):
  // 39 slanted without any roof, 250 flat-only slanted, 0 lod1.3 fallbacks
  // (the 235 formerly-flagged lod2.2 models now bake their real pitched roofs).
  assert.equal(before.noRoof, 39);
  assert.equal(before.flatOnly, 250);
  assert.equal(before.lod13, 0);
  assert.equal(before.defects.length, 289);
  console.log(`BEFORE: ${before.defects.length} defective slanted roofs ` +
    `(noRoof=${before.noRoof}, flatOnly=${before.flatOnly}, lod1.3=${before.lod13})`);
});

test('AFTER: every slanted building has a nonzero pitched roof above its walls', () => {
  assert.deepEqual(after.violations, []);
  assert.equal(after.repaired, before.defects.length);
  console.log(`AFTER: 0 violations; ${after.repaired} roofs reconstructed ` +
    `(${repAgg.size} unique buildings), ${after.repairTris} tris, ${after.repairArea.toFixed(0)} m2 total`);
});

test('reconstructed roofs are closed pitched shells over the real footprint', () => {
  for (const rp of allRepairs) {
    assert.ok(rp.tris.length >= 3, `${rp.id}: closed shell`);
    assert.ok(rp._area > 1, `${rp.id}: nonzero area`);
    assert.ok(rp.rise >= 1.5 && rp.rise <= 4, `${rp.id}: sane rise`);
    // convex hip apex = eaves+rise; concave earcut tents peak at <= eaves+rise but > eaves
    assert.ok(rp._maxY > rp.eaves + 0.4 && rp._maxY <= rp.eaves + rp.rise + 1e-3, `${rp.id}: pitched apex`);
    const b = meta.find((x) => x.id === rp.id);
    assert.equal(b.roof, 'slanted', 'only slanted buildings repaired');
    assert.ok(rp.eaves > b.top, `${rp.id}: eaves above wall top`);
  }
  // Footprints are clipped to bbox + 0.6 m eaves margin: no floating roof fragments.
  assert.deepEqual(overhang.slice(0, 5), []);
});

test('Domkerk and the station / Hoog Catharijne massing get solid roofs', () => {
  // With the val3dity minor-code gate these massings bake their REAL lod2.2 roofs
  // (healed rings), so accept either a baked pitched roof or a runtime repair.
  // minArea = lower bound on roof area (aggregated over cells).
  const targets = {
    '069167': { minArea: 1500 },            // Domkerk (nave+transept cruciform)
    '139916': { minArea: 5000 },            // station / HC west massing
    '139914': { minArea: 5000 },
    '012587': { minArea: 5000 },
    '139912': { minArea: 3000 },
    '139910': { minArea: 2000 },
    '011708': { minArea: 100 },             // real lod2.2 roof ~148 m2; footprint is small
  };
  for (const [suf, { minArea }] of Object.entries(targets)) {
    const b = meta.find((x) => x.id.endsWith(suf));
    assert.ok(b, `meta has ${suf}`);
    const rep = repAgg.get(b.id);
    const baked = bakedAgg.get(b.id);
    const area = rep ? rep.area : (baked ? baked.area : 0);
    const maxY = rep ? rep.maxY : (baked ? baked.maxY : -1e9);
    assert.ok(area >= minArea, `${suf}: roof area ${area.toFixed(0)} >= ${minArea}`);
    if (rep) assert.ok(maxY > b.top + 1, `${suf}: repair apex above wall top`);
    // proper lod2.2: gable walls reach the ridge, so baked apex == top (±0.6 m)
    else assert.ok(maxY > b.top - 0.6, `${suf}: baked apex at ridge (top=${b.top})`);
    console.log(`${suf}: ${rep ? 'repaired' : 'baked'} area=${area.toFixed(0)} m2, apex=${maxY.toFixed(2)} (top=${b.top})`);
  }
});

test('subtractive repair: defective plates removed, healthy roof triangles kept intact', () => {
  const key = '0_-1'; // Domkerk cell
  const f32 = loadRoofF32(key);
  const bs = byCell.get(key) || [];
  const plan = {};
  const reps = computeRoofRepairs(f32, bs, plan);
  assert.ok(reps.length > 0, 'cell has repairs');
  assert.ok(plan.removeTris.size > 0, 'defective tris marked for removal');
  const ntri = f32.length / 27;
  const g = roofGeometryWithout(f32, plan.removeTris);
  assert.equal(g.attributes.position.count, (ntri - plan.removeTris.size) * 3);
  // every removed triangle belongs to a repaired building (attribution consistency)
  const stats = attributeRoofs(f32, bs);
  const repIds = new Set(reps.map((r) => r.id));
  const owner = new Map();
  for (const b of bs) { const s = stats.get(b.id); if (s) for (const ti of s.tris) owner.set(ti, b.id); }
  for (const ti of plan.removeTris) assert.ok(repIds.has(owner.get(ti)), `removed tri ${ti} owned by repaired bldg`);
  // kept triangles preserve their exact vertex data (spot-check first kept triangle)
  let firstKept = -1;
  for (let i = 0; i < ntri; i++) if (!plan.removeTris.has(i)) { firstKept = i; break; }
  const pos = g.attributes.position;
  for (let v = 0; v < 3; v++) {
    assert.equal(pos.getX(v), f32[firstKept * 27 + v * 9]);
    assert.equal(pos.getY(v), f32[firstKept * 27 + v * 9 + 1]);
    assert.equal(pos.getZ(v), f32[firstKept * 27 + v * 9 + 2]);
  }
});

test('hipRoof unit: rectangle gives closed 4-slope shell, apex above eaves', () => {
  const poly = [[0, 0], [20, 0], [20, 10], [0, 10]];
  const tris = hipRoof(poly, 30, 3);
  assert.equal(tris.length, 8);
  let maxY = -1e9, minY = 1e9, area = 0;
  for (const t of tris) { area += triArea(t); for (const p of t) { maxY = Math.max(maxY, p[1]); minY = Math.min(minY, p[1]); } }
  assert.equal(maxY, 33); assert.equal(minY, 30);
  assert.ok(area > 200); // > flat footprint area (slopes)
});

test('hipRoof unit: concave L-footprint tiles closed tents, no spikes/NaN', () => {
  const poly = [[0, 0], [20, 0], [20, 10], [10, 10], [10, 20], [0, 20]]; // L, area 300
  const tris = hipRoof(poly, 30, 3);
  assert.ok(tris.length >= 3);
  let proj = 0, maxY = -1e9, minY = 1e9;
  for (const t of tris) {
    const [a, b, c] = t;
    for (const p of t) {
      assert.ok(Number.isFinite(p[0]) && Number.isFinite(p[1]) && Number.isFinite(p[2]), 'finite');
      maxY = Math.max(maxY, p[1]); minY = Math.min(minY, p[1]);
    }
    proj += Math.abs((b[0] - a[0]) * (c[2] - a[2]) - (c[0] - a[0]) * (b[2] - a[2])) / 2;
  }
  assert.ok(Math.abs(proj - 300) < 1, `tents tile footprint exactly (proj=${proj})`);
  assert.equal(minY, 30);                 // eaves
  assert.ok(maxY > 30.4 && maxY <= 33);   // pitched, capped at eaves+rise
});

test('perf regression: repairs merge into ONE cell geometry (zero extra draw calls)', () => {
  const key = '0_-1';
  const f32 = loadRoofF32(key);
  const bs = byCell.get(key) || [];
  const plan = {};
  const reps = computeRoofRepairs(f32, bs, plan);
  assert.ok(reps.length > 0);
  const ntri = f32.length / 27;
  const extra = reps.reduce((s, r) => s + r.tris.length, 0);
  const g = roofGeometryWithRepairs(f32, plan.removeTris, reps);
  // single interleaved geometry: kept + repaired triangles, stride 9 floats/vertex
  assert.equal(g.attributes.position.count, (ntri - plan.removeTris.size + extra) * 3);
  assert.equal(g.attributes.position.data.stride, 9);
  assert.ok(g.attributes.color && g.attributes.normal);
  // normals of appended shells never point down (slopes up, gable ends vertical)
  const n = g.attributes.normal;
  const start = (ntri - plan.removeTris.size) * 3;
  for (let i = start; i < g.attributes.position.count; i += 3) {
    assert.ok(n.getY(i) >= -1e-6, 'shell normal not downward');
  }
});

// ---- root-fix regressions (fix/roofs2): the pipeline now bakes healthy roofs ----
const roofCache = new Map();
const roofF32 = (key) => {
  if (!roofCache.has(key)) roofCache.set(key, loadRoofF32(key));
  return roofCache.get(key);
};

test('root fix: baked roof slopes never face down (per-facet up orientation)', () => {
  // process.py flips every down-facing roof facet (winding + normal together) so warped /
  // self-intersecting lod2.2 rings (203/204/104/307) bake consistently lit-from-above
  // slopes instead of inverted dark patches. Locks that fix across all 64 cells.
  let tris = 0, down = 0, minNy = 1e9;
  for (const key of cells) {
    const f32 = roofF32(key);
    for (let i = 0; i < f32.length / 27; i++) {
      const ny = f32[i * 27 + 4]; tris++;
      if (ny < minNy) minNy = ny;
      if (ny < -1e-6) down++;
    }
  }
  assert.ok(tris > 100000, 'full roof scan');
  assert.equal(down, 0, `no downward roof-slope normals (minNy=${minNy})`);
});

test('root fix: every slanted building bakes a nonzero roof (exact ranges, no bare walls)', () => {
  // With the val3dity minor-code gate relaxed + rings healed, no slanted building is
  // roofless. Uses the exact per-building triangle ranges (r0/rn) baked into meta,
  // not bbox attribution (which mis-assigns neighbouring roofs).
  let slanted = 0, roofless = 0;
  for (const b of meta) {
    if (b.roof !== 'slanted') continue;
    slanted++;
    const f32 = roofF32(b.cell);
    let area = 0;
    for (let i = 0; i < (b.rn || 0); i++) {
      const o = (b.r0 + i) * 27;
      const e1 = [f32[o + 9] - f32[o], f32[o + 10] - f32[o + 1], f32[o + 11] - f32[o + 2]];
      const e2 = [f32[o + 18] - f32[o], f32[o + 19] - f32[o + 1], f32[o + 20] - f32[o + 2]];
      const cr = [e1[1] * e2[2] - e1[2] * e2[1], e1[2] * e2[0] - e1[0] * e2[2], e1[0] * e2[1] - e1[1] * e2[0]];
      area += 0.5 * Math.hypot(...cr);
    }
    if (!(area > 1e-6)) roofless++;
  }
  assert.equal(slanted, 6656);   // r13: was 6671 before out-of-boundary trim
  assert.equal(roofless, 0, 'no slanted building without a roof');
});
