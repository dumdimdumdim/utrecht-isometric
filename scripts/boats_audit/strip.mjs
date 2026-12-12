import { chromium } from 'playwright';
import fs from 'fs';
// FIXED=1: camera stays at the middle of d0..d1 (for a GIF), crop CROP px
const [route, bid, d0, d1, step, zoom, out] = process.argv.slice(2);
const FIXED = !!process.env.FIXED, CROP = +(process.env.CROP || 160);
const r = JSON.parse(fs.readFileSync('dist/routes.json')).routes.find(x => x.id === route);
const cum = [0]; for (let i = 1; i < r.points.length; i++) cum.push(cum[i - 1] + Math.hypot(r.points[i][0] - r.points[i - 1][0], r.points[i][2] - r.points[i - 1][2]));
const at = d => { let i = 1; while (i < cum.length - 1 && cum[i] < d) i++; const a = r.points[i - 1], c = r.points[i], f = (d - cum[i - 1]) / ((cum[i] - cum[i - 1]) || 1); return [a[0] + (c[0] - a[0]) * f, a[2] + (c[2] - a[2]) * f]; };
const b = await chromium.launch();
const p = await (await b.newContext({ viewport: { width: 600, height: 600 }, deviceScaleFactor: 2 })).newPage();
await p.goto('http://127.0.0.1:8134/painted.html');
await p.waitForFunction(() => window.__READY && window.__VIEWER.stats().motion && window.__VIEWER.stats().motion.ids.some(i => i.startsWith('singel_')), null, { timeout: 60000 });
const ids = await p.evaluate(() => window.__VIEWER.stats().motion.ids);
fs.mkdirSync(out, { recursive: true }); let k = 0;
for (let d = +d0; d <= +d1; d += +step, k++) {
  const [x, z] = at(FIXED ? (+d0 + +d1) / 2 : d);
  await p.evaluate(([x, z, zm, ids, bid, d]) => { const v = window.__VIEWER; v.motion().pause(true); v.setViewWorld(x, z, zm); const m = v.motion(); for (const id of ids) m.setDistance(id, 1e9); m.setDistance(bid, d); }, [x, z, +zoom, ids, bid, d]);
  await p.waitForFunction(() => window.__VIEWER.stats().pending === 0, null, { timeout: 30000 });
  await p.waitForTimeout(200); await p.evaluate(() => window.__VIEWER.motion().setT(0)); await p.waitForTimeout(100);
  await p.screenshot({ path: `${out}/${String(k).padStart(2, '0')}.png`, clip: { x: 300 - CROP / 2, y: 300 - CROP / 2, width: CROP, height: CROP } });
}
await b.close();
