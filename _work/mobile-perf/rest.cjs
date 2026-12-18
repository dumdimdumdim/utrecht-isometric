// Scratch: load local page as iPhone 13 (DPR 3), wait for rest, report dpr and save a screenshot.
const path = require('path');
const { chromium, devices } = require(path.join(__dirname, '../../node_modules/playwright'));
(async () => {
  const b = await chromium.launch({ headless: true, args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
  const ctx = await b.newContext({ ...devices['iPhone 13'] });
  const p = await ctx.newPage();
  await p.goto(process.env.BENCH_URL, { waitUntil: 'load', timeout: 120000 });
  await p.waitForTimeout(20000);
  const s = await p.evaluate(() => ({ ...window.__VIEWER.stats(), coarse: matchMedia('(pointer: coarse)').matches, canvasW: document.getElementById('view').width, canvasH: document.getElementById('view').height, err: window.__VIEWER_ERROR || null }));
  console.log(JSON.stringify(s));
  await p.screenshot({ path: process.env.OUT });
  await b.close();
})().catch(e => console.log('ERR', e.message));
