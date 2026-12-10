// Small boat (id rowboat = sloep set) entering and leaving a bridge arch, route distance
// steps of 1.5 m, paused. Usage: node scripts/shot_arch.mjs <url> <out.png> <x> <z> [zoom]
import { chromium } from 'playwright';
import fs from 'fs';
const [url, out, X, Zw, zoomA] = process.argv.slice(2); const zoom = +(zoomA || 40);
const P = JSON.parse(fs.readFileSync(new URL('../public/routes.json', import.meta.url))).routes.find(r => r.id === 'boat').points;
const cum = [0]; for (let i = 1; i < P.length; i++) cum.push(cum[i - 1] + Math.hypot(P[i][0] - P[i - 1][0], P[i][2] - P[i - 1][2]));
let bi = 0, bd = 1e9; P.forEach((p, i) => { const d = Math.hypot(p[0] - X, p[2] - Zw); if (d < bd) { bd = d; bi = i; } });
const S = cum[bi];
const b = await chromium.launch(); const page = await (await b.newContext({ viewport: { width: 500, height: 400 }, deviceScaleFactor: 2 })).newPage();
await page.goto(url);
await page.waitForFunction(() => window.__READY === true && window.__VIEWER.stats().motion, null, { timeout: 60000 });
await page.evaluate(() => window.__VIEWER.motion().pause(true));
await page.evaluate(([x, z, zm]) => window.__VIEWER.setViewWorld(x, z, zm), [P[bi][0], P[bi][2], zoom]);
await page.waitForTimeout(500); await page.waitForFunction(() => window.__VIEWER.stats().pending === 0, null, { timeout: 30000 });
const shots = [];
for (let d = -12; d <= 12; d += 2) {
  for (let i = 0; i < 2; i++) { await page.evaluate((dd) => { const m = window.__VIEWER.motion(); for (const o of ['motorboat','rowboat','barge','motorboat2','rowboat2','barge2']) m.setDistance(o, o === 'rowboat' ? dd : -1e9); }, S + d); await page.waitForTimeout(500); }
  shots.push((await page.screenshot()).toString('base64'));
}
const sheet = await page.evaluate(async (shots) => {
  const c = document.createElement('canvas'); c.width = 5 * 500; c.height = Math.ceil(shots.length / 5) * 400; const g = c.getContext('2d');
  for (let i = 0; i < shots.length; i++) { const im = new Image(); im.src = 'data:image/png;base64,' + shots[i]; await im.decode(); g.drawImage(im, (i % 5) * 500, Math.floor(i / 5) * 400, 500, 400); }
  return c.toDataURL('image/png').split(',')[1];
}, shots);
fs.writeFileSync(out, Buffer.from(sheet, 'base64')); console.log(out, 'S', S.toFixed(1));
await b.close();
