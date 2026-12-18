// T1b motion layer: boat / cyclist / pedestrian sprites moving over the
// prerendered tiles on their own routes (public/routes.json). Separate canvas
// above the tile canvas so animation never redraws tiles. Occlusion is
// per-pixel against the lossless depth tiles (same camera, metres along the
// camera axis): a sprite pixel is hidden wherever the scene surface is NEARER
// than the sprite anchor — the boat disappears under the Maartensbrug arch and
// reappears behind it. Renders at 30 fps ONLY while a sprite is on screen;
// otherwise the loop stops (idle 0).
import { PALETTE } from '../config.js?v=boats28';
import { worldToPixel, pixelToWorld, TILE } from '../export/tiles.js?v=boats28';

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

// Painted boat sprites (public/sprites/boats, made by scripts/make_boats.py).
// len = hull length in metres; the sprite is scaled so its long axis spans it.
// Each fleet entry rides the 'boat' route at its own phase/speed, keeping to the
// right of the centreline (lat metres) so boats meeting each other pass side by side.
// cache key for routes/sprites: the plain static server sends no Cache-Control, so a
// browser can keep serving an old routes.json after the route is rebuilt
const ASSET_V = '?v=boats29';
// boats_recut: the sheets re-sliced (per-cell size, anchor at hull mid); the old cut stays in boats/
const SPRITE_BASE = (typeof import.meta.env !== 'undefined') ? 'sprites/boats_recut/' : 'public/sprites/boats_recut/';
// painted water: teal, plus the pale cool wave highlights (warm whites = walls, kept out)
const isWater = (r, g, b) => (g > r + 12 && b > r + 5 && b > g - 45) || (r > 190 && g >= r && b >= r - 4);
// a tree's mirror image in the water: grey-green, far less saturated than a painted
// canopy or grass (g - b >= 40 there). The 3D depth has the real tree canopy over the
// water at that spot, so without this the boat hid 'under the reflection'.
// (re-painted centre, 2026-12-13: greener reflections up to g - b ~ 50, g - r ~ 36; a lit lawn is
// g - b >= 52, a canopy 60+. scripts/boats_audit/watcol.mjs samples the route centres
// of a new paint run to re-check this split.)
const isReflection = (r, g, b) => g >= r + 4 && g - b < 52 && g - r < 38;
const BOAT_KINDS = {};   // single sprites retired: only the owner's three sets are used
// Owner-drawn multi-angle sets (scripts/cut_boat_sheet.py): one sprite per measured
// screen heading h (deg, 0 = bow right, 90 = bow up the screen); mirrored for 180-h.
const MIN_BOAT_CSS = 14;   // css px of hull length (at the mean ground scale) below which boats are not drawn
// rotation of a drawn cell towards the real heading; the sheets have 45..60 deg gaps
// (barge 28..90), and a capped rotation left the barge sailing sideways
const MAX_ROT = 35;
const MAX_TURN = 50;   // world-plane turn of a drawing (deg) before another one is taken
const SWITCH_MARGIN = 18;  // deg: a new sprite cell must fit this much better to replace the current one   // boats shorter than this on screen are not drawn
const GUARD_DEPTH = 0.08, GUARD_NODEPTH = 0.15;   // min painted-water share around a boat
const SETS = { kater: { len: 6, beam: 2.2 }, cargo: { len: 7, beam: 2.6 }, tour: { len: 10, beam: 3.0 } };
const QUAY_GAP = 0.3;   // m of water kept between a hull and the quay
const LAT_SLOPE = 0.07; // m of sideways shift per m travelled (~4 deg): keep-right eases in/out
// Traffic: all boats of one canal run at one speed, so a boat never drives through the
// one ahead of it; narrow canals are one-way (two hulls do not fit side by side).
const FAMILY_SPEED = { boat: 1.6, singel: 1.6, nieuwegracht: 1.2 };
const ONE_WAY = { nieuwegracht: true };   // owner's sheets, a=-90..90
// phase: fraction of the route length where the boat starts
const FLEET = [   // Oudegracht: one way, bow first; spread along the route, half go the other way
  { id: 'motorboat', kind: 'tour', set: 'tour', phase: 0.0, speed: 2.0, lat: 2.5 },
  { id: 'rowboat', kind: 'kater', set: 'kater', phase: 0.17, speed: 1.3, lat: 2.5 },
  { id: 'barge', kind: 'cargo', set: 'cargo', phase: 0.33, speed: 1.4, lat: 2.5 },
  { id: 'motorboat2', kind: 'tour', set: 'tour', phase: 0.5, speed: 1.8, lat: 2.5, rev: true },
  { id: 'rowboat2', kind: 'kater', set: 'kater', phase: 0.67, speed: 1.2, lat: 2.5, rev: true },
  { id: 'barge2', kind: 'cargo', set: 'cargo', phase: 0.83, speed: 1.3, lat: 2.5, rev: true },
  { id: 'rowboat3', kind: 'kater', set: 'kater', phase: 0.92, speed: 1.1, lat: 2.5 },
];
// narrow canals: small boats only, no tour boat
const CANAL_FLEET = [
  { id: 'sloep', kind: 'kater', set: 'kater', phase: 0.05, speed: 1.3, lat: 0.4 },
  { id: 'barge', kind: 'cargo', set: 'cargo', phase: 0.5, speed: 1.2, lat: 0.4, rev: true },
  { id: 'sloep2', kind: 'kater', set: 'kater', phase: 0.3, speed: 1.1, lat: 0.4, rev: true },
];
// the Singel is wide: tour boats too
const SINGEL_FLEET = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map(i => ({
  id: ['tour', 'kater', 'cargo', 'kater', 'tour'][i % 5] + i,
  kind: ['tour', 'kater', 'cargo', 'kater', 'tour'][i % 5],
  set: ['tour', 'kater', 'cargo', 'kater', 'tour'][i % 5],
  phase: i / 10 + 0.03, speed: [2.0, 1.3, 1.3, 1.1, 1.8][i % 5], lat: 1.5, rev: i % 2 === 1,
}));
const CANAL_FLEETS = { nieuwegracht: CANAL_FLEET, singel: SINGEL_FLEET };
// owner, 2026-12-13: four times as many boats. Each fleet list is repeated FLEET_MULT times
// (copies get an _b/_c/_d id); the originals come first, so a piece that takes the first n
// boats still has the same mix of kinds, and the old ids stay for the QA scripts.
const FLEET_MULT = 4;
const multiply = (fl) => { const out = []; for (let j = 0; j < FLEET_MULT; j++) for (const f of fl) out.push(j ? { ...f, id: f.id + '_' + 'abcdefgh'[j] } : f); return out; };

// Water routes are traced from the painted canal and zigzag a little (a heading swing of
// 30..70 deg within 20 m turns the boat). Resample at 1 m, gaussian-smooth the centreline
// (sigma SMOOTH_SIGMA m, ends fixed) and keep each point within SMOOTH_FRAC of the local
// half-width of the traced line, so a boat still threads a narrow arch.
const SMOOTH_SIGMA = 9, SMOOTH_FRAC = 0.7, HEADING_WIN = 10;   // m
const LAT_WIN = 25;
const NEAR_HW = 14;   // m
const DECK_HW = 1.5;   // m
const SMOOTH_SIGMA_SINGEL = 14, SMOOTH_MIN_SINGEL = 4;   // m   // m: reach of the keep-right envelope
const SMOOTH_MIN = 1.5;   // m: the traced half-width is tiny under bridges (the deck hides the water); a corner there may still be rounded this much
function smoothRoute(rt) {
  const P = rt.points, hw = rt.hw, c = [0];
  for (let i = 1; i < P.length; i++) c.push(c[i - 1] + Math.hypot(P[i][0] - P[i - 1][0], P[i][2] - P[i - 1][2]));
  const n = Math.max(2, Math.floor(c[c.length - 1]) + 1), Q = [], H = [];
  for (let k = 0, i = 1; k < n; k++) {
    const d = Math.min(c[c.length - 1], k * c[c.length - 1] / (n - 1));
    while (i < c.length - 1 && c[i] < d) i++;
    const f = (d - c[i - 1]) / ((c[i] - c[i - 1]) || 1), a = P[i - 1], b = P[i];
    Q.push([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f]);
    if (hw) H.push(hw[i - 1] + (hw[i] - hw[i - 1]) * f);
  }
  // spurs: the traced Singel runs into a side arm and back (a U-turn on the spot); a
  // point that comes back within a quarter of the path length since an earlier point
  // closes a loop, and the loop is cut out
  for (let i = 0; i < Q.length; i++) {
    let cut = -1;
    for (let j = i + 6; j < Math.min(Q.length, i + 80); j++)
      if (Math.hypot(Q[i][0] - Q[j][0], Q[i][2] - Q[j][2]) < (j - i) / 4) cut = j;
    if (cut > 0) { Q.splice(i + 1, cut - i - 1); if (hw) H.splice(i + 1, cut - i - 1); }
  }
  // Under a wide deck the tracer cannot see the water and wanders (the Singel run under
  // the road by the roundabout made a V): on the Singel a stretch whose traced half-width
  // is under DECK_HW m becomes the straight line from where the water is seen again.
  if (hw && /^singel/.test(rt.id)) {
    for (let i = 0; i < Q.length; i++) {
      if (H[i] >= DECK_HW) continue;
      let j = i; while (j < Q.length && H[j] < DECK_HW) j++;
      const a = i - 1, b = j;
      if (a >= 0 && b < Q.length && b - a > 3 && b - a < 80) {
        for (let k = a + 1; k < b; k++) {
          const t = (k - a) / (b - a);
          Q[k] = [Q[a][0] + (Q[b][0] - Q[a][0]) * t, Q[a][1] + (Q[b][1] - Q[a][1]) * t, Q[a][2] + (Q[b][2] - Q[a][2]) * t];
          H[k] = Math.min(H[a], H[b]);
        }
      }
      i = j;
    }
  }
  const n2 = Q.length;
  // On the Singel the decks are wide spans over open water: the traced half-width under a
  // deck is tiny only because the deck hides the water, and the clamp kept the trace's
  // corners there (the boat jerked sideways at the bridges). There the clamp uses the
  // widest half-width within +-NEAR_HW m; Oudegracht arches keep their own.
  const Hc = H.slice();
  if (hw && /^singel/.test(rt.id)) for (let i = 0; i < n2; i++) { let m = 0; for (let j = Math.max(0, i - NEAR_HW); j <= Math.min(n2 - 1, i + NEAR_HW); j++) m = Math.max(m, H[j]); Hc[i] = m; }
  // the Singel is 15+ m wide everywhere but its trace wiggles (and its half-width is
  // under-read in many spots): smoother there, with a larger minimum allowance
  const sing = /^singel/.test(rt.id), sig = sing ? SMOOTH_SIGMA_SINGEL : SMOOTH_SIGMA, mMin = sing ? SMOOTH_MIN_SINGEL : SMOOTH_MIN;
  const R = Math.ceil(3 * sig), w = [];
  for (let k = -R; k <= R; k++) w.push(Math.exp(-0.5 * (k / sig) ** 2));
  const out = Q.map((q, i) => {
    const r = Math.min(R, i, n2 - 1 - i); let sx = 0, sz = 0, sw = 0;
    for (let k = -r; k <= r; k++) { const ww = w[k + R]; sx += Q[i + k][0] * ww; sz += Q[i + k][2] * ww; sw += ww; }
    let dx = sx / sw - q[0], dz = sz / sw - q[2];
    const dd = Math.hypot(dx, dz), m = hw ? Math.max(mMin, SMOOTH_FRAC * Hc[i]) : 1e9;
    if (dd > m) { dx *= m / dd; dz *= m / dd; }
    // the smoothed line sits off the traced centre: less water on one side
    if (hw) H[i] = Math.max(0, H[i] - Math.min(dd, m));
    return [q[0] + dx, q[1], q[2] + dz];
  });
  return hw ? { ...rt, points: out, hw: H } : { ...rt, points: out };
}

// Phases of one canal piece's fleet. All its boats run at one speed, so two oncoming boats
// always meet at the same two spots of the route ((phiA - phiB) / 2 and that + len/2).
// Forward boats are spread evenly; the reverse group is shifted by the offset that puts
// every meeting spot where the canal is wide enough for both hulls side by side
// (each keeps right: min(lat, hw - beam/2 - QUAY_GAP)), over the length of a hull.
// Keep-right offset along the route for one boat: as far right as rt.lat but never past
// hw - beam/2 - QUAY_GAP, and changing by at most LAT_SLOPE per metre (two passes, so the
// boat starts drifting to the middle before a narrow arch, not jumping sideways at it).
function latProfile(rt) {
  const hw = rt.hw, n = hw.length, beam = rt.set ? SETS[rt.set].beam : 2, step = rt.len / (n - 1);
  const P = new Float32Array(n), r = LAT_SLOPE * step;
  const cap = new Float32Array(n);
  for (let i = 0; i < n; i++) cap[i] = Math.min(rt.lat || 0, Math.max(0, hw[i] - beam / 2 - QUAY_GAP));
  // The traced half-width is noisy (and the smoothing shaved it point by point): following
  // it made the boat sway across the canal. Lower envelope over +-W m, then a Gaussian
  // whose reach (3 sigma) stays inside W, so the result never exceeds the local cap.
  const W = Math.max(1, Math.round(LAT_WIN / step)), sg = W / 3, K = [];
  for (let k = -W; k <= W; k++) K.push(Math.exp(-0.5 * (k / sg) ** 2));
  const E = new Float32Array(n);
  for (let i = 0; i < n; i++) { let m = Infinity; for (let j = Math.max(0, i - W); j <= Math.min(n - 1, i + W); j++) m = Math.min(m, cap[j]); E[i] = m; }
  for (let i = 0; i < n; i++) {
    let sx = 0, sw = 0;
    for (let k = -W; k <= W; k++) { const j = i + k; if (j < 0 || j >= n) continue; sx += E[j] * K[k + W]; sw += K[k + W]; }
    P[i] = Math.min(cap[i], sx / sw);
  }
  for (let i = 1; i < n; i++) P[i] = Math.min(P[i], P[i - 1] + r);
  for (let i = n - 2; i >= 0; i--) P[i] = Math.min(P[i], P[i + 1] + r);
  return P;
}

function placeFleet(base, boats) {
  const L = base.len, fw = boats.filter(b => !b.rev), rv = boats.filter(b => b.rev);
  fw.forEach((b, k) => { b.phase = (k / fw.length + 0.03) * L; });
  if (!rv.length) return;
  const hw = base.hw, N = hw ? hw.length : 0;
  const latAt = (b, d) => {
    if (b.latP) return b.latP[Math.max(0, Math.min(b.latP.length - 1, Math.round(d / L * (b.latP.length - 1))))];
    if (!hw) return b.lat || 0;
    const i = Math.max(0, Math.min(N - 1, Math.round(d / L * (N - 1))));
    return Math.min(b.lat || 0, Math.max(0, hw[i] - SETS[b.set].beam / 2 - QUAY_GAP));
  };
  const margin = (a, b, s) => {   // worst side-by-side clearance (m) around meeting spot s
    let m = Infinity; const half = (SETS[a.set].len + SETS[b.set].len) / 2;
    for (let d = s - half; d <= s + half; d += 1) {
      const dd = ((d % L) + L) % L;
      if (dd < 15 || dd > L - 15) { m = Math.min(m, -1); continue; }   // route ends: one boat fades in over the other
      m = Math.min(m, latAt(a, dd) + latAt(b, dd) - (SETS[a.set].beam + SETS[b.set].beam) / 2);
    }
    return m;
  };
  let best = null;
  for (let off = 0; off < L; off += 1) {
    rv.forEach((b, k) => { b.phase = (k / rv.length) * L + off; });
    let worst = Infinity;
    for (const a of fw) for (const b of rv) {
      const s1 = (((a.phase - b.phase) / 2) % L + L) % L;
      worst = Math.min(worst, margin(a, b, s1), margin(a, b, (s1 + L / 2) % L));
      if (best && worst <= best.worst) break;
    }
    if (!best || worst > best.worst) best = { off, worst };
  }
  base.meetMargin = +best.worst.toFixed(2);
  if (best.worst < -0.2) {   // no offset gives room to pass: this piece is one-way
    boats.forEach((b, k) => { b.rev = false; b.phase = (k / boats.length + 0.03) * L; });
    base.oneWay = true;
    return;
  }
  rv.forEach((b, k) => { b.phase = (k / rv.length) * L + best.off; });
}

export function createMotionLayer(canvas, getState, opts = {}) {
  const ctx = canvas.getContext('2d');
  const kinds = opts.kinds || null;        // e.g. ['boat'] on painted.html
  const useSprites = !!opts.boatSprites;
  let enabled = true;
  const sprites = {};                      // kind -> {img, ang} (ang = long-axis angle, rad, image coords)
  const sets = {};
  const lastPick = {}, lastOcc = {};
  const drawn = [], small = [];   // QA: ids drawn / skipped as too small in the last frame
  const dbg = { noDepth: false, noColumn: false, noGuard: false, noFront: false, axis: false };   // QA switches
  // device px per sheet px for a set: median over its cells of (hull length on screen at
  // the cell's own heading) / (hull length in the drawing). Projection is affine, so the
  // ground->screen Jacobian is taken once at the boat.
  function setScale(name, frame, L, p, f) {
    const o = worldToPixel(frame, L, p), ex = worldToPixel(frame, L, [p[0] + 1, p[1], p[2]]), ez = worldToPixel(frame, L, [p[0], p[1], p[2] + 1]);
    const a = ex[0] - o[0], b = ez[0] - o[0], c = ex[1] - o[1], d = ez[1] - o[1], det = a * d - b * c;
    const r = sets[name].map(cell => {
      const sx = Math.cos(cell.h * Math.PI / 180), sy = -Math.sin(cell.h * Math.PI / 180);
      const wx = (d * sx - b * sy) / det, wz = (-c * sx + a * sy) / det;   // world dir drawn along h
      return SETS[name].len * f / Math.hypot(wx, wz) / cell.axisPx;
    }).sort((x, y) => x - y);
    return r[r.length >> 1];
  }                     // QA: chosen cell per boat                         // set -> [{img, h, axisPx, mx, my}]
  async function loadSets() {
    for (const name of Object.keys(SETS)) {
      try {
        const ix = await fetch(SPRITE_BASE + name + '/index.json' + ASSET_V).then(r => r.json());
        sets[name] = await Promise.all(ix.sprites.map(c => new Promise(res => {
          const img = new Image();
          img.onload = () => res({ img, h: c.h, axisPx: c.axisPx, mx: c.cx, my: c.cy });
          img.onerror = () => res(null);
          img.src = SPRITE_BASE + name + '/' + c.file + ASSET_V;
        }))).then(a => a.filter(Boolean));
      } catch (e) { /* set missing: boats of that kind are skipped */ }
    }
  }
  function loadSprites() {
    return Promise.all(Object.keys(BOAT_KINDS).map(kind => new Promise(res => {
      const img = new Image();
      img.onload = () => {
        // long axis of the hull from the alpha mask (principal component)
        const cv = document.createElement('canvas'); cv.width = img.width; cv.height = img.height;
        const cx = cv.getContext('2d'); cx.drawImage(img, 0, 0);
        const d = cx.getImageData(0, 0, img.width, img.height).data;
        let n = 0, sx = 0, sy = 0, sxx = 0, syy = 0, sxy = 0;
        for (let y = 0; y < img.height; y++) for (let x = 0; x < img.width; x++) {
          if (d[(y * img.width + x) * 4 + 3] < 128) continue;
          n++; sx += x; sy += y; sxx += x * x; syy += y * y; sxy += x * y;
        }
        const mx = sx / n, my = sy / n;
        const cxx = sxx / n - mx * mx, cyy = syy / n - my * my, cxy = sxy / n - mx * my;
        const ang = 0.5 * Math.atan2(2 * cxy, cxx - cyy);
        // extent of the hull along that axis, in image px
        const ux = Math.cos(ang), uy = Math.sin(ang);
        let lo = Infinity, hi = -Infinity;
        for (let y = 0; y < img.height; y += 2) for (let x = 0; x < img.width; x += 2) {
          if (d[(y * img.width + x) * 4 + 3] < 128) continue;
          const t = (x - mx) * ux + (y - my) * uy; if (t < lo) lo = t; if (t > hi) hi = t;
        }
        sprites[kind] = { img, ang, axisPx: hi - lo, mx, my };
        res();
      };
      img.onerror = () => res();
      img.src = SPRITE_BASE + kind + '.png' + ASSET_V;
    })));
  }
  let routes = null, depthMeta = null;
  let t = 0, last = 0, acc = 0, raf = 0, running = false, paused = false;
  let frameMs = 0, frameN = 0, draws = 0;
  const manual = {};
  let canalBases = [], swept = !!opts.swept;   // QA: red band where boats can be                       // QA: frozen route distances
  const depthCache = new Map();            // "L/tx/ty" -> {state, data}
  const tmp = document.createElement('canvas');
  const tmpCtx = tmp.getContext('2d', { willReadFrequently: true });
  // base-map pixels under a boat, read back at the boat's work resolution: the GPU scales
  // the region down first, so a zoomed-in boat no longer reads back a megapixel per frame
  const scr = document.createElement('canvas');
  const scrCtx = scr.getContext('2d', { willReadFrequently: true });
  function readBase(base, x0, y0, bw, bh, f) {
    const tw = Math.max(1, Math.round(bw * f)), th = Math.max(1, Math.round(bh * f));
    if (scr.width !== tw || scr.height !== th) { scr.width = tw; scr.height = th; } else scrCtx.clearRect(0, 0, tw, th);
    scrCtx.imageSmoothingEnabled = false;
    scrCtx.drawImage(base, x0, y0, bw, bh, 0, 0, tw, th);
    return { d: scrCtx.getImageData(0, 0, tw, th).data, tw, th };
  }

  function loadDepthMeta(manifest) { depthMeta = manifest.depth || null; }
  async function loadRoutes() {
    const url = (typeof import.meta.env !== 'undefined') ? 'routes.json' : 'public/routes.json';
    const r = await fetch(url + ASSET_V).then(x => { if (!x.ok) throw new Error('routes ' + x.status); return x.json(); });
    // built in a local first: the draw loop must never see the bare canal routes
    // (no sprite yet) while the sprite sets are still loading
    let rs = r.routes.filter(rt => !kinds || kinds.includes(rt.id) || (kinds.includes('boat') && rt.surface === 'water')).map(rt => {
      if (rt.surface === 'water' && useSprites) rt = smoothRoute(rt);
      const c = [0];
      for (let i = 1; i < rt.points.length; i++) {
        c.push(c[i - 1] + Math.hypot(rt.points[i][0] - rt.points[i - 1][0], rt.points[i][2] - rt.points[i - 1][2]));
      }
      return { ...rt, cum: c, len: c[c.length - 1] };
    });
    if (useSprites) {
      await loadSprites();
      await loadSets();
      // replace the single vector boat by the sprite fleet on the same route
      // (and each other canal by its own small fleet)
      const ok = f => f.set ? (sets[f.set] && sets[f.set].length) : sprites[f.kind];
      // a canal may come in pieces (<id>_p2, _p3: cut where it runs under buildings or
      // through a lock); each piece gets its share of the canal's fleet
      const fam = id => id.replace(/_p\d+$/, '');
      const fleetOf = id => { const fl = fam(id) === 'boat' ? FLEET : CANAL_FLEETS[fam(id)]; return fl && multiply(fl); };
      const canals = rs.filter(rt => fleetOf(rt.id));
      rs = rs.filter(rt => !canals.includes(rt));
      canalBases = canals;
      const famLen = {};
      for (const b of canals) famLen[fam(b.id)] = (famLen[fam(b.id)] || 0) + b.len;
      for (const base of canals) {
        const fleet = fleetOf(base.id);
        const n = Math.max(2, Math.round(fleet.length * base.len / famLen[fam(base.id)]));
        const famId = fam(base.id);
        const boats = fleet.slice(0, n).filter(ok).map((f, i) => ({ ...base, ...f, rev: !ONE_WAY[famId] && i % 2 === 1,
          speed: FAMILY_SPEED[famId] || f.speed,
          id: base.id === 'boat' ? f.id : base.id + '_' + f.id, canal: base.id, sprite: f.set ? null : f.kind }));
        for (const b of boats) if (b.hw && b.lat) b.latP = latProfile(b);
        placeFleet(base, boats);
        rs.push(...boats);
      }
    }
    routes = rs;
  }
  function pose(rt) {
    let d, dir, fade = 1;
    if (manual[rt.id] != null) { d = Math.max(0, Math.min(rt.len, manual[rt.id])); dir = 1; }
    else if (rt.sprite || rt.set) {
      // painted boats go one way only, bow first; at the end of the route they
      // fade out and come back at the start (rev: the other way along the route)
      const u = (t * rt.speed + (rt.phase || 0)) % rt.len;
      d = rt.rev ? rt.len - u : u;
      dir = rt.rev ? -1 : 1;
      fade = Math.max(0, Math.min(1, u / 10, (rt.len - u) / 10));
    } else {
      const u = (t * rt.speed + (rt.phase || 0)) % (2 * rt.len);
      d = u < rt.len ? u : 2 * rt.len - u;
      dir = u < rt.len ? 1 : -1;
    }
    const at = (dd) => {
      dd = Math.max(0, Math.min(rt.len, dd));
      const c = rt.cum;
      let i = 1; while (i < c.length - 1 && c[i] < dd) i++;
      const a = rt.points[i - 1], b = rt.points[i];
      const k = (dd - c[i - 1]) / ((c[i] - c[i - 1]) || 1);
      return [a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k, a[2] + (b[2] - a[2]) * k];
    };
    const p = at(d);
    // heading over +-HEADING_WIN m of route: no jitter from the traced polyline
    const pa = at(d - HEADING_WIN), pb = at(d + HEADING_WIN);
    const tan = [(pb[0] - pa[0]) * dir, (pb[2] - pa[2]) * dir];
    if (rt.lat) {   // keep right of the centreline (right of heading in x/z)
      const tl = Math.hypot(tan[0], tan[1]) || 1;
      // never more than half the local half-width (hw: metres, from the route builder),
      // so a narrow stretch keeps the boat off the quay
      // never so far right that the hull (half its beam) plus QUAY_GAP leaves the water
      let lat = rt.lat;
      if (rt.latP) {   // precomputed, slope-limited (latProfile)
        const f = d / rt.len * (rt.latP.length - 1), i = Math.max(0, Math.min(rt.latP.length - 2, Math.floor(f)));
        lat = rt.latP[i] + (rt.latP[i + 1] - rt.latP[i]) * (f - i);
      } else if (rt.hw) {
        const c = rt.cum; let i = 0; while (i < c.length - 1 && c[i] < d) i++;
        const beam = rt.set ? SETS[rt.set].beam : 2;
        lat = Math.min(lat, Math.max(0, rt.hw[i] - beam / 2 - QUAY_GAP));
      }
      p[0] += (-tan[1] / tl) * lat; p[2] += (tan[0] / tl) * lat;
    }
    return { p, tan, fade };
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

  // QA view: every canal route as a band as wide as the boats can reach (keep-right
  // offset + half a tour boat's beam each side). Red where a boat there is drawn,
  // dark blue where it is hidden (under a bridge or a building), by the same rules
  // as the boats: painted water shows it; elsewhere the depth tile decides (L>=3),
  // and with no depth it is hidden.
  // Reading the map canvas back is slow, so this runs only when the view has been
  // still for 0.3 s, and once more 1.5 s later (tiles that arrived meanwhile).
  let sweptKey = '', sweptMoved = 0, sweptPass = 2, sweptVis = new Map();
  function laneVisibility(frame, view, vw, vh, dpr, L, k) {
    const key = [view.cx, view.cy, view.z, vw, vh, L].join(',');
    const now = performance.now();
    if (key !== sweptKey) { sweptKey = key; sweptMoved = now; sweptPass = 0; return; }
    if (sweptPass >= 2 || now - sweptMoved < (sweptPass === 0 ? 300 : 1500)) return;
    sweptPass++;
    const base = opts.baseCanvas || document.getElementById('view');
    let bd = null;
    try { bd = base.getContext('2d').getImageData(0, 0, base.width, base.height).data; } catch (e) { bd = null; }
    const water = (X, Y) => {
      if (!bd) return true;
      const r = Math.round(2 * dpr);
      for (const [dx, dy] of [[0, 0], [r, 0], [-r, 0], [0, r], [0, -r]]) {
        const x = X + dx, y = Y + dy;
        if (x < 0 || y < 0 || x >= base.width || y >= base.height) continue;
        const o = (y * base.width + x) * 4;
        if (isWater(bd[o], bd[o + 1], bd[o + 2])) return true;
      }
      return false;
    };
    const dir = frame.d, C = frame.C;
    for (const rt of canalBases) {
      const vis = rt.points.map(q => {
        const [lx, ly] = worldToPixel(frame, L, q);
        const sx = (lx / k - view.cx) * view.z + vw / 2, sy = (ly / k - view.cy) * view.z + vh / 2;
        const X = Math.round(sx * dpr), Y = Math.round(sy * dpr);
        if (X < 0 || Y < 0 || X >= vw * dpr || Y >= vh * dpr) return 1;
        // the boat guard: share of painted water around the point (radius ~ a quarter boat)
        const rr = Math.max(3, Math.round(0.25 * 8 * view.z * frame.s0 * dpr));
        let n = 0, wn = 0; const st = Math.max(1, Math.round(rr / 6));
        for (let y = -rr; y <= rr; y += st) for (let x = -rr; x <= rr; x += st) {
          if (x * x + y * y > rr * rr) continue;
          const xx = X + x, yy = Y + y;
          if (!bd || xx < 0 || yy < 0 || xx >= base.width || yy >= base.height) continue;
          const o = (yy * base.width + xx) * 4; n++; if (isWater(bd[o], bd[o + 1], bd[o + 2])) wn++;
        }
        const hasDepth = L >= 3 && depthMeta && sceneDepth(L, lx, ly) != null;
        if (n && wn / n < (hasDepth ? GUARD_DEPTH : GUARD_NODEPTH)) return 0;
        if (water(X, Y)) return 1;
        if (L < 3 || !depthMeta) return 0;
        const sd = sceneDepth(L, lx, ly);
        if (sd == null) return 0;
        const P0 = pixelToWorld(frame, L, lx, ly), t = (q[1] - P0[1]) / dir[1];
        const expected = (P0[0] - C[0]) * dir[0] + (P0[1] - C[1]) * dir[1] + (P0[2] - C[2]) * dir[2] + t * (dir[0] ** 2 + dir[1] ** 2 + dir[2] ** 2);
        return sd > expected + 0.8 ? 0 : 1;
      });
      sweptVis.set(rt.id, vis);
    }
  }
  function drawSwept(frame, view, vw, vh, dpr, L, k) {
    laneVisibility(frame, view, vw, vh, dpr, L, k);
    const scr = (x, z) => { const [lx, ly] = worldToPixel(frame, L, [x, 0.5, z]);
      return [((lx / k - view.cx) * view.z + vw / 2) * dpr, ((ly / k - view.cy) * view.z + vh / 2) * dpr]; };
    const RED = 'rgba(230,0,0,0.55)', HID = 'rgba(25,30,110,0.75)';
    ctx.lineJoin = ctx.lineCap = 'round';
    for (const base of canalBases) {
      const lats = routes.filter(r => r.canal === base.id).map(r => r.lat || 0);
      const half = Math.max(0, ...lats) + 2.0;
      const P = base.points, left = [], right = [], mid = [];
      for (let i = 0; i < P.length; i++) {
        const a = P[Math.max(0, i - 1)], b = P[Math.min(P.length - 1, i + 1)];
        let tx = b[0] - a[0], tz = b[2] - a[2]; const n = Math.hypot(tx, tz) || 1; tx /= n; tz /= n;
        left.push(scr(P[i][0] - tz * half, P[i][2] + tx * half));
        right.push(scr(P[i][0] + tz * half, P[i][2] - tx * half));
        mid.push(scr(P[i][0], P[i][2]));
      }
      const vis = sweptVis.get(base.id) || [];
      const thin = 2 * half * view.z * frame.s0 * dpr < 4 * dpr;     // zoomed out: 4 px line
      for (let i = 0; i + 1 < P.length; i++) {
        const col = (vis[i] ?? 1) && (vis[i + 1] ?? 1) ? RED : HID;
        if (thin) {
          ctx.beginPath(); ctx.moveTo(...mid[i]); ctx.lineTo(...mid[i + 1]);
          ctx.strokeStyle = col; ctx.lineWidth = 4 * dpr; ctx.stroke();
        } else {
          ctx.beginPath(); ctx.moveTo(...left[i]); ctx.lineTo(...left[i + 1]); ctx.lineTo(...right[i + 1]); ctx.lineTo(...right[i]);
          ctx.closePath(); ctx.fillStyle = col; ctx.fill();
        }
      }
      if (!thin) {
        ctx.beginPath(); ctx.moveTo(...mid[0]); for (const q of mid) ctx.lineTo(...q);
        ctx.strokeStyle = 'rgba(90,0,0,0.9)'; ctx.lineWidth = 1 * dpr; ctx.stroke();
      }
    }
  }

  function drawFrame() {
    const s = getState();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (!routes || !s.frame || (!enabled && !swept)) return false;
    const { frame, view, vw, vh, dpr, L } = s;
    const k = Math.pow(2, L);
    if (swept) drawSwept(frame, view, vw, vh, dpr, L, k);   // shown even with the boats off
    if (!enabled) return swept;
    const m = view.z * frame.s0 * dpr;          // device px per metre
    let any = swept;            // keep redrawing while the lanes are shown
    const t0 = performance.now();
    drawn.length = 0; small.length = 0;
    // far boats first: sort by the anchor's level-pixel y (screen y grows towards the camera)
    const order = routes.map(rt => { const ps = pose(rt); return { rt, ps, y: worldToPixel(frame, L, ps.p)[1] }; }).sort((a, b) => a.y - b.y);
    for (const { rt, ps } of order) {
      let { p, tan, fade } = ps;
      if (fade <= 0) continue;
      const [lx, ly] = worldToPixel(frame, L, p);
      const sx = (lx / k - view.cx) * view.z + vw / 2;
      const sy = (ly / k - view.cy) * view.z + vh / 2;
      const [qx, qy] = worldToPixel(frame, L, [p[0] + tan[0], p[1], p[2] + tan[1]]);
      let spr = rt.sprite ? sprites[rt.sprite] : null;
      let w, h, sc = 1, rot = 0, sflip = false, setPick = null;
      if (rt.set) {
        // The cells are drawings of the boat at a few headings. Each one is turned to the
        // exact heading IN THE WATER PLANE: world rotation by theta, seen on screen as
        // A = J R(theta) J^-1 (J = ground -> screen). A plain screen rotation of an
        // isometric drawing does not read as a heading change: the barge looked ~20 deg
        // off its course. Pick the drawing (or its mirror) that needs the least turn.
        const a = Math.atan2(-(qy - ly), qx - lx) * 180 / Math.PI;
        const o = worldToPixel(frame, L, p), ex = worldToPixel(frame, L, [p[0] + 1, p[1], p[2]]), ez = worldToPixel(frame, L, [p[0], p[1], p[2] + 1]);
        const J = [ex[0] - o[0], ez[0] - o[0], ex[1] - o[1], ez[1] - o[1]], det = J[0] * J[3] - J[1] * J[2];
        const toWorld = (hd) => { const ux = Math.cos(hd * Math.PI / 180), uy = -Math.sin(hd * Math.PI / 180); return [(J[3] * ux - J[1] * uy) / det, (-J[2] * ux + J[0] * uy) / det]; };
        const tl = Math.hypot(tan[0], tan[1]) || 1, wm = [tan[0] / tl, tan[1] / tl];
        const theta = (c, fl) => { const wc = toWorld(fl ? 180 - c.h : c.h); return Math.atan2(wc[0] * wm[1] - wc[1] * wm[0], wc[0] * wm[0] + wc[1] * wm[1]) * 180 / Math.PI; };
        let best = null;
        for (const c of sets[rt.set]) for (const fl of [false, true]) {
          const d = theta(c, fl);
          if (!best || Math.abs(d) < Math.abs(best.d)) best = { c, fl, d };
        }
        // hysteresis: keep the drawing in use until another one fits clearly better
        if (rt.cell) {
          const cur = { c: rt.cell.c, fl: rt.cell.fl, d: theta(rt.cell.c, rt.cell.fl) };
          if (Math.abs(cur.d) <= Math.abs(best.d) + SWITCH_MARGIN && Math.abs(cur.d) <= MAX_TURN) best = cur;
        }
        rt.cell = { c: best.c, fl: best.fl };
        spr = best.c;
        lastPick[rt.id] = { a: +a.toFixed(1), h: best.c.h, flip: best.fl, d: +best.d.toFixed(1) };
        const th = best.d * Math.PI / 180, cs = Math.cos(th), sn = Math.sin(th);
        // A = J R J^-1 (screen px -> screen px); R acts on world (x, z)
        const Ji = [J[3] / det, -J[1] / det, -J[2] / det, J[0] / det];
        const R = [cs, -sn, sn, cs];
        const mul = (P, Q) => [P[0] * Q[0] + P[1] * Q[2], P[0] * Q[1] + P[1] * Q[3], P[2] * Q[0] + P[3] * Q[2], P[2] * Q[1] + P[3] * Q[3]];
        setPick = { flip: best.fl, A: mul(mul(J, R), Ji) };
        // screen length of the hull along its heading (foreshortened), in device px
        const per = Math.hypot(qx - lx, qy - ly) / (Math.hypot(tan[0], tan[1]) || 1) * (view.z / k) * dpr;
        // true size only: no minimum size, so when zoomed out (a boat under ~14 css px)
        // the boats are not drawn at all instead of being drawn oversized
        // Zoomed-out cut-off on a size that does not depend on the heading: the hull
        // length along the course is foreshortened differently on every bend, so a barge
        // near the threshold vanished and came back several times along one stretch.
        // One size per zoom (sqrt of the ground->screen area scale), with a short fade.
        const e0 = worldToPixel(frame, L, p), e1 = worldToPixel(frame, L, [p[0] + 1, p[1], p[2]]), e2 = worldToPixel(frame, L, [p[0], p[1], p[2] + 1]);
        const pxm = Math.sqrt(Math.abs((e1[0] - e0[0]) * (e2[1] - e0[1]) - (e2[0] - e0[0]) * (e1[1] - e0[1]))) * (view.z / k) * dpr;
        const realPx = SETS[rt.set].len * pxm, minPx = MIN_BOAT_CSS * dpr;
        if (realPx < minPx) { small.push(rt.id); continue; }
        fade *= Math.min(1, (realPx - minPx) / (0.25 * minPx));
        // one scale for the whole sheet (the owner drew all cells at one scale; the
        // per-cell hull length measured from each drawing varies, so a per-cell scale
        // made the boat grow and shrink at every switch)
        sc = setScale(rt.set, frame, L, p, view.z / k * dpr);
        const A = setPick.A, t2 = A[0] ** 2 + A[1] ** 2 + A[2] ** 2 + A[3] ** 2, dA = A[0] * A[3] - A[1] * A[2];
        const stretch = Math.sqrt((t2 + Math.sqrt(Math.max(0, t2 * t2 - 4 * dA * dA))) / 2);   // largest singular value
        const side = Math.ceil(Math.hypot(spr.img.width, spr.img.height) * sc * Math.max(1, stretch)) + 4;
        w = h = side;
      } else if (spr) {
        // true size, but never shorter than MIN_CSS css px on screen (overview zooms
        // would otherwise shrink an 11 m boat to a few pixels)
        const MIN_CSS = rt.kind === 'rowboat' ? 10 : 16;
        sc = Math.max(BOAT_KINDS[rt.sprite] * m, MIN_CSS * dpr) / spr.axisPx;
        const side = Math.ceil(Math.hypot(spr.img.width, spr.img.height) * sc) + 4;
        w = h = side;
      } else {
        const [wm, hm] = SIZE[rt.id];
        w = Math.ceil(wm * m) + 4; h = Math.ceil(hm * m) + 4;
      }
      if (sx * dpr < -w || sx * dpr > vw * dpr + w || sy * dpr < -h || sy * dpr > vh * dpr + h) continue;
      any = true;
      // Painted boats: occlusion by the depth tile where one covers the boat;
      // elsewhere (no depth tile, or overview levels L<3) by the painted map
      // itself: a sprite pixel shows only over water-coloured screen pixels
      // (dilated 2 px), so the boat never lands on a roof or a bridge deck.
      let depthOk = false;
      if (spr && L >= 3 && depthMeta) {
        const atx = Math.floor(lx / TILE), aty = Math.floor(ly / TILE);
        ensureDepth(L, atx, aty);
        depthOk = depthCache.get(depthTileKey(L, atx, aty)).state === 'ok';
      }
      // screen heading for the flip
      const flip = (qx - lx) < 0;
      // Work resolution: never finer than the sprite drawing itself (zoomed in, a boat box
      // is 1000+ device px while the drawing has ~250; all masks and depth tests ran per
      // device pixel and the map stalled). W x H = device box, w x h = work box, f = w / W.
      const W = w, H = h;
      const f = spr ? Math.min(1, (Math.ceil(Math.hypot(spr.img.width, spr.img.height)) + 4) / W) : 1;
      w = Math.max(1, Math.round(W * f)); h = Math.max(1, Math.round(H * f));
      tmp.width = w; tmp.height = h;
      tmpCtx.setTransform(1, 0, 0, 1, 0, 0);
      tmpCtx.clearRect(0, 0, w, h);
      tmpCtx.save();
      let gx0, gy0;
      if (spr) {
        // Align the hull's long axis with the canal on screen: pick the mirror whose
        // diagonal matches, then rotate the small remainder (clamped). Bow direction
        // follows the heading where the mirror allows it.
        if (setPick) { sflip = setPick.flip; rot = 0; } else {
        const a = Math.atan2(qy - ly, qx - lx);
        const wrap = (v) => { while (v > Math.PI / 2) v -= Math.PI; while (v < -Math.PI / 2) v += Math.PI; return v; };
        const dA = wrap(a - spr.ang), dB = wrap(a - (Math.PI - spr.ang));
        sflip = Math.abs(dB) < Math.abs(dA);
        rot = sflip ? dB : dA;   // full alignment with the canal on screen
        }
        tmpCtx.translate(w / 2, h / 2);
        if (setPick) { const A = setPick.A; tmpCtx.transform(A[0], A[2], A[1], A[3], 0, 0); } else tmpCtx.rotate(rot);
        if (sflip) tmpCtx.scale(-1, 1);
        tmpCtx.scale(sc * f, sc * f);
        tmpCtx.drawImage(spr.img, -spr.mx, -spr.my);
        gx0 = Math.round(sx * dpr - W / 2); gy0 = Math.round(sy * dpr - H / 2);
      } else {
        tmpCtx.translate(w / 2, h - 2);
        if (flip) tmpCtx.scale(-1, 1);
        SHAPES[rt.id](tmpCtx, m);
        gx0 = Math.round(sx * dpr - W / 2); gy0 = Math.round(sy * dpr - H + 2);
      }
      tmpCtx.restore();
      const img = tmpCtx.getImageData(0, 0, w, h);
      const opaque = new Uint8Array(w * h);
      for (let i = 0; i < w * h; i++) opaque[i] = img.data[i * 4 + 3] > 0 ? 1 : 0;
      if (spr) {
        // last guard: drop a boat with hardly any painted water around it (with a depth
        // tile too: where the 3D scene has open water but the painting has houses, the
        // depth test alone would show the boat on the roofs). Partial cover (bridge
        // arch, quay) is clipped per pixel below, so a boat still slides under an arch.
        // Earlier: drop a boat with hardly any water
        // around it; partial cover (bridge arch, quay) is clipped per pixel below,
        // so a boat slides under an arch instead of vanishing whole.
        // was: the painted map around the waterline must be mostly water
        // (a boat on a quay, roof or bank is dropped whatever the route says).
        // Under a bridge or behind a house the anchor is covered anyway, so the
        // boat is hidden there too.
        const base = opts.baseCanvas || document.getElementById('view');
        // whole hull (radius ~0.6 of its length), so a boat half under a bridge still has
        // open water around it; the share fades the boat out instead of a hard cut, and
        // the per-pixel occlusion below hides the covered part gradually
        const rr = Math.max(3, Math.round(0.6 * spr.axisPx * sc));
        const ax = Math.round(sx * dpr), ay = Math.round(sy * dpr);
        const bx0 = Math.max(0, ax - rr), by0 = Math.max(0, ay - rr);
        const bw = Math.min(base.width, ax + rr) - bx0, bh = Math.min(base.height, ay + rr) - by0;
        if (bw > 0 && bh > 0) {
          const rb = readBase(base, bx0, by0, bw, bh, f), bd = rb.d, cx = (ax - bx0) * f, cy = (ay - by0) * f, r2 = (rr * f) ** 2;
          let n = 0, wn = 0;
          for (let y = 0; y < rb.th; y++) for (let x = 0; x < rb.tw; x++) {
            if ((x + 0.5 - cx) ** 2 + (y + 0.5 - cy) ** 2 > r2) continue;
            const o = (y * rb.tw + x) * 4, r = bd[o], g = bd[o + 1], b = bd[o + 2];
            n++; if (isWater(r, g, b)) wn++;
          }
          if (n) {
            const thr = depthOk ? GUARD_DEPTH : GUARD_NODEPTH;
            const g = Math.max(0, Math.min(1, (wn / n - thr) / 0.15));
            if (!dbg.noGuard) { if (g <= 0) continue; fade *= g; }
          }
        }
      }
      // Per-pixel occlusion. The painted map is what the viewer sees, so a sprite
      // pixel over painted water is never hidden (the 3D depth can disagree with the
      // painting: trees, rebuilt quays). Elsewhere the depth tile decides; without
      // one, a non-water pixel hides the boat.
      const depthNearer = (gx, gy) => {   // device px -> is the scene nearer than the water plane?
        const px = ((gx / dpr - vw / 2) / view.z + view.cx) * k, py = ((gy / dpr - vh / 2) / view.z + view.cy) * k;
        const sd = sceneDepth(L, px, py); const dir = frame.d, C = frame.C;
        if (sd === null || Math.abs(dir[1]) < 1e-6) return false;
        const P0 = pixelToWorld(frame, L, px, py), tPl = (p[1] - P0[1]) / dir[1];
        const ex = (P0[0] - C[0]) * dir[0] + (P0[1] - C[1]) * dir[1] + (P0[2] - C[2]) * dir[2] + tPl * (dir[0] ** 2 + dir[1] ** 2 + dir[2] ** 2);
        return sd > ex + 0.8;
      };
      let dil = null, occ = null;
      if (spr) {
        const base = opts.baseCanvas || document.getElementById('view');
        const bx0 = Math.max(0, gx0), by0 = Math.max(0, gy0);
        const bw = Math.min(base.width, gx0 + w) - bx0, bh = Math.min(base.height, gy0 + h) - by0;
        const wat = new Uint8Array(w * h), front = new Uint8Array(w * h);
        if (bw > 0 && bh > 0) {
          const rb = readBase(base, bx0, by0, bw, bh, f), bd = rb.d;
          const ox = Math.round((bx0 - gx0) * f), oy = Math.round((by0 - gy0) * f);
          for (let y = 0; y < rb.th; y++) for (let x = 0; x < rb.tw; x++) {
            const o = (y * rb.tw + x) * 4, r = bd[o], g = bd[o + 1], b = bd[o + 2];
            const xx = x + ox, yy = y + oy; if (xx < 0 || yy < 0 || xx >= w || yy >= h) continue;
            const ii = yy * w + xx;
            if (isWater(r, g, b) || isReflection(r, g, b)) wat[ii] = 1;
            else if (g < r + 10) front[ii] = 1;   // warm / grey paint: deck, railing, quay (green = trees, reflections)
          }
        }
        // 1 css px only: a wider dilation let the hull paint over thin railing bars
        // (the railing has to stay a lattice in front of a boat behind it)
        const R = Math.max(1, Math.round(0.5 * dpr * f)), tmpM = new Uint8Array(w * h);
        dil = new Uint8Array(w * h);
        for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
          let v = 0; for (let d = -R; d <= R && !v; d++) { const xx = x + d; if (xx >= 0 && xx < w) v = wat[y * w + xx]; }
          tmpM[y * w + x] = v;
        }
        for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
          let v = 0; for (let d = -R; d <= R && !v; d++) { const yy = y + d; if (yy >= 0 && yy < h) v = tmpM[yy * w + x]; }
          dil[y * w + x] = v;
        }
        occ = { nodepth: 0, column: 0, front: 0, depth: 0, wat: 0, dil, watArr: wat, w, h, W, H, f: +f.toFixed(3) };
        for (let i = 0; i < w * h; i++) if (img.data[i * 4 + 3] > 40 && wat[i]) occ.wat++;
        // (braces: an 'else' after a one-line for/if bound to the inner if, so the column
        // and front rules ran once per water pixel without depth and never with depth)
        if (!depthOk) {
          for (let i = 0; i < w * h; i++) if (!dil[i]) { if (img.data[i * 4 + 3]) occ.nodepth++; img.data[i * 4 + 3] = 0; }
          // no 3D depth here (most of the Singel): the dilation swallows thin railing bars,
          // so the hull painted over a railing in front of it. Below the anchor (the side
          // nearer the camera) the bars hide the hull as in the depth branch.
          if (!dbg.noFront) for (let y = (h >> 1) + 1; y < h; y++) for (let x = 0; x < w; x++) {
            const i = y * w + x;
            if (front[i] && !wat[i]) { if (img.data[i * 4 + 3]) occ.front++; img.data[i * 4 + 3] = 0; }
          }
        } else {
          // The 3D depth and the painting disagree on bridges and quays (a boat showed
          // on top of a painted bridge deck). Per column: if the hull's lowest pixel (its
          // waterline) is not over painted water, something in front covers it (bridge
          // deck, near quay), so in that column only pixels over painted water stay.
          // Where the waterline is on water, the cabin may still rise over the far quay.
          // Only when the 3D depth also has something nearer there: a painted reflection
          // (a tree's green mirror image in the water) is not water-coloured but covers
          // nothing, and the boat sailed 'under' it.
          for (let x = 0; x < w; x++) {
            let yb = -1;
            for (let y = h - 1; y >= 0; y--) if (img.data[(y * w + x) * 4 + 3] > 40) { yb = y; break; }
            if (dbg.noColumn || yb < 0 || dil[yb * w + x] || !depthNearer(gx0 + (x + 0.5) / f, gy0 + (yb + 0.5) / f)) continue;
            for (let y = 0; y <= yb; y++) if (!dil[y * w + x]) { if (img.data[(y * w + x) * 4 + 3]) occ.column++; img.data[(y * w + x) * 4 + 3] = 0; }
          }
          // Below the hull's middle (the sprite anchor, at the box centre) any warm/grey
          // painted pixel is in front of the boat: a far bridge railing or deck edge the
          // boat sails behind, the near quay. The 3D model has no railings, so the hull was
          // painted over the bars; now the railing stays a lattice in front of it.
          if (!dbg.noFront) for (let y = (h >> 1) + 1; y < h; y++) for (let x = 0; x < w; x++) {
            const i = y * w + x; if (front[i] && !wat[i]) { if (img.data[i * 4 + 3]) occ.front++; img.data[i * 4 + 3] = 0; }
          }
        }
      }
      if ((!spr || depthOk) && L >= 3 && depthMeta) {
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
            const gx = gx0 + (x + 0.5) / f, gy = gy0 + (y + 0.5) / f;
            const px = ((gx / dpr - vw / 2) / view.z + view.cx) * k;
            const py = ((gy / dpr - vh / 2) / view.z + view.cy) * k;
            const sd = sceneDepth(L, px, py);
            if (sd === null || Math.abs(dir[1]) < 1e-6) continue;
            const P0 = pixelToWorld(frame, L, px, py);
            const tPl = (planeY - P0[1]) / dir[1];
            const expected = (P0[0] - C[0]) * dir[0] + (P0[1] - C[1]) * dir[1] + (P0[2] - C[2]) * dir[2]
                           + tPl * (dir[0] * dir[0] + dir[1] * dir[1] + dir[2] * dir[2]);
            // frame.d points from the scene towards the camera, so a LARGER value is
            // NEARER (checked: Maartensbrug deck reads ~4.6 m above the water plane
            // behind it). The old '<' test never hid anything.
            if (!dbg.noDepth && sd > expected + 0.8 && !(dil && dil[y * w + x])) { if (occ) occ.depth++; img.data[o + 3] = 0; }
          }
        }
        // make sure every depth tile under the sprite is requested
        const px0 = ((gx0 / dpr - vw / 2) / view.z + view.cx) * k;
        const py0 = ((gy0 / dpr - vh / 2) / view.z + view.cy) * k;
        const px1 = px0 + (W / dpr) * (k / view.z);
        const py1 = py0 + (H / dpr) * (k / view.z);
        for (let ty = Math.floor(py0 / TILE); ty <= Math.floor(py1 / TILE); ty++) {
          for (let tx = Math.floor(px0 / TILE); tx <= Math.floor(px1 / TILE); tx++) ensureDepth(L, tx, ty);
        }
      }
      if (spr) {
        // a boat with only a sliver left (deep under a bridge, behind a corner)
        // reads as a speck on the water: hide it until a fifth of it shows
        let tot = 0, vis = 0;
        for (let i = 3; i < img.data.length; i += 4) { if (opaque[i >> 2]) { tot++; if (img.data[i] > 0) vis++; } }
        if (occ) {
          let visNon = 0; for (let i = 0; i < w * h; i++) if (opaque[i] && img.data[i * 4 + 3] > 0 && !occ.watArr[i]) visNon++;
          // QA: drawn hull axis (principal axis of the opaque sprite, screen deg, y up, mod 180)
          let ax = null;
          if (dbg.axis) {
            let n = 0, mx = 0, my = 0, xx = 0, yy = 0, xy = 0;
            for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (opaque[y * w + x]) { n++; mx += x; my += y; xx += x * x; yy += y * y; xy += x * y; }
            if (n) { mx /= n; my /= n; const cxx = xx / n - mx * mx, cyy = yy / n - my * my, cxy = xy / n - mx * my; ax = ((Math.atan2(-2 * cxy, cxx - cyy) / 2) * 180 / Math.PI + 180) % 180; }
          }
          const { dil: _d, watArr: _w, ...o } = occ; lastOcc[rt.id] = { tot, vis, visNon, ...o, depthOk, ax };
        }
        // fade out over 25%..5% visible instead of popping off at 20%
        if (tot) { fade *= Math.max(0, Math.min(1, (vis / tot - 0.05) / 0.2)); if (fade <= 0) continue; }
      }
      tmpCtx.putImageData(img, 0, 0);
      ctx.globalAlpha = fade;
      ctx.drawImage(tmp, 0, 0, w, h, gx0, gy0, W, H);
      drawn.push(rt.id);
      ctx.globalAlpha = 1;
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
      // Phones: while zooming or pinching, the boat layer stays paused (its redraw was the
      // judder); it is redrawn at rest, when the viewer's 160 ms settle timer ends the gesture.
      if (!getState().zooming) {
        const any = drawFrame();
        if (!any) { running = false; return; }   // nothing on screen: idle 0
      }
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
    // Not during a phone zoom/pinch: the resize that starts a gesture would redraw the boats for nothing.
    if ((running || paused) && !getState().zooming) drawFrame();
  }
  return {
    loadRoutes, loadDepthMeta, start, resize,
    setEnabled: (v) => { enabled = !!v; if (enabled) start(); else drawFrame(); },
    isEnabled: () => enabled,
    redraw: () => { drawFrame(); },
    qa: {
      pause: (v = true) => { paused = v; if (v) { if (raf) cancelAnimationFrame(raf); raf = 0; running = false; } else start(); },
      setT: (v) => { t = v; drawFrame(); },
      setDistance: (id, d) => { manual[id] = d; drawFrame(); },
      // QA: scene depth vs the water-plane depth under a css screen point
      probe: (cssX, cssY, planeY = 0.5) => {
        const { frame, view, vw, vh, L } = getState(); const k = Math.pow(2, L);
        const px = ((cssX - vw / 2) / view.z + view.cx) * k, py = ((cssY - vh / 2) / view.z + view.cy) * k;
        const sd = sceneDepth(L, px, py); const dir = frame.d, C = frame.C;
        const P0 = pixelToWorld(frame, L, px, py); const tPl = (planeY - P0[1]) / dir[1];
        const expected = (P0[0] - C[0]) * dir[0] + (P0[1] - C[1]) * dir[1] + (P0[2] - C[2]) * dir[2] + tPl * (dir[0] ** 2 + dir[1] ** 2 + dir[2] ** 2);
        return { L, sd, expected, P0 };
      },
      picks: () => ({ ...lastPick }),
      drawnIds: () => drawn.slice(),
      smallIds: () => small.slice(),
      occ: () => JSON.parse(JSON.stringify(lastOcc)),
      debug: (o) => { Object.assign(dbg, o); drawFrame(); return { ...dbg }; },
      // world positions of all boats now (QA: spacing / meeting checks)
      meet: () => (canalBases || []).map(b => ({ id: b.id, margin: b.meetMargin, oneWay: !!b.oneWay })),
      poses: () => (routes || []).filter(r => r.set || r.sprite).map(r => { const q = pose(r); return { id: r.id, canal: r.canal, set: r.set, rev: !!r.rev, p: q.p, tan: q.tan, fade: q.fade }; }),
      setSwept: (v) => { swept = !!v; drawFrame(); }, isSwept: () => swept,
      // css px on screen <-> world point on the water plane (comments use these)
      screenToWorld: (cssX, cssY, planeY = 0.5) => {
        const { frame, view, vw, vh, L } = getState(); const k = Math.pow(2, L);
        const px = ((cssX - vw / 2) / view.z + view.cx) * k, py = ((cssY - vh / 2) / view.z + view.cy) * k;
        const P0 = pixelToWorld(frame, L, px, py), d = frame.d, t = (planeY - P0[1]) / d[1];
        return [P0[0] + d[0] * t, planeY, P0[2] + d[2] * t];
      },
      worldToScreen: (p) => {
        const { frame, view, vw, vh, L } = getState(); const k = Math.pow(2, L);
        const [lx, ly] = worldToPixel(frame, L, p);
        return [(lx / k - view.cx) * view.z + vw / 2, (ly / k - view.cy) * view.z + vh / 2];
      },
      clearManual: () => { for (const k of Object.keys(manual)) delete manual[k]; },
      stats: () => ({
        draws, avgFrameMs: frameN ? +(frameMs / frameN).toFixed(2) : 0,
        running, paused, t: +t.toFixed(2), ids: (routes || []).map(r => r.id),
        depthTiles: [...depthCache.values()].filter(e => e.state === 'ok').length,
      }),
    },
  };
}
