#!/usr/bin/env python3
"""Separate painted-map copy with the 17 model-render ring windows pasted into empty L5 tiles.

Source : public/tiles_painted (untouched) + _work/nb/west-outline/windows/rNN_render.png (2048 px, 4x4 L5 tiles)
         + windows_ring.json (tx0/ty0 per window) + ring_list.json (the 59 ring tiles).
Output : public/tiles_painted_ring (copy). Only ring tiles that are NOT already painted get the render crop
         pasted as-is. Levels L4..L0 keep the existing copy tiles and get the new L5 crops pasted
         (downsampled by 2^(5-L)) into the tiles that cover them; no other pixels change.
Usage  : python3 scripts/repaint/build_ring_copy.py _work/nb/west-outline
"""
import json, os, shutil, sys
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
W = sys.argv[1]
SRC, DST, T, S = "public/tiles_painted", "public/tiles_painted_ring", 512, 2048

if os.path.exists(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

man = json.load(open(os.path.join(SRC, "manifest.json")))
painted = set(map(tuple, man["levels"][5]["tiles"]))
ring = set(map(tuple, json.load(open(os.path.join(W, "ring_list.json")))))
wins = json.load(open(os.path.join(W, "windows_ring.json")))

new = {}  # (tx, ty) -> RGB crop, as-is from the render window
for w in wins:
    img = Image.open(os.path.join(W, "windows", f"{w['name']}_render.png")).convert("RGB")
    assert img.size == (S, S), (w["name"], img.size)
    for j in range(4):
        for i in range(4):
            t = (w["tx0"] + i, w["ty0"] + j)
            if t in ring and t not in painted and t not in new:
                new[t] = img.crop((i * T, j * T, (i + 1) * T, (j + 1) * T))
print("new L5 tiles:", len(new), "of ring", len(ring), "painted skipped", len(ring & painted))

# L5: paste as-is (opaque)
for (tx, ty), im in new.items():
    im.convert("RGBA").save(os.path.join(DST, "5", f"{tx}_{ty}.webp"), quality=82, method=4)

added = {5: set(new)}
for L in range(4, -1, -1):
    k = 2 ** (5 - L)
    sub = T // k
    for (tx, ty), im in new.items():
        ax, ay = tx // k, ty // k
        p = os.path.join(DST, str(L), f"{ax}_{ay}.webp")
        if os.path.exists(p):
            base = Image.open(p).convert("RGBA")
        else:
            base = Image.new("RGBA", (T, T), (0, 0, 0, 0))
        small = im.resize((sub, sub), Image.LANCZOS).convert("RGBA")
        base.paste(small, ((tx % k) * sub, (ty % k) * sub))
        base.save(p, quality=82, method=4)
        added.setdefault(L, set()).add((ax, ay))

# manifest: sparse levels get the new tile list (full levels 0..3 unchanged)
for L in range(6):
    lv = man["levels"][L]
    if lv["full"]:
        continue
    tiles = set(map(tuple, lv["tiles"])) | added.get(L, set())
    lv["tiles"] = [list(t) for t in sorted(tiles)]
    lv["count"] = len(tiles)
man["painted"] = {
    "source": "Painted copy: existing painted tiles + 17 model-render ring windows (r00-r16), pasted as-is into empty ring L5 tiles",
    "date": "2026-12-11",
}
json.dump(man, open(os.path.join(DST, "manifest.json"), "w"))
print("done; L5 count", man["levels"][5]["count"], "L4 count", man["levels"][4]["count"])
