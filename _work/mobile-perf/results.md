# Mobile perf: painted.html (live Pages URL)

Setup: Playwright Chromium, iPhone 13 emulation (390x844, isMobile, touch), CPU throttle 4x,
software GL (SwiftShader), 20 s settle, 10 s measurement, 2 runs per variant, median reported.
Scripts: `measure.cjs` (raw data in `raw.json`), `probe.cjs` (screenshot check).

| Variant | FPS (median) | Long tasks (count / total ms / max ms) | JS heap |
|---|---|---|---|
| Idle, DPR 3 (base) | 60 | 0 / 0 / 0 | 10 MB |
| Idle, DPR 3, terraces hidden | 60 | 0 / 0 / 0 | 10 MB |
| Idle, DPR 3, boats off | 60 | 0 / 0 / 0 | 10 MB |
| Idle, DPR 1 | 60 | 0 / 0 / 0 | 10 MB |
| Pan, DPR 3 (base) | 9.8 | 1 / 81 / 81 | 10 MB |
| Pan, DPR 3, terraces hidden | 9.4 | 1 / 82 / 82 | 10 MB |
| Pan, DPR 3, boats off | 9.2 | 1 / 81 / 81 | 10 MB |
| Pan, DPR 1 | 61 | 0 / 0 / 0 | 10 MB |

Other observations:
- The heap figure (10 MB) is the same in every run and does not reflect GPU memory, so it tells us nothing here.
- Four tile requests return 404: `tiles_painted_ring/1/0_0.webp`, `1/0_1.webp`, `1/0_2.webp`, `1/3_2.webp` (all `?v=ring-out36`). Small cost, but these are missing tiles.

## Reading

Idle, the page is cheap: 60 fps with no long tasks. Panning is the problem. At DPR 3 it falls to about 9-10 fps, while the same pan at DPR 1 stays at about 61 fps. Terraces and boats change nothing measurable, so they are not the cause. Pixel count is the variable that matters: DPR 3 means 9x the pixels of DPR 1 for each of the three 1170x1992 canvases. Each pan frame is therefore bound by fill and compositing work across those canvases, not by JavaScript (the main thread shows only one 80 ms task in 10 s). Caveat: SwiftShader rasterises on the CPU, so the absolute fps is not what a phone GPU would show. The DPR 3 vs DPR 1 ratio is the evidence; a real-device check on an iPhone would confirm the absolute numbers.

Likely cause: on retina phones the map is drawn at full device pixel ratio across several large canvases, so every pan frame costs about 9x the fill work of a 1x screen. Probable fixes to test: cap the render pixel ratio on touch devices (e.g. `Math.min(devicePixelRatio, 1.5)`), and reduce the number of full-screen canvases redrawn per frame during pan.

## After the change: DPR cap 1.5 on touch, 1x while moving (local build, same method)

| Variant | Before (local, median) | After (local, median) |
|---|---|---|
| Pan, DPR 3 | 8.7 fps (7.5 / 9.8) | 61.2 fps (61.3 / 61.1) |

At rest after the change: dpr 1.5, canvas 585x996 CSS-px backing (was 1170x1992). Screenshot: `rest_after.png`. The "before" local run is the same code before the change (`viewer.before.js`). Long tasks in the after pan run: 0.
