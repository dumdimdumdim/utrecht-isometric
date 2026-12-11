"""Build NB3 inputs (render + height) for one 2048 px window from the clean L5 export tiles in _work/nb/tiles.
Same mapping as stitch_centre.py: height = 255*(dmax-dep)/(dmax-dmin) per window, no-geometry pixels = 255.
Usage: python3 scripts/repaint/build_nb3_window_inputs.py c39 11480 12928
Writes big/<name>_render.png and big/<name>_height.png (names expected by run_nb.py)."""
import json, os, sys
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
HERE = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "_work", "nb"))  # NB work folder (tiles/ in, big/ out)
TILES = os.environ.get("NB_TILES") or os.path.join(HERE, "tiles")  # default: clean centre tiles
TS, S = 512, 2048
meta = json.load(open(os.path.join(TILES, "meta.json")))
mn, mx = meta["depthRange"]["min"], meta["depthRange"]["max"]
name, x0, y0 = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
tx0, ty0 = x0 // TS, y0 // TS
tx1, ty1 = (x0 + S - 1) // TS, (y0 + S - 1) // TS
col = np.full((S, S, 3), 255, np.uint8)
dep = np.full((S, S), np.nan)
missing = []
for ty in range(ty0, ty1 + 1):
    for tx in range(tx0, tx1 + 1):
        cp = os.path.join(TILES, f"L5_{tx}_{ty}_color.webp")
        dp = os.path.join(TILES, f"L5_{tx}_{ty}_depth.png")
        if not (os.path.exists(cp) and os.path.exists(dp)):
            missing.append((tx, ty)); continue
        rgba = Image.open(cp).convert("RGBA")  # transparent = no geometry: paper colour, not black
        paper = Image.new("RGBA", rgba.size, (246, 243, 234, 255))
        c = np.asarray(Image.alpha_composite(paper, rgba).convert("RGB"))
        d = np.asarray(Image.open(dp).convert("RGB")).astype(np.int64)
        v = d[..., 0] * 65536 + d[..., 1] * 256 + d[..., 2]
        dm = mn + v / 16777215.0 * (mx - mn); dm[v == 16777215] = np.nan
        ax0, ay0 = tx * TS, ty * TS
        sx0, sy0 = max(x0, ax0), max(y0, ay0); sx1, sy1 = min(x0 + S, ax0 + TS), min(y0 + S, ay0 + TS)
        col[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = c[sy0 - ay0:sy1 - ay0, sx0 - ax0:sx1 - ax0]
        dep[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = dm[sy0 - ay0:sy1 - ay0, sx0 - ax0:sx1 - ax0]
if missing:
    print("NOTE: tiles missing (left white / no geometry):", missing)
ok = ~np.isnan(dep)
dmin, dmax = dep[ok].min(), dep[ok].max()
hgt = np.clip(np.round(255.0 * (dmax - dep) / max(dmax - dmin, 1e-9)), 0, 255).astype(np.uint8)
hgt[~ok] = 255
os.makedirs(os.path.join(HERE, "big"), exist_ok=True)
Image.fromarray(col, "RGB").save(os.path.join(HERE, "big", f"{name}_render.png"))
Image.fromarray(hgt, "L").save(os.path.join(HERE, "big", f"{name}_height.png"))
print(f"{name}: wrote big/{name}_render.png, big/{name}_height.png; geometry px {ok.mean():.3f}; hgt p5/p95 {np.percentile(hgt[ok],[5,95]).tolist()}")
