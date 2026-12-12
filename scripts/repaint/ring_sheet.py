#!/usr/bin/env python3
"""One big sheet of the ring tiles for editing, and the way back.

stitch   : python3 scripts/repaint/ring_sheet.py stitch <ring_list.json> <out_dir>
           writes <out_dir>/sheet_rgba.png (transparent where empty) and <out_dir>/sheet.json
           (tile origin tx0/ty0, grid size). Tiles are the L5 tiles of public/tiles_painted_ring.
unstitch : python3 scripts/repaint/ring_sheet.py unstitch <edited.png> <out_dir>
           cuts the edited sheet back into 512 px L5 tiles, writes ONLY the ring tiles of the
           sheet into public/tiles_painted_ring/5, then rebuilds L4..L0 for the tiles those touch.
           Painted tiles and tiles outside the ring list are not written.
Requires the sheet to keep the same size as sheet.json says (the sheet is not resized)."""
import json, os, sys
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
T = 512
DST = "public/tiles_painted_ring"


def stitch(ring_file, out_dir):
    ring = [tuple(t) for t in json.load(open(ring_file))]
    tx0 = min(t[0] for t in ring); ty0 = min(t[1] for t in ring)
    tx1 = max(t[0] for t in ring); ty1 = max(t[1] for t in ring)
    cols, rows = tx1 - tx0 + 1, ty1 - ty0 + 1
    sheet = Image.new("RGBA", (cols * T, rows * T), (0, 0, 0, 0))
    for (tx, ty) in ring:
        p = f"{DST}/5/{tx}_{ty}.webp"
        if os.path.exists(p):
            sheet.alpha_composite(Image.open(p).convert("RGBA"), ((tx - tx0) * T, (ty - ty0) * T))
    os.makedirs(out_dir, exist_ok=True)
    sheet.save(os.path.join(out_dir, "sheet_rgba.png"))
    json.dump({"tile": T, "tx0": tx0, "ty0": ty0, "cols": cols, "rows": rows,
               "ring": [list(t) for t in ring], "size": [cols * T, rows * T]},
              open(os.path.join(out_dir, "sheet.json"), "w"))
    print("sheet", cols * T, "x", rows * T, "px,", len(ring), "ring tiles ->", os.path.abspath(out_dir))


def unstitch(png, out_dir):
    meta = json.load(open(os.path.join(out_dir, "sheet.json")))
    sheet = Image.open(png).convert("RGBA")
    assert list(sheet.size) == meta["size"], f"sheet size {sheet.size} != {meta['size']}"
    ring = [tuple(t) for t in meta["ring"]]
    tx0, ty0 = meta["tx0"], meta["ty0"]
    touched = set()
    for (tx, ty) in ring:
        x, y = (tx - tx0) * T, (ty - ty0) * T
        tile = sheet.crop((x, y, x + T, y + T))
        tile.save(f"{DST}/5/{tx}_{ty}.webp", quality=85, method=4)
        touched.add((tx, ty))
    # rebuild L4..L0 for the parents of the edited tiles, from the copy's L5 children
    for L in range(4, -1, -1):
        k = 2 ** (5 - L)
        sub = T // k
        parents = {(tx // k, ty // k) for (tx, ty) in touched}
        for (ax, ay) in parents:
            p = f"{DST}/{L}/{ax}_{ay}.webp"
            base = Image.open(p).convert("RGBA") if os.path.exists(p) else Image.new("RGBA", (T, T), (0, 0, 0, 0))
            for dy in range(k):
                for dx in range(k):
                    cx, cy = ax * k + dx, ay * k + dy
                    cp = f"{DST}/5/{cx}_{cy}.webp"
                    if (cx, cy) in touched and os.path.exists(cp):
                        small = Image.open(cp).convert("RGBA").resize((sub, sub), Image.LANCZOS)
                        base.paste(small, (dx * sub, dy * sub))
            base.save(p, quality=85, method=4)
    print("unstitched", len(ring), "ring tiles back into", DST)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "stitch":
        stitch(sys.argv[2], sys.argv[3])
    elif cmd == "unstitch":
        unstitch(sys.argv[2], sys.argv[3])
    else:
        sys.exit(__doc__)
