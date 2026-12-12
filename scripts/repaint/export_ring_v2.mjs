// Ring copy v2 renders. Job file: JSON [{tx,ty,kind:'notrees'} | {tx,ty,kind:'only',ids:[...]}].
// Writes <outDir>/L5_<tx>_<ty>_<kind>.png (RGBA).
// Usage: node scripts/repaint/export_ring_v2.mjs http://127.0.0.1:8811/export.html <jobs.json> <outDir>
import { chromium } from '/Users/Kos/projects/utrecht isometric map/utrecht-isometric/node_modules/playwright/index.mjs';
import fs from 'fs';
const [url, jobFile, outDir] = process.argv.slice(2);
const jobs = JSON.parse(fs.readFileSync(jobFile, 'utf8'));
fs.mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 600, height: 600 } });
  page.on('pageerror', (e) => console.error('pageerror:', e.message));
  await page.goto(url, { waitUntil: 'commit' });
  await page.waitForFunction(() => window.__EXPORT_READY === true || window.__EXPORT_ERROR, null, { timeout: 240000 });
  const err = await page.evaluate(() => window.__EXPORT_ERROR || null);
  if (err) throw new Error('export page failed: ' + err);
  for (const j of jobs) {
    const d = await page.evaluate((j) => j.kind === 'notrees'
      ? window.__EXPORT.renderTileNoTrees(5, j.tx, j.ty)
      : window.__EXPORT.renderTileOnlyBuildings(5, j.tx, j.ty, j.ids), j);
    fs.writeFileSync(`${outDir}/L5_${j.tx}_${j.ty}_${j.kind}.png`, Buffer.from(d.slice(d.indexOf(',') + 1), 'base64'));
  }
  console.log(`exported ${jobs.length} renders -> ${outDir}`);
} finally { await browser.close(); }
