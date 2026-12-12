// Audit: one boat per route, placed every STEP m, camera centred on it; crops + pick log.
import { chromium } from 'playwright';
import fs from 'fs';
const [STEP = '40', ZOOM = '24', OUT = '_work/boats/audit'] = process.argv.slice(2);
fs.mkdirSync(OUT, { recursive: true });
const R = JSON.parse(fs.readFileSync('dist/routes.json')).routes.filter(r => r.surface === 'water');
const first = { boat: 'motorboat', boat_p2: 'boat_p2_motorboat', nieuwegracht: 'nieuwegracht_sloep' };
const b = await chromium.launch();
const p = await (await b.newContext({ viewport: { width: 900, height: 700 }, deviceScaleFactor: 1 })).newPage();
await p.goto('http://127.0.0.1:8134/painted.html');
await p.waitForFunction(() => window.__READY && window.__VIEWER.stats().motion, null, { timeout: 60000 });
await p.evaluate(() => window.__VIEWER.motion().pause(true));
await p.waitForFunction(() => window.__VIEWER.stats().motion.ids.some(i => i.startsWith("singel_")), null, { timeout: 60000 });
const ids = await p.evaluate(() => window.__VIEWER.stats().motion.ids);
console.log(ids.join(" "));
const log = [];
for (const r of R) {
  const bid = first[r.id] || ids.find(i => i.startsWith(r.id + '_'));
  if (!bid) { log.push({ route: r.id, err: 'no boat' }); continue; }
  const cum = [0]; for (let i = 1; i < r.points.length; i++) cum.push(cum[i - 1] + Math.hypot(r.points[i][0] - r.points[i - 1][0], r.points[i][2] - r.points[i - 1][2]));
  const len = cum.at(-1);
  for (let d = 10, k = 0; d < len - 5; d += +STEP, k++) {
    let i = 1; while (i < cum.length - 1 && cum[i] < d) i++;
    const a = r.points[i - 1], c = r.points[i], f = (d - cum[i - 1]) / ((cum[i] - cum[i - 1]) || 1);
    const x = a[0] + (c[0] - a[0]) * f, z = a[2] + (c[2] - a[2]) * f;
    // camera on the boat's own pose (the viewer smooths the route, so its arc length differs)
    await p.evaluate(([x, z, zm, bid, d, ids]) => { const v = window.__VIEWER; const m = v.motion(); for (const id of ids) m.setDistance(id, 1e9); m.setDistance(bid, d);
      const q = m.poses ? m.poses().find(o => o.id === bid) : null; v.setViewWorld(q ? q.p[0] : x, q ? q.p[2] : z, zm); }, [x, z, +ZOOM, bid, d, ids]);
    await p.waitForFunction(() => window.__VIEWER.stats().pending === 0, null, { timeout: 30000 });
    await p.waitForTimeout(250);
    await p.evaluate(() => window.__VIEWER.motion().setT(0));   // redraw after depth tiles load
    await p.waitForTimeout(150);
    const pick = await p.evaluate((bid) => window.__VIEWER.motion().picks()[bid] || null, bid);
    const f2 = `${OUT}/${r.id}_${String(k).padStart(3, '0')}.png`;
    await p.screenshot({ path: f2, clip: { x: 330, y: 230, width: 240, height: 240 } });
    log.push({ route: r.id, bid, k, d: Math.round(d), x: +x.toFixed(1), z: +z.toFixed(1), pick });
  }
}
fs.writeFileSync(`${OUT}/log.json`, JSON.stringify(log, null, 1));
console.log(log.length, 'frames');
await b.close();
