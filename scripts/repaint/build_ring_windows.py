"""Build NB3 inputs (render + height) for each 2048 px window (4x4 L5 tiles) of the ring around the owner's line.
Same mapping as build_nb3_window_inputs.py. Usage: python3 scripts/repaint/build_ring_windows.py <tilesDir> <windows.json> <outDir>
Writes <outDir>/<name>_render.png and <outDir>/<name>_height.png."""
import json, os, sys
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
tiles, wlist, out = sys.argv[1], sys.argv[2], sys.argv[3]
TS, S = 512, 2048
meta = json.load(open(os.path.join(tiles, "meta.json")))
mn, mx = meta["depthRange"]["min"], meta["depthRange"]["max"]
wins = json.load(open(wlist))
os.makedirs(out, exist_ok=True)
for w in wins:
    name, tx0, ty0 = w["name"], w["tx0"], w["ty0"]
    col = np.full((S, S, 3), 255, np.uint8)
    dep = np.full((S, S), np.nan)
    have = 0
    for j in range(4):
        for i in range(4):
            tx, ty = tx0 + i, ty0 + j
            cp = os.path.join(tiles, f"L5_{tx}_{ty}_color.webp")
            dp = os.path.join(tiles, f"L5_{tx}_{ty}_depth.png")
            if not (os.path.exists(cp) and os.path.exists(dp)):
                continue
            have += 1
            rgba = Image.open(cp).convert("RGBA")
            paper = Image.new("RGBA", rgba.size, (246, 243, 234, 255))
            c = np.asarray(Image.alpha_composite(paper, rgba).convert("RGB"))
            d = np.asarray(Image.open(dp).convert("RGB")).astype(np.int64)
            v = d[..., 0] * 65536 + d[..., 1] * 256 + d[..., 2]
            dm = mn + v / 16777215.0 * (mx - mn); dm[v == 16777215] = np.nan
            col[j*TS:(j+1)*TS, i*TS:(i+1)*TS] = c
            dep[j*TS:(j+1)*TS, i*TS:(i+1)*TS] = dm
    ok = ~np.isnan(dep)
    if ok.any():
        dmin, dmax = dep[ok].min(), dep[ok].max()
        hgt = np.clip(np.round(255.0 * (dmax - dep) / max(dmax - dmin, 1e-9)), 0, 255).astype(np.uint8)
    else:
        hgt = np.full((S, S), 255, np.uint8)
    hgt[~ok] = 255
    Image.fromarray(col, "RGB").save(os.path.join(out, f"{name}_render.png"))
    Image.fromarray(hgt, "L").save(os.path.join(out, f"{name}_height.png"))
    print(f"{name} tx{tx0}..{tx0+3} ty{ty0}..{ty0+3}: tiles present {have}/16, geometry px {ok.mean():.3f}")
