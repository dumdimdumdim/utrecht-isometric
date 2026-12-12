#!/usr/bin/env python3
"""NB3 inputs for the owner-trimmed ring windows (2026-12-12).

For each W/nb3_v2/edited/<w>.png (2048 px, owner's trim, alpha):
  big/<w>_render.png  context image: full model render of the 4x4 tiles, the painted map on top where it
                      exists (style + seams), the owner's window on top of that (what will be kept)
  big/<w>_height.png  height map from the depth tiles (same mapping as _work/nb/stitch_centre.py)
  big/<w>_keep.png    the owner's alpha: only these pixels of the NB3 result go back into the map
  review/<w>.jpg      context | keep mask, for a look before any paid call
Usage: python3 scripts/repaint/build_nb3_v2_inputs.py <W>
"""
import glob, json, os, sys
import numpy as np
from PIL import Image

W = sys.argv[1]
D = os.path.join(W, "nb3_v2")
T = 512
for sub in ("big", "review"):
    os.makedirs(os.path.join(D, sub), exist_ok=True)
man = json.load(open("public/tiles_painted/manifest.json"))
P = set(map(tuple, man["levels"][5]["tiles"]))
meta = json.load(open(os.path.join(W, "tiles", "meta.json")))
mn, mx = meta["depthRange"]["min"], meta["depthRange"]["max"]

for p in sorted(glob.glob(os.path.join(D, "edited", "*.png"))):
    name = os.path.basename(p)[:-4]
    tx0 = int(name.split("_tx")[1].split("_")[0]); ty0 = int(name.split("_ty")[1])
    ctx = Image.new("RGBA", (4 * T, 4 * T), (246, 243, 234, 255))
    dep = np.full((4 * T, 4 * T), np.nan)
    for j in range(4):
        for i in range(4):
            tx, ty = tx0 + i, ty0 + j
            ctx.alpha_composite(Image.open(os.path.join(W, "tiles", f"L5_{tx}_{ty}_color.webp")).convert("RGBA"), (i * T, j * T))
            if (tx, ty) in P:
                ctx.alpha_composite(Image.open(f"public/tiles_painted/5/{tx}_{ty}.webp").convert("RGBA"), (i * T, j * T))
            d = np.asarray(Image.open(os.path.join(W, "tiles", f"L5_{tx}_{ty}_depth.png")).convert("RGB")).astype(np.int64)
            v = d[..., 0] * 65536 + d[..., 1] * 256 + d[..., 2]
            dm = mn + v / 16777215.0 * (mx - mn)
            dm[v >= 16777215] = np.nan
            dep[j * T:(j + 1) * T, i * T:(i + 1) * T] = dm
    own = Image.open(p).convert("RGBA")
    ctx.alpha_composite(own)
    ctx.convert("RGB").save(os.path.join(D, "big", f"{name}_render.png"))
    ok = ~np.isnan(dep)
    dmin, dmax = dep[ok].min(), dep[ok].max()
    hgt = np.clip(np.round(255.0 * (dmax - dep) / max(dmax - dmin, 1e-9)), 0, 255).astype(np.uint8)
    hgt[~ok] = 255
    Image.fromarray(hgt, "L").save(os.path.join(D, "big", f"{name}_height.png"))
    keep = (np.asarray(own)[..., 3] > 0).astype(np.uint8) * 255
    Image.fromarray(keep, "L").save(os.path.join(D, "big", f"{name}_keep.png"))
    rv = Image.new("RGB", (2048, 1024))
    rv.paste(ctx.convert("RGB").resize((1024, 1024)), (0, 0))
    rv.paste(Image.fromarray(keep, "L").convert("RGB").resize((1024, 1024)), (1024, 0))
    rv.save(os.path.join(D, "review", f"{name}.jpg"), quality=80)
    print(name, "keep", round(float(keep.mean()) / 2.55, 1), "%")
