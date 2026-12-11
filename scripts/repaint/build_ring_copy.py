#!/usr/bin/env python3
"""Separate painted-map copy with the model-render ring tiles pasted into empty L5 tiles.

Owner rule (v2): for each side of a ring tile
  - side touches another filled tile (painted or ring)  -> nothing
  - side touches void                                   -> every BUILDING touching that side is removed
  - trees and roads are kept
A removed building is cut out by its building ID (ID pass): its pixels become transparent.

Source : public/tiles_painted (untouched)
         _work/nb/west-outline/tiles/L5_<tx>_<ty>_color.webp  (RGBA model render, L5)
         _work/nb/west-outline/ids/L5_<tx>_<ty>_id.png        (building ID pass, RGB 24-bit, 0 = none)
         _work/nb/west-outline/ring_list.json                  (the 59 ring tiles)
Output : public/tiles_painted_ring (copy). Only ring tiles not already painted are pasted.
         L4..L0 keep the copy's existing tiles and get the new L5 tiles pasted (downsampled).
Usage  : python3 scripts/repaint/build_ring_copy.py _work/nb/west-outline [r00,r01,...]
         (second argument optional: only these windows, for a probe)
"""
import json, os, shutil, sys
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
W = sys.argv[1]
ONLY = set(sys.argv[2].split(",")) if len(sys.argv) > 2 and sys.argv[2] != "all" else None
RING = sys.argv[3] if len(sys.argv) > 3 else os.path.join(W, "ring_list.json")
WINS = sys.argv[4] if len(sys.argv) > 4 else os.path.join(W, "windows_ring.json")
SRC, DST, T = "public/tiles_painted", "public/tiles_painted_ring", 512
BAND = 2  # px along each tile side that counts as touching it

if os.path.exists(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

man = json.load(open(os.path.join(SRC, "manifest.json")))
painted = set(map(tuple, man["levels"][5]["tiles"]))
ring = set(map(tuple, json.load(open(RING))))
wins = json.load(open(WINS))
filled = painted | ring

def void(t):
    return t not in filled

new = {}  # (tx, ty) -> RGBA tile after building removal
stats = []
for w in wins:
    if ONLY and w["name"] not in ONLY:
        continue
    for j in range(4):
        for i in range(4):
            t = (w["tx0"] + i, w["ty0"] + j)
            if t not in ring or t in painted or t in new:
                continue
            tx, ty = t
            col = Image.open(os.path.join(W, "tiles", f"L5_{tx}_{ty}_color.webp")).convert("RGBA")
            ids = np.asarray(Image.open(os.path.join(W, "ids", f"L5_{tx}_{ty}_id.png")).convert("RGB")).astype(np.int64)
            idv = ids[..., 0] * 65536 + ids[..., 1] * 256 + ids[..., 2]
            # sides touching void
            band = np.zeros(idv.shape, bool)
            if void((tx, ty - 1)): band[:BAND, :] = True   # north
            if void((tx, ty + 1)): band[-BAND:, :] = True  # south
            if void((tx - 1, ty)): band[:, :BAND] = True   # west
            if void((tx + 1, ty)): band[:, -BAND:] = True  # east
            remove = set(np.unique(idv[band & (idv > 0)]).tolist())
            if remove:
                # removed building pixels come from the render with the building layer hidden
                kill = np.isin(idv, list(remove)) & (idv > 0)
                nob = np.asarray(Image.open(os.path.join(W, "nobuild", f"L5_{tx}_{ty}_nobuild.png")).convert("RGBA")).copy()
                a = np.asarray(col).copy()
                a[kill] = nob[kill]
                col = Image.fromarray(a, "RGBA")
            new[t] = col
            stats.append((w["name"], tx, ty, len(remove)))
print("new L5 tiles:", len(new), "| buildings removed:", sum(s[3] for s in stats))
for s in stats:
    print(" ", s)

# L5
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
        small = im.resize((sub, sub), Image.LANCZOS)
        # paste replaces the child region (incl. transparency), so removed buildings stay removed
        base.paste(small, ((tx % k) * sub, (ty % k) * sub))
        base.save(p, quality=85, method=4)
        added.setdefault(L, set()).add((ax, ay))

for L in range(6):
    lv = man["levels"][L]
    if lv["full"]:
        continue
    tiles = set(map(tuple, lv["tiles"])) | added.get(L, set())
    lv["tiles"] = [list(t) for t in sorted(tiles)]
    lv["count"] = len(tiles)
man["painted"] = {
    "source": "Painted copy: existing painted tiles + model-render ring tiles (r00-r16); buildings touching void sides removed, trees and roads kept",
    "date": "2026-12-11",
}
json.dump(man, open(os.path.join(DST, "manifest.json"), "w"))
print("done; L5 count", man["levels"][5]["count"], "L4 count", man["levels"][4]["count"])
