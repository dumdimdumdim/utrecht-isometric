// Traffic check: step the animation clock, find boat pairs on one canal piece whose hulls
// overlap (along < (lenA+lenB)/2 and across < (beamA+beamB)/2). Usage: node meet.mjs [T] [dt]
import { chromium } from 'playwright';
const [T = '1200', DT = '0.5'] = process.argv.slice(2);
const SETS = { kater: [6, 2.2], cargo: [7, 2.6], tour: [10, 3.0] };
const b = await chromium.launch();
const p = await (await b.newContext({ viewport: { width: 800, height: 600 } })).newPage();
await p.goto('http://127.0.0.1:8134/painted.html');
await p.waitForFunction(() => window.__READY && window.__VIEWER.stats().motion && window.__VIEWER.stats().motion.ids.some(i => i.startsWith('singel_')), null, { timeout: 60000 });
const res = await p.evaluate(([T, DT, SETS]) => {
  const m = window.__VIEWER.motion(); m.pause(true); m.clearManual();
  const hits = {};
  for (let t = 0; t < T; t += DT) {
    m.setT(t); const P = m.poses().filter(q => q.fade > 0);
    for (let i = 0; i < P.length; i++) for (let j = i + 1; j < P.length; j++) {
      const a = P[i], c = P[j]; if (a.canal !== c.canal) continue;
      const tl = Math.hypot(a.tan[0], a.tan[1]) || 1, ux = a.tan[0] / tl, uz = a.tan[1] / tl;
      const dx = c.p[0] - a.p[0], dz = c.p[2] - a.p[2];
      const along = Math.abs(dx * ux + dz * uz), across = Math.abs(dx * uz - dz * ux);
      const [la, ba] = SETS[a.set], [lc, bc] = SETS[c.set];
      if (along < (la + lc) / 2 && across < (ba + bc) / 2) {
        const k = a.id + ' x ' + c.id + (a.rev === c.rev ? ' (same way)' : ' (oncoming)');
        (hits[k] = hits[k] || []).push([+t.toFixed(1), +across.toFixed(2), Math.round(a.p[0]), Math.round(a.p[2])]);
      }
    }
  }
  return hits;
}, [+T, +DT, SETS]);
for (const [k, v] of Object.entries(res)) console.log(k, 'steps', v.length, 'first', JSON.stringify(v[0]), 'min across', Math.min(...v.map(x => x[1])));
if (!Object.keys(res).length) console.log('no overlaps');
await b.close();
