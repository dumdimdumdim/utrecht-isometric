#!/usr/bin/env python3
"""Step 5: build zoom levels L4..L0 of the painted map from L5 only (chained 2x2 downsampling).

Input : SRC/5/<x>_<y>.webp (painted L5, 512 px tiles)
Output: DST/4..0/<x>_<y>.webp (new tiles), DST/BUILD_LEVELS.json (sha256 of each output)
A level-L tile exists when any of its four children exists at level L+1.
Lower levels never read the old base map (public/tiles), so no stale base pieces can come back.
Usage: python3 scripts/repaint/derive_levels.py public/tiles_painted _work/derive_levels
"""
import hashlib, json, os, sys
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
T = 512


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for c in iter(lambda: f.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def main(SRC, DST):
    os.makedirs(os.path.join(DST, "5"), exist_ok=True)
    cur = {}
    for fn in os.listdir(os.path.join(SRC, "5")):
        if fn.endswith(".webp"):
            x, y = map(int, fn[:-5].split("_"))
            cur[(x, y)] = Image.open(os.path.join(SRC, "5", fn)).convert("RGBA")
    out = {}
    for L in range(4, -1, -1):
        nxt = {}
        for (x, y) in sorted({(x // 2, y // 2) for (x, y) in cur}):
            canvas = Image.new("RGBA", (2 * T, 2 * T), (0, 0, 0, 0))
            for dy in (0, 1):
                for dx in (0, 1):
                    t = cur.get((2 * x + dx, 2 * y + dy))
                    if t is not None:
                        canvas.paste(t, (dx * T, dy * T))
            nxt[(x, y)] = canvas.resize((T, T), Image.LANCZOS)
        os.makedirs(os.path.join(DST, str(L)), exist_ok=True)
        for (x, y), im in nxt.items():
            p = os.path.join(DST, str(L), f"{x}_{y}.webp")
            im.save(p, quality=82, method=4)
            out[os.path.relpath(p, DST)] = sha256(p)
        print("L", L, "tiles", len(nxt))
        cur = nxt
    json.dump({"method": "chained 2x2 LANCZOS from L5, quality 82 method 4", "outputs": out},
              open(os.path.join(DST, "BUILD_LEVELS.json"), "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
