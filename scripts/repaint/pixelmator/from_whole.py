#!/usr/bin/env python3
"""Way back from the whole-map Pixelmator file. Takes an export of the whole map (same size as _work/pixelmator_whole/whole_ref.png),
finds the 512 px tiles where any pixel really changed against whole_ref.png, and writes ONLY those tiles into
public/tiles_painted_ring/5. Other tiles keep their original bytes. Then rebuilds levels 0-4, bumps the viewer cache key,
and makes a local commit (no push).

Usage:
  python3 scripts/repaint/pixelmator/from_whole.py <export.png> --check   dry run: prints changed tiles, writes nothing
  python3 scripts/repaint/pixelmator/from_whole.py <export.png>           writes, rebuilds levels, commits locally
"""
import datetime, json, os, re, shutil, subprocess, sys
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None  # the whole map is ~299 Mpx, our own files
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
T = 512
WORK = os.path.join(REPO, "_work", "pixelmator_whole")
RING = os.path.join(REPO, "public", "tiles_painted_ring")


def changed_tiles(ref, exp):
    """Per-pixel change: alpha differs, or alpha > 0 and RGB differs. Fully transparent pixels never count."""
    ra, ea = ref[..., 3], exp[..., 3]
    rgb_diff = np.any(ref[..., :3] != exp[..., :3], axis=-1)
    changed = (ra != ea) | ((ea > 0) & rgb_diff)
    h, w = changed.shape
    blk = changed.reshape(h // T, T, w // T, T).any(axis=(1, 3))
    return blk, changed


def main(path, check_only):
    meta = json.load(open(os.path.join(WORK, "whole_ref.json")))
    ref = np.asarray(Image.open(os.path.join(WORK, "whole_ref.png")).convert("RGBA"))
    im = Image.open(path)
    if im.size != (meta["w"], meta["h"]):
        sys.exit(f"export must be {meta['w']}x{meta['h']}, got {im.size[0]}x{im.size[1]}; do not crop or resize the canvas")
    exp = np.asarray(im.convert("RGBA"))
    blk, changed = changed_tiles(ref, exp)
    n_px = int(changed.sum())
    hits = [(int(x), int(y)) for y, x in zip(*np.nonzero(blk))]
    print(f"changed pixels: {n_px}; changed tiles: {len(hits)}")
    if check_only or not hits:
        if not hits:
            print("nothing changed; nothing written")
        return
    x0, y0 = meta["x0"], meta["y0"]
    ring5 = os.path.join(RING, "5")
    bdir = os.path.join(REPO, "_work", "ring_backup", "from_whole_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(bdir, exist_ok=True)
    for bx, by in hits:
        t = exp[by * T:(by + 1) * T, bx * T:(bx + 1) * T]
        p = os.path.join(ring5, f"{bx + x0}_{by + y0}.webp")
        if os.path.exists(p):
            shutil.copy2(p, bdir)
        Image.fromarray(t, "RGBA").save(p, quality=90, method=4)
    src = os.path.join(REPO, "_work", "ring_from_whole_src")
    shutil.rmtree(src, ignore_errors=True)
    shutil.copytree(ring5, os.path.join(src, "5"))
    lev = os.path.join(REPO, "_work", "ring_from_whole_lev")
    shutil.rmtree(lev, ignore_errors=True)
    subprocess.run([sys.executable, "scripts/repaint/derive_levels.py", src, lev], cwd=REPO, check=True, capture_output=True)
    for L in range(5):
        shutil.rmtree(os.path.join(RING, str(L)), ignore_errors=True)
        shutil.copytree(os.path.join(lev, str(L)), os.path.join(RING, str(L)))
    pm = os.path.join(REPO, "painted.html")
    txt = open(pm).read()
    m = re.search(r"window\.TILE_VERSION = '\?v=ring-out(\d+)'", txt)
    if m:
        txt = txt.replace(m.group(0), m.group(0).replace(f"ring-out{m.group(1)}", f"ring-out{int(m.group(1)) + 1}"))
        open(pm, "w").write(txt)
    subprocess.run(["git", "add", "public/tiles_painted_ring", "painted.html"], cwd=REPO, check=True)
    msg = (f"Painted ring: whole-map Pixelmator export written back ({len(hits)} changed tiles, {n_px} changed px)\n\n"
           f"Backup of old tiles (not in git): {bdir}")
    subprocess.run(["git", "commit", "-q", "-m", msg], cwd=REPO, check=True)
    print("committed; backup", bdir)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        sys.exit(__doc__)
    main(os.path.abspath(os.path.expanduser(args[0])), "--check" in sys.argv)
