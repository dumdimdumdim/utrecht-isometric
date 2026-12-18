// Scratch: long touch swipes into unloaded areas on the live page (Pixel 9 emulation).
// Records tile request start/finish times and how many tiles were still pending during the swipes.
const path = require('path');
const { chromium } = require(path.join(__dirname, '../../node_modules/playwright'));
const URL = 'https://dumdimdumdim.github.io/utrecht-isometric/painted.html';
const GL = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
const UA = 'Mozilla/5.0 (Linux; Android 14; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36';
const cdpOf = new WeakMap();
async function touch(page, type, pts) {
  let c = cdpOf.get(page); if (!c) { c = await page.context().newCDPSession(page); cdpOf.set(page, c); }
  await c.send('Input.dispatchTouchEvent', { type, touchPoints: pts.map((p, i) => ({ x: p.x, y: p.y, id: i })) });
}
async function longSwipes(page) {
  // 6 strokes of ~25 steps each, alternating directions so the view walks across the map
  const dirs = [[-1, 0], [0, -1], [1, 0], [0, 1], [-1, 0], [0, 1]];
  for (const [dx, dy] of dirs) {
    await touch(page, 'touchStart', [{ x: 200, y: 450 }]);
    for (let i = 1; i <= 25; i++) await touch(page, 'touchMove', [{ x: 200 + dx * i * 12, y: 450 + dy * i * 12 }]);
    await touch(page, 'touchEnd', []);
    await page.waitForTimeout(100);
  }
}
async function run(browser, label, throttle) {
  const ctx = await browser.newContext({ viewport: { width: 412, height: 915 }, deviceScaleFactor: 2.625, isMobile: true, hasTouch: true, userAgent: UA });
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  if (throttle) await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: throttle.latency, downloadThroughput: throttle.down, uploadThroughput: 1e6 });
  const tiles = new Map(); let swipeStart = 0;
  page.on('request', r => { if (r.url().includes('/tiles_painted_ring/')) tiles.set(r.url(), { t0: Date.now() }); });
  page.on('requestfinished', r => { const q = tiles.get(r.url()); if (q && !q.t1) q.t1 = Date.now(); });
  page.on('requestfailed', r => { const q = tiles.get(r.url()); if (q && !q.t1) { q.t1 = Date.now(); q.failed = true; } });
  await page.goto(URL, { waitUntil: 'load', timeout: 120000 });
  await page.waitForTimeout(20000);
  tiles.clear();
  // sample pending count every 150 ms while swiping
  const samples = []; let sampling = true;
  const sampler = (async () => { while (sampling) { const st = await page.evaluate(() => window.__VIEWER.stats()).catch(() => null); if (st) samples.push(st.pending); await page.waitForTimeout(150); } })();
  swipeStart = Date.now();
  await longSwipes(page);
  const swipeMs = Date.now() - swipeStart;
  await page.waitForTimeout(4000);
  sampling = false; await sampler;
  const done = [...tiles.values()].filter(q => q.t1);
  const dur = done.map(q => q.t1 - q.t0).sort((a, b) => a - b);
  const q = p => dur.length ? dur[Math.min(dur.length - 1, Math.floor(p * dur.length))] : null;
  const err = await page.evaluate(() => window.__VIEWER_ERROR || null);
  console.log(JSON.stringify({ label, swipeMs, tileRequests: tiles.size, finished: done.length, failed: [...tiles.values()].filter(q => q.failed).length, fetchMs: { median: q(0.5), p90: q(0.9), max: dur.length ? dur[dur.length - 1] : null }, maxPending: Math.max(0, ...samples), pendingSamplesOver0: samples.filter(x => x > 0).length, samples: samples.length, err }));
  await ctx.close();
}
(async () => {
  const browser = await chromium.launch({ headless: true, args: GL });
  await run(browser, 'no network throttle', null);
  await run(browser, 'mobile-ish: 120 ms latency, 5 Mbit/s', { latency: 120, down: 5 * 1024 * 1024 / 8 });
  await browser.close();
})().catch(e => console.log('ERR', e.stack || e.message));
