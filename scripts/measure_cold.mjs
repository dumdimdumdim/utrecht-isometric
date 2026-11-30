// Cold-load measurement: fresh Chromium browser per run, HTTP cache disabled
// via CDP Network.setCacheDisabled. Per run records: requests/bytes until
// window.__READY, ms until __READY, ms until all 64 cells are loaded, and all
// bytes over a 20 s window (plus streets.bin and cell_* splits).
// Byte accounting uses in-page Resource Timing (same timeOrigin as the
// __READY poll, so no cross-clock mapping is needed).
//
// Usage: node scripts/measure_cold.mjs <url> <WxH@DPR> <runs> <out.json>
// Merges into out.json if it exists (raw runs for this viewport replaced,
// medians recomputed per viewport).

import { chromium } from 'playwright';
import fs from 'fs';
import path from 'path';

const [url, vpSpec, runsArg, outPath] = process.argv.slice(2);
if (!url || !vpSpec || !runsArg || !outPath) {
  console.error('usage: measure_cold.mjs <url> <WxH@DPR> <runs> <out.json>');
  process.exit(2);
}
const m = vpSpec.match(/^(\d+)x(\d+)@([\d.]+)$/);
if (!m) { console.error('viewport must be WxH@DPR, e.g. 1280x720@2'); process.exit(2); }
const viewport = { width: +m[1], height: +m[2] };
const dpr = +m[3];
const runs = +runsArg;
const WINDOW_MS = 20000;

const INIT = () => {
  performance.setResourceTimingBufferSize(2000);
  window.__T0 = { ready: 0, cells: 0 };
  const iv = setInterval(() => {
    const t = performance.now();
    if (!window.__T0.ready && window.__READY === true) window.__T0.ready = t;
    if (!window.__T0.cells && window.__APP && window.__APP.stats) {
      try { if (window.__APP.stats().cellsLoaded >= 64) window.__T0.cells = t; } catch (e) { /* mid-build */ }
    }
  }, 10);
  setTimeout(() => clearInterval(iv), 90000);
};

async function measureRun() {
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({ viewport, deviceScaleFactor: dpr });
    const page = await context.newPage();
    await page.addInitScript(INIT);
    const cdp = await context.newCDPSession(page);
    await cdp.send('Network.enable');
    await cdp.send('Network.setCacheDisabled', { cacheDisabled: true });

    await page.goto(url, { waitUntil: 'commit' });
    await new Promise((r) => setTimeout(r, WINDOW_MS));

    const cellsAt20 = await page.evaluate(() => {
      try { return window.__APP ? window.__APP.stats().cellsLoaded : -1; } catch (e) { return -1; }
    });
    // cells64 may land after the 20 s byte window; keep waiting for the
    // timestamp (byte accounting below stays anchored to the 20 s mark).
    // T1 extension: pages without cell streaming (tile viewer) declare
    // window.__NO_CELLS = true; the cells wait is skipped, msToCells64 = null.
    const noCells = await page.evaluate(() => window.__NO_CELLS === true);
    if (!noCells) {
      await page.waitForFunction(() => window.__T0 && window.__T0.cells > 0, null, { timeout: 70000 }).catch(() => {});
    }

    const snap = await page.evaluate(() => {
      const res = performance.getEntriesByType('resource')
        .map((e) => ({ name: e.name, end: e.responseEnd, bytes: e.encodedBodySize }));
      const nav = performance.getEntriesByType('navigation')[0];
      const doc = nav ? [{ name: nav.name, end: nav.responseEnd, bytes: nav.encodedBodySize }] : [];
      return {
        t0: window.__T0,
        entries: doc.concat(res),
        appOk: !!(window.__APP && window.__APP.stats) || !!window.__VIEWER,
        cellsFinal: (() => { try { return window.__APP.stats().cellsLoaded; } catch (e) { return -1; } })(),
      };
    });
    snap.cellsAt20 = cellsAt20;
    await context.close();
    return snap;
  } finally {
    await browser.close();
  }
}

function summarize(s) {
  const ready = s.t0 ? s.t0.ready : Infinity;
  let bytesToReady = 0, reqsToReady = 0, bytesTotal = 0, reqsTotal = 0;
  let streets = 0, cellBytes = 0, cellCount = 0;
  for (const e of s.entries) {
    if (e.end > WINDOW_MS) continue; // byte window is fixed at 20 s
    reqsTotal += 1; bytesTotal += e.bytes;
    if (e.end <= ready) { reqsToReady += 1; bytesToReady += e.bytes; }
    if (/streets\.bin(\?|$)/.test(e.name)) streets += e.bytes;
    else if (/cell_[^/]*\.bin(\?|$)/.test(e.name)) { cellBytes += e.bytes; cellCount += 1; }
  }
  return {
    msToReady: s.t0 && s.t0.ready ? Math.round(s.t0.ready) : null,
    msToCells64: s.t0 && s.t0.cells ? Math.round(s.t0.cells) : null,
    requestsToReady: reqsToReady,
    bytesToReady,
    requestsTotal20s: reqsTotal,
    bytesTotal20s: bytesTotal,
    streetsBinBytes: streets,
    cellBinBytes: cellBytes,
    cellBinCount: cellCount,
    cellsAt20s: s.cellsAt20,
    cellsAtEnd: s.cellsFinal,
  };
}

const median = (arr) => {
  const s = [...arr].filter((v) => typeof v === 'number' && v >= 0).sort((a, b) => a - b);
  if (!s.length) return null;
  const i = s.length >> 1;
  return s.length % 2 ? s[i] : Math.round((s[i - 1] + s[i]) / 2);
};

const results = [];
for (let i = 0; i < runs; i += 1) {
  process.stderr.write(`run ${i + 1}/${runs} (${vpSpec})...\n`);
  const snap = await measureRun();
  results.push({ viewport: vpSpec, dpr, run: i + 1, appOk: snap.appOk, ...summarize(snap) });
}

let doc = { runs: [], medians: {} };
if (fs.existsSync(outPath)) {
  try { doc = JSON.parse(fs.readFileSync(outPath, 'utf8')); } catch (e) { /* start fresh */ }
}
doc.runs = (doc.runs || []).filter((r) => r.viewport !== vpSpec).concat(results);
const nums = ['msToReady', 'msToCells64', 'requestsToReady', 'bytesToReady', 'requestsTotal20s',
  'bytesTotal20s', 'streetsBinBytes', 'cellBinBytes', 'cellBinCount', 'cellsAt20s', 'cellsAtEnd'];
doc.medians = doc.medians || {};
for (const key of [...new Set(doc.runs.map((r) => r.viewport))]) {
  const group = doc.runs.filter((r) => r.viewport === key);
  doc.medians[key] = Object.fromEntries(nums.map((n) => [n, median(group.map((r) => r[n]))]));
}
doc.meta = {
  url, windowMs: WINDOW_MS,
  note: 'cache disabled via CDP Network.setCacheDisabled; fresh browser context per run; bytes = Resource Timing encodedBodySize (body, excl. headers); ms relative to navigationStart',
};
fs.mkdirSync(path.dirname(path.resolve(outPath)), { recursive: true });
fs.writeFileSync(outPath, JSON.stringify(doc, null, 1));
console.log(JSON.stringify({ viewport: vpSpec, medians: doc.medians[vpSpec] }));
