import * as THREE from 'three';

export async function fetchJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`fetch ${url}: ${r.status}`);
  return r.json();
}

// Interleaved float32 buffer stride 9: [x,y,z, nx,ny,nz, r,g,b].
export function geometryFromInterleaved(f32) {
  const g = new THREE.BufferGeometry();
  if (!f32 || f32.length === 0) {
    g.setAttribute('position', new THREE.Float32BufferAttribute([], 3));
    return g;
  }
  const ib = new THREE.InterleavedBuffer(f32, 9);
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