// Acceptance frames for the base reference: clean no-UI shots at 1280x720
// (DPR 2) for overview/pilot/dom, plus the same three at 390x844 WITH UI to
// show how much screen the panels occupy. Uses __APP.hideUI/snapView only.
//
// Usage: node scripts/capture_views.mjs <url> <outdir> [mode]
//   mode 'app' (default): the live three.js app (unchanged T0 behaviour).
//   mode 'viewer' (T1): the tile viewer — overview at both widths, max zoom at
//     Oudegracht/Domplein, 4 tile-seam crops (levels 2 and 4), mobile UI coverage.
// Also writes <outdir>/ui-coverage.json (mobile panel occupancy metrics).

import { chromium } from 'playwright';
import fs from 'fs';
import path from 'path';
import { frameFromManifest, worldToPixel, levelDims, TILE } from '../src/export/tiles.js';

const [url, outDir, mode = 'app'] = process.argv.slice(2);
if (!url || !outDir) { console.error('usage: capture_views.mjs <url> <outdir> [app|viewer]'); process.exit(2); }
fs.mkdirSync(outDir, { recursive: true });
const VIEWS = ['overview', 'pilot', 'dom'];

async function openLoaded(browser, width, height, dpr) {
  const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: dpr });
  const page = await context.newPage();
  await page.goto(url, { waitUntil: 'commit' });
  await page.waitForFunction(() => window.__READY === true, null, { timeout: 60000 });
  await page.waitForFunction(
    () => window.__APP && window.__APP.stats().cellsLoaded >= 64, null, { timeout: 120000 });
  return { context, page };
}

// Union coverage of visible fixed UI rectangles over the pixel grid.
const COVERAGE = (ids = ['top', 'layersPanel', 'infoPanel', 'help', 'buildbadge']) => {
  const w = innerWidth, h = innerHeight;
  const rects = ids.map((id) => {
    const el = document.getElementById(id);
    if (!el) return null;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity === 0) return null;
    const r = el.getBoundingClientRect();
    return { id, x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) };
  }).filter(Boolean);
  const covered = new Uint8Array(w * h);
  for (const r of rects) {
    for (let y = Math.max(0, r.y); y < Math.min(h, r.y + r.h); y += 1) {
      for (let x = Math.max(0, r.x); x < Math.min(w, r.x + r.w); x += 1) covered[y * w + x] = 1;
    }
  }
  let area = 0; const rows = new Set();
  for (let y = 0; y < h; y += 1) {
    let rowHit = false;
    for (let x = 0; x < w; x += 1) if (covered[y * w + x]) { area += 1; rowHit = true; }
    if (rowHit) rows.add(y);
  }
  const top = rects.find((r) => r.id === 'top');
  return {
    screen: [w, h],
    rects,
    panelAreaFrac: +(area / (w * h)).toFixed(4),
    coveredRowsFrac: +(rows.size / h).toFixed(4),
    topBarHeightFrac: top ? +(top.h / h).toFixed(4) : null,
  };
};

const browser = await chromium.launch();
try {
  if (mode === 'viewer') {
    // ---- T1 tile viewer acceptance frames ----
    const settle = async (page) => {
      await page.waitForTimeout(200);
      await page.waitForFunction(() => window.__VIEWER.stats().pending === 0, null, { timeout: 30000 });
      await page.waitForTimeout(120);
    };
    const openViewer = async (width, height, dpr) => {
      const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: dpr });
      const page = await context.newPage();
      await page.goto(url, { waitUntil: 'commit' });
      await page.waitForFunction(() => window.__READY === true || window.__VIEWER_ERROR, null, { timeout: 60000 });
      const err = await page.evaluate(() => window.__VIEWER_ERROR || null);
      if (err) throw new Error('viewer failed: ' + err);
      await settle(page);
      return { context, page };
    };
    const desktop = await openViewer(1280, 720, 2);
    const page = desktop.page;
    await page.screenshot({ path: path.join(outDir, 'overview-1280x720.png') });
    console.log(path.join(outDir, 'overview-1280x720.png'));
    for (const [name, x, z] of [['oudegracht', 6.5, -211], ['domplein', 97.5, -175]]) {
      await page.evaluate(([x, z]) => window.__VIEWER.setViewWorld(x, z, 32), [x, z]);
      await settle(page);
      const file = path.join(outDir, `${name}-max-1280x720.png`);
      await page.screenshot({ path: file });
      console.log(file);
    }
    // Tile-seam crops: centre the view exactly on a tile boundary at the level's
    // native zoom and crop 280x280 around screen centre. A visible seam would
    // show as a straight line through the crop.
    const man = await page.evaluate(() => window.__VIEWER.manifest());
    const frame = frameFromManifest(man.frame);
    const cityC = frame.C;
    const detailC = [(man.detailBox.x0 + man.detailBox.x1) / 2, 0, (man.detailBox.z0 + man.detailBox.z1) / 2];
    const shots = [
      ['seam-l2-vertical', 2, 2, true, cityC],
      ['seam-l2-horizontal', 2, 2, false, cityC],
      ['seam-l4-vertical', 4, 8, true, detailC],
      ['seam-l4-horizontal', 4, 8, false, detailC],
    ];
    for (const [name, L, z, vertical, wc] of shots) {
      const [px, py] = worldToPixel(frame, L, wc);
      const k = Math.round((vertical ? px : py) / TILE);
      const b = (k * TILE) / 2 ** L;
      const [dcx, dcy] = worldToPixel(frame, 0, wc);
      await page.evaluate(([cx, cy, zz]) => window.__VIEWER.setViewL0(cx, cy, zz),
        [vertical ? b : dcx, vertical ? dcy : b, z]);
      await settle(page);
      const file = path.join(outDir, name + '.png');
      await page.screenshot({ path: file, clip: { x: 640 - 140, y: 360 - 140, width: 280, height: 280 } });
      console.log(file);
    }
    await desktop.context.close();

    const mob = await openViewer(390, 844, 3);
    await mob.page.screenshot({ path: path.join(outDir, 'overview-390x844.png') });
    console.log(path.join(outDir, 'overview-390x844.png'));
    const cov = await mob.page.evaluate(COVERAGE, ['controls', 'attr']);
    const ctrl = cov.rects.find(r => r.id === 'controls');
    cov.controlsHeightFrac = ctrl ? +(ctrl.h / 844).toFixed(4) : null;
    await mob.page.evaluate(() => window.__VIEWER.setViewWorld(6.5, -211, 32));
    await settle(mob.page);
    await mob.page.screenshot({ path: path.join(outDir, 'oudegracht-max-390x844.png') });
    console.log(path.join(outDir, 'oudegracht-max-390x844.png'));
    fs.writeFileSync(path.join(outDir, 'ui-coverage.json'), JSON.stringify({ viewer: cov }, null, 1));
    console.log(path.join(outDir, 'ui-coverage.json'));
    await mob.context.close();
  } else {
  // Desktop, clean frames (UI hidden).
  const { context, page } = await openLoaded(browser, 1280, 720, 2);
  await page.evaluate(() => window.__APP.hideUI(true));
  for (const v of VIEWS) {
    await page.evaluate((k) => window.__APP.snapView(k), v);
    await page.waitForTimeout(600); // let shadow refresh + final frame land
    const file = path.join(outDir, `r12-${v}-1280x720.png`);
    await page.screenshot({ path: file });
    console.log(file);
  }
  await context.close();

  // Mobile, UI visible (measure how much it occupies).
  const mob = await openLoaded(browser, 390, 844, 2);
  const coverage = {};
  for (const v of VIEWS) {
    await mob.page.evaluate((k) => window.__APP.snapView(k), v);
    await mob.page.waitForTimeout(600);
    coverage[v] = await mob.page.evaluate(COVERAGE);
    const file = path.join(outDir, `r12-${v}-390x844.png`);
    await mob.page.screenshot({ path: file });
    console.log(file);
  }
  fs.writeFileSync(path.join(outDir, 'ui-coverage.json'), JSON.stringify(coverage, null, 1));
  console.log(path.join(outDir, 'ui-coverage.json'));
  await mob.context.close();
  }
} finally {
  await browser.close();
}
