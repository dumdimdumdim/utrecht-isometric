// Export the L5 render with the building layer hidden for an explicit tile list (JSON [[tx,ty],...]) from the built model
// served at export.html. Writes <outDir>/L5_<tx>_<ty>_nobuild.png (RGBA).
// Usage: node scripts/repaint/export_ring_nobuild.mjs http://127.0.0.1:8811/export.html <tiles.json> <outDir>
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
  for (const [tx, ty] of tiles) {
    const id = await page.evaluate(({ L, tx, ty }) => window.__EXPORT.renderTileNoBuildings(L, tx, ty), { L: 5, tx, ty });
    fs.writeFileSync(`${outDir}/L5_${tx}_${ty}_nobuild.png`, Buffer.from(id.slice(id.indexOf(',') + 1), 'base64'));
  }
  console.log(`exported ${tiles.length} no-building tiles -> ${outDir}`);
} finally { await browser.close(); }
