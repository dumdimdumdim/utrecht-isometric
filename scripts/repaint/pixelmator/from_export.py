#!/usr/bin/env python3
"""Way back from Pixelmator Pro. Writes an exported PNG into public/tiles_painted_ring/5 and touches nothing else:
- spot name (repaint/pixelmator/spots/spots.json, e.g. s01): writes exactly that rectangle (size x size, origin on a
  512 multiple, so it is whole tiles);
- block name bNN (repaint/pixelmator/blocks/blocks.json): its 6144 px square;
- grid name pNN (repaint/pixelmator/grid_index.json / _work/pixelmator_archive/grid_index_all.json): its own 2048 cell.
Old tiles are copied to _work/ring_backup/from_export_<time>/ first, lower levels are rebuilt from L5, local commit only.
Usage: python3 scripts/repaint/pixelmator/from_export.py <exported.png> <spot or pNN>"""
import datetime, json, os, shutil, subprocess, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
T = 512

def rect_for(name):
    spots = os.path.join(REPO, "repaint", "pixelmator", "spots", "spots.json")
    if name in (json.load(open(spots)) if os.path.exists(spots) else {}):
        s = json.load(open(spots))[name]
        return s["x0"], s["y0"], s["size"]
    blocks = os.path.join(REPO, "repaint", "pixelmator", "blocks", "blocks.json")
    if os.path.exists(blocks) and name in json.load(open(blocks)):
        v = json.load(open(blocks))[name]
        return v["x0"], v["y0"], v["size"]
    grid = json.load(open(os.path.join(REPO, "_work", "pixelmator_archive", "grid_index_all.json")))
    if name in grid:
        return grid[name]["x0"], grid[name]["y0"], 2048
    sys.exit(f"{name} is neither a spot (spots.json) nor a grid cell")

def main(path, name):
    x0, y0, size = rect_for(name)
    if x0 % T or y0 % T:
        sys.exit("origin is not on a 512 multiple")
    im = Image.open(path).convert("RGBA")
    if im.size != (size, size):
        sys.exit(f"export must be {size}x{size}, got {im.size}; export the same crop")
    im = np.asarray(im)
    ring = os.path.join(REPO, "public", "tiles_painted_ring")
    bdir = os.path.join(REPO, "_work", "ring_backup", "from_export_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(bdir, exist_ok=True)
    n = 0
    for ty in range(y0 // T, (y0 + size) // T):
        for tx in range(x0 // T, (x0 + size) // T):
            t = im[ty * T - y0: ty * T - y0 + T, tx * T - x0: tx * T - x0 + T]
            p = os.path.join(ring, "5", f"{tx}_{ty}.webp")
            if os.path.exists(p): shutil.copy2(p, bdir)
            Image.fromarray(t, "RGBA").save(p, quality=90, method=4)
            n += 1
    src = os.path.join(REPO, "_work", "ring_from_export_src")
    shutil.rmtree(src, ignore_errors=True); shutil.copytree(os.path.join(ring, "5"), os.path.join(src, "5"))
    lev = os.path.join(REPO, "_work", "ring_from_export_lev"); shutil.rmtree(lev, ignore_errors=True)
    subprocess.run([sys.executable, "scripts/repaint/derive_levels.py", src, lev], cwd=REPO, check=True, capture_output=True)
    for L in range(5):
        shutil.rmtree(os.path.join(ring, str(L)), ignore_errors=True)
        shutil.copytree(os.path.join(lev, str(L)), os.path.join(ring, str(L)))
    # bump the viewer's tile cache key, otherwise the browser keeps serving the old tiles
    pm = os.path.join(REPO, "painted.html")
    import re
    txt = open(pm).read()
    m = re.search(r"window\.TILE_VERSION = '\?v=ring-out(\d+)'", txt)
    if m:
        txt = txt.replace(m.group(0), m.group(0).replace(f"ring-out{m.group(1)}", f"ring-out{int(m.group(1)) + 1}"))
        open(pm, "w").write(txt)
    subprocess.run(["git", "add", "public/tiles_painted_ring", "painted.html"], cwd=REPO, check=True)
    msg = f"Painted ring: {name} written back from Pixelmator export ({n} tiles, origin {x0},{y0} size {size})\n\nBackup of old tiles (not in git): {bdir}"
    subprocess.run(["git", "commit", "-q", "-m", msg], cwd=REPO, check=True)
    print(name, "committed; backup", bdir)

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(os.path.abspath(os.path.expanduser(sys.argv[1])), sys.argv[2])
