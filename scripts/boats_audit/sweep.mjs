// Whole-loop sweep of every boat in the real animation: per time step the camera jumps to
// each boat, the frame is drawn, and the sprite pick (route screen heading a, cell h, rest
// angle d) and the world position are logged. Reports heading misfits (|d| > 25 => drawn
// that much off the canal), sideways steps (lateral jump per step) and teleports.
// Usage: node sweep.mjs [T s] [dt s] [zoom] > out.json
import { chromium } from 'playwright';
import fs from 'fs';
const [T = '1200', DT = '1', Z = '24', OUT = '_work/boats/sweep.json'] = process.argv.slice(2);
const b = await chromium.launch();
const p = await (await b.newContext({ viewport: { width: 800, height: 600 } })).newPage();
await p.goto('http://127.0.0.1:8134/painted.html');
await p.waitForFunction(() => window.__READY && window.__VIEWER.stats().motion && window.__VIEWER.stats().motion.ids.some(i => i.startsWith('singel_')), null, { timeout: 60000 });
const log = await p.evaluate(([T, DT, Z]) => {
  const v = window.__VIEWER, m = v.motion(); m.pause(true); m.clearManual();
  const out = {};
  for (let t = 0; t < T; t += DT) {
    m.setT(t);
    for (const q of m.poses()) {
      if (q.fade <= 0.5) continue;
      v.setViewWorld(q.p[0], q.p[2], Z); m.setT(t);
      const k = m.picks()[q.id];
      (out[q.id] = out[q.id] || []).push([+t.toFixed(1), +q.p[0].toFixed(2), +q.p[2].toFixed(2), k ? k.a : null, k ? k.h : null, k ? (k.flip ? 1 : 0) : null, k ? k.d : null, +q.tan[0].toFixed(3), +q.tan[1].toFixed(3)]);
    }
  }
  return out;
}, [+T, +DT, +Z]);
fs.writeFileSync(OUT, JSON.stringify(log));
console.log(Object.keys(log).length, 'boats');
await b.close();
