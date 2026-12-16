// Café terraces: the owner's sprites (public/sprites/terraces, cut with the sheet's own alpha)
// standing on the pavement in front of outdoor_seating venues (scripts/terraces/place_visible.py
// picks spots a sprite is visible from the camera). Static layer: redrawn on view change only.
// Occlusion: per pixel against the depth tiles where they exist (same rule as the boats in
// motion.js: hidden where the scene is more than 0.8 m nearer the camera than the sprite).
import { worldToPixel, TILE } from '../export/tiles.js?v=boats28';

const VITE = typeof import.meta.env !== 'undefined';
const PUB = VITE ? '' : 'public/';
const DEPTH_BASE = PUB + 'tiles/';
const SENTINEL = 16777215;
const MIN_PERSON_CSS = 7;     // css px of a 1.8 m person below which terraces are not drawn
const ANCHOR = 0.04;          // share of sprite height under the feet (soft floor shadow)
const GLIDE_MS = 7000;        // a waiter's slow walk between two stops (owner: they ran too fast)

export function createTerraceLayer(canvas, getState, manifest) {
  const ctx = canvas.getContext('2d');
      const depthMeta = manifest.depth || null;
  const depthCache = new Map();
  const imgs = new Map();
  let data = null, enabled = localStorage.getItem('terraces') !== 'off', raf = 0;
  const stats = { drawn: 0, hiddenPx: 0, totalPx: 0 };

  async function load() {
    data = await (await fetch(PUB + 'data/terraces.json')).json();
    const base = PUB + data.base;
    const now = performance.now();
    for (const it of data.items) {          // animation state (owner: a change every ~5 s)
      it.cur = it.file; it.flip = false;
      it.next = now + (it.path ? 2000 + Math.random() * 3000 : 5000 + Math.random() * 35000);   // staggered
      if (it.path) { it.pi = 0; it.fx = it.tx = it.path[0][0]; it.fz = it.tz = it.path[0][1]; it.t0 = 0; }
    }
    await Promise.all([...new Set(data.items.flatMap(i => [i.file, ...(i.alts || [])]))].map(f => new Promise(res => {
      const im = new Image();
      im.onload = () => { imgs.set(f, im); res(); };
      im.onerror = res;
      im.src = base + f;
    })));
    for (const it of data.items) if (it.mask) {     // baked occlusion (no depth tiles there)
      const b = atob(it.mask.bits), bits = new Uint8Array(it.mask.w * it.mask.h);
      for (let n = 0; n < bits.length; n++) bits[n] = (b.charCodeAt(n >> 3) >> (7 - (n & 7))) & 1;
      it.mask.grid = bits;
    }
    schedule();
  }

  function ensureDepth(L, tx, ty) {
    const key = L + '/' + tx + '/' + ty;
    if (depthCache.has(key)) return;
    const lv = depthMeta && depthMeta.levels[L];
    if (!lv || !lv.tiles.some(([x, y]) => x === tx && y === ty)) { depthCache.set(key, { state: 'absent' }); return; }
    depthCache.set(key, { state: 'loading' });
    const img = new Image();
    img.onload = () => {
      const cv = document.createElement('canvas'); cv.width = TILE; cv.height = TILE;
      const cx = cv.getContext('2d', { willReadFrequently: true }); cx.drawImage(img, 0, 0);
      depthCache.set(key, { state: 'ok', data: cx.getImageData(0, 0, TILE, TILE).data });
      schedule();
    };
    img.onerror = () => depthCache.set(key, { state: 'fail' });
    img.src = `${DEPTH_BASE}depth/${L}/${tx}_${ty}.png`;
  }
  // scene depth (metres along the camera axis, larger = nearer the camera) or null
  function sceneDepth(L, px, py) {
    const tx = Math.floor(px / TILE), ty = Math.floor(py / TILE);
    const e = depthCache.get(L + '/' + tx + '/' + ty);
    if (!e) { ensureDepth(L, tx, ty); return undefined; }
    if (e.state === 'loading') return undefined;
    if (e.state !== 'ok') return null;
    const o = ((Math.floor(py) - ty * TILE) * TILE + (Math.floor(px) - tx * TILE)) * 4;
    const v = e.data[o] * 65536 + e.data[o + 1] * 256 + e.data[o + 2];
    if (v >= SENTINEL) return -Infinity;
    if (v === 0) return null;                  // clamped at the range minimum: unknown
    return depthMeta.min + (v / SENTINEL) * (depthMeta.max - depthMeta.min);
  }

  // is there a depth tile under this level pixel (or around it)?
  function depthNear(L, px, py) {
    const lv = depthMeta && depthMeta.levels[L];
    if (!lv) return false;
    const tx = Math.floor(px / TILE), ty = Math.floor(py / TILE);
    return lv.tiles.some(([x, y]) => Math.abs(x - tx) <= 1 && Math.abs(y - ty) <= 1);
  }
  function draw() {
    raf = 0;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    stats.drawn = 0; stats.hiddenPx = 0; stats.totalPx = 0;
    const s = getState();
    if (!enabled || !data || !s.frame) return;
    const { frame, view, vw, vh, dpr, L } = s;
    const k = Math.pow(2, L);
    const m = view.z * frame.s0 * dpr;                 // device px per metre
    if (1.8 * m < MIN_PERSON_CSS * dpr) return;
    const sc = m / data.pxPerM;
    const d = frame.d, C = frame.C;
    const now = performance.now();
    let gliding = false;
    const list = data.items.map(it => {
      if (it.path) {                       // waiter: glide to the next stop
        const f = Math.min(1, (now - it.t0) / GLIDE_MS);
        if (f < 1) gliding = true;
        const e = f * f * (3 - 2 * f);
        it.x = it.fx + (it.tx - it.fx) * e; it.z = it.fz + (it.tz - it.fz) * e;
      }
      const [lx, ly] = worldToPixel(frame, L, [it.x, it.y, it.z]);
      return { it, lx, ly, sx: ((lx / k - view.cx) * view.z + vw / 2) * dpr, sy: ((ly / k - view.cy) * view.z + vh / 2) * dpr };
    }).sort((a, b) => a.sy - b.sy);
    const useDepth = depthMeta && L >= 3;
    for (const { it, sx, sy, lx, ly } of list) {
      const im = imgs.get(it.cur || it.file);
      if (!im) continue;
      const w = Math.max(1, Math.round(im.width * sc)), h = Math.max(1, Math.round(im.height * sc));
      const left = Math.round(sx - w / 2), top = Math.round(sy - h * (1 - ANCHOR));
      if (left > canvas.width || top > canvas.height || left + w < 0 || top + h < 0) continue;
      // the occluded sprite is cached per item: rebuilt only when its picture, the zoom or
      // (for a walking waiter) its position changes, so panning and waiter frames are cheap
      const key = (it.cur || it.file) + '|' + (it.flip ? 1 : 0) + '|' + L + '|' + view.z.toFixed(4) + '|' + dpr +
        (it.path ? '|' + it.x.toFixed(2) + ',' + it.z.toFixed(2) : '');
      if (it._ck !== key) {
        const cv = it._cv || (it._cv = document.createElement('canvas'));
        cv.width = w; cv.height = h;
        const cx = cv.getContext('2d', { willReadFrequently: true });
        if (it.flip) { cx.setTransform(-1, 0, 0, 1, w, 0); cx.drawImage(im, 0, 0, w, h); cx.setTransform(1, 0, 0, 1, 0, 0); }
        else cx.drawImage(im, 0, 0, w, h);
        let complete = true;
        const needDepth = useDepth && depthNear(L, lx, ly);
        if ((it.mask && it.mask.grid) || needDepth) {
          const id = cx.getImageData(0, 0, w, h), a = id.data;
          const ax = w / 2, ay = h * (1 - ANCHOR), toL = k / (dpr * view.z);
          const exp = (it.x - C[0]) * d[0] + (it.y - C[1]) * d[1] + (it.z - C[2]) * d[2];
          const M = it.mask && it.mask.grid ? it.mask : null;
          for (let y = 0; y < h; y++) {
            const r = M ? Math.floor((M.v1 - (ay - y) / m) / M.cell) : -1;
            const py = ly + (y - ay) * toL;
            for (let x = 0; x < w; x++) {
              const o = (y * w + x) * 4 + 3;
              if (!a[o]) continue;
              if (M && r >= 0 && r < M.h) {
                const c = Math.floor(((x - ax) / m - M.u0) / M.cell);
                if (c >= 0 && c < M.w && M.grid[r * M.w + c]) { a[o] = 0; continue; }
              }
              if (needDepth) {
                const sd = sceneDepth(L, lx + (x - ax) * toL, py);
                if (sd === undefined) complete = false;
                else if (sd != null && sd > exp + 0.8) a[o] = 0;
              }
            }
          }
          cx.putImageData(id, 0, 0);
        }
        it._ck = complete ? key : '';            // depth tiles still loading: rebuild next time
      }
      ctx.drawImage(it._cv, left, top);
      stats.drawn++;
    }
    if (gliding) schedule();
  }
  // every 0.5 s: tables whose time has come take another sprite of their set, waiters set off
  setInterval(() => {
    if (!enabled || !data || document.hidden) return;
    const now = performance.now(), s = getState();
    let changed = false;
    for (const it of data.items) {
      if (now < it.next) continue;
      // owner: tables change rarely (each every 20-40 s, so the square stays calm), waiters every ~5 s
      it.next = now + (it.path ? 12000 + Math.random() * 8000 : 20000 + Math.random() * 20000);
      if (it.alts && it.alts.length > 1) {
        const others = it.alts.filter(f => f !== it.cur);
        it.cur = others[Math.floor(Math.random() * others.length)];
        changed = true;
      } else if (it.path && it.path.length > 1) {
        it.fx = it.x; it.fz = it.z;
        it.pi = (it.pi + 1 + Math.floor(Math.random() * (it.path.length - 1))) % it.path.length;
        [it.tx, it.tz] = it.path[it.pi];
        it.t0 = now;
        if (s.frame) {                       // face the way it walks (sheet waiters face right)
          const a = worldToPixel(s.frame, 0, [it.fx, it.y, it.fz]), b = worldToPixel(s.frame, 0, [it.tx, it.y, it.tz]);
          it.flip = b[0] < a[0];
        }
        changed = true;
      }
    }
    if (changed) schedule();
  }, 500);
  function schedule() { if (!raf) raf = requestAnimationFrame(draw); }
  function resize(w, h, dpr) {
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
    canvas.style.width = w + 'px'; canvas.style.height = h + 'px';
    schedule();
  }
  return {
    load, resize, redraw: schedule,
    setEnabled: (v) => { enabled = !!v; localStorage.setItem('terraces', enabled ? 'on' : 'off'); schedule(); },
    isEnabled: () => enabled,
    stats: () => ({ ...stats }),
  };
}
