#!/usr/bin/env python3
"""Remove the landmark crop pastes for Domtoren, Bibliotheek Neude 11 and Stadsschouwburg.

The owner redrew these buildings on the window tiles, so the old crops must no longer cover them.
For each dropped landmark box the centre is recomposed from the window sources (repaint/sources/windows,
same 128 px feathered average as compose.py, pure-black pixels keep the old centre). Jacobikerk is kept:
its crop is pasted again on top, exactly as before. Nothing is deleted: the old centre crops go to
repaint/sources/_backup/<timestamp>/. Then L5 and L0-L4 are rebuilt and published (as replace_source.py).

Usage: python3 scripts/repaint/drop_landmark_pastes.py
"""
import datetime, json, os, shutil, sys
import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import replace_source as rs  # noqa: E402  (rebuild_and_publish, load_square, no_invented_water)

Image.MAX_IMAGE_PIXELS = None
SRC = rs.SRC
S, OVL = rs.S, rs.OVL
DROP = ["domtoren", "stadsschouwburg", "bibliotheek_neude11"]
KEEP = ["jacobikerk"]


def compose_box(wins, X0, Y0, box):
    """Window-average for one canvas box (x0, y0, x1, y1), canvas coords."""
    bx0, by0, bx1, by1 = box
    W, H = bx1 - bx0, by1 - by0
    ramp = np.clip(np.minimum(np.arange(S) + 0.5, S - np.arange(S) - 0.5) / OVL, 0.01, 1.0).astype(np.float32)
    WIN2D = (ramp[None, :] * ramp[:, None]).astype(np.float32)
    acc = np.zeros((H, W, 3), np.float32)
    wsum = np.zeros((H, W), np.float32)
    for w in wins:
        wx, wy = w["x0"] - X0, w["y0"] - Y0
        if wx + S <= bx0 or wx >= bx1 or wy + S <= by0 or wy >= by1:
            continue
        import glob
        cands = glob.glob(os.path.join(SRC, "windows", w["name"] + ".*"))
        clean = np.asarray(rs.load_square(os.path.join(SRC, "clean", f"{w['name']}_render.png"))).astype(np.uint8)
        flux = rs.no_invented_water(rs.load_square(cands[0]), Image.fromarray(clean))
        f = np.asarray(flux).astype(np.float32)
        # intersection in canvas coords
        ix0, iy0 = max(wx, bx0), max(wy, by0)
        ix1, iy1 = min(wx + S, bx1), min(wy + S, by1)
        sub = f[iy0 - wy:iy1 - wy, ix0 - wx:ix1 - wx]
        wt = WIN2D[iy0 - wy:iy1 - wy, ix0 - wx:ix1 - wx]
        acc[iy0 - by0:iy1 - by0, ix0 - bx0:ix1 - bx0] += sub * wt[..., None]
        wsum[iy0 - by0:iy1 - by0, ix0 - bx0:ix1 - bx0] += wt
    out = acc / np.maximum(wsum, 1e-6)[..., None]
    covered = wsum > 0
    return np.clip(np.round(out), 0, 255).astype(np.uint8), covered


def main():
    wins = json.load(open(os.path.join(SRC, "windows.json")))["windows"]
    X0 = min(w["x0"] for w in wins)
    Y0 = min(w["y0"] for w in wins)
    crops = json.load(open(os.path.join(SRC, "landmarks", "crops.json")))
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    bdir = os.path.join(SRC, "_backup", stamp + "_drop_landmarks")
    os.makedirs(bdir, exist_ok=True)
    centre_path = os.path.join(SRC, "centre_full.png")
    centre = Image.open(centre_path).convert("RGB")
    arr = np.asarray(centre).copy()

    for name in DROP:
        x0, y0 = crops[name]["box_l5"][0] - X0, crops[name]["box_l5"][1] - Y0
        centre.crop((x0, y0, x0 + S, y0 + S)).save(os.path.join(bdir, f"centre_{name}_before.png"))
        box = (x0, y0, x0 + S, y0 + S)
        part, covered = compose_box(wins, X0, Y0, box)
        if not covered.all():
            sys.exit(f"{name}: box not fully covered by windows, stop")
        arr[y0:y0 + S, x0:x0 + S] = part
        print("recomposed", name, "at", x0, y0, flush=True)

    # Jacobikerk: paste its crop again with the same feathered edge as before
    d = np.arange(S, dtype=np.float32)
    edge = np.minimum(np.minimum(d[:, None], S - 1 - d[:, None]), np.minimum(d[None, :], S - 1 - d[None, :]))
    alpha = Image.fromarray((np.clip((edge + 0.5) / 150, 0, 1) * 255).astype(np.uint8), "L")
    full = Image.fromarray(arr)
    for name in KEEP:
        x0, y0 = crops[name]["box_l5"][0] - X0, crops[name]["box_l5"][1] - Y0
        src = Image.open(os.path.join(SRC, "landmarks", f"{name}_edit.jpg")).convert("RGB").resize((S, S), Image.LANCZOS)
        full.paste(src, (x0, y0), alpha)
        print("kept", name, flush=True)
    full.save(os.path.join(SRC, "centre_full.png"))
    print("centre saved, backup:", bdir, flush=True)
    rs.rebuild_and_publish(f"Painted map: drop landmark pastes Domtoren, Bibliotheek, Stadsschouwburg (redrawn on window tiles); keep Jacobikerk",
                           bdir)


if __name__ == "__main__":
    main()
