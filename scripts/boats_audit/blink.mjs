// Zoomed-out blinking (the 'too small to draw' cut-off only): for each zoom, step every sprite boat along its route and count how
// often it switches between drawn and not drawn. Usage: node blink.mjs
import { chromium } from 'playwright';
const b = await chromium.launch();
const p = await (await b.newContext({ viewport: { width: 600, height: 400 }, deviceScaleFactor: 2 })).newPage();
await p.goto('http://127.0.0.1:8134/painted.html');
await p.waitForFunction(() => window.__READY && window.__VIEWER.stats().motion && window.__VIEWER.stats().motion.ids.some(i => i.startsWith('singel_')), null, { timeout: 60000 });
const ZS = (process.argv[2] || '12,16,20').split(',').map(Number);
const r = await p.evaluate(async (ZS) => {
  const v = window.__VIEWER, m = v.motion(); m.pause(true); const ids = v.stats().motion.ids; const out = {};
  for (const Z of ZS) {
    let flips = 0, on = 0, n = 0;
    for (const bid of ids) {
      let last = null, prevP = null;
      for (let d = 0; d < 1500; d += 8) {
        for (const id of ids) m.setDistance(id, 1e9); m.setDistance(bid, d);
        const q = m.poses().find(x => x.id === bid); if (prevP && Math.hypot(q.p[0] - prevP[0], q.p[2] - prevP[2]) < 0.01) break; prevP = q.p;
        if (q.fade <= 0) { last = null; continue; }
        v.setViewWorld(q.p[0], q.p[2], Z); window.__seen = null; m.setT(0); 
        const st = !m.smallIds().includes(bid);
        n++; if (st) on++; if (last !== null && st !== last) flips++; last = st;
      }
    }
    out[Z] = { flips, on, n };
  }
  return out;
}, ZS);
console.log(JSON.stringify(r));
await b.close();
