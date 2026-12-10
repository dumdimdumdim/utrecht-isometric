"""Make the render+height pair per landmark (same formulas as stitch_centre.py) for run_landmarks.py.
Writes big/<name>_render.png (= <name>_in.png) and big/<name>_height.png, plus windows.json for run_nb.py."""
import json, os
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__)); NB = os.path.dirname(HERE)
TILES = os.path.join(NB, "tiles"); S, T = 2048, 512
meta = json.load(open(os.path.join(TILES, "meta.json")))
mn, mx = meta["depthRange"]["min"], meta["depthRange"]["max"]
crops = json.load(open(os.path.join(HERE, "crops.json")))
os.makedirs(os.path.join(HERE, "big"), exist_ok=True)
def tile_depth(tx, ty):
    d = np.asarray(Image.open(os.path.join(TILES, f"L5_{tx}_{ty}_depth.png")).convert("RGB")).astype(np.int64)
    v = d[..., 0] * 65536 + d[..., 1] * 256 + d[..., 2]
    dm = mn + v / 16777215.0 * (mx - mn); dm[v == 16777215] = np.nan
    return dm
wins = []
for name, c in crops.items():
    x0, y0 = c["box_l5"][0], c["box_l5"][1]
    dep = np.full((S, S), np.nan)
    for ty in range(y0 // T, (y0 + S - 1) // T + 1):
        for tx in range(x0 // T, (x0 + S - 1) // T + 1):
            d = tile_depth(tx, ty); ax, ay = tx * T, ty * T
            sx0, sy0 = max(x0, ax), max(y0, ay); sx1, sy1 = min(x0 + S, ax + T), min(y0 + S, ay + T)
            if sx1 <= sx0 or sy1 <= sy0: continue
            dep[sy0 - y0:sy1 - y0, sx0 - x0:sx1 - x0] = d[sy0 - ay:sy1 - ay, sx0 - ax:sx1 - ax]
    ok = ~np.isnan(dep)
    dmin, dmax = dep[ok].min(), dep[ok].max()
    hgt = np.clip(np.round(255.0 * (dmax - dep) / max(dmax - dmin, 1e-9)), 0, 255).astype(np.uint8); hgt[~ok] = 255
    Image.fromarray(hgt, "L").save(os.path.join(HERE, "big", f"{name}_height.png"))
    Image.open(os.path.join(HERE, f"{name}_in.png")).save(os.path.join(HERE, "big", f"{name}_render.png"))
    wins.append({"name": name, "x0": x0, "y0": y0})
    print(name, "height ok", round(float(ok.mean()), 3))
json.dump({"windows": wins}, open(os.path.join(HERE, "windows.json"), "w"), indent=1)
