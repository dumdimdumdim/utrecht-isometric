# How to build a painted isometric map of your own city

This is the story of the [painted isometric map of Utrecht](https://dumdimdumdim.github.io/utrecht-isometric/painted.html), written as a recipe you can repeat for your own town. Everything here was done by one person with open data, AI models and an image editor.

![The painted map of Utrecht's historic centre](img/01-painted-overview.jpg)

| | |
|---|---|
| **Live map** | [painted.html](https://dumdimdumdim.github.io/utrecht-isometric/painted.html) · [3D model](https://dumdimdumdim.github.io/utrecht-isometric/) |
| **Data** | 3DBAG buildings, PDOK BGT (water, streets, bridges, greenery), AHN elevation, OpenStreetMap, Bomenkaart trees |
| **Painting** | Nano Banana 3 (`gemini-nano-banana-3`), tiles of 2048 × 2048 px with ~256 px overlap |
| **Hand finish** | 2048 px pieces fixed in Nano Banana with Street View references, pasted back in Pixelmator Pro |
| **AI cost of the final painting** | about $2–3 |
| **Hosting** | GitHub Pages, fully static, no API keys at view time |

**Contents:** [1. Why](#1-why-i-did-this) · [2. Preparing the map](#2-preparing-the-map) · [3. Rendering](#3-rendering-and-painting) · [4. Fixing errors](#4-fixing-errors) · [5. Publishing and updates](#5-publishing-and-updates) · [6. Mistakes I made](#6-mistakes-i-made) · [7. Life hacks](#7-life-hacks-scripts-and-skills) · [8. Bonus: hand finishing](#8-bonus-hand-finishing) · [9. What's next](#9-whats-next)

---

## 1. Why I did this

I started with a first-person walk through old Utrecht and a comparison site, [utrecht-through-time](https://dumdimdumdim.github.io/utrecht-through-time/). To go further I needed a usable map of the city around 1550–1570, and a modern map to compare it with.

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

The pipeline is three scripts (see the main [README](../../README.md#data-pipeline-rebuild-from-scratch)):

1. `fetch_data.py` downloads the raw data.
2. `boundary.py` cuts the scene to the old town plus a margin.
3. `process.py` triangulates everything into small binary meshes that three.js loads directly.

All layers share one coordinate system (RD New, heights in NAP). Pick one early and never mix.

![The 3D model built from open data, before any painting](img/02-model-overview.jpg)

> [!TIP]
> The data gives you 90% of the city. The last 10% (quays, cellars, stairs, bank profiles, bridges) is where the character lives, and you will model it by rules and by hand.

---

## 3. Rendering and painting

**Step 1: a clean render.** The 3D model is exported from a fixed isometric camera into flat tiles. Each tile is 2048 × 2048 px. Next to the colour image the export also writes a **depth map**: the distance from the camera for every pixel. You will need it later for boats and trees.

**Step 2: AI painting, window by window.** Each tile is sent to Nano Banana 3 with ~256 px of its neighbours around it, so the model sees what continues past the edge. The prompt asks it to repaint the render as an illustration **without moving anything**. The geometry stays true to the data; only the look changes.

![Render on the left, painted tile on the right](img/04-tile-render-vs-painted.jpg)

Landmarks get their own pass with a tighter crop, because the general prompt tends to simplify them.

![Domtoren: clean render vs painted](img/03-dom-render-vs-painted.jpg)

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

![A tower fix: before and after](img/05-fix-before-after.jpg)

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

   ![Fixing one building in Nano Banana with reference photos](img/09-nb3-edit-with-references.jpg)

3. **Paste it back.** The fixed square goes back into the whole map in Pixelmator Pro (one image of about 18,500 × 12,800 px), where I blend the edges by hand.

   ![The whole map as one image in Pixelmator Pro](img/08-pixelmator-whole-map.jpg)

4. **Slice and publish.** The `replace-painted-tile` skill cuts the map back into tiles, rewrites only the tiles that really changed, rebuilds the zoom levels, shows me a preview and pushes the update after my go-ahead.

   ![Tiles changed by one Pixelmator pass (red)](img/06-pixelmator-changed-tiles.jpg)

Other manual work:

- **Phone and bicycle.** When the data is missing something, I cycle there and take a photo. (Painting a facade straight from a photo of the library did not work out.)
- **Boats.** 80 animated boats sail one-way canals. Their sprites are generated from several angles per boat type; the depth map hides them behind bridges and buildings, and keeps them off land.

  ![Boat sprites, several angles per type](img/07-boat-sprites.jpg)

---

## 9. What's next

- **The historic layer:** the same centre around 1550–1570, reconstructed from an old map on the same grid, so you can switch between then and now.
- **Life on the lower quays:** cafes on the wharf level.
- **The shopping-centre district:** many new buildings still need to be drawn by hand; it is the least accurate area today.

---

### Try it yourself

1. Find your country's open building and topography data.
2. Render a grey isometric model of one small area.
3. Paint **one** tile with an image model and look at it.
4. Only then scale up.

With today's models this path is many times easier than it was. The data exists, smart models exist, visualization tools exist. Go for it.
