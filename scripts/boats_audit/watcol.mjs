import { chromium } from 'playwright';
import fs from 'fs';
const b = await chromium.launch();
const p = await (await b.newContext({ viewport: { width: 800, height: 600 }, deviceScaleFactor: 1 })).newPage();
await p.goto('http://127.0.0.1:8134/painted.html');
await p.waitForFunction(() => window.__READY && window.__VIEWER.stats().motion && window.__VIEWER.stats().motion.ids.some(i => i.startsWith('singel_')), null, { timeout: 60000 });
const routes = (await (await fetch('http://127.0.0.1:8134/routes.json')).json()).routes.filter(r => r.surface === 'water');
const out = [];
await p.evaluate(() => { const m = window.__VIEWER.motion(); m.toggle && 0; });
await p.click('#boatsBtn');   // boats off: the base canvas only matters, but keep the motion layer empty
for (const r of routes) for (let i = 0; i < r.points.length; i += 6) {
  const q = r.points[i];
  await p.evaluate(([x, z]) => window.__VIEWER.setViewWorld(x, z, 24), [q[0], q[2]]);
  await p.waitForFunction(() => window.__VIEWER.stats().pending === 0, null, { timeout: 30000 });
  const px = await p.evaluate(() => { const c = document.getElementById('view'); const d = c.getContext('2d').getImageData(c.width / 2 - 12, c.height / 2 - 12, 25, 25).data; const a = []; for (let k = 0; k < d.length; k += 4 * 8) a.push([d[k], d[k + 1], d[k + 2]]); return a; });
  out.push({ id: r.id, i, hw: r.hw ? r.hw[i] : null, px });
}
fs.writeFileSync('_work/boats/watcol.json', JSON.stringify(out));
console.log(out.length);
await b.close();
