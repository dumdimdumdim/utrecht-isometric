// Scratch: which interaction janks on a phone emulation? pan, zoom buttons, pinch; boats on/off.
const path = require('path');
const { chromium, devices } = require(path.join(__dirname, '../../node_modules/playwright'));
const URL = process.env.BENCH_URL || 'https://dumdimdumdim.github.io/utrecht-isometric/painted.html';
const GL = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
const INIT = () => {
  window.__rafGaps = []; let last = 0;
  const loop = (t) => { if (last) window.__rafGaps.push(t - last); last = t; requestAnimationFrame(loop); };
  requestAnimationFrame(loop);
  window.__tasks = [];
  try { new PerformanceObserver(l => { for (const e of l.getEntries()) window.__tasks.push(e.duration); }).observe({ type: 'longtask', buffered: true }); } catch (e) {}
};
async function scenario(browser, name, noBoats, act) {
  const ctx = await browser.newContext({ viewport: { width: 412, height: 915 }, deviceScaleFactor: 2.625, isMobile: true, hasTouch: true, userAgent: 'Mozilla/5.0 (Linux; Android 14; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36' });
  const page = await ctx.newPage();
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  await page.addInitScript(INIT);
  if (noBoats) await ctx.route('**/painted.html*', async r => { const resp = await r.fetch(); await r.fulfill({ response: resp, body: (await resp.text()).replace("kinds: ['boat']", 'kinds: []') }); });
  await page.goto(URL, { waitUntil: 'load', timeout: 120000 });
  await page.waitForTimeout(20000);
  await page.evaluate(() => { window.__rafGaps = []; window.__tasks = []; });
  const s0 = await page.evaluate(() => window.__VIEWER.stats().motion && window.__VIEWER.stats().motion.draws);
  await act(page);
  const r = await page.evaluate(() => {
    const g = window.__rafGaps.slice(1); const sorted = [...g].sort((a, b) => a - b);
    const st = window.__VIEWER.stats();
    return { frames: g.length, medianGapMs: +sorted[Math.floor(sorted.length / 2)].toFixed(1), p95GapMs: +sorted[Math.floor(sorted.length * 0.95)].toFixed(1), worstGapMs: +Math.max(...g).toFixed(0), longTasks: window.__tasks.length, longMaxMs: Math.round(Math.max(0, ...window.__tasks)), dpr: st.dpr, level: st.level, motionDraws: st.motion && st.motion.draws, motionAvgMs: st.motion && st.motion.avgFrameMs, dpr1: window.devicePixelRatio };
  });
  r.motionDrawsDuring = (r.motionDraws || 0) - (s0 || 0);
  console.log(JSON.stringify({ scenario: name, boats: !noBoats, ...r }));
  await ctx.close();
}
async function pan(page) {
  for (let k = 0; k < 4; k++) {
    await page.mouse.move(250, 500); await page.mouse.down();
    for (let i = 1; i <= 25; i++) await page.mouse.move(250 - i * 8, 500 + (k % 2) * 2);
    await page.mouse.up();
  }
}
async function zoomButtons(page) {
  for (let k = 0; k < 4; k++) { await page.click('#zoomIn'); await page.waitForTimeout(400); }
  for (let k = 0; k < 4; k++) { await page.click('#zoomOut'); await page.waitForTimeout(400); }
}
async function pinch(page) {
  const cx = 195, cy = 420;
  for (let k = 0; k < 2; k++) {
    const d0 = 40, d1 = 160;
    const pts = (d) => [{ x: cx - d, y: cy }, { x: cx + d, y: cy }];
    await cdp0(page, 'touchStart', pts(d0));
    for (let i = 1; i <= 20; i++) await cdp0(page, 'touchMove', pts(d0 + (d1 - d0) * i / 20));
    await cdp0(page, 'touchEnd', []);
    await page.waitForTimeout(300);
    await cdp0(page, 'touchStart', pts(d1));
    for (let i = 1; i <= 20; i++) await cdp0(page, 'touchMove', pts(d1 - (d1 - d0) * i / 20));
    await cdp0(page, 'touchEnd', []);
  }
}
const cdps = new WeakMap();
async function cdp0(page, type, pts) {
  let c = cdps.get(page); if (!c) { c = await page.context().newCDPSession(page); cdps.set(page, c); }
  await c.send('Input.dispatchTouchEvent', { type, touchPoints: pts.map((p, i) => ({ x: p.x, y: p.y, id: i })) });
}
(async () => {
  const browser = await chromium.launch({ headless: true, args: GL });
  for (let rep = 1; rep <= 2; rep++) { await scenario(browser, "zoom buttons", false, zoomButtons); await scenario(browser, "pinch", false, pinch); }
  await browser.close();
})().catch(e => console.log('ERR', e.stack || e.message));
