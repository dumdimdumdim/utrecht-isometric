// Boats sample frames on painted.html around Maartensbrug: each sprite boat before /
// under / after the bridge, paused at fixed route distances. Also an "off" frame.
// Usage: node scripts/capture_boats.mjs <painted-url> <outdir>
import { chromium } from 'playwright';
import fs from 'fs';
import path from 'path';

const [url, outDir] = process.argv.slice(2);
fs.mkdirSync(outDir, { recursive: true });
const boat = JSON.parse(fs.readFileSync(new URL('../public/routes.json', import.meta.url))).routes.find(r => r.id === 'boat');
const cum = [0];
for (let i = 1; i < boat.points.length; i++) cum.push(cum[i - 1] + Math.hypot(boat.points[i][0] - boat.points[i - 1][0], boat.points[i][2] - boat.points[i - 1][2]));
let bi = 0, bd = Infinity;
boat.points.forEach((p, i) => { const d = Math.hypot(p[0] - 34, p[2] + 146); if (d < bd) { bd = d; bi = i; } });
const S = cum[bi];

const browser = await chromium.launch();
const page = await (await browser.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 1 })).newPage();
await page.goto(url, { waitUntil: 'commit' });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 60000 });
await page.waitForFunction(() => window.__VIEWER.stats().motion, null, { timeout: 30000 });
await page.evaluate(() => window.__VIEWER.motion().pause(true));
const shoot = async (name, zoom, d) => {
  await page.evaluate(([z]) => window.__VIEWER.setViewWorld(34, -146, z), [zoom]);
  await page.waitForTimeout(300);
  await page.waitForFunction(() => window.__VIEWER.stats().pending === 0, null, { timeout: 30000 });
  for (let i = 0; i < 2; i++) {
    await page.evaluate(([a, b, c]) => { const m = window.__VIEWER.motion(); m.setDistance('motorboat', a); m.setDistance('rowboat', b); m.setDistance('barge', c); for (const id of ['motorboat2','rowboat2','barge2']) m.setDistance(id, -1e9); }, d);
    await page.waitForTimeout(900);
  }
  const f = path.join(outDir, name + '.png'); await page.screenshot({ path: f }); console.log(f);
};
await shoot('z16-spread', 16, [S - 25, S + 4, S + 30]);
await shoot('z32-motor-under', 32, [S, S - 18, S + 22]);
await shoot('z32-motor-half', 32, [S - 4, S - 18, S + 22]);
await shoot('z32-motor-after', 32, [S + 10, S - 18, S + 22]);
await page.click('#boatsBtn'); await page.waitForTimeout(300);
await page.screenshot({ path: path.join(outDir, 'z32-off.png') });
await page.click('#boatsBtn');
console.log(JSON.stringify(await page.evaluate(() => window.__VIEWER.stats().motion)));
await browser.close();
