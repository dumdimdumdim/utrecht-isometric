"""Shared code for the 'everything outside the Singel' NB3 re-render (2026-12-12).
Windows: 4x4 L5 tiles (2048 px), grid stride 3 = 1-tile overlap. Paint of finished windows is blended with
tent weights (ramp over 512 px from the window border), so neighbours meet without seams."""
import json, os
import numpy as np
from PIL import Image
ROOT = "/Users/Kos/projects/utrecht isometric map/utrecht-isometric"
W = os.path.join(ROOT, "_work/nb/west-outline"); O = os.path.join(W, "outside"); T = 512
MT = os.path.join(W, "tiles"); RING = os.path.join(ROOT, "public/tiles_painted_ring")
PAPER = (240, 236, 226)
grid = json.load(open(os.path.join(O, "grid.json")))
WINS = sorted(grid["wins"]); NAME = {tuple(w): f"o_tx{w[0]}_ty{w[1]}" for w in WINS}
_disk = None
def inside(tx, ty):
    global _disk
    if _disk is None: _disk = np.asarray(Image.open(os.path.join(O, "singel_inside.png"))) > 0
    sub = _disk[ty * 32:(ty + 1) * 32, tx * 32:(tx + 1) * 32]
    if sub.shape != (32, 32): sub = np.zeros((32, 32), bool)
    return np.kron(sub, np.ones((16, 16), bool))
def ring_rgba(tx, ty):
    p = f"{RING}/5/{tx}_{ty}.webp"
    return np.asarray(Image.open(p).convert("RGBA")) if os.path.exists(p) else np.zeros((T, T, 4), np.uint8)
def tent():
    r = np.minimum(np.arange(4 * T) + 0.5, 4 * T - np.arange(4 * T) - 0.5) / T
    r = np.clip(r, 0.02, 1.0); return np.outer(r, r)
TENT = tent()
def out_path(w): return os.path.join(O, "out", NAME[tuple(w)] + ".png")
def blended(tx, ty):
    """Blend of all finished windows over tile (tx,ty): (rgb float, weight) or (None, 0)."""
    acc = np.zeros((T, T, 3)); ws = np.zeros((T, T))
    for w in WINS:
        if w[0] <= tx < w[0] + 4 and w[1] <= ty < w[1] + 4 and os.path.exists(out_path(w)):
            im = np.asarray(Image.open(out_path(w)).convert("RGB").resize((4 * T, 4 * T), Image.LANCZOS)).astype(float)
            i, j = tx - w[0], ty - w[1]; k = TENT[j * T:(j + 1) * T, i * T:(i + 1) * T]
            acc += im[j * T:(j + 1) * T, i * T:(i + 1) * T] * k[..., None]; ws += k
    return (acc / np.maximum(ws, 1e-6)[..., None], ws) if ws.max() > 0 else (None, ws)
def render_input(w):
    """Window input: inside Singel = current painted map; outside = finished paint if any, else model colour;
    transparent (deleted / void) = paper."""
    img = np.zeros((4 * T, 4 * T, 3), np.uint8)
    for j in range(4):
        for i in range(4):
            tx, ty = w[0] + i, w[1] + j; a = ring_rgba(tx, ty); ins = inside(tx, ty)
            mp = f"{MT}/L5_{tx}_{ty}_color.webp"
            model = np.asarray(Image.open(mp).convert("RGB")) if os.path.exists(mp) else np.full((T, T, 3), PAPER, np.uint8)
            al = a[..., 3:4] / 255.
            painted = (a[..., :3] * al + np.array(PAPER) * (1 - al)).astype(np.uint8)
            blk = np.where(ins[..., None], painted, model)
            rgb, ws = blended(tx, ty)
            if rgb is not None:
                m = (~ins) & (ws > 0.05); blk[m] = rgb[m].astype(np.uint8)
            blk[(a[..., 3] == 0)] = PAPER
            img[j * T:(j + 1) * T, i * T:(i + 1) * T] = blk
    return Image.fromarray(img)
