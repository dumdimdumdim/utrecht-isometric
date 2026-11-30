// T1b building cards: click -> building-ID tile (lossless RGB24, meta index + 1)
// -> compact cards.json (exported from buildings_meta.json, loaded on FIRST
// click only) -> card with BAG id / year / height / floors + BAG Viewer link.
// No API requests at view time. Mobile: bottom sheet <= 40% height, closes by
// swipe-down or the x button.
import { TILE } from '../export/tiles.js';

const BASE = (typeof import.meta.env !== 'undefined') ? 'tiles/' : 'public/tiles/';

export function createCards(getState) {
  const el = document.getElementById('card');
  const body = document.getElementById('cardBody');
  const link = document.getElementById('cardLink');
  const closeBtn = document.getElementById('cardClose');
  const idCache = new Map();       // "L/tx/ty" -> {state, data}
  let cards = null, cardsPromise = null, openIdx = -1;

  function idExists(L, tx, ty) {
    const s = getState();
    const lv = s.manifest && s.manifest.id && s.manifest.id.levels[L];
    if (!lv) return false;
    if (lv.full) return tx >= 0 && ty >= 0 && tx < lv.ntx && ty < lv.nty;
    return lv.tiles.some(([x, y]) => x === tx && y === ty);
  }
  function ensureId(L, tx, ty, cb) {
    const key = L + '/' + tx + '/' + ty;
    const e = idCache.get(key);
    if (e && e.state === 'ok') return cb(e.data);
    if (e && e.state === 'loading') { e.waiters.push(cb); return; }
    if (!idExists(L, tx, ty)) return cb(null);
    const rec = { state: 'loading', waiters: [cb] };
    idCache.set(key, rec);
    const img = new Image();
    img.onload = () => {
      const cv = document.createElement('canvas');
      cv.width = TILE; cv.height = TILE;
      const cx = cv.getContext('2d', { willReadFrequently: true });
      cx.drawImage(img, 0, 0);
      rec.state = 'ok'; rec.data = cx.getImageData(0, 0, TILE, TILE).data;
      for (const w of rec.waiters) w(rec.data);
      rec.waiters = [];
    };
    img.onerror = () => { rec.state = 'fail'; for (const w of rec.waiters) w(null); rec.waiters = []; };
    img.src = `${BASE}id/${L}/${tx}_${ty}.png`;
  }
  function loadCards() {
    if (!cardsPromise) {
      cardsPromise = fetch(BASE + 'cards.json')
        .then(r => { if (!r.ok) throw new Error('cards ' + r.status); return r.json(); })
        .then(j => { cards = j; return j; });
    }
    return cardsPromise;
  }
  function show(idx) {
    const c = cards[idx];
    if (!c) return hide();
    openIdx = idx;
    // id comes from the data file: set it as text, never as HTML
    body.textContent = '';
    const cid = document.createElement('div');
    cid.className = 'cid';
    cid.textContent = String(c.id);
    body.appendChild(cid);
    const rows = [
      ['Built', c.jaar != null ? String(c.jaar) : 'unknown'],
      ['Height', c.h != null ? c.h.toFixed(1) + ' m' : 'unknown'],
      ['Floors', c.floors != null ? String(c.floors) : 'unknown'],
    ];
    for (const [label, value] of rows) {
      const row = document.createElement('div');
      row.className = 'row';
      const span = document.createElement('span');
      span.textContent = label;
      const b = document.createElement('b');
      b.textContent = value;
      row.append(span, b);
      body.appendChild(row);
    }
    link.href = 'https://bagviewer.kadaster.nl/lvbag/bag-viewer/?objectId=' + encodeURIComponent(c.id);
    el.hidden = false;
    el.classList.remove('swiping');
    el.style.transform = '';
  }
  function hide() { el.hidden = true; openIdx = -1; }

  // click in css pixels -> ID at the current level
  function openAt(cssX, cssY) {
    const s = getState();
    const L = s.L;
    if (!s.frame || L < 2) return hide();
    const k = Math.pow(2, L);
    const px = ((cssX - s.vw / 2) / s.view.z + s.view.cx) * k;
    const py = ((cssY - s.vh / 2) / s.view.z + s.view.cy) * k;
    const tx = Math.floor(px / TILE), ty = Math.floor(py / TILE);
    ensureId(L, tx, ty, (data) => {
      if (!data) return hide();
      const ix = Math.floor(px - tx * TILE), iy = Math.floor(py - ty * TILE);
      const o = (iy * TILE + ix) * 4;
      const v = data[o] * 65536 + data[o + 1] * 256 + data[o + 2];
      if (v === 0) return hide();
      loadCards().then(() => show(v - 1)).catch(() => hide());
    });
  }

  closeBtn.addEventListener('click', hide);
  // swipe-down closes the sheet (mouse drag too)
  let sy = null;
  el.addEventListener('pointerdown', (e) => {
    if (e.target === link || e.target === closeBtn) return;
    sy = e.clientY;
    el.setPointerCapture(e.pointerId);
  });
  el.addEventListener('pointermove', (e) => {
    if (sy === null) return;
    const dy = Math.max(0, e.clientY - sy);
    el.style.transform = `translateY(${dy}px)`;
    el.classList.toggle('swiping', dy > 0);
  });
  const endSwipe = (e) => {
    if (sy === null) return;
    const dy = e.clientY - sy;
    sy = null;
    el.style.transform = '';
    el.classList.remove('swiping');
    if (dy > 60) hide();
  };
  el.addEventListener('pointerup', endSwipe);
  el.addEventListener('pointercancel', () => { sy = null; el.style.transform = ''; });

  return {
    openAt, hide,
    stats: () => ({ open: openIdx >= 0, idx: openIdx, idTiles: [...idCache.values()].filter(e => e.state === 'ok').length, cardsLoaded: !!cards }),
  };
}
