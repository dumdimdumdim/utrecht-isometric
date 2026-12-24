# Utrecht · a painted isometric map of the historic centre

**Live:** [painted map](https://dumdimdumdim.github.io/utrecht-isometric/painted.html) · [3D model](https://dumdimdumdim.github.io/utrecht-isometric/)

A painted isometric map of Utrecht's historic centre, built by one person from open data, AI models and an image editor. Below is the full story, written as a recipe you can repeat for your own city. The technical reference (setup, data pipeline, licences) follows after it.

![The painted map of Utrecht's historic centre](docs/guide/img/01-painted-overview.jpg)

| | |
|---|---|
| **Live map** | [painted.html](https://dumdimdumdim.github.io/utrecht-isometric/painted.html) · [3D model](https://dumdimdumdim.github.io/utrecht-isometric/) |
| **Data** | 3DBAG buildings, PDOK BGT (water, streets, bridges, greenery), AHN elevation, OpenStreetMap, Bomenkaart trees |
| **Painting** | Nano Banana 3 (`gemini-nano-banana-3`), tiles of 2048 × 2048 px with ~256 px overlap |
| **Hand finish** | 2048 px pieces fixed in Nano Banana with Street View references, pasted back in Pixelmator Pro |
| **AI cost of the final painting** | about $2–3 |
| **Hosting** | GitHub Pages, fully static, no API keys at view time |

**Contents:** [1. Why](#1-why-i-did-this) · [2. Preparing the map](#2-preparing-the-map) · [3. Rendering](#3-rendering-and-painting) · [4. Fixing errors](#4-fixing-errors) · [5. Publishing and updates](#5-publishing-and-updates) · [6. Mistakes I made](#6-mistakes-i-made) · [7. Life hacks](#7-life-hacks-scripts-and-skills) · [8. Bonus: hand finishing](#8-bonus-hand-finishing) · [9. What's next](#9-whats-next) · [10. Ideal workflow](#10-if-i-started-today-the-ideal-workflow)

> [!TIP]
> Short on time? Jump straight to [the ideal workflow](#10-if-i-started-today-the-ideal-workflow): seven steps, distilled from everything below.

---

## 1. Why I did this

I started with a first-person walk through old Utrecht and a comparison site, [utrecht-through-time](https://dumdimdumdim.github.io/utrecht-through-time/). To go further I needed a usable map of the city around 1570, and a modern map to compare it with.

A full 3D city turned out to be too heavy, so I chose an isometric map: one fixed camera angle, which looks like a hand-drawn bird's-eye view and runs in any browser. The hard requirement was Utrecht's signature: **two-level quays and canals** (the *werven*), with the wharf cellars down by the water.

> [!NOTE]
> **The plan:** modern isometric map first, then the historic layer drawn from an old map on the same grid.

---

## 2. Preparing the map

Everything starts with open geodata. The Netherlands is generous here, but most countries now have something similar.

| Layer | Source | What it gives |
|---|---|---|
| Buildings | [3DBAG](https://3dbag.nl) | 3D buildings with roof shapes (LoD 2.2 / 1.3) |
| Water, streets, bridges, greenery | [PDOK BGT](https://www.pdok.nl) | Large-scale topography |
| Elevation | [AHN](https://www.ahn.nl) | Height of the ground |
| Extras | [OpenStreetMap](https://www.openstreetmap.org) | Names, details the others miss |
| Trees | [Bomenkaart Utrecht](https://data.overheid.nl/dataset/utrecht-bomen) | Every municipal tree |

The pipeline is three scripts (see [Data pipeline](#data-pipeline-rebuild-from-scratch)):

1. `fetch_data.py` downloads the raw data.
2. `boundary.py` cuts the scene to the old town plus a margin.
3. `process.py` triangulates everything into small binary meshes that three.js loads directly.

All layers share one coordinate system (RD New, heights in NAP). Pick one early and never mix.

![The 3D model built from open data, before any painting](docs/guide/img/02-model-overview.jpg)

> [!TIP]
> The data gives you 90% of the city. The last 10% (quays, cellars, stairs, bank profiles, bridges) is where the character lives, and you will model it by rules and by hand.

---

## 3. Rendering and painting

**Step 1: a clean render.** The 3D model is exported from a fixed isometric camera into flat tiles. Each tile is 2048 × 2048 px. Next to the colour image the export also writes a **depth map**: the distance from the camera for every pixel. You will need it later for boats and trees.

**Step 2: AI painting, window by window.** Each tile is sent to Nano Banana 3 with ~256 px of its neighbours around it, so the model sees what continues past the edge. The prompt asks it to repaint the render as an illustration **without moving anything**. The geometry stays true to the data; only the look changes.

![Render on the left, painted tile on the right](docs/guide/img/04-tile-render-vs-painted.jpg)

Landmarks get their own pass with a tighter crop, because the general prompt tends to simplify them.

![Domtoren: clean render vs painted](docs/guide/img/03-dom-render-vs-painted.jpg)

**Step 3: stitch and cut.** The painted windows are composited into one big image and cut into a tile pyramid (levels 0–5), so the browser loads only what you are looking at.

> [!NOTE]
> **Models I used, each for what it does best**
> | Job | Model |
> |---|---|
> | Research and early experiments | Qwen |
> | Rough renders | FLUX |
> | First prototypes | Codex |
> | Assembling the map, long runs | DeepSeek |
> | Coordination, review, hard fixes | Claude (Opus as coordinator, Haiku for routine coding) |
> | Final illustration | Nano Banana 3 |

---

## 4. Fixing errors

Open data is good, not perfect. Expect a long tail of small, specific bugs:

- buildings that **sink** into the street or **float** above it;
- canal bank walls that face the wrong way and so become invisible;
- bridges whose arches do not meet the banks;
- a building whose footprint pokes out onto a road;
- facades with no windows, or round towers drawn as blank cylinders.

![A tower fix: before and after](docs/guide/img/05-fix-before-after.jpg)

How I worked through them:

1. **Collect.** Comments were pinned directly on the live map, then checked one by one against it.
2. **Identify.** A small script finds which building (by its 3DBAG id) sits under a clicked pixel.
3. **Fix by rule, not by hand, where possible.** A rule fixes every similar building at once.
4. **Write each fix as a patch script** that can run again on a clean baseline without breaking anything (see section 7).

---

## 5. Publishing and updates

The whole map is static files on **GitHub Pages**: no server, no keys, no geoservice calls when someone opens it.

- Work happens on a branch; the published site is updated only after a visual check.
- When tiles change, bump the tile version number in the viewer so browsers do not serve stale cached tiles.
- Tag each release, so you can always go back to the last good map.

> [!IMPORTANT]
> Before every publish, check that earlier fixes are still in. I once published a build that silently lost three of them (see the next section).

---

## 6. Mistakes I made

| Mistake | What happened | Lesson |
|---|---|---|
| Repainting everything with AI at once | The first big AI repaint cost about **$12.7** and was not usable | Always run a small sample first and look at it before the full run |
| Fixes living outside the build | A publish lost fixes to Janskerk, museum walls and the Nicolaikerk roof | Every fix is a patch script listed in one manifest and run by the build |
| Tiles without overlap | Visible seams between painted windows | Give the model ~256 px of neighbour context |
| Big binary files in git | One terrain file bloated the repo and blocked pushes | Keep heavy intermediates out of git; archive, don't commit |
| Re-saving every tile from the editor | Re-encoding marked hundreds of untouched tiles as "changed" | Compare pixels, write back only tiles that really changed |
| Trusting data for unusual shapes | Observatory domes came only as a height | Look at the real building and draw it |

---

## 7. Life hacks: scripts and skills

**Scripts instead of reading.** Ask the AI to write a small script that answers the question, rather than to read a huge file. It is faster, cheaper and repeatable.

**One topic per conversation.** A short thread with one job stays sharp; a long thread drifts.

**Sample first, then the full run.** Run one or two tiles, look, then approve the rest. Allow at most two retries of the same failing step, then stop and rethink.

**Right model for the job.** A cheap fast model for routine coding and mass recompute, a strong model for review and hard fixes.

**Idempotent patches.** Each fix is a script that can run on a frozen baseline again and again with the same result. One manifest lists them in order.

**A skill for the repeating chore.** The most common task, "I edited this painted window, put it in", became a project skill, `replace-painted-tile`: it backs up the old window, swaps in the new one, rebuilds the tiles and shows a preview. It publishes only after my explicit go-ahead.

> [!TIP]
> If you explain the same thing to an AI a third time, turn it into a script or a skill.

---

## 8. Bonus: hand finishing

The last mile is manual, and that is fine. My loop looked like this:

1. **Cut a piece.** From the whole painted map I cut a 2048 × 2048 px square around the place that looked wrong.
2. **Fix it in Nano Banana.** I gave the model that square plus views of the real building from Google Street View and aerial imagery as references, and asked it to restore the architecture while keeping the angle and the drawing style. Sometimes it took a few rounds of corrections.

   ![Fixing one building in Nano Banana with reference photos](docs/guide/img/09-nb3-edit-with-references.jpg)

3. **Paste it back.** The fixed square goes back into the whole map in Pixelmator Pro (one image of about 18,500 × 12,800 px), where I blend the edges by hand.

   ![The whole map as one image in Pixelmator Pro](docs/guide/img/08-pixelmator-whole-map.jpg)

4. **Slice and publish.** The `replace-painted-tile` skill cuts the map back into tiles, rewrites only the tiles that really changed, rebuilds the zoom levels, shows me a preview and pushes the update after my go-ahead.

   ![Tiles changed by one Pixelmator pass (red)](docs/guide/img/06-pixelmator-changed-tiles.jpg)

Other manual work:

- **Phone and bicycle.** When the data is missing something, I cycle there and take a photo. (Painting a facade straight from a photo of the library did not work out.)
- **Boats.** 80 animated boats sail one-way canals. Their sprites are generated from several angles per boat type; the depth map hides them behind bridges and buildings, and keeps them off land.

  ![Boat sprites, several angles per type](docs/guide/img/07-boat-sprites.jpg)

---

## 9. What's next

- **The historic layer:** the same centre around 1570, reconstructed from an old map on the same grid, so you can switch between then and now.
- **Life on the lower quays:** cafes on the wharf level.
- **The shopping-centre district:** many new buildings still need to be drawn by hand; it is the least accurate area today.

---

## 10. If I started today: the ideal workflow

Looking back, this is the order I would follow now. It avoids almost every mistake from section 6.

| Step | What to do | Why it matters |
|---|---|---|
| **1. Fix the format first** | One isometric camera, tiles of 2048 × 2048 px with ~256 px overlap, one coordinate system for every layer. | Changing the camera or tile grid later means re-rendering and repainting everything. Skip full 3D and parallel prototypes in several models. |
| **2. Data through one script** | `fetch → boundary → process`, never hand-edit the output. Every manual fix is a patch script listed in a manifest and run by the build. | Fixes made by hand get lost on the next rebuild. Scripts make every fix repeatable. |
| **3. Finish the grey model before painting** | Quays, bridges, sunk and floating buildings are fixed by rules on the plain 3D model and checked with screenshots. | A geometry error found after painting costs many times more: you fix the model *and* repaint the tiles. |
| **4. Paint a sample, then everything** | Paint one or two tiles, look, approve, then run the whole map. Landmarks get their own pass. Export the depth map and masks together with the render. | One bad prompt over the whole map is how I lost $12.7. A sample costs cents. |
| **5. One loop for hand finishing** | Whole map in Pixelmator → cut a 2048 px piece → fix it in Nano Banana with reference photos → paste back → a skill slices only the changed tiles and publishes after your OK. | Build this skill on day one; it turns every edit into a two-minute routine. |
| **6. Publish from main, safely** | `main` is the live site, work happens in branches, every release gets a tag, and a check before each push confirms earlier fixes are still there. | You can always roll back, and a publish never silently undoes old work. |
| **7. Work with AI like a team** | One conversation per task, a cheap model for routine work, a strong model for review and hard fixes, scripts instead of reading big files. Keep working notes outside the repo. | Short focused threads stay accurate, cost less, and the repo stays clean for readers. |

> [!TIP]
> The two rules that would have saved me the most time: **finish the geometry before painting**, and **keep every fix in a script from day one**.

### Try it yourself

1. Find your country's open building and topography data.
2. Render a grey isometric model of one small area.
3. Paint **one** tile with an image model and look at it.
4. Only then scale up.

With today's models this path is many times easier than it was. The data exists, smart models exist, visualization tools exist. Go for it.

---

## 11. The 1570 map: sources and references

The 1570 map is a pet project. I wanted to find out how Utrecht changed, so I built the same centre as it may have looked around 1570, and put it next to today's map with the switch on the map page.

Today's map is built from open data (BGT, 3DBAG, the Bomenkaart trees, AHN heights, OpenStreetMap). The 1570 map is based on Braun & Hogenberg's bird's-eye engraving of Utrecht, Jacob van Deventer's town plan (1569/70) and several other sources listed below. I used photos, illustrations, Nano Banana, Claude and Codex to draw the maps.

The engraver placed the houses roughly, and so did I. You won't find out what your own house looked like 500 years ago, but you can see roughly what the neighbourhood was like. In some places I relied on the "Utrecht 1550" 3D model by Daan Claessen (Erfgoed Utrecht).

**Full list of sources and references, with the links and what each one was used for: [SOURCES.md](SOURCES.md).** The main ones:

- Braun & Hogenberg, "Traiectum", about 1570 (bird's-eye engraving: house rows, roof directions)
- Jacob van Deventer, 1569/70, "Trajectum inferius" (Utrecht University Library, Kaart IX.E.a.35): <https://annotations.allmaps.org/images/69d093ccc84f18c6>
- Municipal map of Utrecht about 1550 (erfgoed Utrecht), used for the wall check: <https://erfgoed.utrecht.nl/fileadmin/uploads/documenten/zz-erfgoed/verhalen/singel-en-bastions/kaart-van-utrecht-rond-1550.pdf>
- "Utrecht 1550" 3D model by Daan Claessen (Erfgoed Utrecht), used for some houses and convent layouts: <https://sketchfab.com/3d-models/utrecht-1550-d40de9cacd1545659c099e8144152337>
- Erfgoed Utrecht stories and archaeology reports for the walls, bastions, Vredenburg, St Servaas and the Bemuurde Weerd: <https://erfgoed.utrecht.nl/verhalen>
- Utrecht through time, the points and their sources: <https://github.com/dumdimdumdim/utrecht-through-time>

---

# Technical reference

An interactive isometric miniature of Utrecht's Oude Binnenstad built from **real open geodata**:
the Stadsbuitengracht singel ring, the inner canals (Oudegracht, Nieuwegracht, Kromme Nieuwegracht,
Drift, Plompetorengracht), 3DBAG buildings, PDOK BGT water/streets/bridges/greenery and Bomenkaart trees.
The pilot stretch of the Oudegracht, **Maartensbrug → Stadhuisbrug**, is modelled in detail: the two-level
quay (werf), werfkelder arches, stairs, bollards, animated people, bicycles and boats, with the Domtoren nearby.

The scene runs **fully static, with no API keys and no geoservice requests at view time**: all meshes are
prepared in advance in `public/data/`, and three.js is vendored.

Pre-rendered viewer (tiles, routes, building cards): [viewer.html](viewer.html); locally run `python3 scripts/serve.py 8801`, then open http://localhost:8801/viewer.html.

---

## Quick start

Requirements: **Node.js ≥ 18**, **Python ≥ 3.10**, npm.

```bash
cd utrecht-isometric
npm install                 # three (r170) + vite

# 1) Data is already prepared in public/data/ (~80 MB).
#    To rebuild the pipeline from scratch, see "Data pipeline" below.

# 2) Run (any of three modes):
npm run serve               # no build: python server on http://localhost:8770
python3 scripts/serve.py 8791   # same server on any port: no-cache + HTTP Range
npm run dev                 # Vite dev server on http://localhost:8771
npm run build && npm run preview   # production build into dist/ + preview on http://localhost:8772

# 3) Tests (pure logic + data integrity):
npm test                    # node --test tests/*.mjs
```

Open the printed address in a browser. The main screen is the map itself.

> `npm run serve` serves the repository root, so data is read from `public/data/`.
> Vite modes (`dev`/`build`/`preview`) serve `public/` at the root, so data is read from `data/`.
> `src/loader.js` picks the path automatically based on `import.meta.env`.

## Controls

| Action | Control |
|---|---|
| Pan | left mouse drag (touch: one finger) |
| Zoom | wheel / pinch |
| Rotate (limited) | right mouse drag |
| Views | "Overview", "Oudegracht · werf", "Domplein" buttons |
| Back to overview | "↺ Reset view" |
| Pause motion | "⏸ Motion" (respects `prefers-reduced-motion`) |
| Layers | checkboxes: Buildings, Windows/doors, Water, Trees, Greenery, Bridges, Werf/Dom, People/boats |

Orthographic camera, ≈ 35–45° tilt, warm side daylight with soft shadows.
The number of active characters drops as you zoom out (LOD). A progress indicator and error text
are shown while assets load or if they fail.

## Data pipeline (rebuild from scratch)

```bash
# Python environment for geoprocessing (no GDAL needed):
python3 -m venv .venv
.venv/bin/pip install shapely numpy pyproj mapbox_earcut Pillow

npm run fetch     # python3 scripts/fetch_data.py  → data/raw/  (3DBAG tiles, BGT, Bomenkaart)
npm run process   # .venv/bin/python scripts/process.py → public/data/ (meshes + manifest + pilot)
```

Stages:
1. **`scripts/fetch_data.py`**: boundary with margin; 16 3DBAG CityJSON tiles `.city.json.gz`
   (v20250903), 7 BGT OGC GeoJSON collections (EPSG:28992), Bomenkaart ArcGIS JSON.
2. **`scripts/boundary.py`**: scene boundary = outer outline of the union of nearby BGT water
   (`dist < 1250`, `area < 60000`) + 85 m buffer + 6 m simplify. Saved to
   `data/processed/boundary.geojson`. All 10 landmarks fall inside (checked).
3. **`scripts/process.py`**: boundary filtering, triangulation (mapbox_earcut),
   whole buildings/bridges kept at the boundary, separate wall/roof surfaces,
   interleaved Float32 export (stride 9: xyz·normal·rgb) to `public/data/cell_*.bin`,
   `water/streets/green/terrain/bridges.bin`, `manifest.json`, `pilot.json`, `trees.json`.

### Coordinate system (shared by all layers)

- XY: **RD New `EPSG:28992`**, metres; heights: **NAP**.
- Common origin: `OX, OY = 136680.0, 455680.0` (subtracted before meshing).
- To three.js: `sceneX = rd_x − OX; sceneY = nap_z; sceneZ = −(rd_y − OY)`.
- Building cells are 250 m; key `floor(sceneX/250)_floor(sceneZ/250)`; buildings are never split.
- Pilot levels: water `0.5`, lower quay (wharf) `1.3`, upper street `3.0` (NAP-referenced).

## Sources and licences

| Data | Version / date | Licence | Attribution |
|---|---|---|---|
| 3DBAG (buildings LoD2.2/1.3) | v2025.09.03, CityJSON 2.0, EPSG:7415 | CC BY 4.0 | © 3DBAG / Kadaster |
| PDOK BGT (water, roads, bridges, greenery) | downloaded 2026-11-22 | CC0 | © Kadaster / PDOK |
| Bomenkaart Utrecht (trees) | downloaded 2026-11-22 | © gemeente Utrecht | gemeente Utrecht |
| three.js | r170 (vendored) | MIT | © three.js authors |
| Map icons (zoom, info, points, close) | from utrecht-through-time | MIT | © dumdimdumdim, [utrecht-through-time](https://github.com/dumdimdumdim/utrecht-through-time) |

Exact attribution and terms: <https://docs.3dbag.nl/en/copyright/>,
<https://www.pdok.nl/ogc-apis/-/article/basisregistratie-grootschalige-topografie-bgt->.
Google Maps/Earth/Street View were **not** used in the data pipeline; they served only as visual references during the hand finishing of the painted map.

## Painted map: how it is built

Published tiles: `public/tiles_painted/` (levels 0–5). The viewer is `painted.html`.

1. **Inputs (not in git, in `_work/nb/`):** `centre_full.png` (composite of Nano Banana windows, L5 px), `windows.json` (window list), `tiles/L5_*_color.webp` (clean L5 export), `landmarks/masks.json`.
2. **L5 and the composite:** `python3 scripts/repaint/build_painted.py _work/nb <out_dir>` writes a full set into `<out_dir>` (never into the repo by default; check it against `public/tiles_painted` first).
3. **Zoom levels L4..L0 from L5 only:** `python3 scripts/repaint/derive_levels.py public/tiles_painted <out_dir>`.
4. **Owner-edit index (which windows cover each L5 tile):** `python3 scripts/repaint/tile_index.py _work/nb` → `scripts/repaint/owner/tile_index.json`.
5. **Cache:** when tiles change, bump `TILE_VER` in `src/viewer/viewer.js`.

Old intermediates and worktrees are archived outside the repo (`../archive-2026-12-10/`), not deleted.

## Layout

```
src/            client ESM modules (config, geo, loader, scene, buildings, water, trees, pilot, life, main)
  geo.js        pure logic without three (node-testable): curves, facades, transforms
scripts/        fetch_data.py, boundary.py, process.py, serve.py
tests/          node tests
public/data/    prepared meshes + manifest.json + pilot.json (~80 MB)
data/processed/ boundary.geojson + debug outlines
vendor/three/   three r170 for the no-build mode
review/         screenshots and review material (see REVIEW.md)
```

Development notes (REVIEW.md, HANDOFF.md) are kept in Russian.

## License

- Code (scripts, JavaScript, HTML): MIT. See [LICENSE](LICENSE).
- Map images, painted tiles, sprites and other artwork made for this project: CC0 1.0 Universal (public domain dedication). See [LICENSE-tiles](LICENSE-tiles).
- Underlying data keeps its own licence. Keep the attribution when you reuse the map:
  - 3DBAG building geometry: CC BY 4.0, https://3dbag.nl
  - BGT (Basisregistratie Grootschalige Topografie) via PDOK: open government data
  - © OpenStreetMap contributors, ODbL 1.0, https://www.openstreetmap.org/copyright
  - Trees (Bomenkaart, Utrecht): © gemeente Utrecht. Not covered by CC0 1.0; not free to reuse without permission from the city. Ask the gemeente before reuse.
- Suggested credit: "Utrecht isometric map by Kanstantsin Kisleika, https://dumdimdumdim.github.io/utrecht-isometric/"
