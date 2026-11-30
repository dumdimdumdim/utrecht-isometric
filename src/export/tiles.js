// Tile-pyramid math for the prerendered overview (T1). PURE module — no three,
// no DOM: node-testable (tests/test_tiles.mjs) and shared by the exporter
// (src/export/exportMain.js) and the lightweight viewer (src/viewer/viewer.js).
//
// One orthographic camera for the whole pyramid: azimuth/elevation come from
// src/projection.js (single source of truth). The "frame" is the projected
// boundary bbox (plus a small margin) in camera screen space. Level 0 fits the
// long side into 1024 px; every next level doubles the resolution. Tiles are
// 512 px, rendered with a 16 px field (544 px) and cropped, so the outline
// post-pass and shadows never produce a seam at tile borders.
import { AZIMUTH_DEG, ELEVATION_DEG } from '../projection.js';

export const TILE = 512;          // final tile size (px)
export const FIELD = 16;          // render field around each tile (px)
export const RENDER = TILE + 2 * FIELD; // 544 px render target
export const L0_LONG = 1024;      // level 0 long side (px)
export const MARGIN = 16;         // frame margin at level 0 (px per side)
export const REF_VH = 720;        // nominal viewport height for per-level zoom params
export const MAX_LEVEL = 5;
export const DETAIL_FROM = 4;     // levels 4..5 cover only the pilot+Dom bbox

const rad = (d) => (d * Math.PI) / 180;
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [
  a[1] * b[2] - a[2] * b[1],
  a[2] * b[0] - a[0] * b[2],
  a[0] * b[1] - a[1] * b[0],
];
const norm = (v) => { const l = Math.hypot(v[0], v[1], v[2]) || 1; return [v[0] / l, v[1] / l, v[2] / l]; };

// Camera basis: d = target->camera direction, right/up = screen axes.
// Matches three.js lookAt convention: camera x = cross(worldUp, d), y = cross(d, x).
export function cameraBasis() {
  const az = rad(AZIMUTH_DEG), el = rad(ELEVATION_DEG);
  const d = [Math.sin(az) * Math.cos(el), Math.sin(el), Math.cos(az) * Math.cos(el)];
  const right = norm(cross([0, 1, 0], d));
  const up = cross(d, right);
  return { d, right, up };
}

// Projected frame of a scene-space box {x0,x1,y0,y1,z0,z1}.
// Returns world anchor C (frame centre), basis, level-0 scale s0 (px/metre) and
// integer level-0 pixel dims W0/H0 (long side exactly L0_LONG). fw/fh are the
// frame size in metres derived FROM the integer dims so pixels stay square at
// every level (w/fw === h/fh === s0 * 2^L exactly).
export function computeFrame(box) {
  const { d, right, up } = cameraBasis();
  const c = [(box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2, (box.z0 + box.z1) / 2];
  let uMin = Infinity, uMax = -Infinity, vMin = Infinity, vMax = -Infinity;
  for (const x of [box.x0, box.x1]) for (const y of [box.y0, box.y1]) for (const z of [box.z0, box.z1]) {
    const p = [x - c[0], y - c[1], z - c[2]];
    const u = dot(p, right), v = dot(p, up);
    uMin = Math.min(uMin, u); uMax = Math.max(uMax, u);
    vMin = Math.min(vMin, v); vMax = Math.max(vMax, v);
  }
  const fw0 = uMax - uMin, fh0 = vMax - vMin;
  const s0 = (L0_LONG - 2 * MARGIN) / Math.max(fw0, fh0);
  const W0 = Math.ceil(fw0 * s0) + 2 * MARGIN;
  const H0 = Math.ceil(fh0 * s0) + 2 * MARGIN;
  const uMid = (uMin + uMax) / 2, vMid = (vMin + vMax) / 2;
  const C = [
    c[0] + right[0] * uMid + up[0] * vMid,
    c[1] + right[1] * uMid + up[1] * vMid,
    c[2] + right[2] * uMid + up[2] * vMid,
  ];
  return { C, d, right, up, s0, W0, H0, fw: W0 / s0, fh: H0 / s0, box };
}

// Serializable frame for the tile manifest (viewer reconstructs without the bbox).
export function frameToManifest(f) {
  return { C: f.C, d: f.d, right: f.right, up: f.up, s0: f.s0, W0: f.W0, H0: f.H0 };
}
export function frameFromManifest(m) {
  return { C: m.C, d: m.d, right: m.right, up: m.up, s0: m.s0, W0: m.W0, H0: m.H0, fw: m.W0 / m.s0, fh: m.H0 / m.s0 };
}

export function levelScale(frame, L) { return frame.s0 * Math.pow(2, L); }
export function levelDims(frame, L) {
  const k = Math.pow(2, L);
  const w = frame.W0 * k, h = frame.H0 * k;
  return { w, h, s: levelScale(frame, L), ntx: Math.ceil(w / TILE), nty: Math.ceil(h / TILE) };
}

// Final tile rect and the rendered rect (with field) in level pixel space.
// Offsets may be negative / exceed the image: out-of-frame area renders
// transparent, so edge tiles need no special casing and seams stay exact.
export function tileRect(L, tx, ty) { return { x: tx * TILE, y: ty * TILE, w: TILE, h: TILE }; }
export function tileRenderRect(L, tx, ty) {
  return { x: tx * TILE - FIELD, y: ty * TILE - FIELD, w: RENDER, h: RENDER };
}
export function tileName(L, tx, ty) { return `${L}/${tx}_${ty}.webp`; }

// World (scene metres) <-> level pixel coordinates (py measured from the top).
export function worldToPixel(frame, L, p) {
  const { w, h, s } = levelDims(frame, L);
  const q = [p[0] - frame.C[0], p[1] - frame.C[1], p[2] - frame.C[2]];
  return [w / 2 + dot(q, frame.right) * s, h / 2 - dot(q, frame.up) * s];
}
export function pixelToWorld(frame, L, px, py) {
  const { w, h, s } = levelDims(frame, L);
  const u = (px - w / 2) / s, v = (h / 2 - py) / s;
  return [
    frame.C[0] + frame.right[0] * u + frame.up[0] * v,
    frame.C[1] + frame.right[1] * u + frame.up[1] * v,
    frame.C[2] + frame.right[2] * u + frame.up[2] * v,
  ];
}

// Tile indices whose 512 px rects intersect the projected box at level L.
export function tilesForBox(frame, L, box) {
  const { ntx, nty } = levelDims(frame, L);
  let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
  for (const x of [box.x0, box.x1]) for (const y of [box.y0, box.y1]) for (const z of [box.z0, box.z1]) {
    const [px, py] = worldToPixel(frame, L, [x, y, z]);
    x0 = Math.min(x0, px); x1 = Math.max(x1, px);
    y0 = Math.min(y0, py); y1 = Math.max(y1, py);
  }
  const tx0 = Math.max(0, Math.floor(x0 / TILE));
  const tx1 = Math.min(ntx - 1, Math.floor((x1 - 1e-6) / TILE));
  const ty0 = Math.max(0, Math.floor(y0 / TILE));
  const ty1 = Math.min(nty - 1, Math.floor((y1 - 1e-6) / TILE));
  const out = [];
  for (let ty = ty0; ty <= ty1; ty++) for (let tx = tx0; tx <= tx1; tx++) out.push([tx, ty]);
  return out;
}

// Per-LEVEL fixed zoom-dependent parameters (requirement: freeze per level, not
// per tile). Nominal view height = REF_VH px / scale, i.e. what a 720 px tall
// viewport sees when the level is shown near native resolution. Mirrors
// main.js renderNow() (outline strength/depthThr) and buildings.js LOD tiers.
export function levelParams(frame, L) {
  const s = levelScale(frame, L);
  const vh = REF_VH / s;
  const halfH = vh / 2;
  const fade = Math.min(1, Math.max(0, (350 - halfH) / 250));
  return {
    vh,
    strength: 0.12 + 0.43 * fade,
    depthThr: Math.min(3.0, Math.max(1.5, halfH * 0.006)),
    tier: vh > 600 ? 'overview' : vh > 210 ? 'district' : 'street',
    detailVisible: vh <= 210,
    shadows: L >= 2,
    camDist: L >= DETAIL_FROM ? 300 : 1100,
  };
}

// Detail bbox for levels 4..5: pilot wharf segment (Maartensbrug -> Stadhuisbrug)
// + Domplein tower, from public/data/pilot.json. Margin 40 m keeps banks, bridge
// decks and the tower spire inside; y1 = 120 covers Domtoren (top 115.5 m).
export function detailBoxFromPilot(pilot, margin = 40) {
  let x0 = Infinity, x1 = -Infinity, z0 = Infinity, z1 = -Infinity;
  const add = (x, z) => { x0 = Math.min(x0, x); x1 = Math.max(x1, x); z0 = Math.min(z0, z); z1 = Math.max(z1, z); };
  for (const f of pilot.frames || []) add(f.x, f.z);
  for (const b of pilot.bridges || []) add(b.pos[0], b.pos[1]);
  if (pilot.domtoren) add(pilot.domtoren.pos[0], pilot.domtoren.pos[1]);
  for (const k of ['domplein', 'pandhof', 'stadhuis']) if (pilot[k]) add(pilot[k][0], pilot[k][1]);
  return { x0: x0 - margin, x1: x1 + margin, y0: 0, y1: 120, z0: z0 - margin, z1: z1 + margin };
}

// Scene-space city box from the manifest boundary bbox (RD) + origin.
export function cityBoxFromManifest(manifest, y1 = 120) {
  const b = manifest.boundary_bbox, o = manifest.origin_rd;
  return { x0: b[0] - o[0], x1: b[2] - o[0], y0: 0, y1, z0: -(b[3] - o[1]), z1: -(b[1] - o[1]) };
}

// Full tile plan: levels 0..3 cover the whole frame, 4..5 only the detail bbox.
export function buildPlan(frame, detailBox) {
  const levels = [];
  const tiles = [];
  for (let L = 0; L <= MAX_LEVEL; L++) {
    const dims = levelDims(frame, L);
    let list;
    if (L < DETAIL_FROM) {
      list = [];
      for (let ty = 0; ty < dims.nty; ty++) for (let tx = 0; tx < dims.ntx; tx++) list.push([tx, ty]);
    } else {
      list = tilesForBox(frame, L, detailBox);
    }
    levels.push({ L, w: dims.w, h: dims.h, ntx: dims.ntx, nty: dims.nty, full: L < DETAIL_FROM, count: list.length });
    for (const [tx, ty] of list) tiles.push({ L, tx, ty, name: tileName(L, tx, ty) });
  }
  return { levels, tiles };
}
