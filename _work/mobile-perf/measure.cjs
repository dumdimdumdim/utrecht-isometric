// Scratch measurement script: iPhone 13 emulation, CPU throttle 4x, live Pages URL.
const path = require('path');
const fs = require('fs');
const { chromium, devices } = require(path.join(__dirname, '../../node_modules/playwright'));
const URL = process.env.BENCH_URL || 'https://dumdimdumdim.github.io/utrecht-isometric/painted.html';
const MEASURE_MS = 10000, SETTLE_MS = 20000;
const GL = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'];
const NOT_FOUND = [];

const INIT = () => {
  window.__frames = 0; window.__tasks = [];
  const loop = () => { window.__frames++; requestAnimationFrame(loop); };
  requestAnimationFrame(loop);
  try {
    new PerformanceObserver(list => {
      for (const e of list.getEntries()) window.__tasks.push(e.duration);
    }).observe({ type: 'longtask', buffered: true });
  } catch (err) { window.__tasksErr = String(err); }
};

async function run(browser, { dpr, hideTerraces, noBoats, pan }) {
  const ctx = await browser.newContext({ ...devices['iPhone 13'], deviceScaleFactor: dpr });
  const page = await ctx.newPage();
  page.on('response', r => { if (r.status() === 404) NOT_FOUND.push(r.url()); });
  const cdp = await ctx.newCDPSession(page);
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  await page.addInitScript(INIT);
  if (noBoats) {
    await ctx.route('**/painted.html*', async route => {
      const resp = await route.fetch();
      const body = (await resp.text()).replace("kinds: ['boat']", 'kinds: []');
      await route.fulfill({ response: resp, body });
    });
  }
  await page.goto(URL, { waitUntil: 'load', timeout: 120000 });
  await page.waitForTimeout(SETTLE_MS);
  if (hideTerraces) {
    await page.click('#terracesBtn', { timeout: 15000 }).catch(e => console.log('terrace click failed', e.message));
    await page.waitForTimeout(3000);
  }
  await page.evaluate(() => { window.__frames = 0; window.__tasks = []; });
  if (pan) {
    const t1 = Date.now(); let x = 250, dir = -1;
    while (Date.now() - t1 < MEASURE_MS) {
      await page.mouse.move(x, 500); await page.mouse.down();
      for (let i = 1; i <= 20; i++) await page.mouse.move(x + dir * i * 8, 500 + i * 2);
      await page.mouse.up(); dir = -dir; x = dir < 0 ? 250 : 150;
    }
  } else {
    await page.waitForTimeout(MEASURE_MS);
  }
  const r = await page.evaluate(() => ({
    fps: +(window.__frames / 10).toFixed(1),
    longTaskCount: window.__tasks.length,
    longTaskTotalMs: Math.round(window.__tasks.reduce((a, b) => a + b, 0)),
    longTaskMaxMs: Math.round(Math.max(0, ...window.__tasks)),
    heapMB: performance.memory ? Math.round(performance.memory.usedJSHeapSize / 1048576) : null,
    dpr: window.__VIEWER && window.__VIEWER.stats().dpr,
    terraceBtn: (document.getElementById('terracesBtn') || {}).className || null,
  }));
  await ctx.close();
  return r;
}

(async () => {
  const variants = [
    { name: 'base DPR3', dpr: 3 },
    { name: 'no terraces', dpr: 3, hideTerraces: true },
    { name: 'no boats', dpr: 3, noBoats: true },
    { name: 'base DPR1', dpr: 1 },
    { name: 'base DPR3 pan', dpr: 3, pan: true },
    { name: 'no terraces DPR3 pan', dpr: 3, hideTerraces: true, pan: true },
    { name: 'no boats DPR3 pan', dpr: 3, noBoats: true, pan: true },
    { name: 'base DPR1 pan', dpr: 1, pan: true },
  ].filter(v => !process.env.ONLY || v.name.endsWith(process.env.ONLY));
  let browser = null;
  for (let attempt = 1; attempt <= 2 && !browser; attempt++) {
    try { browser = await chromium.launch({ headless: true, args: GL }); }
    catch (e) { console.log('launch attempt', attempt, 'failed:', e.message.split('\n')[0]); }
  }
  if (!browser) { console.log('STOP: browser cannot launch'); process.exit(2); }
  const out = [];
  for (const v of variants) {
    for (let rep = 1; rep <= 2; rep++) {
      const t0 = Date.now();
      const r = await run(browser, v);
      const row = { variant: v.name, rep, ...r, secs: Math.round((Date.now() - t0) / 1000) };
      console.log(JSON.stringify(row));
      out.push(row);
    }
  }
  console.log('404 URLs:', JSON.stringify([...new Set(NOT_FOUND)]));
  fs.writeFileSync(path.join(__dirname, 'raw.json'), JSON.stringify(out, null, 2));
  await browser.close();
})().catch(e => { console.log('ERROR', e.message); process.exit(1); });
