#!/usr/bin/env python3
"""Way back from Pixelmator Pro. Take the flattened export of ONE grid file (pNN, 2048 px, same crop as the PSD) and write
it into public/tiles_painted_ring/5, only inside that file's own cell (cells do not overlap, so no other file is touched).
Then rebuild L0-L4 from L5 and commit (no push). Old tiles are kept in _work/ring_backup/from_export_<time>/.
Usage: python3 scripts/repaint/pixelmator/from_export.py <exported.png> <pNN>"""
import datetime, json, os, shutil, subprocess, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
T, S = 512, 2048

def main(path, name):
    grid = json.load(open(os.path.join(HERE_OUT(), "grid_index.json")))
    if name not in grid:
        sys.exit(f"{name} is not a grid file (pNN from grid_index.json)")
    x0, y0 = grid[name]["x0"], grid[name]["y0"]
    im = Image.open(path).convert("RGBA")
    if im.size != (S, S):
        sys.exit(f"export must be {S}x{S}, got {im.size}; re-export the same crop size")
    im = np.asarray(im)
    ring = os.path.join(REPO, "public", "tiles_painted_ring")
    bdir = os.path.join(REPO, "_work", "ring_backup", "from_export_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(bdir, exist_ok=True)
    n = 0
    for ty in range(y0 // T, (y0 + S) // T):
        for tx in range(x0 // T, (x0 + S) // T):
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
    subprocess.run(["git", "add", "public/tiles_painted_ring"], cwd=REPO, check=True)
    msg = f"Painted ring: cell {name} replaced from Pixelmator export ({n} tiles)\n\nBackup of old tiles (not in git): {bdir}"
    subprocess.run(["git", "commit", "-q", "-m", msg], cwd=REPO, check=True)
    print(name, "committed; backup", bdir)

def HERE_OUT():
    return os.path.join(REPO, "repaint", "pixelmator")

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(os.path.abspath(os.path.expanduser(sys.argv[1])), sys.argv[2])
