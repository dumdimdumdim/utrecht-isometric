#!/usr/bin/env python3
"""Build the painted-map tile pyramid into an output folder (new, safe version of build_painted_tiles.py).

Same algorithm as scripts/repaint/build_painted_tiles.py (step 3 of PLAN-REFACTOR-2026-12-10.md:
reproduce the published set first, change the method later). Differences:
  - the output folder is a parameter; the script never deletes the repo's public/tiles_painted
  - it refuses to write into public/tiles_painted unless --into-repo is given
  - it writes BUILD.json with sha256 of every input and every output tile

Inputs (all in RUN = repaint/sources): centre_full.png, windows.json, tiles/L5_<x>_<y>_color.webp,
         base_tiles/ (base map, levels 0..5). Nothing is read from public/tiles.
Usage:   python3 scripts/repaint/build_painted.py repaint/sources _work/rebuild_check
"""
import hashlib, json, os, shutil, sys
from PIL import Image, ImageDraw

Image.MAX_IMAGE_PIXELS = None
T = 512
REPO_DST = os.path.normpath("public/tiles_painted")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv):
    args = [a for a in argv if not a.startswith("--")]
    if len(args) != 2:
        sys.exit(__doc__)
    RUN, DST = args
    global SRC
    SRC = os.path.join(RUN, "base_tiles")  # untouched base tiles live with the sources
    if os.path.normpath(DST) == REPO_DST and "--into-repo" not in argv:
        sys.exit("refusing to write into public/tiles_painted without --into-repo")

    man = json.load(open(os.path.join(SRC, "manifest.json")))
    wins = json.load(open(os.path.join(RUN, "windows.json")))["windows"]
    X0 = min(w["x0"] for w in wins)
    Y0 = min(w["y0"] for w in wins)
    full = Image.open(os.path.join(RUN, "centre_full.png")).convert("RGB")
    CW, CH = full.size
    mask = Image.new("L", (CW, CH), 0)
    md = ImageDraw.Draw(mask)
    for w in wins:
        md.rectangle([w["x0"] - X0, w["y0"] - Y0, w["x0"] - X0 + 2047, w["y0"] - Y0 + 2047], fill=255)
    print("composite", CW, CH, "at L5", X0, Y0)

    if os.path.exists(DST):
        shutil.rmtree(DST)
    for L in range(6):
        os.makedirs(os.path.join(DST, str(L)), exist_ok=True)

    def has(L, tx, ty):
        lv = man["levels"][L]
        if tx < 0 or ty < 0 or tx >= lv["ntx"] or ty >= lv["nty"]:
            return False
        return lv["full"] or [tx, ty] in lv["tiles"]

    def base_tile(L, tx, ty):
        """Own base tile, else crop of the nearest existing ancestor, upscaled."""
        for up in range(0, L + 1):
            A = L - up
            ax, ay = tx >> up, ty >> up
            if not has(A, ax, ay):
                continue
            im = Image.open(os.path.join(SRC, str(A), f"{ax}_{ay}.webp")).convert("RGBA")
            if up == 0:
                return im
            k = 2 ** up
            sub = T // k
            ox, oy = (tx - (ax << up)) * sub, (ty - (ay << up)) * sub
            return im.crop((ox, oy, ox + sub, oy + sub)).resize((T, T), Image.LANCZOS)
        return Image.new("RGBA", (T, T), (0, 0, 0, 0))

    made = {}
    for L in range(5, -1, -1):
        k = 2 ** (5 - L)
        x0, y0, x1, y1 = X0 / k, Y0 / k, (X0 + CW) / k, (Y0 + CH) / k
        lv = man["levels"][L]
        tiles = [(tx, ty)
                 for ty in range(int(y0 // T), int((y1 - 1) // T) + 1)
                 for tx in range(int(x0 // T), int((x1 - 1) // T) + 1)
                 if 0 <= tx < lv["ntx"] and 0 <= ty < lv["nty"]]
        for tx, ty in tiles:
            if L == 5:
                p = os.path.join(RUN, "tiles", f"L5_{tx}_{ty}_color.webp")
                im = Image.open(p).convert("RGBA") if os.path.exists(p) else base_tile(L, tx, ty)
            else:
                im = base_tile(L, tx, ty)
            gx0, gy0 = tx * T, ty * T
            ix0, iy0 = max(gx0, x0), max(gy0, y0)
            ix1, iy1 = min(gx0 + T, x1), min(gy0 + T, y1)
            if ix1 <= ix0 or iy1 <= iy0:
                continue
            ix0, iy0, ix1, iy1 = int(round(ix0)), int(round(iy0)), int(round(ix1)), int(round(iy1))
            box = (int((ix0 - x0) * k), int((iy0 - y0) * k), int((ix1 - x0) * k), int((iy1 - y0) * k))
            m = mask.crop(box)
            if not m.getbbox():
                continue
            src = full.crop(box)
            if k > 1:
                src = src.resize((ix1 - ix0, iy1 - iy0), Image.LANCZOS)
                m = m.resize((ix1 - ix0, iy1 - iy0), Image.BILINEAR)
            alpha = im.getchannel("A")  # keep base outline: no paint where the render is empty
            im.paste(src.convert("RGBA"), (ix0 - gx0, iy0 - gy0), m)
            im.putalpha(alpha)
            im.save(os.path.join(DST, str(L), f"{tx}_{ty}.webp"), quality=82, method=4)
            made.setdefault(L, set()).add((tx, ty))
        lv_tiles = ([(x, y) for y in range(lv["nty"]) for x in range(lv["ntx"])]
                    if lv["full"] else [tuple(t) for t in lv["tiles"]])
        for tx, ty in lv_tiles:
            if (tx, ty) in made.get(L, ()):
                continue
            shutil.copy(os.path.join(SRC, str(L), f"{tx}_{ty}.webp"),
                        os.path.join(DST, str(L), f"{tx}_{ty}.webp"))
        if not lv["full"]:
            allt = sorted(set(lv_tiles) | made.get(L, set()))
            lv["tiles"] = [list(t) for t in allt]
            lv["count"] = len(allt)
        print("L", L, "rebuilt", len(made.get(L, ())), "total",
              lv["count"] if not lv["full"] else lv["ntx"] * lv["nty"])

    man["painted"] = {"source": "Nano Banana 3, PROMPT_v8, 41 centre windows", "date": "2026-12-09"}
    json.dump(man, open(os.path.join(DST, "manifest.json"), "w"))

    outs = {}
    for root, _, files in os.walk(DST):
        for fn in files:
            p = os.path.join(root, fn)
            outs[os.path.relpath(p, DST)] = sha256(p)
    build = {
        "inputs": {
            "centre_full.png": sha256(os.path.join(RUN, "centre_full.png")),
            "windows.json": sha256(os.path.join(RUN, "windows.json")),
        },
        "outputs": dict(sorted(outs.items())),
    }
    json.dump(build, open(os.path.join(DST, "BUILD.json"), "w"), indent=1)
    print("done, files:", len(outs))


if __name__ == "__main__":
    main(sys.argv[1:])
