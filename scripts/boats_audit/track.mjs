// Track one boat stepping along its route: per step, diff vs boats-off -> pixel count, centroid.
import { chromium } from 'playwright';
import fs from 'fs';
// MODE=t: real animation (t steps, rev boats too); d0/d1 = t range, step in s, CAM=d along route
const [route, bid, d0, d1, step, zoom, out] = process.argv.slice(2);
const MODE = process.env.MODE || 'd', CAM = +(process.env.CAM || 0);
const r = JSON.parse(fs.readFileSync('dist/routes.json')).routes.find(x => x.id === route);
const cum = [0]; for (let i = 1; i < r.points.length; i++) cum.push(cum[i - 1] + Math.hypot(r.points[i][0] - r.points[i - 1][0], r.points[i][2] - r.points[i - 1][2]));
const at = d => { let i = 1; while (i < cum.length - 1 && cum[i] < d) i++; const a = r.points[i - 1], c = r.points[i], f = (d - cum[i - 1]) / ((cum[i] - cum[i - 1]) || 1); return [a[0] + (c[0] - a[0]) * f, a[2] + (c[2] - a[2]) * f]; };
const [cx, cz] = at(MODE === 't' ? CAM : (+d0 + +d1) / 2);
const b = await chromium.launch();
const p = await (await b.newContext({ viewport: { width: 1200, height: 900 }, deviceScaleFactor: 1 })).newPage();
await p.goto('http://127.0.0.1:8134/painted.html');
await p.waitForFunction(() => window.__READY && window.__VIEWER.stats().motion && window.__VIEWER.stats().motion.ids.some(i => i.startsWith('singel_')), null, { timeout: 60000 });
await p.evaluate(([x, z, zm]) => { window.__VIEWER.motion().pause(true); window.__VIEWER.setViewWorld(x, z, zm); }, [cx, cz, +zoom]);
await p.waitForFunction(() => window.__VIEWER.stats().pending === 0, null, { timeout: 30000 });
// motion canvas alone: alpha > 0 = boat pixels. Move other boats far (clamped to 0 -> may be on screen; use route length instead)
const ids = await p.evaluate(() => window.__VIEWER.stats().motion.ids);
const rows = [];
for (let d = +d0; d <= +d1; d += +step) {
  if (MODE === 't') await p.evaluate(([ids, bid, t]) => { const m = window.__VIEWER.motion(); m.clearManual(); for (const id of ids) if (id !== bid) m.setDistance(id, 1e9); m.setT(t); }, [ids, bid, d]);
  else await p.evaluate(([ids, bid, d]) => { const m = window.__VIEWER.motion(); for (const id of ids) m.setDistance(id, 1e9); m.setDistance(bid, d); }, [ids, bid, d]);
  await p.waitForTimeout(60);
  if (MODE !== 't') await p.evaluate(() => window.__VIEWER.motion().setT(0));
  await p.waitForTimeout(40);
  const { n, sx, sy } = await p.evaluate(() => { const c = document.getElementById('motion'); const D = c.getContext('2d').getImageData(0, 0, c.width, c.height).data; let n = 0, sx = 0, sy = 0;
    for (let i = 3, k = 0; i < D.length; i += 4, k++) if (D[i] > 40) { n++; sx += k % c.width; sy += (k / c.width) | 0; } return { n, sx, sy }; });
  const pick = await p.evaluate(bid => window.__VIEWER.motion().picks()[bid], bid);
  rows.push({ d: +d.toFixed(1), n, x: n ? +(sx / n).toFixed(1) : null, y: n ? +(sy / n).toFixed(1) : null, h: pick && pick.h, fl: pick && pick.flip, rot: pick && pick.d });
}
fs.writeFileSync(out, JSON.stringify(rows));
console.log(rows.length);
await b.close();
