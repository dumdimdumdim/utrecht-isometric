const path = require('path');
const { chromium, devices } = require(path.join(__dirname, '../../node_modules/playwright'));
(async () => {
  const b = await chromium.launch({ headless: true, args: ['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist'] });
  const ctx = await b.newContext({ ...devices['iPhone 13'] });
  const p = await ctx.newPage();
  const errs = [];
  p.on('console', m => { if (['error','warning'].includes(m.type())) errs.push(m.type()+': '+m.text().slice(0,200)); });
  p.on('pageerror', e => errs.push('pageerror: '+e.message.slice(0,200)));
  await p.goto('https://dumdimdumdim.github.io/utrecht-isometric/painted.html', { waitUntil: 'load', timeout: 120000 });
  await p.waitForTimeout(20000);
  const info = await p.evaluate(() => ({ canvases: [...document.querySelectorAll('canvas')].map(c => [c.width, c.height]), title: document.title, bodyLen: document.body.innerHTML.length }));
  console.log(JSON.stringify(info));
  console.log(errs.slice(0, 15).join('\n'));
  await p.screenshot({ path: path.join(__dirname, 'probe.png') });
  await b.close();
})().catch(e => console.log('ERR', e.message));
