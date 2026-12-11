// Export L5 colour + depth tiles for the western strip (tx/ty range given on the command line)
// from the built model via window.__EXPORT, same as _work/nb/export_centre.mjs. Writes into
// _work/nb/west/tiles/ (never public/tiles). Usage:
//   node scripts/repaint/export_west_tiles.mjs http://127.0.0.1:8811/export.html tx0 tx1 ty0 ty1
import { chromium } from '/Users/Kos/projects/utrecht isometric map/utrecht-isometric/node_modules/playwright/index.mjs';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
const HERE = path.dirname(fileURLToPath(import.meta.url));
const OUT = path.resolve(HERE, '..', '..', '_work', 'nb', 'west', 'tiles');
const [url, tx0, tx1, ty0, ty1] = [process.argv[2], ...process.argv.slice(3).map(Number)];
fs.mkdirSync(OUT, { recursive: true });
const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 600, height: 600 } });
  page.on('pageerror', (e) => console.error('pageerror:', e.message));
  await page.goto(url, { waitUntil: 'commit' });
  await page.waitForFunction(() => window.__EXPORT_READY === true || window.__EXPORT_ERROR, null, { timeout: 240000 });
  const err = await page.evaluate(() => window.__EXPORT_ERROR || null);
  if (err) throw new Error('export page failed: ' + err);
  const meta = await page.evaluate(() => ({ frame: window.__EXPORT.frame, depthRange: window.__EXPORT.depthRange }));
  fs.writeFileSync(path.join(OUT, 'meta.json'), JSON.stringify(meta, null, 1));
  let n = 0;
  for (let ty = ty0; ty <= ty1; ty++) for (let tx = tx0; tx <= tx1; tx++) {
    const col = await page.evaluate(({ L, tx, ty }) => window.__EXPORT.renderTile(L, tx, ty), { L: 5, tx, ty });
    const dep = await page.evaluate(({ L, tx, ty }) => window.__EXPORT.renderDepth(L, tx, ty), { L: 5, tx, ty });
    const ext = col.startsWith('data:image/webp') ? 'webp' : 'png';
    fs.writeFileSync(path.join(OUT, `L5_${tx}_${ty}_color.${ext}`), Buffer.from(col.slice(col.indexOf(',') + 1), 'base64'));
    fs.writeFileSync(path.join(OUT, `L5_${tx}_${ty}_depth.png`), Buffer.from(dep.slice(dep.indexOf(',') + 1), 'base64'));
    if (process.env.WITH_ID) {
      const idp = await page.evaluate(({ L, tx, ty }) => window.__EXPORT.renderId(L, tx, ty), { L: 5, tx, ty });
      fs.writeFileSync(path.join(OUT, `L5_${tx}_${ty}_id.png`), Buffer.from(idp.slice(idp.indexOf(',') + 1), 'base64'));
    }
    n++;
  }
  console.log(`exported ${n} L5 tiles (tx ${tx0}..${tx1}, ty ${ty0}..${ty1}) -> ${OUT}`);
} finally { await browser.close(); }
