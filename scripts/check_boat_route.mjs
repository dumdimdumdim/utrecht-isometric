// Checks the boat route against the PAINTED map: samples the painted L5 tile under
// every route point (centreline and +-lat offsets) and reports stretches that are
// not water-coloured. Usage: node scripts/check_boat_route.mjs <painted-url> [lat]
import { chromium } from 'playwright';
import fs from 'fs';
const [url, latArg] = process.argv.slice(2);
const lat = +(latArg || 2);
const boat = JSON.parse(fs.readFileSync(new URL('../public/routes.json', import.meta.url))).routes.find(r => r.id === 'boat');
const b = await chromium.launch();
const page = await (await b.newContext({ viewport: { width: 800, height: 600 } })).newPage();
await page.goto(url);
await page.waitForFunction(() => window.__READY === true, null, { timeout: 60000 });
const res = await page.evaluate(async ([pts, lat]) => {
  const { frameFromManifest, worldToPixel } = await import('./src/export/tiles.js');
  const man = window.__VIEWER.manifest(); const frame = frameFromManifest(man.frame);
  const L = 5, TILE = 512; const cache = {};
  const tile = (tx, ty) => cache[tx + '_' + ty] ||= new Promise(res => {
    const im = new Image(); im.onload = () => { const c = document.createElement('canvas'); c.width = c.height = TILE;
      const g = c.getContext('2d'); g.drawImage(im, 0, 0); res(g.getImageData(0, 0, TILE, TILE).data); };
    im.onerror = () => res(null); im.src = `public/tiles_painted/${L}/${tx}_${ty}.webp`; });
  const out = [];
  let d = 0;
  for (let i = 0; i < pts.length; i++) {
    if (i) d += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][2] - pts[i - 1][2]);
    const a = pts[Math.max(0, i - 1)], c = pts[Math.min(pts.length - 1, i + 1)];
    const tx_ = c[0] - a[0], tz = c[2] - a[2], tl = Math.hypot(tx_, tz) || 1;
    const row = { i, d: +d.toFixed(1), x: +pts[i][0].toFixed(1), z: +pts[i][2].toFixed(1), s: '' };
    for (const o of [-lat, 0, lat]) {
      const p = [pts[i][0] - tz / tl * o, pts[i][1], pts[i][2] + tx_ / tl * o];
      const [px, py] = worldToPixel(frame, L, p);
      const tx = Math.floor(px / TILE), ty = Math.floor(py / TILE);
      const data = await tile(tx, ty);
      if (!data) { row.s += '?'; continue; }
      const k = (Math.floor(py - ty * TILE) * TILE + Math.floor(px - tx * TILE)) * 4;
      const r = data[k], g = data[k + 1], bl = data[k + 2];
      row.s += (g > r + 12 && bl > r + 5) ? 'w' : 'X';
      if (o === 0) row.rgb = [r, g, bl];
    }
    out.push(row);
  }
  return { frameOk: !!frame, out };
}, [boat.points, lat]);
const bad = res.out.filter(r => r.s !== 'www');
console.log('points', res.out.length, 'not all water', bad.length);
for (const r of bad) console.log(JSON.stringify(r));
await b.close();
