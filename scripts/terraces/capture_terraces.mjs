// Close-ups of the café terrace layer on the local painted_terraces.html.
// No server: the browser's requests to http://local.test/ are answered from the repo files.
// Run: node scripts/terraces/capture_terraces.mjs  -> review/terraces_live/*.png + report.json
import { chromium } from 'playwright';
import fs from 'fs';
import path from 'path';
const ROOT = process.cwd();
const ZOOM = +(process.env.ZOOM || 20);
const TYPES = { '.html': 'text/html', '.js': 'text/javascript', '.mjs': 'text/javascript', '.json': 'application/json',
  '.png': 'image/png', '.webp': 'image/webp', '.jpg': 'image/jpeg', '.css': 'text/css', '.bin': 'application/octet-stream' };
const data = JSON.parse(fs.readFileSync('public/data/terraces.json', 'utf8'));
const venues = [];
const ONLY = process.env.ONLY ? process.env.ONLY.split(',') : null;   // e.g. ONLY=Neude,Tolsteeg
for (const it of data.items) if (!venues.find(v => v.venue === it.venue) && (!ONLY || ONLY.some(o => it.venue.includes(o)))) {
  const own = data.items.filter(q => q.venue === it.venue);   // centre on the middle of the venue's tables
  venues.push({ ...it, x: own.reduce((a, q) => a + q.x, 0) / own.length, z: own.reduce((a, q) => a + q.z, 0) / own.length });
}
fs.mkdirSync('review/terraces_live', { recursive: true });
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: 760, height: 520 }, deviceScaleFactor: 1 });
await p.route('http://local.test/**', async (route) => {
  const u = new URL(route.request().url());
  const f = path.join(ROOT, decodeURIComponent(u.pathname));
  if (!f.startsWith(ROOT) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) return route.fulfill({ status: 404, body: '' });
  route.fulfill({ status: 200, body: fs.readFileSync(f), contentType: TYPES[path.extname(f)] || 'application/octet-stream' });
});
const errs = []; p.on('pageerror', e => errs.push(String(e))); p.on('console', m => { if (m.type() === 'error') errs.push(m.text()); });
await p.goto('http://local.test/painted_terraces.html');
await p.waitForFunction(() => window.__READY || window.__VIEWER_ERROR, null, { timeout: 90000 });
await p.waitForFunction(() => window.__VIEWER.terraces(), null, { timeout: 20000 });
const settle = async () => {
  for (let i = 0; i < 60; i++) { const s = await p.evaluate(() => window.__VIEWER.stats().pending); if (!s) break; await p.waitForTimeout(250); }
  await p.waitForTimeout(900);
};
const out = [];
for (const [i, v] of venues.entries()) {
  await p.evaluate(([x, z, zm]) => window.__VIEWER.setViewWorld(x, z, zm), [v.x, v.z, ZOOM]);
  await settle();
  const st = await p.evaluate(() => window.__VIEWER.terraces().stats());
  const f = `review/terraces_live/${String(i).padStart(2, '0')}.png`;
  await p.screenshot({ path: f });
  out.push({ venue: v.venue, file: f, ...st });
}
const v = venues[0];
await p.evaluate(([x, z, zm]) => window.__VIEWER.setViewWorld(x, z, zm), [v.x, v.z, ZOOM]);
await p.evaluate(() => window.__VIEWER.terraces().setEnabled(false)); await settle();
await p.screenshot({ path: 'review/terraces_live/00_off.png' });
await p.evaluate(() => window.__VIEWER.terraces().setEnabled(true));
// animation: three frames 6 s apart at the venue with a waiter
const wv = data.items.find(i => i.path) || v;
await p.evaluate(([x, z, zm]) => window.__VIEWER.setViewWorld(x, z, zm), [wv.x, wv.z, ZOOM]); await settle();
for (let i = 0; i < 3; i++) { await p.screenshot({ path: `review/terraces_live/anim_${i}.png` }); await p.waitForTimeout(6000); }
fs.writeFileSync('review/terraces_live/report.json', JSON.stringify({ errs, out }, null, 1));
console.log(JSON.stringify({ errs: errs.slice(0, 8), out }, null, 0));
await b.close();
