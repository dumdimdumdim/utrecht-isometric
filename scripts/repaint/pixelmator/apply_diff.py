#!/usr/bin/env python3
"""Write back ONLY the owner's changes. Compares the owner's exported block with the base export it was made from
(the unedited block), and writes into the map only the opaque pixels that differ. Everything else on the map stays,
so an overlapping block cannot undo edits made in another block.
Usage: apply_diff.py <owner_export.png> <base_export.png> <bNN>"""
import datetime, os, shutil, subprocess, sys, re, json
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import from_export as FE
REPO = FE.REPO; T = 512

def main(owner, base, name):
    sp = os.path.join(REPO, "repaint", "pixelmator", "blocks", "strips.json")
    strips = json.load(open(sp)) if os.path.exists(sp) else {}
    if name in strips:
        x0, y0, w, h = strips[name]["x0"], strips[name]["y0"], strips[name]["w"], strips[name]["h"]
    else:
        x0, y0, size = FE.rect_for(name); w = h = size
    E = np.asarray(Image.open(owner).convert("RGBA")).astype(int)
    B = np.asarray(Image.open(base).convert("RGBA")).astype(int)
    if E.shape[:2] != (h, w) or B.shape[:2] != (h, w):
        sys.exit("export and base must both be %dx%d" % (w, h))
    live = (E[..., 3] > 0) | (B[..., 3] > 0)
    changed = (np.abs(E - B).max(2) > 12) & live
    print(name, "changed opaque px", int(changed.sum()))
    if not changed.any():
        sys.exit("nothing changed: no write-back")
    ring = os.path.join(REPO, "public", "tiles_painted_ring")
    bdir = os.path.join(REPO, "_work", "ring_backup", "apply_diff_" + name + "_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(bdir, exist_ok=True)
    n = 0
    for ty in range(y0 // T, (y0 + h) // T):
        for tx in range(x0 // T, (x0 + w) // T):
            sl = (slice(ty * T - y0, ty * T - y0 + T), slice(tx * T - x0, tx * T - x0 + T))
            m = changed[sl]
            if not m.any(): continue
            p = os.path.join(ring, "5", f"{tx}_{ty}.webp")
            cur = np.asarray(Image.open(p).convert("RGBA")).astype(int) if os.path.exists(p) else np.zeros((T, T, 4), int)
            if os.path.exists(p): shutil.copy2(p, bdir)
            out = cur.copy()
            out[m] = E[sl][m]
            Image.fromarray(out.astype(np.uint8), "RGBA").save(p, quality=90, method=4)
            n += 1
    print("tiles written", n, "backup", bdir)
    src = os.path.join(REPO, "_work", "ring_from_export_src")
    shutil.rmtree(src, ignore_errors=True); shutil.copytree(os.path.join(ring, "5"), os.path.join(src, "5"))
    lev = os.path.join(REPO, "_work", "ring_from_export_lev"); shutil.rmtree(lev, ignore_errors=True)
    subprocess.run([sys.executable, "scripts/repaint/derive_levels.py", src, lev], cwd=REPO, check=True, capture_output=True)
    for L in range(5):
        shutil.rmtree(os.path.join(ring, str(L)), ignore_errors=True)
        shutil.copytree(os.path.join(lev, str(L)), os.path.join(ring, str(L)))
    pm = os.path.join(REPO, "painted.html"); txt = open(pm).read()
    mm = re.search(r"window\.TILE_VERSION = '\?v=ring-out(\d+)'", txt)
    if mm:
        txt = txt.replace(mm.group(0), mm.group(0).replace(f"ring-out{mm.group(1)}", f"ring-out{int(mm.group(1)) + 1}"))
        open(pm, "w").write(txt)
    subprocess.run(["git", "add", "public/tiles_painted_ring", "painted.html"], cwd=REPO, check=True)
    subprocess.run(["git", "commit", "-q", "-m", f"Painted ring: {name} owner edits written back (only changed pixels; {n} tiles)\n\nBackup (not in git): {bdir}"], cwd=REPO, check=True)
    print(name, "committed")

if __name__ == "__main__":
    if len(sys.argv) != 4: sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3])
