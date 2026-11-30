// T1b acceptance frames: boat before / half-under / under (with cyclist on the
// deck) / after the Maartensbrug arch, at two zoom levels (L4 and L5), plus
// building-card frames at 1280x720 and 390x844 (bottom sheet <= 40% height).
// Motion is paused and route distances set explicitly so frames are repeatable.
//
// Usage: node scripts/capture_motion.mjs <viewer-url> <outdir>
import { chromium } from 'playwright';
import fs from 'fs';
import path from 'path';
import { frameFromManifest, worldToPixel } from '../src/export/tiles.js';

const [url, outDir] = process.argv.slice(2);
if (!url || !outDir) { console.error('usage: capture_motion.mjs <viewer-url> <outdir>'); process.exit(2); }
fs.mkdirSync(outDir, { recursive: true });

const routes = JSON.parse(fs.readFileSync(new URL('../public/routes.json', import.meta.url)));
const boat = routes.routes.find(r => r.id === 'boat');
const cum = [0];
for (let i = 1; i < boat.points.length; i++) {
  cum.push(cum[i - 1] + Math.hypot(boat.points[i][0] - boat.points[i - 1][0], boat.points[i][2] - boat.points[i - 1][2]));
}
let bi = 0, bd = Infinity;
boat.points.forEach((p, i) => { const d = Math.hypot(p[0] - 34, p[2] + 146); if (d < bd) { bd = d; bi = i; } });
const S_BRIDGE = cum[bi];
const meta = JSON.parse(fs.readFileSync(new URL('../public/data/buildings_meta.json', import.meta.url)));
const cardB = meta.find(b => b.cx > 5 && b.cx < 40 && b.cz > -235 && b.cz < -185 && b.h > 10);

const browser = await chromium.launch();
const settle = async (page, ms = 1200) => {
  await page.waitForTimeout(250);
  await page.waitForFunction(() => window.__VIEWER.stats().pending === 0, null, { timeout: 30000 });
  await page.waitForTimeout(ms);
};
try {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 2 });
  const page = await ctx.newPage();
  await page.goto(url, { waitUntil: 'commit' });
  await page.waitForFunction(() => window.__READY === true, null, { timeout: 60000 });
  await settle(page, 400);
  await page.evaluate(() => window.__VIEWER.motion().pause(true));

  const shoot = async (name, zoom, boatD, cyclistD) => {
    await page.evaluate(([z]) => window.__VIEWER.setViewWorld(34, -146, z), [zoom]);
    await settle(page);
    await page.evaluate(([bd, cd]) => {
      const m = window.__VIEWER.motion();
      m.setDistance('boat', bd); m.setDistance('cyclist', cd); m.setDistance('pedestrian', 74);
    }, [S_BRIDGE + boatD, cyclistD]);
    await page.waitForTimeout(900);   // depth tiles land
    await page.evaluate(([bd, cd]) => {
      const m = window.__VIEWER.motion();
      m.setDistance('boat', bd); m.setDistance('cyclist', cd); m.setDistance('pedestrian', 74);
    }, [S_BRIDGE + boatD, cyclistD]);
    await page.waitForTimeout(200);
    const file = path.join(outDir, name + '.png');
    await page.screenshot({ path: file });
    console.log(file);
  };
  await shoot('boat-before', 32, -14, 2);
  await shoot('boat-half', 32, -3, 4);
  await shoot('boat-under-cyclist', 32, 0, 6.5);
  await shoot('boat-after', 32, 14, 11);
  await shoot('boat-before-l4', 8, -14, 2);
  await shoot('boat-under-cyclist-l4', 8, 0, 6.5);

  // animation cost + idle behaviour with motion live
  await page.evaluate(() => { const m = window.__VIEWER.motion(); m.clearManual(); m.pause(false); });
  await page.waitForTimeout(3000);
  const live = await page.evaluate(() => window.__VIEWER.stats().motion);
  await page.evaluate(() => window.__VIEWER.fit());
  await page.waitForTimeout(600);
  const idle = await page.evaluate(() => window.__VIEWER.stats().motion);
  fs.writeFileSync(path.join(outDir, 'motion-stats.json'), JSON.stringify({ live, idleOverview: idle }, null, 1));
  console.log(path.join(outDir, 'motion-stats.json'), JSON.stringify({ live, idleOverview: idle }));

  // card at desktop: centre on a real building and click it
  await page.evaluate(([x, z]) => window.__VIEWER.setViewWorld(x, z, 8), [cardB.cx, cardB.cz]);
  await settle(page);
  await page.mouse.click(640, 332);
  await page.waitForFunction(() => window.__VIEWER.stats().cards.open, null, { timeout: 15000 });
  await page.waitForTimeout(300);
  await page.screenshot({ path: path.join(outDir, 'card-open-1280x720.png') });
  console.log(path.join(outDir, 'card-open-1280x720.png'));
  await ctx.close();

  // card at mobile: bottom sheet, height fraction, swipe-close
  const mob = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 3 });
  const mp = await mob.newPage();
  await mp.goto(url, { waitUntil: 'commit' });
  await mp.waitForFunction(() => window.__READY === true, null, { timeout: 60000 });
  await settle(mp, 400);
  await mp.evaluate(([x, z]) => window.__VIEWER.setViewWorld(x, z, 8), [cardB.cx, cardB.cz]);
  await settle(mp);
  await mp.mouse.click(195, 372);
  await mp.waitForFunction(() => window.__VIEWER.stats().cards.open, null, { timeout: 15000 });
  await mp.waitForTimeout(300);
  const cardRect = await mp.evaluate(() => {
    const r = document.getElementById('card').getBoundingClientRect();
    return { h: Math.round(r.height), frac: +(r.height / innerHeight).toFixed(4) };
  });
  await mp.screenshot({ path: path.join(outDir, 'card-open-390x844.png') });
  console.log(path.join(outDir, 'card-open-390x844.png'), JSON.stringify(cardRect));
  // swipe down closes
  await mp.mouse.move(195, 700); await mp.mouse.down();
  await mp.mouse.move(195, 800, { steps: 8 }); await mp.mouse.up();
  await mp.waitForTimeout(300);
  const closed = await mp.evaluate(() => !window.__VIEWER.stats().cards.open);
  fs.writeFileSync(path.join(outDir, 'card-coverage.json'), JSON.stringify({ ...cardRect, swipeClosed: closed }, null, 1));
  console.log('swipeClosed:', closed);
  await mob.close();
} finally {
  await browser.close();
}
