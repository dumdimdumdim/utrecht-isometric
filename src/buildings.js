import * as THREE from 'three';
import { loadCell } from './loader.js';
import { facadeUnitsFromWalls, hash01 } from './geo.js';
import { PALETTE, LOD, CELL } from './config.js';

// Wall shells have MIXED baked winding (most outward, ~20% inward); DoubleSide renders
// both faces so every facade is visible and correctly lit regardless of winding.
const wallMat = new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide });
// DoubleSide as well: facade units are oriented outward by wallFaceNormals, but this
// keeps any residual open-patch unit visible instead of silently back-face culled.
const winMat = new THREE.MeshLambertMaterial({ side: THREE.DoubleSide });
// Windows are spread across the WHOLE visible city, not concentrated near the camera.
// Each loaded cell caches an evenly-sampled subset of its facade units; rebuildFacades
// gives every visible cell a guaranteed base quota plus a distance boost (dense up close,
// a light sprinkle far away) so there is no bare outer ring and no center-only blob.
const WIN_CAP = 110000;
const MAX_PER_CELL = 2800;   // cached facade units per cell (evenly sampled)
const UNIFORM_QUOTA = 1300;  // windows per visible cell — uniform density city-wide

// Extract a tight stride-3 Float32Array from a (possibly interleaved) buffer attribute.
function tight3(attr) {
  const src = attr.data ? attr.data.array : attr.array;
  const stride = attr.data ? attr.data.stride : attr.itemSize;
  const off = attr.offset || 0;
  const n = attr.count;
  const out = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) {
    out[i * 3] = src[i * stride + off];
    out[i * 3 + 1] = src[i * stride + off + 1];
    out[i * 3 + 2] = src[i * stride + off + 2];
  }
  return out;
}

export class BuildingLayer {
  constructor(scene, manifest, meta) {
    this.scene = scene;
    this.manifest = manifest;
    this.meta = meta;
    this.cellList = Object.entries(manifest.cells).map(([key, v]) => {
      const [cx, cy] = key.split('_').map(Number);
      return { key, cx, cy, w: v.w, r: v.r };
    });
    this.group = new THREE.Group();
    this.group.name = 'buildings';
    scene.add(this.group);
    this.cells = new Map();      // key -> {group, center, loaded}
    this.loading = new Set();
    this.queue = [];
    // facade instancing
    const winGeo = new THREE.PlaneGeometry(1, 1);
    this.windows = new THREE.InstancedMesh(winGeo, winMat, WIN_CAP);
    this.windows.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    this.windows.frustumCulled = false;
    this.windows.name = 'facades';
    this.group.add(this.windows);
    this._lastFacadeTarget = new THREE.Vector3(1e9, 0, 1e9);
    this._lastFacadeZoom = 0;
    this._lastFacadeCells = 0;
    this._lastFacadeVisible = 0;
    this._m = new THREE.Matrix4();
    this._q = new THREE.Quaternion();
    this._s = new THREE.Vector3();
    this._p = new THREE.Vector3();
    this._c = new THREE.Color();
    this._euler = new THREE.Euler();
    this.stats = { cellsLoaded: 0, windows: 0 };
  }

  cellCenter(c) {
    return new THREE.Vector3((c.cx + 0.5) * CELL, 0, (c.cy + 0.5) * CELL);
  }

  // Request cells near a target, prioritized by distance; returns when nearest batch ready.
  async ensureAround(target, radius = LOD.cellRadius, budget = 6) {
    const cand = [];
    for (const c of this.cellList) {
      const ctr = this.cellCenter(c);
      const d = Math.hypot(ctr.x - target.x, ctr.z - target.z);
      if (d < radius && !this.cells.has(c.key) && !this.loading.has(c.key)) cand.push({ c, d });
    }
    cand.sort((a, b) => a.d - b.d);
    const batch = cand.slice(0, budget);
    await Promise.all(batch.map(({ c }) => this._load(c)));
  }

  async _load(c) {
    this.loading.add(c.key);
    try {
      const { walls, roofs } = await loadCell(c.key);
      const g = new THREE.Group();
      const wm = new THREE.Mesh(walls, wallMat); wm.name = 'walls';
      const rm = new THREE.Mesh(roofs, wallMat); rm.name = 'roofs';
      wm.castShadow = true; wm.receiveShadow = true;
      rm.castShadow = true; rm.receiveShadow = true;
      g.add(wm, rm);
      this.group.add(g);
      const units = this._cellFacadeUnits(wm.geometry);
      this.cells.set(c.key, { group: g, center: this.cellCenter(c), units });
      this.stats.cellsLoaded++;
    } catch (e) {
      console.warn('cell load failed', c.key, e);
    } finally {
      this.loading.delete(c.key);
    }
  }

  // Evenly-sampled, bounded subset of a cell's facade units (cached at load time).
  _cellFacadeUnits(g) {
    const all = facadeUnitsFromWalls(tight3(g.attributes.position), tight3(g.attributes.normal), g.index ? g.index.array : null);
    if (all.length <= MAX_PER_CELL) return all;
    const out = new Array(MAX_PER_CELL);
    for (let j = 0; j < MAX_PER_CELL; j++) out[j] = all[Math.floor(j * all.length / MAX_PER_CELL)];
    return out;
  }

  updateVisibility(target) {
    for (const [key, cell] of this.cells) {
      const d = Math.hypot(cell.center.x - target.x, cell.center.z - target.z);
      cell.group.visible = d < LOD.farCellRadius;
    }
  }

  rebuildFacades(target, viewHeight = 300) {
    let visibleCells = 0;
    for (const [, cell] of this.cells) if (cell.group.visible) visibleCells++;
    const moved = this._lastFacadeTarget.distanceTo(target) >= 25;
    const zoomed = Math.abs(viewHeight - this._lastFacadeZoom) > this._lastFacadeZoom * 0.15 + 1;
    const cellsChanged = this.cells.size !== this._lastFacadeCells || visibleCells !== this._lastFacadeVisible;
    if (!moved && !zoomed && !cellsChanged) return;
    this._lastFacadeTarget.copy(target);
    this._lastFacadeZoom = viewHeight;
    this._lastFacadeCells = this.cells.size;
    this._lastFacadeVisible = visibleCells;
    const win = PALETTE.window, lit = PALETTE.windowLit, door = PALETTE.door;
    // Physical window size is CONSTANT (no zoom scaling). Beyond this visible-world
    // height the facade detail is hidden entirely — overview shows massing + roofs only,
    // so no window dashes float over roofs / courtyards at city scale.
    if (viewHeight > 210) {
      this.windows.count = 0;
      this.windows.instanceMatrix.needsUpdate = true;
      this.stats.windows = 0;
      return;
    }
    let n = 0;
    // Uniform quota per visible cell -> even window density city-wide (no center blob,
    // no bare outer ring). Units are each cell's cached, evenly-sampled facade subset,
    // placed on real wall geometry so they never float over courtyards / plazas.
    for (const [, cell] of this.cells) {
      const units = cell.units;
      if (!units || !units.length) continue;
      // Windows must never outlive their walls: a cell whose wall group is hidden
      // (LOD distance) contributes no facade instances.
      if (!cell.group.visible) continue;
      const d = Math.hypot(cell.center.x - target.x, cell.center.z - target.z);
      if (d > LOD.farCellRadius) continue;
      const quota = Math.min(units.length, UNIFORM_QUOTA);
      for (let j = 0; j < quota; j++) {
        if (n >= WIN_CAP) break;
        const u = units[Math.floor(j * units.length / quota)];
        this._p.set(u.x, u.y, u.z);
        this._euler.set(0, u.ry, 0);
        this._q.setFromEuler(this._euler);
        this._s.set(u.w, u.h, 1);
        this._m.compose(this._p, this._q, this._s);
        this.windows.setMatrixAt(n, this._m);
        let col;
        if (u.kind === 'door') col = door;
        else if (hash01(u.seed) < 0.14) col = lit;
        else col = win;
        this._c.setRGB(col[0], col[1], col[2]);
        this.windows.setColorAt(n, this._c);
        n++;
      }
      if (n >= WIN_CAP) break;
    }
    this.windows.count = n;
    this.windows.instanceMatrix.needsUpdate = true;
    if (this.windows.instanceColor) this.windows.instanceColor.needsUpdate = true;
    this.stats.windows = n;
  }

  update(target, viewHeight = 300) {
    this.updateVisibility(target);
    this.rebuildFacades(target, viewHeight);
  }
}