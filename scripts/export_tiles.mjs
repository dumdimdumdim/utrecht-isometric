// T1 tile export: Playwright opens export.html (same scene modules as main.js,
// no UI / no life / no animation), renders every pyramid tile through
// camera.setViewOffset with a 16 px field, crops to 512 px and saves WebP q85.
// Levels 0..3 cover the whole boundary frame; levels 4..5 only the pilot+Dom
// bbox (from public/data/pilot.json). Writes public/tiles/manifest.json.
//
// Usage: node scripts/export_tiles.mjs [url] [outDir] [--check N] [--skip-color]
//   url     default http://localhost:8801/export.html
//   outDir  default public/tiles
//   --check N  re-render N random tiles and compare pixel-for-pixel with the
//              saved files (determinism acceptance).
//   --skip-color  reuse existing colour tiles; export only depth/ID/cards (T1b).
// T1b aux layers (lossless PNG, same grid + 16 px field):
//   depth/  metres along the camera axis in RGB 24 bit — pilot bbox, levels 3-5
//   id/     building meta index + 1 in RGB 24 bit — levels 2-3 full, 4-5 bbox
//   cards.json  compact building card fields (loaded by the viewer on first click)
// If the url is not reachable and points at localhost:8801, the script starts
// scripts/serve.py itself and stops it on exit.

import { chromium } from 'playwright';
import fs from 'fs';
import path from 'path';
import { spawn } from 'child_process';
import { fileURLToPath } from 'url';
import { levelDims, tilesForBox } from '../src/export/tiles.js';

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const args = process.argv.slice(2);
const checkIdx = args.indexOf('--check');
const CHECK = checkIdx >= 0 ? +(args[checkIdx + 1] || 5) : 0;
const SKIP_COLOR = args.includes('--skip-color');
const pos = args.filter((a, i) => !a.startsWith('--') && !(checkIdx >= 0 && i === checkIdx + 1));
const URL_ = pos[0] || 'http://localhost:8801/export.html';
const OUT = path.resolve(ROOT, pos[1] || 'public/tiles');

async function reachable(url) {
  try { const r = await fetch(url, { signal: AbortSignal.timeout(1500) }); return r.ok; } catch (e) { return false; }
}

let server = null;
if (!(await reachable(URL_)) && /localhost:8801\//.test(URL_)) {
  server = spawn('python3', ['scripts/serve.py', '8801'], { cwd: ROOT, stdio: 'ignore' });
  for (let i = 0; i < 40 && !(await reachable(URL_)); i++) await new Promise(r => setTimeout(r, 250));
  if (!(await reachable(URL_))) { console.error('server did not start on 8801'); process.exit(1); }
}

const browser = await chromium.launch();
let exitCode = 0;
try {
  const page = await browser.newPage({ viewport: { width: 600, height: 600 } });
  page.on('pageerror', (e) => console.error('pageerror:', e.message));
  await page.goto(URL_, { waitUntil: 'commit' });
  await page.waitForFunction(() => window.__EXPORT_READY === true || window.__EXPORT_ERROR, null, { timeout: 240000 });
  const err = await page.evaluate(() => window.__EXPORT_ERROR || null);
  if (err) throw new Error('export page failed: ' + err);

  const { frame, detailBox, depthRange, plan, cards } = await page.evaluate(() => ({
    frame: window.__EXPORT.frame, detailBox: window.__EXPORT.detailBox,
    depthRange: window.__EXPORT.depthRange, plan: window.__EXPORT.plan(),
    cards: window.__EXPORT.cards(),
  }));
  fs.mkdirSync(OUT, { recursive: true });
  // T1b aux plans: depth = pilot bbox at levels 3..5; ID = full grid at 2..3,
  // pilot bbox at 4..5 (same coverage as the colour tiles there).
  const depthLevels = {};
  for (let L = 3; L <= 5; L++) depthLevels[L] = { tiles: tilesForBox(frame, L, detailBox) };
  const idLevels = {};
  for (let L = 2; L <= 5; L++) {
    const d = levelDims(frame, L);
    idLevels[L] = L < 4 ? { full: true, ntx: d.ntx, nty: d.nty } : { tiles: tilesForBox(frame, L, detailBox) };
  }
  const manifest = {
    frame, detailBox, tile: 512, field: 16, quality: 0.85,
    maxLevel: plan.levels.length - 1,
    // restricted levels carry an explicit tile list so the viewer never requests
    // tiles that were not exported (levels 4..5 cover only the detail bbox)
    levels: plan.levels.map(lv => lv.full ? lv : {
      ...lv, tiles: plan.tiles.filter(t => t.L === lv.L).map(t => [t.tx, t.ty]),
    }),
    depth: { min: depthRange.min, max: depthRange.max, levels: depthLevels },
    id: { levels: idLevels },
  };
  fs.writeFileSync(path.join(OUT, 'manifest.json'), JSON.stringify(manifest));
  fs.writeFileSync(path.join(OUT, 'cards.json'), JSON.stringify(cards));

  const t0 = Date.now();
  let bytes = 0;
  if (!SKIP_COLOR) {
    for (let i = 0; i < plan.tiles.length; i++) {
      const t = plan.tiles[i];
      const dataUrl = await page.evaluate(({ L, tx, ty }) => window.__EXPORT.renderTile(L, tx, ty), t);
      const buf = Buffer.from(dataUrl.slice(dataUrl.indexOf(',') + 1), 'base64');
      const file = path.join(OUT, t.name);
      fs.mkdirSync(path.dirname(file), { recursive: true });
      fs.writeFileSync(file, buf);
      bytes += buf.length;
      if ((i + 1) % 40 === 0 || i === plan.tiles.length - 1) {
        console.log(`${i + 1}/${plan.tiles.length} tiles, ${(bytes / 1048576).toFixed(1)} MiB, ${((Date.now() - t0) / 1000).toFixed(0)} s`);
      }
    }
    console.log(`exported ${plan.tiles.length} colour tiles (${(bytes / 1048576).toFixed(1)} MiB)`);
  }
  // lossless aux layers (PNG): depth + building ID
  const auxJobs = [];
  for (const [L, lv] of Object.entries(depthLevels)) for (const [tx, ty] of lv.tiles) auxJobs.push({ kind: 'depth', L: +L, tx, ty });
  for (const [L, lv] of Object.entries(idLevels)) {
    if (lv.full) { for (let ty = 0; ty < lv.nty; ty++) for (let tx = 0; tx < lv.ntx; tx++) auxJobs.push({ kind: 'id', L: +L, tx, ty }); }
    else for (const [tx, ty] of lv.tiles) auxJobs.push({ kind: 'id', L: +L, tx, ty });
  }
  let auxBytes = 0;
  for (let i = 0; i < auxJobs.length; i++) {
    const t = auxJobs[i];
    const dataUrl = await page.evaluate(({ kind, L, tx, ty }) =>
      (kind === 'depth' ? window.__EXPORT.renderDepth(L, tx, ty) : window.__EXPORT.renderId(L, tx, ty)), t);
    const buf = Buffer.from(dataUrl.slice(dataUrl.indexOf(',') + 1), 'base64');
    const file = path.join(OUT, t.kind, String(t.L), `${t.tx}_${t.ty}.png`);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, buf);
    auxBytes += buf.length;
    if ((i + 1) % 60 === 0 || i === auxJobs.length - 1) {
      console.log(`aux ${i + 1}/${auxJobs.length} (depth+id), ${(auxBytes / 1048576).toFixed(1)} MiB, ${((Date.now() - t0) / 1000).toFixed(0)} s`);
    }
  }
  console.log(`exported ${auxJobs.length} aux tiles + cards.json -> ${OUT} (${(auxBytes / 1048576).toFixed(1)} MiB, ${((Date.now() - t0) / 1000).toFixed(0)} s total)`);

  if (CHECK > 0) {
    // Determinism acceptance: re-render N random tiles, decode the saved WebP
    // and compare every RGBA channel. Must be pixel-identical.
    const picks = [];
    const used = new Set();
    while (picks.length < Math.min(CHECK, plan.tiles.length)) {
      const i = Math.floor(Math.random() * plan.tiles.length);
      if (used.has(i)) continue;
      used.add(i); picks.push(plan.tiles[i]);
    }
    let allOk = true;
    for (const t of picks) {
      const b64 = fs.readFileSync(path.join(OUT, t.name)).toString('base64');
      const res = await page.evaluate(async ({ L, tx, ty, b64 }) => {
        // Re-EXPORT: render + WebP-encode again, then decode BOTH the saved and
        // the fresh file through the same lossy pipeline and compare pixels.
        // (Raw render pixels vs lossy-decoded pixels would always differ.)
        const freshUrl = window.__EXPORT.renderTile(L, tx, ty);
        const decode = async (src) => {
          const img = new Image();
          img.src = src;
          await img.decode();
          const cv = document.createElement('canvas');
          cv.width = img.width; cv.height = img.height;
          const cx = cv.getContext('2d', { willReadFrequently: true });
          cx.drawImage(img, 0, 0);
          return cx.getImageData(0, 0, cv.width, cv.height).data;
        };
        const fresh = await decode(freshUrl);
        const saved = await decode('data:image/webp;base64,' + b64);
        let diff = 0, maxAbs = 0;
        for (let i = 0; i < fresh.length; i++) {
          const d = Math.abs(fresh[i] - saved[i]);
          if (d > 0) { diff++; if (d > maxAbs) maxAbs = d; }
        }
        return { diff, maxAbs, n: fresh.length };
      }, { ...t, b64 });
      const ok = res.diff === 0;
      allOk = allOk && ok;
      console.log(`check ${t.name}: ${ok ? 'IDENTICAL' : `DIFF ${res.diff}/${res.n} max ${res.maxAbs}`}`);
    }
    if (!allOk) exitCode = 1;
  }
} catch (e) {
  console.error(e);
  exitCode = 1;
} finally {
  await browser.close();
  if (server) server.kill();
}
process.exit(exitCode);
