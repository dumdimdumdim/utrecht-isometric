#!/usr/bin/env python3
"""Step 3 (free): composite the painted windows into one centre image.
- inside the Singel polygon: FLUX output; outside: clean render (feather ~16 px at the boundary)
- windows stitched with linear feather over the 128 px overlaps (normalised weighted average)
- windows without a painted output fall back to the clean render (listed in fails.txt)
Writes centre/centre_full.png (large, .gitignored), centre/centre_phone.jpg (longest side 2000, q80),
centre/close_*.jpg (1000x1000, q82) and centre/fails.txt. Usage: python3 composite_centre.py
--choices: a window listed in preview/choices.json uses the output chosen there (ids from preview/options.json,
made by make_options.py); other windows keep the state.json output."""
import json, os, sys
sys.path.insert(0, "/Users/Kos/projects/utrecht isometric map/wt-combined/_sample/flux/centre")
import numpy as np
from PIL import Image

from common import POLY, S, OVL  # noqa: E402  (run from this folder or with it on sys.path)
from common import HERE as CH  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
GEM = {n: os.path.join("/Users/Kos/projects/utrecht isometric map/utrecht-isometric/_work/nb/gemini_in", n + ("_gemini.png" if n in ("c33","c34") else "_gemini.jpg")) for n in ["c06","c08","c14","c16","c25","c26","c31","c33","c34"]}
PREV = os.path.join(os.path.dirname(HERE), "preview")
CHOICES = "--choices" in sys.argv
if CHOICES:
    OPTS = json.load(open(os.path.join(PREV, "options.json")))["windows"]
    CHOSEN = json.load(open(os.path.join(PREV, "choices.json")))
    print("choices from preview/choices.json:", len(CHOSEN), flush=True)
# 41 windows of the fixed mask (79afcbc): 29 from the first run + 12 west windows (paint_west.py)
wins = json.load(open(os.path.join(HERE, "windows.json")))["windows"]
st = json.load(open(os.path.join(HERE, "state.json")))
done = st.get("done", {})
X0 = min(w["x0"] for w in wins); Y0 = min(w["y0"] for w in wins)
X1 = max(w["x0"] for w in wins) + S; Y1 = max(w["y0"] for w in wins) + S
W, H = X1 - X0, Y1 - Y0
print("canvas", W, "x", H, flush=True)

from PIL import ImageDraw, ImageFilter  # noqa: E402
GEM_ONLY = True


def singel_feather(x0, y0):
    """Singel mask in window-local px (PIL polygon raster), blurred ~16 px across the boundary."""
    m = Image.new("L", (S, S), 0)
    ImageDraw.Draw(m).polygon([(x - x0, y - y0) for x, y in POLY.exterior.coords], fill=255)
    m = m.filter(ImageFilter.GaussianBlur(6))
    return np.asarray(m).astype(np.float32) / 255.0


ramp = lambda n: np.clip(np.minimum(np.arange(S) + 0.5, S - np.arange(S) - 0.5) / OVL, 0.01, 1.0).astype(np.float32)
RX = ramp(S)
WIN2D = (RX[None, :] * RX[:, None]).astype(np.float32)

acc = np.zeros((H, W, 3), np.float32)
wsum = np.zeros((H, W), np.float32)
fails = []
painted = 0
for w in wins:
    name = w["name"]
    x0, y0 = w["x0"] - X0, w["y0"] - Y0
    clean = np.asarray(Image.open(os.path.join(HERE, "big", f"{name}_render.png")).convert("RGB")).astype(np.float32)
    rec = done.get(name)
    if name in GEM: rec = {"out": GEM[name]}
    chosen = CHOSEN.get(name) if CHOICES else None
    if chosen is not None:
        if name not in OPTS: raise SystemExit(f"{name}: in choices.json but not in options.json")
        opt = next((o for o in OPTS[name]["options"] if o["id"] == chosen), None)
        if opt is None: raise SystemExit(f"{name}: choice {chosen!r} is not in options.json")
        im = Image.open(os.path.join(HERE, opt["path"])).convert("RGB")
        if im.size != (S, S): im = im.resize((S, S), Image.LANCZOS)  # same as full_fix.py
        flux = np.asarray(im).astype(np.float32)
        painted += 1
        print(name, "chosen:", chosen, flush=True)
    elif rec and os.path.exists(rec.get("out", "")):
        im = Image.open(rec["out"]).convert("RGB")
        if im.size != (S, S): im = im.resize((S, S), Image.LANCZOS)
        flux = np.asarray(im).astype(np.float32)
        if rec.get("failed"): fails.append(f"{name} (best attempt used, share {rec.get('share')})")
        painted += 1
    else:
        flux = clean; fails.append(f"{name} (not painted: clean render used)")
    m = singel_feather(w["x0"], w["y0"])[..., None]
    comp = flux  # no Singel mask: NB paint kept everywhere (owner 2026-12-10)
    acc[y0:y0 + S, x0:x0 + S] += comp * WIN2D[..., None]
    wsum[y0:y0 + S, x0:x0 + S] += WIN2D
    print(name, "painted" if rec else "clean", flush=True)
acc /= np.maximum(wsum, 1e-6)[..., None]
full = np.clip(np.round(acc), 0, 255).astype(np.uint8)
del acc
full_img = Image.fromarray(full)
full_img.save(os.path.join(HERE, "centre_full.png"))
print("saved centre_full.png", full_img.size, "painted windows", painted, flush=True)

ph = full_img.copy(); ph.thumbnail((2000, 2000), Image.LANCZOS)
ph.convert("RGB").save(os.path.join(HERE, "centre_phone.jpg"), quality=80)

CLOSE = {
    "dom": (19329.7, 9547.5), "neude": (17745.5, 8949.2), "oudegracht": (18558, 8818),
    "nieuwegracht": (21006.2, 8097.3),
    # Zocherpark_1 (21789, 13998) lies outside the Singel mask and the window grid; its crop is moved onto the
    # nearest covered area. Mariaplaats (16052.6, 9600) is inside the fixed mask and covered by the west windows.
    "zocherpark": (20200, 13950), "mariaplaats": (16052.6, 9600),
}
COVER = np.zeros((H, W), bool)
COVER[:, :] = wsum > 0
for k, (cx, cy) in CLOSE.items():
    ox, oy = int(cx - 500 - X0), int(cy - 500 - Y0)
    cov = COVER[oy:oy + 1000, ox:ox + 1000].mean()
    print("close", k, "covered share", round(float(cov), 3), flush=True)
    crop = full_img.crop((ox, oy, ox + 1000, oy + 1000))
    crop.save(os.path.join(HERE, f"close_{k}.jpg"), quality=82)
    print("close", k, flush=True)

open(os.path.join(HERE, "fails.txt"), "w").write("\n".join(fails) + ("\n" if fails else ""))
if CHOICES:  # what the map now shows; the preview's overlay and "in map now" labels read this
    json.dump(CHOSEN, open(os.path.join(PREV, "built_choices.json"), "w"), indent=1)
print("fails:", fails)
