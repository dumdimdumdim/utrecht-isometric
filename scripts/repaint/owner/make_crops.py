"""Cut one 2048 px L5 crop centred on each landmark from the clean export tiles (tiles/L5_*_color.webp).
Output: landmarks/<name>_in.png (the file to repaint in Gemini) and landmarks/crops.json (box in L5 px)."""
import json, os
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
HERE = os.path.dirname(os.path.abspath(__file__))
TILES = os.path.join(os.path.dirname(HERE), "tiles")
T, S = 512, 2048
# centre = ground point of the building in L5 px; lift = upward screen shift of the crop centre so the whole
# object (base to top, incl. spire) is inside: half the height in px (9.1 px per metre, common.py frame U[1]*S_).
LANDMARKS = {
    "domtoren": ((19109, 9538), 112),          # scripts/patches/domtoren_align.py (97.5, -175.0), ~112 m
    "stadsschouwburg": ((24874, 9831), 30),    # pand 0344100000053440, h 29.7 m
    "bibliotheek_neude11": ((19144, 7391), 31),  # pand 0344100000040699, h 31.1 m
    "jacobikerk": ((19098, 5668), 63),         # pand 0344100000027479, spire to 63 m
}
meta = {}
for name, ((gx, gy), hm) in LANDMARKS.items():
    cx, cy = gx, gy - hm * 9.1 / 2
    x0, y0 = int(round(cx - S / 2)), int(round(cy - S / 2))
    out = Image.new("RGB", (S, S), (0, 0, 0))
    missing = 0
    for ty in range(y0 // T, (y0 + S - 1) // T + 1):
        for tx in range(x0 // T, (x0 + S - 1) // T + 1):
            p = os.path.join(TILES, f"L5_{tx}_{ty}_color.webp")
            if not os.path.exists(p): missing += 1; continue
            t = Image.open(p).convert("RGB")
            ax, ay = tx * T, ty * T
            sx0, sy0 = max(x0, ax), max(y0, ay); sx1, sy1 = min(x0 + S, ax + T), min(y0 + S, ay + T)
            out.paste(t.crop((sx0 - ax, sy0 - ay, sx1 - ax, sy1 - ay)), (sx0 - x0, sy0 - y0))
    out.save(os.path.join(HERE, f"{name}_in.png"))
    meta[name] = {"box_l5": [x0, y0, x0 + S, y0 + S], "ground_l5": [gx, gy], "crop_centre_l5": [cx, cy], "height_m": hm, "missing_tiles": missing}
    print(name, meta[name])
json.dump(meta, open(os.path.join(HERE, "crops.json"), "w"), indent=1)
