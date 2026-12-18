// Scratch: slow 3 s pan at the default zoom-8 start view (Pixel 9 emulation) on the live page.
// Logs each tile request (level, size, duration) via CDP and in-flight count; approximates when a
// new tile is drawn from the viewer's tilesLoaded counter sampled every 50 ms.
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
async function slowPan(page, ms) {
  await touch(page, 'touchStart', [{ x: 330, y: 700 }]);
  const steps = 60, t0 = Date.now();
  for (let i = 1; i <= steps; i++) {
    await touch(page, 'touchMove', [{ x: 330 - i * 4, y: 700 - i * 6 }]);
    const wait = (ms / steps) * i - (Date.now() - t0);
    if (wait > 0) await page.waitForTimeout(wait);
  }
  await touch(page, 'touchEnd', []);
}
async function run(browser, label, throttle) {
  const ctx = await browser.newContext({ viewport: { width: 412, height: 915 }, deviceScaleFactor: 2.625, isMobile: true, hasTouch: true, userAgent: UA });
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  await cdp.send('Network.enable');
  if (throttle) await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: throttle.latency, downloadThroughput: throttle.down, uploadThroughput: 1e6 });
  const reqs = new Map();
  cdp.on('Network.requestWillBeSent', e => { if (e.request.url.includes('/tiles_painted_ring/')) reqs.set(e.requestId, { url: e.request.url, t0: e.timestamp }); });
  cdp.on('Network.loadingFinished', e => { const q = reqs.get(e.requestId); if (q) { q.t1 = e.timestamp; q.bytes = e.encodedDataLength; } });
  cdp.on('Network.loadingFailed', e => { const q = reqs.get(e.requestId); if (q) { q.t1 = e.timestamp; q.failed = true; } });
  await page.goto(URL, { waitUntil: 'load', timeout: 120000 });
  await page.waitForTimeout(20000);
  for (let k = 0; k < (+process.env.ZOOM_CLICKS || 0); k++) { await page.click('#zoomIn'); await page.waitForTimeout(1200); }
  await page.waitForTimeout(1500);
  const lvl0 = await page.evaluate(() => window.__VIEWER.stats().level);
  reqs.clear();
  const samples = []; let sampling = true;
  const sampler = (async () => { while (sampling) { const st = await page.evaluate(() => window.__VIEWER.stats()).catch(() => null); if (st) samples.push({ t: Date.now(), loaded: st.tilesLoaded, pending: st.pending, level: st.level }); await page.waitForTimeout(50); } })();
  const start = Date.now();
  await slowPan(page, 3000);
  await page.waitForTimeout(3000);
  sampling = false; await sampler;
  const all = [...reqs.values()];
  const list = all.filter(q => q.t1);
  const rows = list.map(q => ({ L: +q.url.match(/tiles_painted_ring\/(\d+)\//)[1], kb: +(q.bytes / 1024).toFixed(1), ms: Math.round((q.t1 - q.t0) * 1000), failed: !!q.failed }));
  let maxInFlight = 0;
  for (const q of all) { const n = all.filter(o => o.t0 <= q.t0 && (!o.t1 || o.t1 > q.t0)).length; maxInFlight = Math.max(maxInFlight, n); }
  const ms = rows.map(r => r.ms).sort((a, b) => a - b);
  const loadedJumps = []; for (let i = 1; i < samples.length; i++) if (samples[i].loaded > samples[i - 1].loaded) loadedJumps.push(samples[i].t - start);
  const byLevel = rows.reduce((a, r) => { a[r.L] = (a[r.L] || 0) + 1; return a; }, {});
  console.log(JSON.stringify({ label, requests: all.length, finished: rows.length, byLevel, kbPerTile: rows.length ? +(rows.reduce((a, r) => a + r.kb, 0) / rows.length).toFixed(1) : null, fetchMs: { median: ms.length ? ms[Math.floor(ms.length / 2)] : null, worst: ms.length ? ms[ms.length - 1] : null }, failed: rows.filter(r => r.failed).length, maxInFlight, maxPendingSeen: Math.max(0, ...samples.map(s => s.pending)), firstArrivalMs: loadedJumps[0] ?? null, lastArrivalMs: loadedJumps.length ? loadedJumps[loadedJumps.length - 1] : null, arrivals: loadedJumps.length, levelsSeen: [...new Set(samples.map(s => s.level))], levelBeforePan: lvl0 }));
  await ctx.close();
}
(async () => {
  const browser = await chromium.launch({ headless: true, args: GL });
  await run(browser, 'no throttle', null);
  await run(browser, 'mobile-ish 120 ms latency, 5 Mbit/s', { latency: 120, down: 5 * 1024 * 1024 / 8 });
  await browser.close();
})().catch(e => console.log('ERR', e.stack || e.message));
