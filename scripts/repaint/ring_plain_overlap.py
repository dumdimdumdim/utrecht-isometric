#!/usr/bin/env python3
"""Preview centre from whole NB3 windows only, with plain alpha overlap. No building ids, no ground rules.
For every L5 tile where the painted centre base (public/tiles_painted/5, built from repaint/sources/centre_full.png,
which holds the raw NB3 windows with a 128 px feathered overlap) has any alpha, the preview tile becomes
painted-over-backup (backup = previous ring painting _work/ring_old). Tiles without centre paint are not touched.
Then L0-L4 are rebuilt from L5 (derive_levels.py) and copied into public/tiles_painted_ring. Commit only, no push."""
import glob, os, shutil, subprocess, sys
import numpy as np
from PIL import Image
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
P5 = os.path.join(REPO, "public", "tiles_painted", "5")
B5 = os.path.join(REPO, "_work", "ring_old", "public", "tiles_painted_ring", "5")
R = os.path.join(REPO, "public", "tiles_painted_ring")
R5 = os.path.join(R, "5")
SRC = os.path.join(REPO, "_work", "plain_src"); LEV = os.path.join(REPO, "_work", "plain_lev")
n = 0
for p in glob.glob(P5 + "/*.webp"):
    name = os.path.basename(p)
    painted = np.asarray(Image.open(p).convert("RGBA")).astype(np.float32)
    a = painted[..., 3:4] / 255.0
    if a.max() == 0:
        continue
    bp = os.path.join(B5, name)
    if os.path.exists(bp):
        back = np.asarray(Image.open(bp).convert("RGBA")).astype(np.float32)
    else:
        back = np.zeros_like(painted)
    rgb = painted[..., :3] * a + back[..., :3] * (1 - a)
    alpha = np.clip(255 * (a[..., 0] + back[..., 3] / 255.0 * (1 - a[..., 0])), 0, 255)
    out = np.dstack([rgb, alpha]).clip(0, 255).astype(np.uint8)
    Image.fromarray(out, "RGBA").save(os.path.join(R5, name), quality=90, method=4)
    n += 1
print("tiles overlaid", n)
shutil.rmtree(SRC, ignore_errors=True); shutil.copytree(R5, os.path.join(SRC, "5"))
shutil.rmtree(LEV, ignore_errors=True)
subprocess.run([sys.executable, "scripts/repaint/derive_levels.py", SRC, LEV], cwd=REPO, check=True, capture_output=True)
for L in range(5):
    shutil.rmtree(os.path.join(R, str(L)), ignore_errors=True)
    shutil.copytree(os.path.join(LEV, str(L)), os.path.join(R, str(L)))
subprocess.run(["git", "add", "public/tiles_painted_ring"], cwd=REPO, check=True)
subprocess.run(["git", "commit", "-q", "-m", f"Painted ring: centre preview from whole NB3 windows with plain overlap ({n} tiles); lower levels rebuilt"], cwd=REPO, check=True)
print("committed")
