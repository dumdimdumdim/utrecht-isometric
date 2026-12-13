#!/usr/bin/env python3
"""Way back from Pixelmator Pro: take the window you exported (flattened PNG, same 2048 px crop) and put it back.
Centre windows c00..c40: the usual replace_source step (backup, replace, rebuild tiles, commit; no push).
Ring windows r00..rNN: the 2048 px crop is cut into 512 px L5 tiles in public/tiles_painted_ring/5 (the crop's place is in
repaint/pixelmator/rings_index.json), lower levels are rebuilt from L5, commit; no push. Backup of the old tiles in _work/ring_backup.
Usage: python3 scripts/repaint/pixelmator/from_export.py <exported_file> <window: c00..c40 or rNN>"""
import datetime, json, os, shutil, subprocess, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.dirname(HERE))

def ring_put(path, name):
    idx = json.load(open(os.path.join(HERE, "rings_index.json")))
    if name not in idx:
        sys.exit(f"{name} is not a ring window")
    x0, y0 = idx[name]["x0"], idx[name]["y0"]
    im = np.asarray(Image.open(path).convert("RGBA"))
    if im.shape[:2] != (2048, 2048):
        im = np.asarray(Image.fromarray(im).resize((2048, 2048), Image.LANCZOS))
    ring = os.path.join(REPO, "public", "tiles_painted_ring")
    bdir = os.path.join(REPO, "_work", "ring_backup", "from_export_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(bdir, exist_ok=True)
    for ty in range(y0 // 512, (y0 + 2048) // 512):
        for tx in range(x0 // 512, (x0 + 2048) // 512):
            t = im[(ty * 512 - y0):(ty * 512 - y0 + 512), (tx * 512 - x0):(tx * 512 - x0 + 512)]
            p = os.path.join(ring, "5", f"{tx}_{ty}.webp")
            if t.shape[:2] != (512, 512) or not os.path.exists(p) and (t[..., 3] == 0).all():
                continue
            if os.path.exists(p): shutil.copy2(p, bdir)
            Image.fromarray(t, "RGBA").save(p, quality=90, method=4)
    src = os.path.join(REPO, "_work", "ring_from_export_src")
    shutil.rmtree(src, ignore_errors=True); shutil.copytree(os.path.join(ring, "5"), os.path.join(src, "5"))
    lev = os.path.join(REPO, "_work", "ring_from_export_lev"); shutil.rmtree(lev, ignore_errors=True)
    subprocess.run([sys.executable, "scripts/repaint/derive_levels.py", src, lev], cwd=REPO, check=True, capture_output=True)
    for L in range(5):
        shutil.rmtree(os.path.join(ring, str(L)), ignore_errors=True)
        shutil.copytree(os.path.join(lev, str(L)), os.path.join(ring, str(L)))
    subprocess.run(["git", "add", "public/tiles_painted_ring"], cwd=REPO, check=True)
    subprocess.run(["git", "commit", "-q", "-m", f"Painted ring: window {name} replaced from Pixelmator export\n\nBackup (not in git): {bdir}"], cwd=REPO, check=True)
    print("ring window", name, "committed; backup", bdir)

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    path, name = sys.argv[1], sys.argv[2]
    if name.startswith("r"):
        ring_put(os.path.abspath(os.path.expanduser(path)), name)
    else:
        import replace_source
        replace_source.main([path, name])
