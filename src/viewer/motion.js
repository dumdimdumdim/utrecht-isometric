// T1b motion layer: boat / cyclist / pedestrian sprites moving over the
// prerendered tiles on their own routes (public/routes.json). Separate canvas
// above the tile canvas so animation never redraws tiles. Occlusion is
// per-pixel against the lossless depth tiles (same camera, metres along the
// camera axis): a sprite pixel is hidden wherever the scene surface is NEARER
// than the sprite anchor — the boat disappears under the Maartensbrug arch and
// reappears behind it. Renders at 30 fps ONLY while a sprite is on screen;
// otherwise the loop stops (idle 0).
import { PALETTE } from '../config.js';
import { worldToPixel, pixelToWorld, TILE } from '../export/tiles.js';

const BASE = (typeof import.meta.env !== 'undefined') ? 'tiles/' : 'public/tiles/';
const SENTINEL = 16777215;
const css = (c, k = 0.8) => `rgb(${c.map(v => Math.max(0, Math.min(255, Math.round(v * k * 255)))).join(',')})`;

// Simple isometric silhouettes in metres, anchor = bottom centre (waterline /
// wheel contact / feet). Drawn in device pixels, flipped by screen heading.
const SHAPES = {
  boat: (g, m) => {
    g.fillStyle = css(PALETTE.boat[0]);
    g.beginPath();
    g.moveTo(-3 * m, -0.55 * m); g.lineTo(3 * m, -0.55 * m);
    g.lineTo(2.3 * m, 0); g.lineTo(-2.3 * m, 0); g.closePath(); g.fill();
    g.fillStyle = css(PALETTE.boat[3]);
    g.fillRect(-0.9 * m, -1.2 * m, 1.9 * m, 0.65 * m);
  },
  cyclist: (g, m) => {
    g.fillStyle = '#3a3a3a';
    for (const x of [-0.55, 0.55]) { g.beginPath(); g.arc(x * m, -0.33 * m, 0.33 * m, 0, 7); g.fill(); }
    g.strokeStyle = css(PALETTE.person[1]); g.lineWidth = Math.max(1, 0.12 * m);
    g.beginPath(); g.moveTo(-0.55 * m, -0.33 * m); g.lineTo(0, -0.9 * m); g.lineTo(0.55 * m, -0.33 * m); g.stroke();
    g.fillStyle = css(PALETTE.person[1]);
    g.fillRect(-0.18 * m, -1.5 * m, 0.4 * m, 0.75 * m);
    g.fillStyle = css(PALETTE.person[2]);
    g.beginPath(); g.arc(0.05 * m, -1.62 * m, 0.2 * m, 0, 7); g.fill();
  },
  pedestrian: (g, m) => {
    g.fillStyle = css(PALETTE.person[4]);
    g.fillRect(-0.13 * m, -0.8 * m, 0.26 * m, 0.8 * m);
    g.fillStyle = css(PALETTE.person[0]);
    g.fillRect(-0.21 * m, -1.42 * m, 0.42 * m, 0.66 * m);
    g.fillStyle = css(PALETTE.person[2]);
    g.beginPath(); g.arc(0, -1.55 * m, 0.19 * m, 0, 7); g.fill();
  },
};
const SIZE = { boat: [6.4, 1.3], cyclist: [1.6, 1.9], pedestrian: [0.6, 1.8] };

export function createMotionLayer(canvas, getState) {
  const ctx = canvas.getContext('2d');
  let routes = null, depthMeta = null;
  let t = 0, last = 0, acc = 0, raf = 0, running = false, paused = false;
  let frameMs = 0, frameN = 0, draws = 0;
  const manual = {};                       // QA: frozen route distances
  const depthCache = new Map();            // "L/tx/ty" -> {state, data}
  const tmp = document.createElement('canvas');
  const tmpCtx = tmp.getContext('2d', { willReadFrequently: true });

  function loadDepthMeta(manifest) { depthMeta = manifest.depth || null; }
  async function loadRoutes() {
    const url = (typeof import.meta.env !== 'undefined') ? 'routes.json' : 'public/routes.json';
    const r = await fetch(url).then(x => { if (!x.ok) throw new Error('routes ' + x.status); return x.json(); });
    routes = r.routes.map(rt => {
      const c = [0];
      for (let i = 1; i < rt.points.length; i++) {
        c.push(c[i - 1] + Math.hypot(rt.points[i][0] - rt.points[i - 1][0], rt.points[i][2] - rt.points[i - 1][2]));
      }
      return { ...rt, cum: c, len: c[c.length - 1] };
    });
  }
  function pose(rt) {
    let d, dir;
    if (manual[rt.id] != null) { d = Math.max(0, Math.min(rt.len, manual[rt.id])); dir = 1; }
    else {
      const u = (t * rt.speed) % (2 * rt.len);
      d = u < rt.len ? u : 2 * rt.len - u;
      dir = u < rt.len ? 1 : -1;
    }
    const c = rt.cum;
    let i = 1; while (i < c.length - 1 && c[i] < d) i++;
    const a = rt.points[i - 1], b = rt.points[i];
    const k = (d - c[i - 1]) / ((c[i] - c[i - 1]) || 1);
    return {
      p: [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k],
      tan: [(b[0] - a[0]) * dir, (b[2] - a[2]) * dir],
    };
  }

  function depthTileKey(L, tx, ty) { return L + '/' + tx + '/' + ty; }
  function depthExists(L, tx, ty) {
    if (!depthMeta || !depthMeta.levels[L]) return false;
    const lv = depthMeta.levels[L];
    return lv.tiles.some(([x, y]) => x === tx && y === ty);
  }
  function ensureDepth(L, tx, ty) {
    const key = depthTileKey(L, tx, ty);
    if (depthCache.has(key)) return;
    if (!depthExists(L, tx, ty)) { depthCache.set(key, { state: 'absent' }); return; }
    depthCache.set(key, { state: 'loading' });
    const img = new Image();
    img.onload = () => {
      const cv = document.createElement('canvas');
      cv.width = TILE; cv.height = TILE;
      const cx = cv.getContext('2d', { willReadFrequently: true });
      cx.drawImage(img, 0, 0);
      depthCache.set(key, { state: 'ok', data: cx.getImageData(0, 0, TILE, TILE).data });
    };
    img.onerror = () => depthCache.set(key, { state: 'fail' });
    img.src = `${BASE}depth/${L}/${tx}_${ty}.png`;
  }
  // scene depth (metres along camera axis) at a level pixel, or null if unknown
  function sceneDepth(L, px, py) {
    const tx = Math.floor(px / TILE), ty = Math.floor(py / TILE);
    const e = depthCache.get(depthTileKey(L, tx, ty));
    if (!e || e.state !== 'ok') { ensureDepth(L, tx, ty); return null; }
    const ix = Math.floor(px - tx * TILE), iy = Math.floor(py - ty * TILE);
    if (ix < 0 || iy < 0 || ix >= TILE || iy >= TILE) return null;
    const o = (iy * TILE + ix) * 4;
    const v = e.data[o] * 65536 + e.data[o + 1] * 256 + e.data[o + 2];
    if (v >= SENTINEL) return Infinity;
    return depthMeta.min + (v / SENTINEL) * (depthMeta.max - depthMeta.min);
  }

  function drawFrame() {
    const s = getState();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (!routes || !s.frame) return false;
    const { frame, view, vw, vh, dpr, L } = s;
    const k = Math.pow(2, L);
    const m = view.z * frame.s0 * dpr;          // device px per metre
    let any = false;
    const t0 = performance.now();
    for (const rt of routes) {
      const { p, tan } = pose(rt);
      const [lx, ly] = worldToPixel(frame, L, p);
      const sx = (lx / k - view.cx) * view.z + vw / 2;
      const sy = (ly / k - view.cy) * view.z + vh / 2;
      const [wm, hm] = SIZE[rt.id];
      const w = Math.ceil(wm * m) + 4, h = Math.ceil(hm * m) + 4;
      if (sx * dpr < -w || sx * dpr > vw * dpr + w || sy * dpr < -h || sy * dpr > vh * dpr + h) continue;
      any = true;
      // screen heading for the flip
      const [qx, qy] = worldToPixel(frame, L, [p[0] + tan[0], p[1], p[2] + tan[1]]);
      const flip = (qx - lx) < 0;
      tmp.width = w; tmp.height = h;
      tmpCtx.setTransform(1, 0, 0, 1, 0, 0);
      tmpCtx.clearRect(0, 0, w, h);
      tmpCtx.save();
      tmpCtx.translate(w / 2, h - 2);
      if (flip) tmpCtx.scale(-1, 1);
      SHAPES[rt.id](tmpCtx, m);
      tmpCtx.restore();
      const img = tmpCtx.getImageData(0, 0, w, h);
      const gx0 = Math.round(sx * dpr - w / 2), gy0 = Math.round(sy * dpr - h + 2);
      // per-pixel occlusion against the depth tile (same camera)
      if (L >= 3 && depthMeta) {
        // Expected depth of the sprite's own surface per pixel: the ray through the
        // pixel meets the route's height plane (water / deck) there. A pixel is hidden
        // only when the depth tile has something nearer than that plane. Comparing
        // with the anchor depth alone hid most of a 6 m boat, because a horizontal
        // plane seen at this elevation spans ~3 m of depth.
        const dir = frame.d, C = frame.C;
        const planeY = p[1];
        for (let y = 0; y < h; y++) {
          for (let x = 0; x < w; x++) {
            const o = (y * w + x) * 4;
            if (img.data[o + 3] === 0) continue;
            const gx = gx0 + x, gy = gy0 + y;
            const px = ((gx / dpr - vw / 2) / view.z + view.cx) * k;
            const py = ((gy / dpr - vh / 2) / view.z + view.cy) * k;
            const sd = sceneDepth(L, px, py);
            if (sd === null || Math.abs(dir[1]) < 1e-6) continue;
            const P0 = pixelToWorld(frame, L, px, py);
            const tPl = (planeY - P0[1]) / dir[1];
            const expected = (P0[0] - C[0]) * dir[0] + (P0[1] - C[1]) * dir[1] + (P0[2] - C[2]) * dir[2]
                           + tPl * (dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
            if (sd < expected - 0.25) img.data[o + 3] = 0;
          }
        }
        // make sure every depth tile under the sprite is requested
        const px0 = ((gx0 / dpr - vw / 2) / view.z + view.cx) * k;
        const py0 = ((gy0 / dpr - vh / 2) / view.z + view.cy) * k;
        const px1 = px0 + (w / dpr) * (k / view.z);
        const py1 = py0 + (h / dpr) * (k / view.z);
        for (let ty = Math.floor(py0 / TILE); ty <= Math.floor(py1 / TILE); ty++) {
          for (let tx = Math.floor(px0 / TILE); tx <= Math.floor(px1 / TILE); tx++) ensureDepth(L, tx, ty);
        }
      }
      tmpCtx.putImageData(img, 0, 0);
      ctx.drawImage(tmp, gx0, gy0);
      draws++;
    }
    if (any) { frameN++; frameMs += performance.now() - t0; }
    return any;
  }

  function tick(now) {
    raf = 0;
    if (paused) { running = false; return; }
    const dt = Math.min(0.1, (now - last) / 1000);
    last = now;
    t += dt;
    acc += dt;
    if (acc >= 1 / 30) {
      acc = 0;
      const any = drawFrame();
      if (!any) { running = false; return; }   // nothing on screen: idle 0
    }
    raf = requestAnimationFrame(tick);
  }
  function start() {
    if (running || paused || !routes) return;
    running = true; last = performance.now(); acc = 1;
    raf = requestAnimationFrame(tick);
  }
  function resize(w, h, dpr) {
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    canvas.style.width = w + 'px';
    canvas.style.height = h + 'px';
    if (running || paused) drawFrame();
  }
  return {
    loadRoutes, loadDepthMeta, start, resize,
    redraw: () => { drawFrame(); },
    qa: {
      pause: (v = true) => { paused = v; if (v) { if (raf) cancelAnimationFrame(raf); raf = 0; running = false; } else start(); },
      setT: (v) => { t = v; drawFrame(); },
      setDistance: (id, d) => { manual[id] = d; drawFrame(); },
      clearManual: () => { for (const k of Object.keys(manual)) delete manual[k]; },
      stats: () => ({
        draws, avgFrameMs: frameN ? +(frameMs / frameN).toFixed(2) : 0,
        running, paused, t: +t.toFixed(2),
        depthTiles: [...depthCache.values()].filter(e => e.state === 'ok').length,
      }),
    },
  };
}
