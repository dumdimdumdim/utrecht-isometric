#!/usr/bin/env python3
"""Ring copy v2 (owner's algorithm, 2026-12-12).

Fresh copy of public/tiles_painted -> public/tiles_painted_ring, plus model ring tiles.
For every ring tile side that faces void (no painted or ring tile there):
  - roads/ground stay cut at the tile edge (the render as is);
  - buildings touching that side are added whole: their part beyond the tile is rendered with only
    those buildings visible into the void neighbour tiles (new transparent tiles);
  - trees touching that side are hidden (pixels from the no-trees render).
Ring tiles west of the street line (tile centre west of xcut) are left out.

Usage:
  python3 scripts/repaint/build_ring_v2.py <W> jobs  -> W/v2/jobs_notrees.json
  python3 scripts/repaint/build_ring_v2.py <W> jobs2 -> W/v2/jobs_only.json (needs ids + notrees)
  python3 scripts/repaint/build_ring_v2.py <W> build
Renders: node scripts/repaint/export_ring_v2.mjs <url> <jobs.json> W/v2/r
"""
import json, os, shutil, sys
from collections import defaultdict
import numpy as np
from PIL import Image
from scipy import ndimage

W, mode = sys.argv[1], sys.argv[2]
T, BAND = 512, 2
SRC, DST = "public/tiles_painted", "public/tiles_painted_ring"
V2 = os.path.join(W, "v2"); RD = os.path.join(V2, "r"); os.makedirs(RD, exist_ok=True)
man = json.load(open(os.path.join(SRC, "manifest.json")))
P = set(map(tuple, man["levels"][5]["tiles"]))
R0 = set(map(tuple, json.load(open(os.path.join(W, "ring_list_v9.json"))))) - P
sh = json.load(open(os.path.join(W, "sheet", "sheet.json")))
xcut = json.load(open(os.path.join(W, "sheet", "sheet_cut_xcut.json")))["xcut"]
R = {t for t in R0 if (t[0] - sh["tx0"]) * T + T / 2 >= xcut[(t[1] - sh["ty0"]) * T + T // 2]}
PRESENT = P | R
SIDES = {(0, -1): (slice(0, BAND), slice(None)), (0, 1): (slice(T - BAND, T), slice(None)),
         (-1, 0): (slice(None), slice(0, BAND)), (1, 0): (slice(None), slice(T - BAND, T))}


def void_sides(t):
    return [d for d in SIDES if (t[0] + d[0], t[1] + d[1]) not in PRESENT]


def ids_of(t):
    a = np.asarray(Image.open(os.path.join(W, "ids", f"L5_{t[0]}_{t[1]}_id.png")).convert("RGB")).astype(np.int64)
    return a[..., 0] * 65536 + a[..., 1] * 256 + a[..., 2]


edge = sorted(t for t in R if void_sides(t))
print("ring tiles", len(R), "(left out west of the line:", len(R0 - R), ") edge tiles", len(edge))

if mode == "jobs":
    json.dump([{"tx": t[0], "ty": t[1], "kind": "notrees"} for t in edge], open(os.path.join(V2, "jobs_notrees.json"), "w"))
    sys.exit()

# buildings touching void sides, per void neighbour tile
need = defaultdict(set)
SEL = {}
for t in edge:
    ids = ids_of(t)
    band = np.zeros((T, T), bool)
    for d in void_sides(t):
        band[SIDES[d]] = True
    S = set(np.unique(ids[band & (ids > 0)]).tolist())
    SEL[t] = (S, band)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            n = (t[0] + dx, t[1] + dy)
            if n not in PRESENT and S:
                need[n] |= S
# buildings that run on past a rendered void tile: render them into the next void tile too
ext_f = os.path.join(V2, "jobs_ext.json")
if mode == "jobs3":
    ext = defaultdict(set)
    for n, ids in list(need.items()):
        p = os.path.join(RD, f"L5_{n[0]}_{n[1]}_only.png")
        a = np.asarray(Image.open(p).convert("RGBA"))[..., 3]
        for d, sl in SIDES.items():
            m = (n[0] + d[0], n[1] + d[1])
            if m not in PRESENT and m not in need and (a[sl] > 0).any():
                ext[m] |= ids
    json.dump([{"tx": m[0], "ty": m[1], "kind": "only", "ids": sorted(v)} for m, v in sorted(ext.items())], open(ext_f, "w"))
    print("extension tiles", len(ext))
    sys.exit()
if os.path.exists(ext_f) and mode == "build":
    for j in json.load(open(ext_f)):
        need[(j["tx"], j["ty"])] |= set(j["ids"])
if mode == "jobs2":
    json.dump([{"tx": n[0], "ty": n[1], "kind": "only", "ids": sorted(s)} for n, s in sorted(need.items())],
              open(os.path.join(V2, "jobs_only.json"), "w"))
    print("void tiles to render buildings into", len(need), "buildings", len(set().union(*need.values())))
    sys.exit()

# ---- build
shutil.rmtree(DST, ignore_errors=True)
shutil.copytree(SRC, DST)
new = {}
for t in sorted(R):
    col = Image.open(os.path.join(W, "tiles", f"L5_{t[0]}_{t[1]}_color.webp")).convert("RGBA")
    if t in SEL:
        a = np.asarray(col).copy()
        nt = np.asarray(Image.open(os.path.join(RD, f"L5_{t[0]}_{t[1]}_notrees.png")).convert("RGBA"))
        S, band = SEL[t]
        diff = (np.abs(a[..., :3].astype(int) - nt[..., :3].astype(int)).max(-1) > 10) | (a[..., 3] != nt[..., 3])
        lab, n = ndimage.label(diff, structure=np.ones((3, 3)))
        hit = np.unique(lab[band & (lab > 0)])
        trees = np.isin(lab, hit[hit > 0])
        a[trees] = nt[trees]
        col = Image.fromarray(a, "RGBA")
    new[t] = col
prot = 0
for n in need:
    p = os.path.join(RD, f"L5_{n[0]}_{n[1]}_only.png")
    im = Image.open(p).convert("RGBA")
    if im.getchannel("A").getbbox() is None:
        continue
    new[n] = im
    prot += 1
print("L5 written", len(new), "of them protrusion tiles", prot)

for (tx, ty), im in new.items():
    im.save(os.path.join(DST, "5", f"{tx}_{ty}.webp"), quality=85, method=4)
added = {5: set(new)}
for L in range(4, -1, -1):
    k = 2 ** (5 - L)
    sub = T // k
    for (tx, ty), im in new.items():
        ax, ay = tx // k, ty // k
        p = os.path.join(DST, str(L), f"{ax}_{ay}.webp")
        base = Image.open(p).convert("RGBA") if os.path.exists(p) else Image.new("RGBA", (T, T), (0, 0, 0, 0))
        base.paste(im.resize((sub, sub), Image.LANCZOS), ((tx % k) * sub, (ty % k) * sub))
        base.save(p, quality=85, method=4)
        added.setdefault(L, set()).add((ax, ay))
for L in range(6):
    lv = man["levels"][L]
    if lv["full"]:
        continue
    tiles = set(map(tuple, lv["tiles"])) | added.get(L, set())
    lv["tiles"] = [list(t) for t in sorted(tiles)]
    lv["count"] = len(tiles)
man["painted"] = {"source": "Painted copy v2: painted tiles + model ring tiles; void sides: roads cut at the tile edge, "
                            "touching buildings added whole past the edge, touching trees hidden", "date": "2026-12-12"}
json.dump(man, open(os.path.join(DST, "manifest.json"), "w"))
json.dump([list(t) for t in sorted(R)], open(os.path.join(V2, "ring_list_v2.json"), "w"))
print("done; L5 count", man["levels"][5]["count"])
