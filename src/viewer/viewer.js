// T1 lightweight tile viewer: canvas 2D, NO external libraries (not even three).
// Draws the prerendered pyramid (public/tiles) on demand — idle 0 frames/s.
// Startup loads levels 0..1 only; deeper levels are fetched per visible tile,
// with a loaded-ancestor fallback so panning/zooming never shows holes.
// Shares the pure pyramid math with the exporter (src/export/tiles.js).
import { frameFromManifest, levelDims, tileName, worldToPixel, TILE } from '../export/tiles.js?v=boats28';
import { createMotionLayer } from './motion.js?v=boats28';
import { createCards } from './cards.js?v=boats28';
import { createComments } from './comments.js?v=boats28';

const DEF_BASE = (typeof import.meta.env !== 'undefined') ? 'tiles/' : 'public/tiles/';
// painted.html sets window.TILE_SET = 'tiles_painted' (colour tiles only; depth/id/cards stay in tiles/).
const BASE = window.TILE_SET ? DEF_BASE.replace('tiles/', window.TILE_SET + '/') : DEF_BASE;
// Cache-busting for the painted set: a new version string forces browsers to fetch the rebuilt zoom levels.
const TILE_VER = window.TILE_SET ? (window.TILE_VERSION || '?v=202612131448') : '';
const $ = (id) => document.getElementById(id);
const canvas = $('view');
const ctx = canvas.getContext('2d');
// Phones (coarse pointer): cap the canvas pixel ratio at 1.5. Retina x3 means 9x the
// fill work of a 1x screen for each of the three full-screen canvases, which made panning crawl.
// Desktop keeps the old cap of 3.
const coarse = !!(window.matchMedia && window.matchMedia('(pointer: coarse)').matches);
const baseDpr = Math.min(window.devicePixelRatio || 1, coarse ? 1.5 : 3);
// While the view is being panned or zoomed on a phone, draw at 1x; back to baseDpr when it settles.
const moveDpr = coarse ? Math.min(baseDpr, 1) : baseDpr;
let dpr = baseDpr;

let manifest = null, frame = null, maxLevel = 0;
let motion = null, cards = null, terraces = null;   // terraces: only where the page sets window.TERRACES
const getState = () => ({ frame, view, vw, vh, dpr, L: levelFor(), manifest, zooming });
let exists = [];               // per level: Set of "tx_ty" or null (= full grid)
const cache = new Map();       // "L/tx/ty" -> {state:'loading'|'ok'|'fail', img}
const queue = [];
let active = 0;
const MAX_ACTIVE = 6;

// view: cx/cy = frame centre in LEVEL-0 pixels, z = css px per level-0 px
const view = { cx: 0, cy: 0, z: 1 };
let vw = 0, vh = 0, fitZ = 1, raf = 0, draws = 0, ready = false;

function tileKey(L, tx, ty) { return L + '/' + tx + '/' + ty; }
function tileExists(L, tx, ty) {
  if (L < 0 || L > maxLevel) return false;
  const lv = manifest.levels[L];
  if (!lv || tx < 0 || ty < 0 || tx >= lv.ntx || ty >= lv.nty) return false;
  return exists[L] === null || exists[L].has(tx + '_' + ty);
}
function getTile(L, tx, ty) { return cache.get(tileKey(L, tx, ty)); }

function pump() {
  while (active < MAX_ACTIVE && queue.length) {
    const { L, tx, ty } = queue.shift();
    const key = tileKey(L, tx, ty);
    if (cache.has(key)) continue;
    cache.set(key, { state: 'loading' });
    active++;
    const img = new Image();
    img.decoding = 'async';
    img.onload = () => { cache.set(key, { state: 'ok', img }); active--; pump(); requestDraw(); };
    img.onerror = () => { cache.set(key, { state: 'fail' }); active--; pump(); requestDraw(); };
    img.src = BASE + tileName(L, tx, ty) + TILE_VER;
  }
}
function ensureTile(L, tx, ty) {
  if (!tileExists(L, tx, ty)) return;
  if (cache.has(tileKey(L, tx, ty))) return;
  queue.push({ L, tx, ty });   // pump() marks 'loading' and dedupes via cache
  pump();
}

function levelFor() {
  // baseDpr, not the live dpr: the tile level must not change while the canvas is temporarily 1x.
  return Math.max(0, Math.min(maxLevel, Math.round(Math.log2(view.z * baseDpr))));
}
function clampView() {
  const zmin = fitZ * 0.6, zmax = Math.pow(2, maxLevel);
  view.z = Math.max(zmin, Math.min(zmax, view.z));
  const visW = vw / view.z, visH = vh / view.z;
  const loX = Math.min(visW / 2, frame.W0 / 2), hiX = Math.max(frame.W0 - visW / 2, frame.W0 / 2);
  const loY = Math.min(visH / 2, frame.H0 / 2), hiY = Math.max(frame.H0 - visH / 2, frame.H0 / 2);
  view.cx = Math.max(loX, Math.min(hiX, view.cx));
  view.cy = Math.max(loY, Math.min(hiY, view.cy));
}
function zoomAt(sx, sy, factor) {
  moving(true);
  const wx = view.cx + (sx - vw / 2) / view.z;
  const wy = view.cy + (sy - vh / 2) / view.z;
  view.z *= factor;
  clampView();
  view.cx = wx - (sx - vw / 2) / view.z;
  view.cy = wy - (sy - vh / 2) / view.z;
  clampView();
  requestDraw();
}
function fit() {
  fitZ = Math.min(vw / frame.W0, vh / frame.H0);
  view.z = fitZ; view.cx = frame.W0 / 2; view.cy = frame.H0 / 2;
  clampView();
  requestDraw();
}

function draw() {
  draws++;
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, vw, vh);
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = 'high';
  const L = levelFor();
  const k = Math.pow(2, L);
  const tileL0 = TILE / k;                 // tile size in level-0 px
  const x0 = view.cx - vw / (2 * view.z), y0 = view.cy - vh / (2 * view.z);
  const x1 = view.cx + vw / (2 * view.z), y1 = view.cy + vh / (2 * view.z);
  const dims = levelDims(frame, L);
  const tx0 = Math.max(0, Math.floor(x0 / tileL0)), tx1 = Math.min(dims.ntx - 1, Math.floor((x1 - 1e-6) / tileL0));
  const ty0 = Math.max(0, Math.floor(y0 / tileL0)), ty1 = Math.min(dims.nty - 1, Math.floor((y1 - 1e-6) / tileL0));
  for (let ty = ty0; ty <= ty1; ty++) for (let tx = tx0; tx <= tx1; tx++) {
    const sx = (tx * tileL0 - view.cx) * view.z + vw / 2;
    const sy = (ty * tileL0 - view.cy) * view.z + vh / 2;
    // Snap dest rects to the DEVICE pixel grid: neighbours share the exact same
    // rounded boundary, so the grid covers the screen with no gap and no overlap.
    // (A fractional overlap would stretch each tile and eat one source column at
    // every seam — a visible 1 px discontinuity; exact rects at native zoom are
    // a 1:1 copy.)
    const X0 = Math.round(sx * dpr), X1 = Math.round((sx + tileL0 * view.z) * dpr);
    const Y0 = Math.round(sy * dpr), Y1 = Math.round((sy + tileL0 * view.z) * dpr);
    const dx = X0 / dpr, dy = Y0 / dpr, dw = (X1 - X0) / dpr, dh = (Y1 - Y0) / dpr;
    const t = getTile(L, tx, ty);
    if (t && t.state === 'ok') {
      ctx.drawImage(t.img, dx, dy, dw, dh);
      continue;
    }
    ensureTile(L, tx, ty);
    // fallback: nearest loaded ancestor, cropped to this tile's quadrant
    for (let A = L - 1; A >= 0; A--) {
      const f = Math.pow(2, L - A);
      const ax = Math.floor(tx / f), ay = Math.floor(ty / f);
      const at = getTile(A, ax, ay);
      if (at && at.state === 'ok') {
        const sub = TILE / f;
        ctx.drawImage(at.img, (tx - ax * f) * sub, (ty - ay * f) * sub, sub, sub, dx, dy, dw, dh);
        break;
      }
    }
  }
  // Prefetch one ring of tiles around the view on this level: the blur came from waiting for
  // the first draw of each new tile, so the ring is requested before the pan reaches it.
  for (let ty = Math.max(0, ty0 - 1); ty <= Math.min(dims.nty - 1, ty1 + 1); ty++) {
    for (let tx = Math.max(0, tx0 - 1); tx <= Math.min(dims.ntx - 1, tx1 + 1); tx++) {
      if (tx >= tx0 && tx <= tx1 && ty >= ty0 && ty <= ty1) continue;   // visible: requested above
      if (queue.length < 40) ensureTile(L, tx, ty);
    }
  }
}
function requestDraw() {
  if (motion) motion.start();   // re-evaluate sprite visibility on any view change
  if (terraces) terraces.redraw();
  if (raf) return;
  raf = requestAnimationFrame(() => { raf = 0; draw(); });
}

// Change the canvas pixel ratio of all three layers (tiles, boats, terraces) and redraw.
function setLiveDpr(d) {
  if (d === dpr) return;
  dpr = d;
  resize();
}
let moveTimer = 0;
let zooming = false;   // zoom or pinch in progress on a phone: the boat layer pauses (pan does not)
// Called on every pan/zoom input. Phones drop to moveDpr while moving and restore baseDpr
// after 160 ms without input. Desktop (moveDpr === baseDpr) does nothing here.
function moving(isZoom = false) {
  if (moveDpr === baseDpr) return;
  if (isZoom) zooming = true;
  if (dpr !== moveDpr) setLiveDpr(moveDpr);
  clearTimeout(moveTimer);
  moveTimer = setTimeout(() => { zooming = false; setLiveDpr(baseDpr); }, 160);
}

function resize() {
  vw = window.innerWidth; vh = window.innerHeight;
  canvas.width = Math.round(vw * dpr);
  canvas.height = Math.round(vh * dpr);
  canvas.style.width = vw + 'px';
  canvas.style.height = vh + 'px';
  if (motion) motion.resize(vw, vh, dpr);
  if (terraces) terraces.resize(vw, vh, dpr);
  if (frame) { clampView(); requestDraw(); }
}

// ---- input: mouse pan, wheel zoom, touch pan + pinch, buttons, keys ----
const pointers = new Map();
let pinch = null;
canvas.addEventListener('pointerdown', (e) => {
  canvas.setPointerCapture(e.pointerId);
  pointers.set(e.pointerId, { x: e.clientX, y: e.clientY, sx: e.clientX, sy: e.clientY, t0: performance.now() });
  if (pointers.size === 2) {
    const [a, b] = [...pointers.values()];
    const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
    pinch = {
      dist: Math.hypot(a.x - b.x, a.y - b.y) || 1, z0: view.z,
      wx: view.cx + (mx - vw / 2) / view.z, wy: view.cy + (my - vh / 2) / view.z,
    };
  }
});
canvas.addEventListener('pointermove', (e) => {
  const p = pointers.get(e.pointerId);
  if (!p) return;
  moving(pointers.size === 2);   // two fingers = pinch
  const dx = e.clientX - p.x, dy = e.clientY - p.y;
  p.x = e.clientX; p.y = e.clientY;
  if (pointers.size === 1) {
    view.cx -= dx / view.z; view.cy -= dy / view.z;
    clampView(); requestDraw();
  } else if (pointers.size === 2 && pinch) {
    const [a, b] = [...pointers.values()];
    const dist = Math.hypot(a.x - b.x, a.y - b.y) || 1;
    const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
    view.z = pinch.z0 * (dist / pinch.dist);
    clampView();
    view.cx = pinch.wx - (mx - vw / 2) / view.z;
    view.cy = pinch.wy - (my - vh / 2) / view.z;
    clampView(); requestDraw();
  }
});
const endPointer = (e) => {
  const p = pointers.get(e.pointerId);
  pointers.delete(e.pointerId);
  if (pointers.size < 2) pinch = null;
  // tap (no drag, single finger) = building click -> card
  if (p && pointers.size === 0 && cards && !window.NO_CARDS &&   // painted.html: no building cards
      Math.hypot(e.clientX - p.sx, e.clientY - p.sy) < 5 && performance.now() - p.t0 < 500) {
    cards.openAt(e.clientX, e.clientY);
  }
};
canvas.addEventListener('pointerup', endPointer);
canvas.addEventListener('pointercancel', endPointer);
canvas.addEventListener('wheel', (e) => {
  e.preventDefault();
  zoomAt(e.clientX, e.clientY, Math.exp(-e.deltaY * 0.0015));
}, { passive: false });
canvas.addEventListener('dblclick', (e) => zoomAt(e.clientX, e.clientY, 2));
$('zoomIn').addEventListener('click', () => zoomAt(vw / 2, vh / 2, 1.6));
$('zoomOut').addEventListener('click', () => zoomAt(vw / 2, vh / 2, 1 / 1.6));
window.addEventListener('keydown', (e) => {
  if (e.key === '+' || e.key === '=') zoomAt(vw / 2, vh / 2, 1.6);
  else if (e.key === '-' || e.key === '_') zoomAt(vw / 2, vh / 2, 1 / 1.6);
  else if (e.key === '0') fit();
});
window.addEventListener('resize', resize);

// ---- boot ----
async function boot() {
  resize();
  manifest = await fetch(BASE + 'manifest.json' + (window.TILE_VERSION ? TILE_VER : '')).then(r => { if (!r.ok) throw new Error('manifest ' + r.status); return r.json(); });
  frame = frameFromManifest(manifest.frame);
  maxLevel = manifest.maxLevel;
  exists = manifest.levels.map(lv => lv.full ? null : new Set((lv.tiles || []).map(([x, y]) => x + '_' + y)));
  fit();
  // optional start view (painted.html: medium zoom on the Domtoren): world point [x, y, z]
  // in scene metres and a zoom relative to the fit-to-screen zoom
  if (window.START_VIEW) {
    const sv = window.START_VIEW, [px, py] = worldToPixel(frame, 0, sv.at);
    view.cx = px; view.cy = py; view.z = fitZ * sv.zoom;
    clampView(); requestDraw();
  }
  // startup: levels 0..1 in full; deeper levels only when visible
  const pre = [];
  for (const L of [0, 1]) {
    const dims = levelDims(frame, L);
    for (let ty = 0; ty < dims.nty; ty++) for (let tx = 0; tx < dims.ntx; tx++) {
      if (!tileExists(L, tx, ty)) continue;
      pre.push(new Promise((res) => {
        const key = tileKey(L, tx, ty);
        cache.set(key, { state: 'loading' });   // claim before first draw: no duplicate fetches
        const img = new Image();
        img.decoding = 'async';
        img.onload = () => { cache.set(key, { state: 'ok', img }); res(); };
        img.onerror = () => { cache.set(key, { state: 'fail' }); res(); };
        img.src = BASE + tileName(L, tx, ty) + TILE_VER;
      }));
    }
  }
  await Promise.all(pre);
  draw();
  ready = true;
  $('loading').classList.add('hidden');
  window.__READY = true;
  // T1b: motion layer (routes + depth occlusion) and building cards. Routes are
  // a few KB; depth/ID tiles stay lazy (only when sprites are on screen / click).
  // painted.html sets window.MOTION = { kinds:['boat'], boatSprites:true } (painted boats only).
  motion = createMotionLayer($('motion'), getState, window.MOTION || {});
  motion.loadDepthMeta(manifest);
  cards = createCards(getState);
  motion.resize(vw, vh, dpr);
  if (window.TERRACES && $('terraces')) {
    const { createTerraceLayer } = await import('./terraces.js?v=terr11');
    terraces = createTerraceLayer($('terraces'), getState, manifest);
    terraces.resize(vw, vh, dpr);
    terraces.load();
    const tb = $('terracesBtn');
    if (tb) {
      tb.classList.toggle('off', !terraces.isEnabled());
      tb.addEventListener('click', () => { const v = !terraces.isEnabled(); terraces.setEnabled(v); tb.classList.toggle('off', !v); });
    }
  }
  await motion.loadRoutes();
  const boatsBtn = $('boatsBtn');
  if (!boatsBtn) motion.setEnabled(true);   // no switch on the page (painted.html): boats always on
  else {
    const on = localStorage.getItem('boats') !== 'off';
    motion.setEnabled(on); boatsBtn.classList.toggle('off', !on);
    boatsBtn.addEventListener('click', () => {
      const v = !motion.isEnabled();
      motion.setEnabled(v); boatsBtn.classList.toggle('off', !v);
      localStorage.setItem('boats', v ? 'on' : 'off');
    });
  }
  // review tools (red lanes, comments) only on ?swept=1 or ?review=1
  if (!/[?&](swept|review)=1/.test(location.search)) for (const id of ['sweptBtn', 'commentBtn']) { const el = $(id); if (el) el.remove(); }
  const sweptBtn = $('sweptBtn');
  if (sweptBtn) {
    sweptBtn.classList.toggle('off', !motion.qa.isSwept());
    sweptBtn.addEventListener('click', () => {
      const v = !motion.qa.isSwept(); motion.qa.setSwept(v); sweptBtn.classList.toggle('off', !v);
      if (v && !motion.isEnabled()) { motion.setEnabled(true); if (boatsBtn) boatsBtn.classList.remove('off'); }
    });
  }
  if ($('commentBtn')) createComments(motion.qa);
  motion.start();
}

window.__VIEWER = {
  fit,
  // QA/capture hook: centre on a world (scene metres) point at a given css zoom
  setViewWorld: (x, z, zoom) => {
    const [px, py] = worldToPixel(frame, 0, [x, 0, z]);
    view.cx = px; view.cy = py; view.z = zoom;
    clampView(); requestDraw();
  },
  setViewL0: (cx, cy, z) => { view.cx = cx; view.cy = cy; view.z = z; clampView(); requestDraw(); },
  stats: () => ({
    ready, level: levelFor(), zoom: +view.z.toFixed(3), draws,
    tilesLoaded: [...cache.values()].filter(t => t.state === 'ok').length,
    pending: queue.length + active, maxLevel, dpr,
    motion: motion ? motion.qa.stats() : null,
    cards: cards ? cards.stats() : null,
  }),
  manifest: () => manifest,
  motion: () => motion && motion.qa,
  terraces: () => terraces,
  cards: () => cards,
};
window.__NO_CELLS = true;   // measure_cold.mjs: no cell streaming in the viewer

boot().catch((e) => {
  console.error(e);
  const el = $('loadlabel'); if (el) el.textContent = 'Failed to load map: ' + e.message;
  window.__VIEWER_ERROR = String((e && e.stack) || e);
});
