import { chromium } from 'playwright';
const [url, out, ...pts] = process.argv.slice(2);
const b = await chromium.launch();
const p = await (await b.newContext({ viewport: { width: 900, height: 700 }, deviceScaleFactor: 2 })).newPage();
await p.goto(url, { waitUntil: 'commit' });
await p.waitForFunction(() => window.__READY === true, null, { timeout: 90000 });
await p.waitForFunction(() => window.__APP.stats().cellsLoaded >= 64, null, { timeout: 420000 });
for (const s of pts) {
  const [name, x, z, hh, nb] = s.split(',');
  p.on("console", m => { if (m.text().startsWith("KEYS")) console.log(m.text()); });
  await p.evaluate(([x, z, hh, nb]) => {
    const A = window.__APP; A.snapView('pilot'); A.hideUI(true); for (const e of document.body.children) if (e.tagName !== 'CANVAS' && !e.querySelector('canvas')) e.style.display = 'none';
    const t = A.vc.target; const off = A.camera.position.clone().sub(t);
    t.set(x, 3, z); A.camera.position.copy(t).add(off); A.camera.zoom = 1000 / hh; A.camera.updateProjectionMatrix();
    A.vc.controls.update(); A.buildings.update(t, hh); A.renderOnce();
    if (nb) { const sc = A.scene; console.log('KEYS', Object.keys(A).join(' ')); if (sc) sc.traverse(o => { if (o.isMesh && o.geometry) { o.geometry.computeBoundingBox(); const bb = o.geometry.boundingBox; if (bb.max.y > 7 && !(o.name||'').match(/bridge/i)) o.visible = false; } }); A.renderOnce(); }
  }, [+x, +z, +(hh || 30), nb]);
  await p.waitForTimeout(2500);
  await p.evaluate(() => window.__APP.renderOnce());
  await p.screenshot({ path: `${out}/${name}.png` });
}
await b.close();
