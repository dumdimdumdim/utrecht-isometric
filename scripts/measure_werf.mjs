// T2 werf share: fraction of frame pixels within tolerance 22 of the werf
// terrace reference RGB (197,176,160), full readback at 1280x720@2.
// Usage: node scripts/measure_werf.mjs <url> <view> <outPng?>
import { chromium } from 'playwright';
import fs from 'fs';
const [url, view = 'pilot', outPng] = process.argv.slice(2);
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 720 }, deviceScaleFactor: 2 });
await page.goto(url, { waitUntil: 'commit' });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 60000 });
await page.waitForFunction(() => window.__APP && window.__APP.stats().cellsLoaded >= 64, null, { timeout: 180000 });
await page.evaluate(() => window.__APP.hideUI(true));
await page.evaluate((v) => window.__APP.snapView(v), view);
await page.waitForTimeout(2500);
const png = await page.screenshot();
if (outPng) fs.writeFileSync(outPng, png);
const share = await page.evaluate(async (b64) => {
  const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode();
  const cv = document.createElement('canvas'); cv.width = img.width; cv.height = img.height;
  const c = cv.getContext('2d'); c.drawImage(img, 0, 0);
  const d = c.getImageData(0, 0, img.width, img.height).data;
  let n = 0;
  for (let i = 0; i < d.length; i += 4) {
    if (Math.abs(d[i] - 197) <= 22 && Math.abs(d[i + 1] - 176) <= 22 && Math.abs(d[i + 2] - 160) <= 22) n++;
  }
  return { w: img.width, h: img.height, share: +(n / (img.width * img.height) * 100).toFixed(2) };
}, png.toString('base64'));
console.log(JSON.stringify({ view, ...share }));
await browser.close();
