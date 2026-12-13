// Export L5 colour tiles with the facade WINDOWS turned off (export.html?nowin=1), the input type the outskirts used.
// Usage: node scripts/repaint/centre/export_nowin_tiles.mjs http://127.0.0.1:8811/export.html <tiles.json> <outDir>
// tiles.json = [[tx,ty],...]. Writes <outDir>/L5_<tx>_<ty>_color.<ext>. Never writes public/.
import { chromium } from '/Users/Kos/projects/utrecht isometric map/utrecht-isometric/node_modules/playwright/index.mjs';
import fs from 'fs';
const [baseUrl, listFile, outDir] = process.argv.slice(2);
const tiles = JSON.parse(fs.readFileSync(listFile, 'utf8'));
const mode = process.env.NOWIN_MODE || '1';  // '1' = windows and doors off, 'pale' = pale hints
const url = baseUrl + (baseUrl.includes('?') ? '&' : '?') + 'nowin=' + mode;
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
    const col = await page.evaluate(({ L, tx, ty }) => window.__EXPORT.renderTile(L, tx, ty), { L: 5, tx, ty });
    const ext = col.startsWith('data:image/webp') ? 'webp' : 'png';
    fs.writeFileSync(`${outDir}/L5_${tx}_${ty}_color.${ext}`, Buffer.from(col.slice(col.indexOf(',') + 1), 'base64'));
  }
  console.log(`exported ${tiles.length} no-window L5 colour tiles -> ${outDir}`);
} finally { await browser.close(); }
