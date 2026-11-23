// Tree acceptance: species+age size model, caps, dedup, Domplein placement.
// The size table below MIRRORS scripts/process.py (TREE_GENUS / TREE_CULTIVARS /
// constants) — the exact-match test on every baked record fails if they drift.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import * as THREE from 'three';
import { createTrees, treeSize, TREE_CAPS, TREE_FORMS } from '../src/trees.js';

const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const J = (p) => JSON.parse(readFileSync(join(root, p), 'utf8'));
const trees = J('public/data/trees.json');
const pilot = J('public/data/pilot.json');
const manifest = J('public/data/manifest.json');
const [OX, OY] = manifest.origin_rd;

// ---- mirror of the Python size model (scripts/process.py) ----
const GENUS = {
  Tilia: [20, 5.5], Platanus: [25, 7.0], Ulmus: [20, 6.0], Acer: [18, 5.5],
  Fraxinus: [22, 6.0], Aesculus: [20, 6.0], Quercus: [22, 7.0], Prunus: [8, 3.0],
  Pyrus: [9, 2.5], Robinia: [15, 5.0], Salix: [18, 5.5], Malus: [7, 3.0],
  Carpinus: [15, 4.5], Gleditsia: [15, 5.0], Sorbus: [10, 3.5], Liquidambar: [18, 5.0],
  Populus: [25, 6.0], Fagus: [20, 6.0], Alnus: [18, 5.0], Crataegus: [8, 3.0],
  Ginkgo: [15, 4.0], Parrotia: [10, 4.0], Catalpa: [12, 5.0], Styphnolobium: [12, 4.5],
  Magnolia: [8, 3.0], Taxus: [8, 2.5], Juglans: [20, 6.0], Ailanthus: [18, 5.0],
  Pterocarya: [18, 6.0], Metasequoia: [20, 4.0], Corylus: [6, 3.0], Betula: [15, 4.0],
  Taxodium: [18, 4.0], Cornus: [6, 3.0], Castanea: [20, 6.0], Morus: [12, 5.0],
  Paulownia: [15, 5.0], Pinus: [15, 4.0], Amelanchier: [6, 2.5], Zelkova: [15, 5.0],
  Laburnum: [6, 2.5], Broussonetia: [10, 4.0], Liriodendron: [20, 5.0], Cedrus: [18, 5.0],
  Cercis: [6, 3.0], Ostrya: [10, 3.5], Davidia: [12, 4.0], Koelreuteria: [8, 3.5],
  Juniperus: [6, 1.5], Ilex: [8, 2.5], Sequoiadendron: [25, 5.0], Larix: [20, 4.0],
  Sambucus: [5, 2.5], Picea: [18, 3.5], Clerodendrum: [4, 2.0], Nothofagus: [15, 5.0],
  Ficus: [10, 4.0], Soortnaam: [10, 3.5],
};
const DEFAULT = [10, 3.5];
const CULTIVARS = {
  'Sierpeer': [9, 1.8, 'column'],
  'Smalkronige iep': [15, 2.2, 'column'],
  'Zuilbeuk': [12, 1.8, 'column'],
  'Kegelvormige haagbeuk': [10, 1.8, 'column'],
  'Kogelrobinia': [5, 2.5, 'globe'],
  'Noorse bolesdoorn': [6, 3.0, 'globe'],
  'Oosterse plataan': [20, 6.0, 'round'],
  'Dubbelbloemige paardenkastanje': [15, 5.0, 'round'],
};
const SH = 0.5, SR = 0.35, HMIN = 3.5, HMAX = 12.0, RMIN = 0.9, RMAX = 2.6, DEDUP = 0.5;
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
// Exact Python round(x, 2) semantics: round-half-even on the EXACT binary value.
// toFixed(60) is the exact decimal expansion for our magnitudes (<=53 fraction
// digits); BigInt arithmetic then avoids the *100 tie-snapping of Math.round and
// the tie-away-from-even of Number(toFixed(2)).
function round2(v) {
  const s = v.toFixed(60);
  const neg = s.startsWith('-');
  const [ip, fp] = (neg ? s.slice(1) : s).split('.');
  const digits = BigInt(ip + fp);      // |v| * 10^60, exact
  const unit = 10n ** 58n;
  const scaled = digits / unit;        // floor(|v| * 100)
  const rem = digits % unit;
  const half = 5n * 10n ** 57n;
  let n = scaled;
  if (rem > half || (rem === half && scaled % 2n === 1n)) n += 1n;
  return (neg ? -1 : 1) * Number(n) / 100;
}
function age(pj) { return (pj == null || !Number.isFinite(pj)) ? 40 : clamp(2026 - pj, 0, 250); }
function modelSize(sp, nl, pj) {
  const [h, r, form] = CULTIVARS[nl] ? CULTIVARS[nl] : [...(GENUS[sp] || DEFAULT), 'round'];
  const f = 0.30 + 0.70 * Math.min(age(pj), 50) / 50;
  return { h: round2(clamp(h * SH * f, HMIN, HMAX)), r: round2(clamp(r * SR * f, RMIN, RMAX)), form };
}
const hseed = (s) => parseInt(createHash('md5').update(String(s)).digest('hex').slice(0, 8), 16);

// raw Bomenkaart is gitignored (symlinked from the data repo); skip raw cross-checks
// when absent, the baked-data tests still run.
const RAW_BOMEN = join(root, 'data/raw/bomen/bomen.geojson');
const raw = existsSync(RAW_BOMEN) ? J('data/raw/bomen/bomen.geojson').features : null;
const boundary = J('data/processed/boundary.geojson').geometry;

// even-odd ray casting over all rings (handles holes), coords [x,y]
function inRings(px, py, rings) {
  let inside = false;
  for (const ring of rings) {
    for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
      const [xi, yi] = ring[i], [xj, yj] = ring[j];
      if ((yi > py) !== (yj > py) && px < ((xj - xi) * (py - yi)) / (yj - yi) + xi) inside = !inside;
    }
  }
  return inside;
}
function inGeom(px, py, g) {
  if (g.type === 'Polygon') return inRings(px, py, g.coordinates);
  if (g.type === 'MultiPolygon') return g.coordinates.some((p) => inRings(px, py, p));
  return false;
}

test('species table: key genera present, sane mature sizes, caps ordered', () => {
  for (const g of ['Tilia', 'Platanus', 'Acer', 'Ulmus', 'Pyrus', 'Magnolia', 'Soortnaam']) {
    assert.ok(GENUS[g], `genus ${g} in table`);
    const [h, r] = GENUS[g];
    assert.ok(h >= 4 && h <= 30 && r >= 1 && r <= 8, `${g} realistic mature size`);
  }
  assert.ok(GENUS.Platanus[0] > GENUS.Pyrus[0], 'plane taller than ornamental pear');
  assert.ok(HMIN < HMAX && RMIN < RMAX);
  assert.deepEqual(TREE_CAPS, { hMin: HMIN, hMax: HMAX, rMin: RMIN, rMax: RMAX });
  assert.ok(CULTIVARS['Sierpeer'][2] === 'column' && CULTIVARS['Kogelrobinia'][2] === 'globe');
});

test('every baked tree matches the species+age model exactly (table in sync)', () => {
  assert.ok(trees.length > 4000);
  for (const t of trees) {
    const m = modelSize(t.sp, t.nl, t.pj);
    assert.equal(t.h, m.h, `h ${t.nl} pj=${t.pj}`);
    assert.equal(t.r, m.r, `r ${t.nl} pj=${t.pj}`);
    assert.equal(t.form, m.form, `form ${t.nl}`);
    assert.ok(t.h >= HMIN && t.h <= HMAX && t.r >= RMIN && t.r <= RMAX);
  }
});

test('size regression: crowns small and tidy (old bug r=5 m, h=24 m)', () => {
  const rs = trees.map((t) => t.r).sort((a, b) => a - b);
  const hs = trees.map((t) => t.h).sort((a, b) => a - b);
  const med = (a) => a[a.length >> 1];
  assert.ok(rs[rs.length - 1] <= 2.6, 'max crown radius capped at 2.6 m');
  assert.ok(med(rs) < 2.2, `median crown radius small (got ${med(rs)})`);
  assert.ok(hs[hs.length - 1] <= 12, 'max nominal height capped at 12 m');
  assert.ok(med(hs) < 10, `median height small (got ${med(hs)})`);
  // age actually drives size: a young tree of the same species is smaller
  const young = trees.find((t) => t.sp === 'Tilia' && t.pj != null && t.pj >= 2010);
  const old = trees.find((t) => t.sp === 'Tilia' && t.pj != null && t.pj <= 1960);
  assert.ok(young && old && young.h < old.h, 'young linden smaller than mature linden');
  // species actually drives size: mature plane > ornamental pear (all Sierpeer
  // in the registry are young plantings, so compare any of them)
  const pl = trees.find((t) => t.nl === 'Gewone plataan' && t.pj <= 1970);
  const pe = trees.find((t) => t.nl === 'Sierpeer');
  assert.ok(pl && pe && pl.h > pe.h && pl.r > pe.r);
});

test('no duplicate registrations: same-genus points never closer than 0.5 m', () => {
  const pts = trees.map((t) => [t.x, t.z, t.sp]).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  for (let i = 0; i < pts.length; i++) {
    for (let j = i + 1; j < pts.length; j++) {
      if (pts[j][0] - pts[i][0] > DEDUP) break;
      const d = Math.hypot(pts[j][0] - pts[i][0], pts[j][1] - pts[i][1]);
      assert.ok(!(d < DEDUP && pts[i][2] === pts[j][2]), `dup ${pts[i]} ~ ${pts[j]}`);
    }
  }
  const seeds = new Set(trees.map((t) => t.seed));
  assert.equal(seeds.size, trees.length, 'unique Boomnummer seeds');
});

test('Domplein cluster: trees ring the square on green, none in the tower or paved open', () => {
  const [dx, dz] = pilot.domtoren.pos;
  const cl = trees.filter((t) => Math.hypot(t.x - dx, t.z - dz) < 60);
  assert.equal(cl.length, 20, '20 registered trees within 60 m of the Domtoren');
  const dmin = Math.min(...cl.map((t) => Math.hypot(t.x - dx, t.z - dz)));
  assert.ok(dmin >= 15, `closest tree ${dmin.toFixed(1)} m clears the ~19x16 m tower footprint`);
  assert.equal(new Set(cl.map((t) => t.seed)).size, cl.length, 'no duplicate Dom trees');
  // crowns in the cluster are small (max diameter < 5 m) so the square reads paved
  assert.ok(Math.max(...cl.map((t) => t.r)) <= 2.6);
});

test('createTrees: instanced meshes, finite matrices, capped crown scales', () => {
  const { group, count } = createTrees(trees);
  assert.equal(count, trees.length);
  const [trunks, crowns] = group.children;
  assert.ok(trunks.isInstancedMesh && crowns.isInstancedMesh);
  assert.equal(trunks.count, count); assert.equal(crowns.count, count);
  const m = new THREE.Matrix4(), p = new THREE.Vector3(), q = new THREE.Quaternion(), s = new THREE.Vector3();
  let maxR = 0, maxTop = 0;
  for (let i = 0; i < count; i++) {
    crowns.getMatrixAt(i, m); m.decompose(p, q, s);
    assert.ok(Number.isFinite(p.x) && Number.isFinite(p.y) && Number.isFinite(p.z), `crown ${i} finite`);
    assert.ok(s.x > 0 && s.y > 0);
    maxR = Math.max(maxR, s.x, s.z);
    maxTop = Math.max(maxTop, p.y + s.y);
    trunks.getMatrixAt(i, m); m.decompose(p, q, s);
    assert.ok(Number.isFinite(p.y) && s.y > 0, `trunk ${i} finite`);
  }
  assert.ok(maxR <= RMAX * 1.001, `max crown horizontal radius ${maxR} <= ${RMAX}`);
  assert.ok(maxTop <= 3.0 + HMAX, 'nothing taller than street level + height cap');
  // legacy record with only age scale s must NOT resurrect the 24 m / 5 m giants
  const legacy = treeSize({ s: 1.6 });
  assert.ok(legacy.h <= HMAX && legacy.r <= RMAX);
  assert.equal(treeSize({ h: 99, r: 99 }).h, HMAX);
  assert.equal(treeSize({ h: 99, r: 99 }).r, RMAX);
  assert.equal(treeSize({ form: 'bogus' }).form, 'round');
  assert.ok(TREE_FORMS.column.sy > TREE_FORMS.round.sy && TREE_FORMS.column.sx < 1);
});

// ---- raw-data cross-checks (run when data/raw is available) ----
test('raw cross-check: transform, dedup count and Dom green placement', (t) => {
  if (!raw) return t.skip('data/raw/bomen/bomen.geojson not present');
  const inb = raw.filter((f) => inGeom(f.geometry.coordinates[0], f.geometry.coordinates[1], boundary));
  // every baked tree ties to a registry record: seed = md5(Boomnummer), coords = RD transform
  const bySeed = new Map(raw.map((f) => [hseed(f.properties.Boomnummer), f]));
  for (const tr of trees) {
    const f = bySeed.get(tr.seed);
    assert.ok(f, `seed ${tr.seed} found in Bomenkaart`);
    const [x, y] = f.geometry.coordinates;
    assert.ok(Math.abs(x - OX - tr.x) <= 0.011 && Math.abs(-(y - OY) - tr.z) <= 0.011,
      `RD->scene transform exact for Boomnummer ${f.properties.Boomnummer}`);
    assert.equal(tr.sp, f.properties.Legenda);
    assert.equal(tr.nl, f.properties.Nederlands);
  }
  // dedup sweep identical to process.py -> same kept count
  const cand = inb.map((f) => ({ x: f.geometry.coordinates[0], y: f.geometry.coordinates[1], f }))
    .sort((a, b) => a.x - b.x || a.y - b.y);
  const kept = [];
  for (const c of cand) {
    const gen = c.f.properties.Legenda || 'Soortnaam';
    let dup = null;
    for (let k = kept.length - 1; k >= 0; k--) {
      if (c.x - kept[k].x > DEDUP) break;
      if (Math.hypot(c.x - kept[k].x, c.y - kept[k].y) < DEDUP && kept[k].gen === gen) { dup = kept[k]; break; }
    }
    if (dup) {
      const pj = (p) => { const v = parseInt(p.Plantjaar, 10); return Number.isFinite(v) ? v : 0; };
      const bn = (p) => parseInt(p.Boomnummer, 10) || 0;
      if (pj(c.f.properties) > pj(dup.f.properties) ||
          (pj(c.f.properties) === pj(dup.f.properties) && bn(c.f.properties) < bn(dup.f.properties))) {
        dup.x = c.x; dup.y = c.y; dup.f = c.f;
      }
      continue;
    }
    kept.push({ ...c, gen });
  }
  assert.equal(trees.length, kept.length, 'baked count == raw-in-boundary minus same-genus <0.5 m dups');
  assert.equal(inb.length - trees.length, 3, 'exactly 3 duplicate registrations removed');
  // Dom cluster: every tree sits on BGT begroeidterreindeel (planted strip),
  // i.e. none is planted in the paved open of Domplein; coords match the registry.
  const [dx, dz] = pilot.domtoren.pos;
  const domRD = [dx + OX, -dz + OY];
  const domRaw = inb.filter((f) => Math.hypot(f.geometry.coordinates[0] - domRD[0], f.geometry.coordinates[1] - domRD[1]) < 60);
  assert.equal(domRaw.length, 20, 'registry itself has 20 trees within 60 m — scene adds none');
  const green = J('data/raw/bgt/begroeidterreindeel.geojson').features;
  for (const f of domRaw) {
    const [x, y] = f.geometry.coordinates;
    const onGreen = green.some((g) => {
      const b = g.geometry; // bbox prefilter via first ring extent
      return inGeom(x, y, b);
    });
    assert.ok(onGreen, `Dom tree ${f.properties.Boomnummer} on begroeidterreindeel`);
  }
});