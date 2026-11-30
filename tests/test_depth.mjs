// T1b depth tiles: depth decoded from the exported-quality render (RGB 24 bit,
// metres along the camera axis) must match a raycast through the SAME pixel and
// camera within 0.05 m, on 20 random pixels of a pilot tile (level 4).
// Runs the export page in Playwright (WebGL needed); node --test compatible.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { chromium } from 'playwright';
import { frameFromManifest, tilesForBox } from '../src/export/tiles.js';

// deterministic PRNG so the 20 pixels are reproducible
function mulberry32(a) {
  return () => {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// The export page must be served on localhost:8801 (npm run serve -- 8801, or
// scripts/export_tiles.mjs which starts it). Without it the test is skipped, not failed.
async function reachable(url) {
  try { const r = await fetch(url, { signal: AbortSignal.timeout(3000) }); return r.ok; }
  catch { return false; }
}

test('depth tile matches scene raycast within 0.05 m on 20 random pilot pixels', async (t) => {
  if (!(await reachable('http://localhost:8801/export.html'))) {
    return t.skip('localhost:8801 not serving export.html (start: python3 scripts/serve.py 8801)');
  }
  const browser = await chromium.launch();
  try {
    const page = await browser.newPage({ viewport: { width: 600, height: 600 } });
    await page.goto('http://localhost:8801/export.html', { waitUntil: 'commit' });
    await page.waitForFunction(() => window.__EXPORT_READY === true || window.__EXPORT_ERROR, null, { timeout: 240000 });
    const err = await page.evaluate(() => window.__EXPORT_ERROR || null);
    assert.ok(!err, err);
    const { frame, detailBox } = await page.evaluate(() => ({ frame: window.__EXPORT.frame, detailBox: window.__EXPORT.detailBox }));
    const f = frameFromManifest(frame);
    const tiles = tilesForBox(f, 4, detailBox);
    const [tx, ty] = tiles[Math.floor(tiles.length / 2)];
    const rnd = mulberry32(20261129);
    const pixels = Array.from({ length: 20 }, () => [Math.floor(rnd() * 512), Math.floor(rnd() * 512)]);
    const res = await page.evaluate(([L, tx, ty, pixels]) => window.__EXPORT.depthCheck(L, tx, ty, pixels), [4, tx, ty, pixels]);
    let hits = 0;
    for (const r of res) {
      if (r.tileDepth === null && r.rayDepth === null) continue; // both see paper
      assert.ok(r.tileDepth !== null && r.rayDepth !== null, `pixel ${r.px},${r.py}: tile ${r.tileDepth} ray ${r.rayDepth}`);
      assert.ok(Math.abs(r.tileDepth - r.rayDepth) <= 0.05, `pixel ${r.px},${r.py}: |${r.tileDepth} - ${r.rayDepth}| > 0.05`);
      hits++;
    }
    assert.ok(hits >= 15, `only ${hits}/20 pixels on surfaces`);
  } finally {
    await browser.close();
  }
});
