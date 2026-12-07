// Shots along the werf through each passage listed in _sample/city/reports/bridge_passages.json
// usage: node scripts/bridge_shots_werf.mjs <url> <passages.json> <outdir>
import { chromium } from 'playwright';
import fs from 'fs';
const [url, pj, out] = process.argv.slice(2);
const P = JSON.parse(fs.readFileSync(pj, 'utf8'));
const b = await chromium.launch();
const p = await (await b.newContext({ viewport: { width: 900, height: 600 }, deviceScaleFactor: 1 })).newPage();
await p.goto(url, { waitUntil: 'commit' });
await p.waitForFunction(() => window.__READY === true, null, { timeout: 90000 });
await p.waitForFunction(() => window.__APP.stats().cellsLoaded >= 64, null, { timeout: 180000 });
let i = 0;
for (const q of P) {
  for (const dir of [1, -1]) {
    const [a, c] = dir > 0 ? [q.a, q.b] : [q.b, q.a];
    await p.evaluate(([a, c]) => {
      const A = window.__APP; A.snapView('pilot'); A.hideUI(true);
      for (const e of document.body.children) if (e.tagName !== 'CANVAS' && !e.querySelector('canvas')) e.style.display = 'none';
      const dx = c[0] - a[0], dz = c[1] - a[1], L = Math.hypot(dx, dz);
      const cam = A.camera;
      cam.position.set(a[0] - dx / L * 6, 2.3, a[1] - dz / L * 6);
      cam.near = 0.1; cam.far = 400; cam.zoom = 1000 / 3.2; cam.up.set(0, 1, 0);
      cam.lookAt(c[0], 1.6, c[1]); cam.updateProjectionMatrix();
      A.vc.controls.enabled = false; A.vc.update = () => {}; A.vc.controls.update = () => {}; A.buildings.update(A.vc.target, 30); A.renderOnce();
    }, [a, c]);
    await p.waitForTimeout(1500);
    await p.evaluate(() => window.__APP.renderOnce());
    await p.screenshot({ path: `${out}/werf_${i}_${dir > 0 ? 'f' : 'b'}.png` });
  }
  i++;
}
await b.close();
