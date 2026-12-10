// Owner's view: the bridge by the pink house with the glass ground floor (route ~455 m),
// normal zoom, live animation, Retina. Frames every 8 s. Usage: node scripts/shot_bridge455.mjs <url> <outdir>
import { chromium } from 'playwright';
import fs from 'fs';
const [url, out] = process.argv.slice(2); fs.mkdirSync(out, { recursive: true });
const P = JSON.parse(fs.readFileSync(new URL('../public/routes.json', import.meta.url))).routes.find(r => r.id === 'boat').points;
let c = 0, i = 1; for (; i < P.length && c < 455; i++) c += Math.hypot(P[i][0] - P[i - 1][0], P[i][2] - P[i - 1][2]);
const b = await chromium.launch(); const page = await (await b.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 })).newPage();
await page.goto(url);
await page.waitForFunction(() => window.__READY === true && window.__VIEWER.stats().motion, null, { timeout: 60000 });
await page.evaluate(([x, z, zm]) => window.__VIEWER.setViewWorld(x, z, zm), [P[i][0], P[i][2], +(process.env.Z || 40)]);
for (let k = 0; k < 6; k++) { await page.waitForTimeout(8000); await page.screenshot({ path: `${out}/live_${k}.png` }); }
console.log(JSON.stringify(await page.evaluate(() => window.__VIEWER.stats().motion)));
await b.close();
