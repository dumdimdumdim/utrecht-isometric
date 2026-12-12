// Frame cost at high zoom on a busy stretch (retina dpr 2): motion-layer ms per frame and
// page fps over 4 s, boats on vs off. Usage: node perf.mjs [zoom] [boat id]
import { chromium } from 'playwright';
const [Z = '96', BID = 'singel_p3_tour0'] = process.argv.slice(2);
const b = await chromium.launch();
const p = await (await b.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })).newPage();
await p.goto('http://127.0.0.1:8134/painted.html');
await p.waitForFunction(() => window.__READY && window.__VIEWER.stats().motion && window.__VIEWER.stats().motion.ids.some(i => i.startsWith('singel_')), null, { timeout: 60000 });
const measure = async () => p.evaluate(async () => {
  let n = 0; const t0 = performance.now(); let worst = 0, last = t0;
  await new Promise(res => { const f = (t) => { n++; worst = Math.max(worst, t - last); last = t; if (t - t0 < 4000) requestAnimationFrame(f); else res(); }; requestAnimationFrame(f); });
  return { fps: +(n / ((performance.now() - t0) / 1000)).toFixed(1), worstMs: +worst.toFixed(0), motionMs: window.__VIEWER.stats().motion.avgFrameMs };
});
// follow a boat: find it, zoom on it, let the clock run
const q = await p.evaluate((BID) => { const m = window.__VIEWER.motion(); return m.poses().find(x => x.id === BID).p; }, BID);
await p.evaluate(([x, z, Z]) => window.__VIEWER.setViewWorld(x, z, Z), [q[0], q[2], +Z]);
await p.waitForFunction(() => window.__VIEWER.stats().pending === 0, null, { timeout: 30000 });
await p.waitForTimeout(1500);
const on = await measure();
await p.click('#boatsBtn'); await p.waitForTimeout(500);
const off = await measure();
await p.click('#boatsBtn');
console.log(JSON.stringify({ zoom: +Z, on, off }));
await b.close();
