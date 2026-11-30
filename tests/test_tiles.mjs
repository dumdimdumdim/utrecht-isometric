// T1 tile-pyramid math: frame bounds, level doubling, 512 px tiles + 16 px field,
// gap-free grid, world<->pixel roundtrips, deterministic names, detail-bbox
// coverage at levels 4..5, per-level frozen zoom params, and the export camera
// sub-frustum (setViewOffset) landing tile centres/corners at exact pixels.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import { AZIMUTH_DEG, ELEVATION_DEG } from '../src/projection.js';
import {
  TILE, FIELD, RENDER, L0_LONG, MARGIN, MAX_LEVEL, DETAIL_FROM,
  cameraBasis, computeFrame, levelDims, levelScale, tileRect, tileRenderRect,
  tileName, worldToPixel, pixelToWorld, tilesForBox, levelParams,
  detailBoxFromPilot, cityBoxFromManifest, buildPlan, frameToManifest, frameFromManifest,
} from '../src/export/tiles.js';
import { createExportCamera, applyLevel, applyTile } from '../src/export/camera.js';
import fs from 'node:fs';

const manifest = JSON.parse(fs.readFileSync(new URL('../public/data/manifest.json', import.meta.url)));
const pilot = JSON.parse(fs.readFileSync(new URL('../public/data/pilot.json', import.meta.url)));
const cityBox = cityBoxFromManifest(manifest);
const frame = computeFrame(cityBox);
const detailBox = detailBoxFromPilot(pilot);

test('basis: orthonormal, up.y > 0, matches projection angles', () => {
  const { d, right, up } = cameraBasis();
  const len = (v) => Math.hypot(...v);
  assert.ok(Math.abs(len(d) - 1) < 1e-9);
  assert.ok(Math.abs(len(right) - 1) < 1e-9);
  assert.ok(Math.abs(len(up) - 1) < 1e-9);
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  assert.ok(Math.abs(dot(d, right)) < 1e-9);
  assert.ok(Math.abs(dot(d, up)) < 1e-9);
  assert.ok(Math.abs(dot(right, up)) < 1e-9);
  assert.ok(up[1] > 0);
  const az = Math.atan2(d[0], d[2]) * 180 / Math.PI;
  const el = Math.atan2(d[1], Math.hypot(d[0], d[2])) * 180 / Math.PI;
  assert.ok(Math.abs(az - AZIMUTH_DEG) < 1e-3);
  assert.ok(Math.abs(el - ELEVATION_DEG) < 1e-3);
});

test('frame: level 0 long side exactly 1024, short side <= 1024', () => {
  assert.equal(Math.max(frame.W0, frame.H0), L0_LONG);
  assert.ok(Math.min(frame.W0, frame.H0) <= L0_LONG);
  assert.ok(frame.W0 % 1 === 0 && frame.H0 % 1 === 0);
});

test('frame: whole boundary projects inside level 0 with >= 16 px margin', () => {
  for (const x of [cityBox.x0, cityBox.x1]) for (const y of [cityBox.y0, cityBox.y1]) for (const z of [cityBox.z0, cityBox.z1]) {
    const [px, py] = worldToPixel(frame, 0, [x, y, z]);
    assert.ok(px >= MARGIN - 1e-6 && px <= frame.W0 - MARGIN + 1e-6, `px ${px}`);
    assert.ok(py >= MARGIN - 1e-6 && py <= frame.H0 - MARGIN + 1e-6, `py ${py}`);
  }
});

test('levels: dims and scale double exactly, pixels stay square', () => {
  for (let L = 0; L <= MAX_LEVEL; L++) {
    const d = levelDims(frame, L);
    assert.equal(d.w, frame.W0 * 2 ** L);
    assert.equal(d.h, frame.H0 * 2 ** L);
    assert.ok(Math.abs(levelScale(frame, L) - frame.s0 * 2 ** L) < 1e-12);
    assert.ok(Math.abs(d.w / frame.fw - d.h / frame.fh) < 1e-9, 'square pixels');
  }
});

test('grid: tile counts cover the image with no gaps and no overlap', () => {
  for (let L = 0; L <= MAX_LEVEL; L++) {
    const d = levelDims(frame, L);
    assert.equal(d.ntx, Math.ceil(d.w / TILE));
    assert.equal(d.nty, Math.ceil(d.h / TILE));
    assert.ok((d.ntx - 1) * TILE < d.w && d.ntx * TILE >= d.w);
    assert.ok((d.nty - 1) * TILE < d.h && d.nty * TILE >= d.h);
    for (let ty = 0; ty < d.nty; ty++) for (let tx = 0; tx < d.ntx; tx++) {
      const r = tileRect(L, tx, ty);
      assert.equal(r.w, TILE); assert.equal(r.h, TILE);
      assert.equal(r.x, tx * TILE); assert.equal(r.y, ty * TILE);
      if (tx + 1 < d.ntx) assert.equal(tileRect(L, tx + 1, ty).x, r.x + TILE); // shared edge, no gap
      if (ty + 1 < d.nty) assert.equal(tileRect(L, tx, ty + 1).y, r.y + TILE);
    }
  }
});

test('field: render rect = tile + 16 px on every side, crop restores 512', () => {
  const r = tileRenderRect(2, 3, 4);
  const t = tileRect(2, 3, 4);
  assert.equal(r.x, t.x - FIELD); assert.equal(r.y, t.y - FIELD);
  assert.equal(r.w, RENDER); assert.equal(r.h, RENDER);
  assert.equal(RENDER - 2 * FIELD, TILE);
  // edge tiles may render outside the image (transparent), never clamped
  assert.equal(tileRenderRect(0, 0, 0).x, -FIELD);
});

test('names: deterministic, level/tx/ty encoded, unique across the plan', () => {
  assert.equal(tileName(2, 3, 4), '2/3_4.webp');
  assert.equal(tileName(0, 0, 0), tileName(0, 0, 0));
  const plan = buildPlan(frame, detailBox);
  const names = new Set(plan.tiles.map(t => t.name));
  assert.equal(names.size, plan.tiles.length);
  for (const t of plan.tiles) assert.equal(t.name, tileName(t.L, t.tx, t.ty));
});

test('world<->pixel roundtrip at levels 0/3/5 (frame plane is exact)', () => {
  // points ON the frame plane roundtrip exactly
  for (const L of [0, 3, 5]) for (const [a, b] of [[0, 0], [120.5, -80.25], [-1400, 900], [1400, -900]]) {
    const p = [0, 1, 2].map(i => frame.C[i] + frame.right[i] * a + frame.up[i] * b);
    const [px, py] = worldToPixel(frame, L, p);
    const q = pixelToWorld(frame, L, px, py);
    for (let i = 0; i < 3; i++) assert.ok(Math.abs(q[i] - p[i]) < 1e-6, `L${L} axis${i}`);
  }
  // arbitrary 3D points: the inverse returns the point minus its depth along d
  const pts = [[0, 0, 0], [97.5, 115.5, -175], [-900, 3, 1000], [500, 40, -1200]];
  for (const L of [0, 3, 5]) for (const p of pts) {
    const [px, py] = worldToPixel(frame, L, p);
    const q = pixelToWorld(frame, L, px, py);
    const depth = (p[0] - frame.C[0]) * frame.d[0] + (p[1] - frame.C[1]) * frame.d[1] + (p[2] - frame.C[2]) * frame.d[2];
    for (let i = 0; i < 3; i++) assert.ok(Math.abs(q[i] - (p[i] - frame.d[i] * depth)) < 1e-6, `L${L} axis${i}`);
  }
});

test('manifest frame roundtrip preserves projection', () => {
  const f2 = frameFromManifest(frameToManifest(frame));
  for (const L of [0, 2, 5]) {
    const a = worldToPixel(frame, L, [100, 20, -300]);
    const b = worldToPixel(f2, L, [100, 20, -300]);
    assert.ok(Math.abs(a[0] - b[0]) < 1e-9 && Math.abs(a[1] - b[1]) < 1e-9);
  }
});

test('plan: levels 0..3 full grid, 4..5 restricted to the detail bbox', () => {
  const plan = buildPlan(frame, detailBox);
  assert.equal(plan.levels.length, MAX_LEVEL + 1);
  for (const lv of plan.levels) {
    if (lv.L < DETAIL_FROM) {
      assert.equal(lv.count, lv.ntx * lv.nty);
      assert.ok(lv.full);
    } else {
      assert.ok(lv.count < lv.ntx * lv.nty);
      assert.ok(!lv.full);
      assert.ok(lv.count > 0);
    }
  }
  // every restricted tile intersects the projected detail box; no tile outside it
  for (const L of [4, 5]) {
    const d = levelDims(frame, L);
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const x of [detailBox.x0, detailBox.x1]) for (const y of [detailBox.y0, detailBox.y1]) for (const z of [detailBox.z0, detailBox.z1]) {
      const [px, py] = worldToPixel(frame, L, [x, y, z]);
      x0 = Math.min(x0, px); x1 = Math.max(x1, px); y0 = Math.min(y0, py); y1 = Math.max(y1, py);
    }
    const inPlan = new Set(plan.tiles.filter(t => t.L === L).map(t => t.tx + '_' + t.ty));
    for (let ty = 0; ty < d.nty; ty++) for (let tx = 0; tx < d.ntx; tx++) {
      const hit = tx * TILE < x1 && (tx + 1) * TILE > x0 && ty * TILE < y1 && (ty + 1) * TILE > y0;
      assert.equal(inPlan.has(tx + '_' + ty), hit, `L${L} ${tx}_${ty}`);
    }
  }
});

test('detail box contains the wharf segment, bridges and Domtoren', () => {
  for (const f of pilot.frames) {
    assert.ok(f.x >= detailBox.x0 && f.x <= detailBox.x1);
    assert.ok(f.z >= detailBox.z0 && f.z <= detailBox.z1);
  }
  const [dx, dz] = pilot.domtoren.pos;
  assert.ok(dx >= detailBox.x0 && dx <= detailBox.x1 && dz >= detailBox.z0 && dz <= detailBox.z1);
  assert.ok(detailBox.y1 >= pilot.domtoren.base + pilot.domtoren.height);
});

test('level params: vh halves, tiers monotone, ink/shadow gates per level', () => {
  let prev = Infinity;
  for (let L = 0; L <= MAX_LEVEL; L++) {
    const p = levelParams(frame, L);
    assert.ok(Math.abs(p.vh - prev / 2) < 1e-9 || L === 0);
    prev = p.vh;
    assert.ok(p.strength >= 0.12 && p.strength <= 0.55);
    assert.ok(p.depthThr >= 1.5 && p.depthThr <= 3.0);
    assert.equal(p.shadows, L >= 2);
    assert.equal(p.detailVisible, p.vh <= 210);
    assert.equal(p.tier, p.vh > 600 ? 'overview' : p.vh > 210 ? 'district' : 'street');
  }
  const tiers = [...Array(MAX_LEVEL + 1).keys()].map(L => levelParams(frame, L).tier);
  const rank = { overview: 0, district: 1, street: 2 };
  for (let i = 1; i < tiers.length; i++) assert.ok(rank[tiers[i]] >= rank[tiers[i - 1]]);
  // close levels must show street detail + pilot micro-detail
  assert.equal(levelParams(frame, MAX_LEVEL).tier, 'street');
  assert.ok(levelParams(frame, MAX_LEVEL).detailVisible);
});

test('export camera: tile centre lands at render centre, corners at the field', () => {
  const cam = createExportCamera(frame);
  for (const L of [0, 2, 4]) {
    const d = levelDims(frame, L);
    const tx = Math.min(1, d.ntx - 1), ty = Math.min(1, d.nty - 1);
    applyLevel(cam, frame, L);
    applyTile(cam, frame, L, tx, ty);
    cam.updateMatrixWorld();
    const project = (p) => {
      const v = new THREE.Vector3(...p).project(cam);
      return [(v.x + 1) / 2 * RENDER, (1 - v.y) / 2 * RENDER];
    };
    const centre = pixelToWorld(frame, L, tx * TILE + TILE / 2, ty * TILE + TILE / 2);
    const [cx, cy] = project(centre);
    assert.ok(Math.abs(cx - RENDER / 2) < 1e-3, `L${L} centre x ${cx}`);
    assert.ok(Math.abs(cy - RENDER / 2) < 1e-3, `L${L} centre y ${cy}`);
    const corner = pixelToWorld(frame, L, tx * TILE, ty * TILE);
    const [kx, ky] = project(corner);
    assert.ok(Math.abs(kx - FIELD) < 1e-3, `L${L} corner x ${kx}`);
    assert.ok(Math.abs(ky - FIELD) < 1e-3, `L${L} corner y ${ky}`);
    // a point one tile to the right lands exactly TILE px away (no gap/overlap)
    const right = pixelToWorld(frame, L, (tx + 1) * TILE + TILE / 2, ty * TILE + TILE / 2);
    const [rx] = project(right);
    assert.ok(Math.abs(rx - (RENDER / 2 + TILE)) < 1e-3);
  }
});

test('camera orientation matches the shared projection for every level', () => {
  const cam = createExportCamera(frame);
  const { d } = cameraBasis();
  for (let L = 0; L <= MAX_LEVEL; L++) {
    applyLevel(cam, frame, L);
    cam.updateMatrixWorld();
    const fwd = new THREE.Vector3(0, 0, -1).applyQuaternion(cam.quaternion);
    assert.ok(Math.abs(fwd.x + d[0]) < 1e-6 && Math.abs(fwd.y + d[1]) < 1e-6 && Math.abs(fwd.z + d[2]) < 1e-6);
  }
});
