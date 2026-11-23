import * as THREE from 'three';
import { PALETTE, LEGACY } from './config.js';

// old baked rgb -> reference rgb (nearest legacy entry wins; unmatched colours kept).
const RECOLOR = (() => {
  const m = new Map();
  const put = (old, neu) => { if (old && neu) m.set(old.map(v => v.toFixed(3)).join(','), neu); };
  for (const k of ['walls', 'roofs', 'crown']) {
    (LEGACY[k] || []).forEach((o, i) => put(o, (PALETTE[k] || [])[i]));
  }
  for (const k of ['water', 'waterDeep', 'street', 'green', 'ground', 'wharf', 'werfmuur', 'stone', 'window', 'door']) {
    put(LEGACY[k], PALETTE[k]);
  }
  return m;
})();

export async function fetchJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`fetch ${url}: ${r.status}`);
  return r.json();
}

// Interleaved float32 buffer stride 9: [x,y,z, nx,ny,nz, r,g,b].
// flip=true reverses triangle winding and negates normals (used for wall shells whose
// baked winding faces inward; without it FrontSide culls every facade and windows float).
export function geometryFromInterleaved(f32, flip = false) {
  const g = new THREE.BufferGeometry();
  if (!f32 || f32.length === 0) {
    g.setAttribute('position', new THREE.Float32BufferAttribute([], 3));
    return g;
  }
  if (flip) {
    for (let t = 0; t + 27 <= f32.length; t += 27) {
      for (let k = 0; k < 9; k++) {
        const a = t + 9 + k, b = t + 18 + k;
        const tmp = f32[a]; f32[a] = f32[b]; f32[b] = tmp;
      }
    }
    for (let i = 3; i < f32.length; i += 9) { f32[i] = -f32[i]; f32[i + 1] = -f32[i + 1]; f32[i + 2] = -f32[i + 2]; }
  }
  const ib = new THREE.InterleavedBuffer(f32, 9);
  // Recolour baked vertices to the reference palette in place.
  for (let i = 0; i < f32.length; i += 9) {
    const key = f32[i + 6].toFixed(3) + ',' + f32[i + 7].toFixed(3) + ',' + f32[i + 8].toFixed(3);
    const neu = RECOLOR.get(key);
    if (neu) { f32[i + 6] = neu[0]; f32[i + 7] = neu[1]; f32[i + 8] = neu[2]; }
  }
  g.setAttribute('position', new THREE.InterleavedBufferAttribute(ib, 3, 0));
  g.setAttribute('normal', new THREE.InterleavedBufferAttribute(ib, 3, 3));
  g.setAttribute('color', new THREE.InterleavedBufferAttribute(ib, 3, 6));
  g.computeBoundingSphere();
  return g;
}

export async function loadInterleaved(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`fetch ${url}: ${r.status}`);
  const buf = await r.arrayBuffer();
  return geometryFromInterleaved(new Float32Array(buf));
}

// In Vite (dev or build) publicDir is served at root → data/. Plain static server at repo root → public/data/.
export const DATA = (typeof import.meta.env !== 'undefined') ? 'data/' : 'public/data/';

export async function loadManifest() { return fetchJSON(DATA + 'manifest.json'); }
export async function loadPilot() { return fetchJSON(DATA + 'pilot.json'); }
export async function loadTrees() { return fetchJSON(DATA + 'trees.json'); }
export async function loadBuildingsMeta() { return fetchJSON(DATA + 'buildings_meta.json'); }

export async function loadSurfaces(onProgress) {
  const names = ['terrain', 'water', 'streets', 'green', 'bridges'];
  const out = {};
  for (let i = 0; i < names.length; i++) {
    out[names[i]] = await loadInterleaved(DATA + names[i] + '.bin');
    if (onProgress) onProgress((i + 1) / names.length, names[i]);
  }
  return out;
}

// Load one building cell (walls + roofs).
export async function loadCell(key) {
  const [w, r] = await Promise.all([
    loadInterleaved(DATA + `cell_${key}_w.bin`),
    loadInterleaved(DATA + `cell_${key}_r.bin`),
  ]);
  return { walls: w, roofs: r };
}