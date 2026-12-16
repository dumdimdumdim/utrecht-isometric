import { chromium } from 'playwright'; import fs from 'fs'; import path from 'path';
const ROOT = process.cwd(), [X, Z, ZM, OUT] = [+process.argv[2], +process.argv[3], +process.argv[4], process.argv[5]];
const T = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.webp': 'image/webp' };
const b = await chromium.launch(); const p = await b.newPage({ viewport: { width: 1000, height: 800 }, deviceScaleFactor: +(process.env.DPR || 1) });
await p.route('http://local.test/**', r => { const f = path.join(ROOT, decodeURIComponent(new URL(r.request().url()).pathname));
  if (!fs.existsSync(f) || fs.statSync(f).isDirectory()) return r.fulfill({ status: 404, body: '' });
  r.fulfill({ status: 200, body: fs.readFileSync(f), contentType: T[path.extname(f)] || 'application/octet-stream' }); });
await p.goto('http://local.test/painted_terraces.html'); await p.waitForFunction(() => window.__READY);
await p.evaluate(([x, z, zm]) => window.__VIEWER.setViewWorld(x, z, zm), [X, Z, ZM]);
for (let i = 0; i < 60; i++) { if (!(await p.evaluate(() => window.__VIEWER.stats().pending))) break; await p.waitForTimeout(250); }
await p.waitForTimeout(1200); await p.screenshot({ path: OUT }); await b.close();
