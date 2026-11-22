import * as THREE from 'three';
import { loadCell } from './loader.js';
import { facadeUnitsFromWalls, hash01 } from './geo.js';
import { PALETTE, LOD, CELL } from './config.js';

const wallMat = new THREE.MeshLambertMaterial({ vertexColors: true });
const winMat = new THREE.MeshLambertMaterial({});
const WIN_CAP = 30000;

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
      this.cells.set(c.key, { group: g, center: this.cellCenter(c) });
      this.stats.cellsLoaded++;
    } catch (e) {
      console.warn('cell load failed', c.key, e);
    } finally {
      this.loading.delete(c.key);
    }
  }

  updateVisibility(target) {
    for (const [key, cell] of this.cells) {
      const d = Math.hypot(cell.center.x - target.x, cell.center.z - target.z);
      cell.group.visible = d < LOD.farCellRadius;
    }
  }

  rebuildFacades(target) {
    if (this._lastFacadeTarget.distanceTo(target) < 25) return;
    this._lastFacadeTarget.copy(target);
    let n = 0;
    const R = LOD.facadeRadius + CELL;
    const win = PALETTE.window, lit = PALETTE.windowLit, door = PALETTE.door;
    // Windows are placed on the ACTUAL wall geometry of loaded cells (not building
    // bboxes), so they never float over courtyards / plazas where there is no wall.
    for (const [, cell] of this.cells) {
      if (Math.hypot(cell.center.x - target.x, cell.center.z - target.z) > R) continue;
      const wallsMesh = cell.group.children.find((c) => c.name === 'walls');
      if (!wallsMesh) continue;
      const geo = wallsMesh.geometry;
      const pos = tight3(geo.attributes.position);
      const nor = tight3(geo.attributes.normal);
      const idx = geo.index ? geo.index.array : null;
      const units = facadeUnitsFromWalls(pos, nor, idx);
      for (const u of units) {
        if (n >= WIN_CAP) break;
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

  update(target) {
    this.updateVisibility(target);
    this.rebuildFacades(target);
  }
}