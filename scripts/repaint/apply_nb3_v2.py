#!/usr/bin/env python3
"""Put the NB3 results of the ring windows into public/tiles_painted_ring: for every tile of a window
(nb3_v2/index.json), the NB3 pixels inside the owner's keep mask, transparent elsewhere. Rebuilds L4..L0.
Usage: python3 scripts/repaint/apply_nb3_v2.py <W>"""
import json, os, sys
import numpy as np
from PIL import Image
W = sys.argv[1]; D = os.path.join(W, "nb3_v2"); DST = "public/tiles_painted_ring"; T = 512
changed = set()
for w in json.load(open(os.path.join(D, "index.json"))):
    name = w["file"][:-4]
    out = os.path.join(D, os.environ.get("NB_OUT", "out"), f"{name}_nb3.png")
    if not os.path.exists(out):
        print("no result", name); continue
    nb = np.asarray(Image.open(out).convert("RGB").resize((4 * T, 4 * T), Image.LANCZOS))
    keep = np.asarray(Image.open(os.path.join(D, "big", f"{name}_keep.png")).convert("L"))
    for tx, ty in w["tiles"]:
        i, j = tx - w["tx0"], ty - w["ty0"]
        rgb = nb[j * T:(j + 1) * T, i * T:(i + 1) * T]
        a = keep[j * T:(j + 1) * T, i * T:(i + 1) * T]
        Image.fromarray(np.dstack([rgb, a]), "RGBA").save(f"{DST}/5/{tx}_{ty}.webp", quality=85, method=4)
        changed.add((tx, ty))
for L in range(4, -1, -1):
    k = 2 ** (5 - L); sub = T // k
    for (ax, ay) in {(x // k, y // k) for (x, y) in changed}:
        p = f"{DST}/{L}/{ax}_{ay}.webp"
        base = Image.open(p).convert("RGBA") if os.path.exists(p) else Image.new("RGBA", (T, T), (0, 0, 0, 0))
        for dy in range(k):
            for dx in range(k):
                c = (ax * k + dx, ay * k + dy)
                if c in changed:
                    base.paste(Image.open(f"{DST}/5/{c[0]}_{c[1]}.webp").convert("RGBA").resize((sub, sub), Image.LANCZOS), (dx * sub, dy * sub))
        base.save(p, quality=85, method=4)
print("tiles replaced", len(changed))
