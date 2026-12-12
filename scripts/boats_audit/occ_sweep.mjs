// Occlusion audit: one boat per canal piece stepped along its route (STEP m), camera on
// the boat, tiles loaded; per step the pixels hidden by each rule and the painted-water
// share under the hull. Usage: node occ_sweep.mjs [STEP] [ZOOM] [OUT] [ids,comma]
import { chromium } from 'playwright';
import fs from 'fs';
const [STEP = '4', ZOOM = '32', OUT = '_work/boats/occ.json', IDS = ''] = process.argv.slice(2);
const b = await chromium.launch();
const p = await (await b.newContext({ viewport: { width: 700, height: 500 }, deviceScaleFactor: 1 })).newPage();
await p.goto('http://127.0.0.1:8134/painted.html');
await p.waitForFunction(() => window.__READY && window.__VIEWER.stats().motion && window.__VIEWER.stats().motion.ids.some(i => i.startsWith('singel_')), null, { timeout: 60000 });
const ids = await p.evaluate(() => window.__VIEWER.stats().motion.ids);
const lens = await p.evaluate(() => { const m = window.__VIEWER.motion(); m.pause(true); const o = {}; for (const q of m.poses()) o[q.id] = q.canal; return o; });
const pick = IDS ? IDS.split(',') : Object.values([...new Map(Object.entries(lens).map(([id, c]) => [c, id])).entries()].reduce((a, [c, id]) => (a[c] = a[c] || id, a), {}));
const out = [];
for (const bid of pick) {
  const L = await p.evaluate((bid) => { const m = window.__VIEWER.motion(); m.setDistance(bid, 1e9); return m.poses().find(q => q.id === bid); }, bid);
  // route length: distance where clamping stops moving
  let len = 0; { const r = await p.evaluate((bid) => { const m = window.__VIEWER.motion(); m.setDistance(bid, 1e9); const a = m.poses().find(q => q.id === bid).p; return a; }, bid); }
  for (let d = 6; ; d += +STEP) {
    const st = await p.evaluate(([ids, bid, d, Z]) => { const v = window.__VIEWER, m = v.motion(); for (const id of ids) m.setDistance(id, 1e9); m.setDistance(bid, d); const q = m.poses().find(x => x.id === bid); v.setViewWorld(q.p[0], q.p[2], Z); return q.p; }, [ids, bid, d, +ZOOM]);
    if (out.length && out[out.length - 1].bid === bid && Math.hypot(out[out.length - 1].p[0] - st[0], out[out.length - 1].p[2] - st[2]) < 0.01) break;
    await p.waitForFunction(() => window.__VIEWER.stats().pending === 0, null, { timeout: 30000 });
    await p.waitForTimeout(120);
    await p.evaluate(() => window.__VIEWER.motion().setT(0)); await p.waitForTimeout(30);
    await p.evaluate(() => window.__VIEWER.motion().setT(0));
    const o = await p.evaluate((bid) => window.__VIEWER.motion().occ()[bid] || null, bid);
    await p.evaluate((bid) => { const m = window.__VIEWER.motion(); }, bid);
    out.push({ bid, d, p: st, o });
    if (d > 2500) break;
  }
  // clear stale entry
  await p.evaluate(() => {});
}
fs.writeFileSync(OUT, JSON.stringify(out));
console.log(out.length, 'steps', pick.join(' '));
await b.close();
