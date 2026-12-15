# Utrecht · isometric 3D map of the historic centre

**Live:** https://dumdimdumdim.github.io/utrecht-isometric/

**How it was made, and how to repeat it for your city:** [docs/guide/HOW-TO-REPEAT.md](docs/guide/HOW-TO-REPEAT.md)

An interactive isometric miniature of Utrecht's Oude Binnenstad built from **real open geodata**:
the Stadsbuitengracht singel ring, the inner canals (Oudegracht, Nieuwegracht, Kromme Nieuwegracht,
Drift, Plompetorengracht), 3DBAG buildings, PDOK BGT water/streets/bridges/greenery and Bomenkaart trees.
The pilot stretch of the Oudegracht, **Maartensbrug → Stadhuisbrug**, is modelled in detail: the two-level
quay (werf), werfkelder arches, stairs, bollards, animated people, bicycles and boats, with the Domtoren nearby.

The scene runs **fully static, with no API keys and no geoservice requests at view time**: all meshes are
prepared in advance in `public/data/`, and three.js is vendored.

Пререндер-просмотрщик (тайлы, маршруты, карточки зданий): [viewer.html](viewer.html), локально `python3 scripts/serve.py 8801`, затем http://localhost:8801/viewer.html.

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

Exact attribution and terms: <https://docs.3dbag.nl/en/copyright/>,
<https://www.pdok.nl/ogc-apis/-/article/basisregistratie-grootschalige-topografie-bgt->.
Google Maps/Earth/Street View were **not** used in the data pipeline; they served only as visual references during the hand finishing of the painted map.

## Painted map (раскрашенная карта): how it is built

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
