// Export L5 colour + depth for an explicit tile list (JSON [[tx,ty],...]) from the built model
// served at export.html (same API as export_west_tiles.mjs). Writes to the folder given as 3rd arg.
// Usage: node scripts/repaint/export_ring_tiles.mjs http://127.0.0.1:8811/export.html <tiles.json> <outDir>
import { chromium } from '/Users/Kos/projects/utrecht isometric map/utrecht-isometric/node_modules/playwright/index.mjs';
import fs from 'fs';
const [url, listFile, outDir] = process.argv.slice(2);
const tiles = JSON.parse(fs.readFileSync(listFile, 'utf8'));
fs.mkdirSync(outDir, { recursive: true });
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 600, height: 600 } });
  page.on('pageerror', (e) => console.error('pageerror:', e.message));
  await page.goto(url, { waitUntil: 'commit' });
  await page.waitForFunction(() => window.__EXPORT_READY === true || window.__EXPORT_ERROR, null, { timeout: 240000 });
  const err = await page.evaluate(() => window.__EXPORT_ERROR || null);
  if (err) throw new Error('export page failed: ' + err);
  const meta = await page.evaluate(() => ({ frame: window.__EXPORT.frame, depthRange: window.__EXPORT.depthRange }));
  fs.writeFileSync(`${outDir}/meta.json`, JSON.stringify(meta, null, 1));
  for (const [tx, ty] of tiles) {
    const col = await page.evaluate(({ L, tx, ty }) => window.__EXPORT.renderTile(L, tx, ty), { L: 5, tx, ty });
    const dep = await page.evaluate(({ L, tx, ty }) => window.__EXPORT.renderDepth(L, tx, ty), { L: 5, tx, ty });
    const ext = col.startsWith('data:image/webp') ? 'webp' : 'png';
    fs.writeFileSync(`${outDir}/L5_${tx}_${ty}_color.${ext}`, Buffer.from(col.slice(col.indexOf(',') + 1), 'base64'));
    fs.writeFileSync(`${outDir}/L5_${tx}_${ty}_depth.png`, Buffer.from(dep.slice(dep.indexOf(',') + 1), 'base64'));
  }
  console.log(`exported ${tiles.length} L5 tiles -> ${outDir}`);
} finally { await browser.close(); }
