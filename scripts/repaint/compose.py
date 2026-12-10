#!/usr/bin/env python3
"""Compose the centre image from the window sources in repaint/sources/ (one folder, one truth).

Reads only from SRC (default repaint/sources):
  windows.json        41 windows: name, x0, y0 (L5 px, 2048 px square each)
  windows/<name>.*    the image used for each window (NB3 output, owner Gemini edit, or no-water variant)
  clean/<name>_render.png   clean render of the window (used by the water filter)
Writes SRC/centre_from_windows.png (experimental: not yet identical to the published centre, see
REBUILD-CHECK-2026-12-10.md). The published centre is SRC/centre_full.png, which build reads.

Same arithmetic as the old composite_preview.py: 128 px linear feather over the overlaps,
no_invented_water() applied to every window, then a weighted average.
Usage: python3 scripts/repaint/compose.py [repaint/sources]
"""
import glob, json, os, sys
import numpy as np
from PIL import Image, ImageFilter

Image.MAX_IMAGE_PIXELS = None
S, OVL = 2048, 128


def load_square(path):
    im = Image.open(path).convert("RGB")
    if im.size != (S, S):
        im = im.resize((S, S), Image.LANCZOS)  # same as the old composite
    return im


def no_invented_water(flux_img, clean_img):
    """Where the painted window shows water the clean render does not have, use the clean render."""
    def wm(im):
        a = np.asarray(im.convert("RGB"), np.int16)
        r, g, b = a[..., 0], a[..., 1], a[..., 2]
        return Image.fromarray((((g > 150) & (b > 150) & (r < 170) & (g - r > 40)) * 255).astype(np.uint8), "L")
    cw = wm(clean_img).filter(ImageFilter.MaxFilter(9))
    bad = Image.fromarray(np.asarray(wm(flux_img)) & (255 - np.asarray(cw)), "L").filter(ImageFilter.MaxFilter(7))
    return Image.composite(clean_img.convert("RGB"), flux_img.convert("RGB"), bad)


def main(SRC):
    wins = json.load(open(os.path.join(SRC, "windows.json")))["windows"]
    X0 = min(w["x0"] for w in wins)
    Y0 = min(w["y0"] for w in wins)
    X1 = max(w["x0"] for w in wins) + S
    Y1 = max(w["y0"] for w in wins) + S
    W, H = X1 - X0, Y1 - Y0
    ramp = np.clip(np.minimum(np.arange(S) + 0.5, S - np.arange(S) - 0.5) / OVL, 0.01, 1.0).astype(np.float32)
    WIN2D = (ramp[None, :] * ramp[:, None]).astype(np.float32)
    acc = np.zeros((H, W, 3), np.float32)
    wsum = np.zeros((H, W), np.float32)
    for w in wins:
        name = w["name"]
        cands = glob.glob(os.path.join(SRC, "windows", name + ".*"))
        if len(cands) != 1:
            sys.exit(f"{name}: expected exactly one file in windows/, found {len(cands)}")
        clean_path = os.path.join(SRC, "clean", f"{name}_render.png")
        clean = np.asarray(load_square(clean_path)).astype(np.uint8)
        flux = load_square(cands[0])
        flux = no_invented_water(flux, Image.fromarray(clean))
        x0, y0 = w["x0"] - X0, w["y0"] - Y0
        acc[y0:y0 + S, x0:x0 + S] += np.asarray(flux).astype(np.float32) * WIN2D[..., None]
        wsum[y0:y0 + S, x0:x0 + S] += WIN2D
        print(name, os.path.basename(cands[0]), flush=True)
    acc /= np.maximum(wsum, 1e-6)[..., None]
    out = np.clip(np.round(acc), 0, 255).astype(np.uint8)
    full = Image.fromarray(out)
    # owner's landmark edits (Domtoren, Stadsschouwburg, Bibliotheek, Jacobikerk): feathered paste at their boxes
    crops = json.load(open(os.path.join(SRC, "landmarks", "crops.json")))
    d = np.arange(S, dtype=np.float32)
    edge = np.minimum(np.minimum(d[:, None], S - 1 - d[:, None]), np.minimum(d[None, :], S - 1 - d[None, :]))
    alpha = Image.fromarray((np.clip((edge + 0.5) / 150, 0, 1) * 255).astype(np.uint8), "L")
    for name, c in crops.items():
        src = Image.open(os.path.join(SRC, "landmarks", f"{name}_edit.jpg")).convert("RGB").resize((S, S), Image.LANCZOS)
        full.paste(src, (c["box_l5"][0] - X0, c["box_l5"][1] - Y0), alpha)
        print("landmark", name, flush=True)
    full.save(os.path.join(SRC, "centre_from_windows.png"))
    print("wrote", os.path.join(SRC, "centre_from_windows.png"), (W, H))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "repaint/sources")
