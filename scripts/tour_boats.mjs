// Contact sheet: the motorboat at every ~STEP m of the boat route, view centred on it
// (zoom 16), crop 300x300 around the boat. Usage: node scripts/tour_boats.mjs <url> <out.png> [step]
import { chromium } from 'playwright';
import fs from 'fs';
const [url, out, stepArg] = process.argv.slice(2); const STEP = +(stepArg || 30);
const boat = JSON.parse(fs.readFileSync(new URL('../public/routes.json', import.meta.url))).routes.find(r => r.id === (process.env.ROUTE || 'boat'));
const P = boat.points; const cum = [0];
for (let i = 1; i < P.length; i++) cum.push(cum[i - 1] + Math.hypot(P[i][0] - P[i - 1][0], P[i][2] - P[i - 1][2]));
const at = (d) => { let i = 1; while (i < P.length - 1 && cum[i] < d) i++; const k = (d - cum[i - 1]) / (cum[i] - cum[i - 1]); return [P[i - 1][0] + (P[i][0] - P[i - 1][0]) * k, P[i - 1][2] + (P[i][2] - P[i - 1][2]) * k]; };
const b = await chromium.launch();
const page = await (await b.newContext({ viewport: { width: 600, height: 600 }, deviceScaleFactor: 2 })).newPage();
await page.goto(url);
await page.waitForFunction(() => window.__READY === true && window.__VIEWER.stats().motion, null, { timeout: 60000 });
await page.evaluate(() => window.__VIEWER.motion().pause(true));
const shots = [];
for (let d = 5; d < cum[cum.length - 1]; d += STEP) {
  const [x, z] = at(d);
  await page.evaluate(([x, z, zm]) => window.__VIEWER.setViewWorld(x, z, zm), [x, z, +(process.env.Z || 16)]);
  await page.waitForTimeout(250);
  await page.waitForFunction(() => window.__VIEWER.stats().pending === 0, null, { timeout: 30000 });
  for (let i = 0; i < 2; i++) { await page.evaluate(([d, id]) => { const m = window.__VIEWER.motion(); for (const o of m.stats().ids || ['motorboat','rowboat','barge','motorboat2','rowboat2','barge2']) m.setDistance(o, o === id ? d : -1e9); }, [d, process.env.BOAT || 'motorboat']); await page.waitForTimeout(700); }
  shots.push({ d, buf: (await page.screenshot({ clip: (() => { const c = +(process.env.CLIP || 300); return { x: 300 - c / 2, y: 300 - c / 2, width: c, height: c }; })() })).toString('base64') });
}
// assemble on a canvas in the page
const sheet = await page.evaluate(async (shots) => {
  const cols = 6, rows = Math.ceil(shots.length / cols); const c = document.createElement('canvas');
  c.width = cols * 300; c.height = rows * 300; const g = c.getContext('2d'); g.font = '16px sans-serif';
  for (let i = 0; i < shots.length; i++) { const im = new Image(); im.src = 'data:image/png;base64,' + shots[i].buf; await im.decode();
    g.drawImage(im, (i % cols) * 300, Math.floor(i / cols) * 300, 300, 300); g.fillStyle = 'red'; g.fillText(shots[i].d + ' m', (i % cols) * 300 + 6, Math.floor(i / cols) * 300 + 20); }
  return c.toDataURL('image/png').split(',')[1];
}, shots);
fs.writeFileSync(out, Buffer.from(sheet, 'base64')); console.log(out, shots.length);
await b.close();
