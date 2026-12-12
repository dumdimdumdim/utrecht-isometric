// Close-ups of given boats at given route distances: node shots_at.mjs OUTDIR ZOOM bid:d ...
import { chromium } from 'playwright';
import fs from 'fs';
const [OUT, Z, ...items] = process.argv.slice(2);
fs.mkdirSync(OUT, { recursive: true });
const b = await chromium.launch();
const p = await (await b.newContext({ viewport: { width: 500, height: 500 }, deviceScaleFactor: +(process.env.DPR || 1) })).newPage();
await p.goto('http://127.0.0.1:8134/painted.html');
await p.waitForFunction(() => window.__READY && window.__VIEWER.stats().motion && window.__VIEWER.stats().motion.ids.some(i => i.startsWith('singel_')), null, { timeout: 60000 });
const ids = await p.evaluate(() => window.__VIEWER.stats().motion.ids);
let k = 0;
for (const it of items) {
  const [bid, d] = it.split(':');
  await p.evaluate(([ids, bid, d, Z]) => { const v = window.__VIEWER, m = v.motion(); m.pause(true); for (const id of ids) m.setDistance(id, 1e9); m.setDistance(bid, +d); const q = m.poses().find(x => x.id === bid); v.setViewWorld(q.p[0], q.p[2], +Z); }, [ids, bid, d, Z]);
  await p.waitForFunction(() => window.__VIEWER.stats().pending === 0, null, { timeout: 30000 });
  await p.waitForTimeout(250); await p.evaluate(() => window.__VIEWER.motion().setT(0)); await p.waitForTimeout(60); await p.evaluate(() => window.__VIEWER.motion().setT(0));
  const a = await p.evaluate((bid) => (window.__VIEWER.motion().picks()[bid] || {}).a, bid);
  await p.screenshot({ path: `${OUT}/${String(k++).padStart(3, '0')}_${bid}_${d}_a${a == null ? 'x' : Math.round(a)}.png`, clip: process.env.CLIP ? { x: 200, y: 200, width: 100, height: 100 } : { x: 150, y: 150, width: 200, height: 200 } });
}
await b.close();
