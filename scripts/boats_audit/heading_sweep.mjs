// Drawn heading vs course for every sprite boat: the principal axis of the drawn sprite
// (after the world-plane turn) against the screen direction of motion, every STEP m.
// Usage: node heading_sweep.mjs [STEP] [OUT]
import { chromium } from 'playwright';
import fs from 'fs';
const [STEP = '5', OUT = '_work/boats/heading.json'] = process.argv.slice(2);
const b = await chromium.launch();
const p = await (await b.newContext({ viewport: { width: 500, height: 400 }, deviceScaleFactor: 1 })).newPage();
await p.goto('http://127.0.0.1:8134/painted.html');
await p.waitForFunction(() => window.__READY && window.__VIEWER.stats().motion && window.__VIEWER.stats().motion.ids.some(i => i.startsWith('singel_')), null, { timeout: 60000 });
const out = await p.evaluate(async (STEP) => {
  const v = window.__VIEWER, m = v.motion(); m.pause(true); m.debug({ axis: true });
  const ids = v.stats().motion.ids.filter(id => /tour|kater|cargo/.test(id) || /barge|sloep|motorboat|rowboat/.test(id));
  const res = [];
  for (const bid of ids) {
    let last = null;
    for (let d = 0; d < 3000; d += STEP) {
      for (const id of ids) m.setDistance(id, 1e9);
      m.setDistance(bid, d);
      const q = m.poses().find(x => x.id === bid);
      if (last && Math.hypot(q.p[0] - last[0], q.p[2] - last[2]) < 0.01) break;
      last = q.p;
      v.setViewWorld(q.p[0], q.p[2], 32); m.setT(0);
      const o = m.occ()[bid], k = m.picks()[bid];
      if (!o || o.ax == null || !k) continue;
      const a = ((k.a % 180) + 180) % 180, err = ((o.ax - a + 270) % 180) - 90;
      res.push([bid, d, +q.p[0].toFixed(1), +q.p[2].toFixed(1), k.a, +o.ax.toFixed(1), +err.toFixed(1), k.h, k.flip ? 1 : 0, k.d]);
    }
  }
  return res;
}, +STEP);
fs.writeFileSync(OUT, JSON.stringify(out));
console.log(out.length, 'steps');
await b.close();
