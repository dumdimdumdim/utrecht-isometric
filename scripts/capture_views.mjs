// Acceptance frames for the base reference: clean no-UI shots at 1280x720
// (DPR 2) for overview/pilot/dom, plus the same three at 390x844 WITH UI to
// show how much screen the panels occupy. Uses __APP.hideUI/snapView only.
//
// Usage: node scripts/capture_views.mjs <url> <outdir>
// Also writes <outdir>/ui-coverage.json (mobile panel occupancy metrics).

import { chromium } from 'playwright';
import fs from 'fs';
import path from 'path';

const [url, outDir] = process.argv.slice(2);
if (!url || !outDir) { console.error('usage: capture_views.mjs <url> <outdir>'); process.exit(2); }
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
const COVERAGE = () => {
  const w = innerWidth, h = innerHeight;
  const ids = ['top', 'layersPanel', 'infoPanel', 'help', 'buildbadge'];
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
} finally {
  await browser.close();
}
