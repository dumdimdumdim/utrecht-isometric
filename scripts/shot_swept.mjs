// QA: the red boat-lane view; whole map + a few close-ups; also tests a comment round trip.
// Usage: node scripts/shot_swept.mjs <base-url> <outdir>
import { chromium } from 'playwright';
const [base, out] = process.argv.slice(2);
const b = await chromium.launch();
const page = await (await b.newContext({ viewport: { width: 1200, height: 800 }, deviceScaleFactor: 1 })).newPage();
page.on('pageerror', e => console.log('pageerror', e.message));
page.on('dialog', d => d.accept('тест комментария'));
await page.goto(base + '/painted.html?swept=1');
await page.waitForFunction(() => window.__READY === true && window.__VIEWER.stats().motion, null, { timeout: 60000 });
const idle = async () => { await page.waitForTimeout(400); await page.waitForFunction(() => window.__VIEWER.stats().pending === 0, null, { timeout: 30000 }); await page.waitForTimeout(400); };
await idle(); await page.screenshot({ path: out + '/swept_all.png' });
const spots = JSON.parse(process.env.SPOTS || '[]');
for (const [i, [x, z, zm]] of spots.entries()) {
  await page.evaluate(([x, z, zm]) => window.__VIEWER.setViewWorld(x, z, zm), [x, z, zm]); await idle();
  await page.screenshot({ path: `${out}/swept_${i}.png` });
}
await page.click('#commentBtn'); await page.mouse.click(600, 400); await page.waitForTimeout(500);
console.log('pins', await page.$$eval('#pins .pin', e => e.length), await (await fetch(base + '/api/comments')).text());
await b.close();
