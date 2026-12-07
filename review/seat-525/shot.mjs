// Screenshot of the seat sample: node review/seat-525/shot.mjs <url> <out.png> <x> <z> <zoom>
import { chromium } from 'playwright';
const [url, out, x, z, zoom] = process.argv.slice(2);
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 });
await page.goto(url, { waitUntil: 'commit' });
await page.waitForFunction(() => window.__READY === true, null, { timeout: 60000 });
await page.waitForFunction(() => window.__APP && window.__APP.stats().cellsLoaded >= 64, null, { timeout: 120000 });
await page.evaluate(([x, z, zoom]) => {
  const A = window.__APP, t = A.vc.controls.target, cam = A.camera;
  t.set(x, 3, z);
  const d = new cam.position.constructor(1, 1, 1).normalize();
  cam.position.copy(t).addScaledVector(d, 120);
  cam.zoom = zoom; cam.updateProjectionMatrix(); cam.lookAt(t);
  A.vc.controls.update && A.vc.controls.update(); A.invalidate();
}, [+x, +z, +zoom]);
await page.waitForTimeout(1500);
await page.screenshot({ path: out });
await browser.close();
console.log('saved', out);
