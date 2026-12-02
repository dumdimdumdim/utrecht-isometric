import * as THREE from 'three';
import { PALETTE, LEGACY } from './config.js';

// old baked rgb -> reference rgb, SEPARATE map per surface kind. Wall and roof legacy
// keys overlap ((0.659,0.424,0.329), (0.847,0.784,0.659) baked in both), so a single
// merged map would paint ~26% of wall vertices with dark roof slate. kind: 'walls' |
// 'roofs' | 'surf' (surfaces: terrain/water/streets/green/bridges).
const RECOLOR = (() => {
  const key = (o) => o.map(v => v.toFixed(3)).join(',');
  const pairMap = (olds, news) => {
    const m = new Map();
    olds.forEach((o, i) => { if (o && news[i]) m.set(key(o), news[i]); });
    return m;
  };
  const walls = pairMap(LEGACY.walls, PALETTE.walls);
  const roofs = pairMap(LEGACY.roofs, PALETTE.roofs);
  // r14: landmark bodies (Sonnenborgh turrets, Lauwerhof cornice, Stadskraan house) -> brick
  for (const k of ['lmPlaster', 'lmWeather', 'lmCornice']) roofs.set(key(LEGACY[k]), PALETTE.landmarkBrick);
  const surf = new Map();
  // crown keys first; green/green2 share two of them and must win for park surfaces
  LEGACY.crown.forEach((o, i) => { if (o && PALETTE.crown[i]) surf.set(key(o), PALETTE.crown[i]); });
  for (const k of ['water', 'waterDeep', 'street', 'street2', 'brick', 'asphalt', 'green', 'green2', 'ground', 'wharf', 'werfmuur', 'stone', 'window', 'door']) {
    if (LEGACY[k] && PALETTE[k]) surf.set(key(LEGACY[k]), PALETTE[k]);
  }
  return { walls, roofs, surf };
})();

export async function fetchJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`fetch ${url}: ${r.status}`);
  return r.json();
}

// Interleaved float32 buffer stride 9: [x,y,z, nx,ny,nz, r,g,b].
// flip=true reverses triangle winding and negates normals (used for wall shells whose
// baked winding faces inward; without it FrontSide culls every facade and windows float).
export function geometryFromInterleaved(f32, flip = false, kind = 'surf') {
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
  // Recolour baked vertices to the reference palette in place (kind-specific map).
  const map = RECOLOR[kind] || RECOLOR.surf;
  for (let i = 0; i < f32.length; i += 9) {
    const key = f32[i + 6].toFixed(3) + ',' + f32[i + 7].toFixed(3) + ',' + f32[i + 8].toFixed(3);
    const neu = map.get(key);
    if (neu) { f32[i + 6] = neu[0]; f32[i + 7] = neu[1]; f32[i + 8] = neu[2]; }
  }
  g.setAttribute('position', new THREE.InterleavedBufferAttribute(ib, 3, 0));
  g.setAttribute('normal', new THREE.InterleavedBufferAttribute(ib, 3, 3));
  g.setAttribute('color', new THREE.InterleavedBufferAttribute(ib, 3, 6));
  g.computeBoundingSphere();
  return g;
}

export async function loadInterleaved(url, kind) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`fetch ${url}: ${r.status}`);
  const buf = await r.arrayBuffer();
  const k = kind || (/_w\.bin$/.test(url) ? 'walls' : /_r\.bin$/.test(url) ? 'roofs' : 'surf');
  return geometryFromInterleaved(new Float32Array(buf), false, k);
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