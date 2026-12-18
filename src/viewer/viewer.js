// T1 lightweight tile viewer: canvas 2D, NO external libraries (not even three).
// Draws the prerendered pyramid (public/tiles) on demand — idle 0 frames/s.
// Startup loads levels 0..1 only; deeper levels are fetched per visible tile,
// with a loaded-ancestor fallback so panning/zooming never shows holes.
// Shares the pure pyramid math with the exporter (src/export/tiles.js).
import { frameFromManifest, levelDims, tileName, worldToPixel, TILE } from '../export/tiles.js?v=boats28';
import { createMotionLayer } from './motion.js?v=boats30';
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
const capDpr = Math.min(window.devicePixelRatio || 1, coarse ? 1.5 : 3);
// Embedded and shown scaled down (e.g. a Framer page with viewport width=1200 on a phone):
// the iframe is 1200 css px wide but appears ~3x smaller on screen. Without this the canvas
// held ~8x the pixels the phone shows and loaded tiles a level too deep. shrink = how much
// the page is scaled down; it lowers the canvas pixel ratio and the tile level to match.
// Phones only; desktop and the direct link get shrink = 1.
function embedShrink() {
  if (!coarse || !window.screen) return 1;
  const sw = screen.width, sh = screen.height, iw = window.innerWidth, ih = window.innerHeight;
  if (!sw || !sh || !iw) return 1;
  const screenW = ih >= iw ? Math.min(sw, sh) : Math.max(sw, sh);   // matching side after rotation
  return Math.max(0.2, Math.min(1, screenW / iw));
}
let shrink = embedShrink();
let baseDpr = capDpr * shrink;
// While the view is being panned or zoomed on a phone, draw at 1x; back to baseDpr when it settles.
let moveDpr = coarse ? Math.min(baseDpr, shrink) : baseDpr;
let dpr = baseDpr;
function updateShrink() {
  const s = embedShrink();
  if (Math.abs(s - shrink) < 1e-3) return;
  shrink = s; baseDpr = capDpr * s; moveDpr = coarse ? Math.min(baseDpr, s) : baseDpr;
  dpr = baseDpr;
}

let manifest = null, frame = null, maxLevel = 0;
let motion = null, cards = null, terraces = null;   // terraces: only where the page sets window.TERRACES
const getState = () => ({ frame, view, vw, vh, dpr, L: levelFor(), manifest, zooming });
let exists = [];               // per level: Set of "tx_ty" or null (= full grid)
const cache = new Map();       // "L/tx/ty" -> {state:'loading'|'ok'|'fail', img, used}
// Tile loading works like Leaflet/OpenLayers: every draw rebuilds the set of WANTED tiles
// (visible ones by distance from the screen centre, then a one-tile ring around the view);
// loads start in that order, and loads for tiles no longer wanted are cancelled. The old
// first-in-first-out queue kept every tile ever passed during a fling or a zoom, so the tile
// on screen waited behind a backlog of tiles already gone (the long blur on phones).
let wanted = new Map();        // key -> {key, L, tx, ty, pri}; pri < RING = on screen
const inflight = new Map();    // key -> Image (deep-level loads only; startup levels 0..1 are not cancelled)
let active = 0;
const MAX_ACTIVE = 6;
const RING = 1000;             // priority offset of the prefetch ring
// Decoded 512 px tiles take 1 MB each; an unbounded cache made phones evict and re-decode
// images on the main thread. Least recently drawn tiles above the cap are dropped (levels 0..1 stay).
const CACHE_MAX = coarse ? 160 : 600;
// ?perf=1 measurement (see setupPerf): tile load ms, blur ms (tile on screen -> drawn sharp), draw ms
const perf = { on: /[?&]perf=1/.test(location.search), load: [], blur: [], drawMs: [], seen: new Map(), dprSwitch: true };
const push20 = (a, v) => { a.push(v); if (a.length > 40) a.shift(); };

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

function loadTile({ key, L, tx, ty }) {
  cache.set(key, { state: 'loading' });
  active++;
  const img = new Image();
  inflight.set(key, img);
  const t0 = performance.now();
  const done = (ok) => {
    if (inflight.get(key) !== img) return;          // cancelled meanwhile
    inflight.delete(key); active--;
    if (perf.on && ok) push20(perf.load, performance.now() - t0);
    cache.set(key, ok ? { state: 'ok', img, used: performance.now() } : { state: 'fail' });
    if (ok) trimCache();
    pump(); requestDraw();
  };
  img.src = BASE + tileName(L, tx, ty) + TILE_VER;
  // decode() resolves once the bitmap is decoded off the main thread, so the first
  // drawImage does not stall a frame decoding a 512 px WebP
  if (img.decode) img.decode().then(() => done(true), () => done(img.complete && img.naturalWidth > 0));
  else { img.onload = () => done(true); img.onerror = () => done(false); }
}
function pump() {
  // cancel loads for tiles that left the view (or belong to a zoom level passed through)
  for (const [key, img] of inflight) {
    if (wanted.has(key)) continue;
    inflight.delete(key); cache.delete(key); active--;
    img.src = '';                                   // aborts the request
  }
  if (active >= MAX_ACTIVE) return;
  const todo = [];
  let onScreen = 0;
  for (const w of wanted.values()) {
    if (cache.has(w.key)) { if (w.pri < RING && inflight.has(w.key)) onScreen++; continue; }
    todo.push(w);
    if (w.pri < RING) onScreen++;
  }
  todo.sort((a, b) => a.pri - b.pri);
  for (const w of todo) {
    if (active >= MAX_ACTIVE) break;
    // the ring waits until the screen is complete, and leaves 2 slots free for new visible tiles
    if (w.pri >= RING && (onScreen > 0 || active >= MAX_ACTIVE - 2)) break;
    loadTile(w);
  }
}
function trimCache() {
  let n = 0;
  for (const t of cache.values()) if (t.state === 'ok') n++;
  if (n <= CACHE_MAX) return;
  const old = [];
  for (const [key, t] of cache) {
    if (t.state !== 'ok' || wanted.has(key)) continue;
    if (+key.slice(0, key.indexOf('/')) <= 1) continue;   // startup levels stay
    old.push([t.used || 0, key]);
  }
  old.sort((a, b) => a[0] - b[0]);
  for (let i = 0; i < old.length && n > CACHE_MAX; i++, n--) cache.delete(old[i][1]);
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
  const now = performance.now();
  const want = new Map();
  const cxT = view.cx / tileL0 - 0.5, cyT = view.cy / tileL0 - 0.5;   // screen centre in tile units
  const addWant = (tx, ty, base) => {
    if (!tileExists(L, tx, ty)) return;
    const key = tileKey(L, tx, ty), c = cache.get(key);
    if (c && c.state !== 'loading') return;
    want.set(key, { key, L, tx, ty, pri: base + Math.hypot(tx - cxT, ty - cyT) });
  };
  for (let ty = ty0 - 1; ty <= ty1 + 1; ty++) for (let tx = tx0 - 1; tx <= tx1 + 1; tx++) {
    const inside = tx >= tx0 && tx <= tx1 && ty >= ty0 && ty <= ty1;
    addWant(tx, ty, inside ? 0 : RING);
  }
  wanted = want;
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
    if (perf.on) {
      const key = tileKey(L, tx, ty), s0 = perf.seen.get(key);
      if (t && t.state === 'ok') { if (s0 !== undefined) { if (s0 >= 0) push20(perf.blur, now - s0); perf.seen.set(key, -1); } }
      else if (s0 === undefined) perf.seen.set(key, now);
      if (perf.seen.size > 2000) perf.seen.clear();
    }
    if (t && t.state === 'ok') {
      t.used = now;
      ctx.drawImage(t.img, dx, dy, dw, dh);
      continue;
    }
    // fallback: nearest loaded ancestor, cropped to this tile's quadrant
    for (let A = L - 1; A >= 0; A--) {
      const f = Math.pow(2, L - A);
      const ax = Math.floor(tx / f), ay = Math.floor(ty / f);
      const at = getTile(A, ax, ay);
      if (at && at.state === 'ok') {
        at.used = now;
        const sub = TILE / f;
        ctx.drawImage(at.img, (tx - ax * f) * sub, (ty - ay * f) * sub, sub, sub, dx, dy, dw, dh);
        break;
      }
    }
  }
  pump();
}
function requestDraw() {
  if (motion) motion.start();   // re-evaluate sprite visibility on any view change
  if (terraces) terraces.redraw();
  if (raf) return;
  raf = requestAnimationFrame(() => { raf = 0; const t0 = performance.now(); draw(); if (perf.on) push20(perf.drawMs, performance.now() - t0); });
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
  if (moveDpr === baseDpr || !perf.dprSwitch) return;
  if (isZoom) zooming = true;
  if (dpr !== moveDpr) setLiveDpr(moveDpr);
  clearTimeout(moveTimer);
  moveTimer = setTimeout(() => { zooming = false; setLiveDpr(baseDpr); }, 160);
}

function resize() {
  updateShrink();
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
window.addEventListener('orientationchange', () => setTimeout(resize, 200));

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
  if (perf.on) setupPerf();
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
    pending: [...wanted.keys()].filter(k => !cache.has(k)).length + active, inflight: active, maxLevel, dpr,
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

// ?perf=1: small live overlay for measuring on a real phone. Shows frame rate, stalls,
// how long a tile stays blurred on screen, tile download time, and switches for each layer.
function setupPerf() {
  const box = document.createElement('div');
  box.style.cssText = 'position:fixed;left:6px;top:6px;z-index:9999;background:rgba(0,0,0,.78);color:#fff;font:11px/1.35 monospace;padding:6px 8px;border-radius:6px;max-width:94vw;pointer-events:auto;white-space:pre';
  const txt = document.createElement('div'); box.appendChild(txt);
  const row = document.createElement('div'); row.style.marginTop = '4px'; box.appendChild(row);
  const btn = (label, get, set) => {
    const b = document.createElement('button');
    b.style.cssText = 'font:11px monospace;margin:2px 4px 0 0;padding:3px 6px';
    const sync = () => { b.textContent = label + (get() ? ' ON' : ' OFF'); };
    b.onclick = (e) => { e.stopPropagation(); set(!get()); sync(); };
    sync(); row.appendChild(b);
  };
  btn('boats', () => motion.isEnabled(), v => motion.setEnabled(v));
  if (terraces) btn('cafes', () => terraces.isEnabled(), v => terraces.setEnabled(v));
  btn('dpr-switch', () => perf.dprSwitch, v => { perf.dprSwitch = v; if (!v) setLiveDpr(baseDpr); });
  const reset = document.createElement('button');
  reset.style.cssText = 'font:11px monospace;margin:2px 4px 0 0;padding:3px 6px'; reset.textContent = 'reset';
  row.appendChild(reset);
  document.body.appendChild(box);
  let frames = [], gaps = [], lastT = performance.now(), longs = [];
  const clear = () => { frames = []; gaps = []; longs = []; perf.load.length = 0; perf.blur.length = 0; perf.drawMs.length = 0; perf.seen.clear(); };
  reset.onclick = (e) => { e.stopPropagation(); clear(); };
  (function loop(t) { frames.push(t); gaps.push([t, t - lastT]); lastT = t; requestAnimationFrame(loop); })(performance.now());
  try { new PerformanceObserver(l => { for (const e of l.getEntries()) longs.push([performance.now(), e.duration]); }).observe({ type: 'longtask', buffered: false }); } catch (e) {}
  const med = a => { if (!a.length) return '-'; const b = [...a].sort((x, y) => x - y); return Math.round(b[b.length >> 1]); };
  const max = a => a.length ? Math.round(Math.max(...a)) : '-';
  setInterval(() => {
    const now = performance.now();
    frames = frames.filter(t => t > now - 1000);
    gaps = gaps.filter(([t]) => t > now - 5000);
    longs = longs.filter(([t]) => t > now - 10000);
    const c = navigator.connection || {};
    txt.textContent =
      `fps ${frames.length}  worst frame 5s ${max(gaps.map(g => g[1]))} ms\n` +
      `stalls>50ms 10s: ${longs.length}, max ${max(longs.map(l => l[1]))} ms\n` +
      `BLUR on screen: med ${med(perf.blur)} / worst ${max(perf.blur)} ms (n ${perf.blur.length})\n` +
      `tile download: med ${med(perf.load)} / worst ${max(perf.load)} ms\n` +
      `tile draw: med ${med(perf.drawMs)} / worst ${max(perf.drawMs)} ms\n` +
      `queue ${[...wanted.keys()].filter(k => !cache.has(k)).length} loading ${active} cached ${cache.size}\n` +
      `level ${levelFor()} dpr ${+dpr.toFixed(2)} shrink ${+shrink.toFixed(2)} (dev ${window.devicePixelRatio}) net ${c.effectiveType || '?'} ${c.downlink || '?'}Mb`;
  }, 500);
}
