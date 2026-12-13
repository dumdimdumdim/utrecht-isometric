#!/usr/bin/env python3
"""One PSD for one spot the owner circled. Usage: make_crop.py <name> <L5 x> <L5 y> [size=2048]
Origin is rounded down to a multiple of 512 so the spot is whole tiles (write-back is then exact).
Layers, top to bottom: 'new' (current preview = raw NB3 composite), 'old' (painting before today, from the ring backup),
'model' (grey 3D render from public/tiles/5, hidden by default; skipped if that folder is missing).
Writes repaint/pixelmator/spots/<name>.psd and records the origin in repaint/pixelmator/spots/spots.json."""
import json, os, struct, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
SP = os.path.join(REPO, "repaint", "pixelmator", "spots")
T = 512

def tiles_crop(folder, x, y, size):
    out = np.zeros((size, size, 4), np.uint8)
    for ty in range(y // T, (y + size) // T):
        for tx in range(x // T, (x + size) // T):
            p = os.path.join(folder, f"{tx}_{ty}.webp")
            if os.path.exists(p):
                out[ty * T - y: ty * T - y + T, tx * T - x: tx * T - x + T] = np.asarray(Image.open(p).convert("RGBA"))
    return out

def layer(name, rgba, hidden):
    h, w = rgba.shape[:2]
    planes = [np.ascontiguousarray(rgba[..., 3]), np.ascontiguousarray(rgba[..., 0]),
              np.ascontiguousarray(rgba[..., 1]), np.ascontiguousarray(rgba[..., 2])]
    rec = struct.pack(">iiii", 0, 0, h, w) + struct.pack(">H", 4)
    data = []
    for cid, pl in zip((-1, 0, 1, 2), planes):
        d = struct.pack(">H", 0) + pl.tobytes(); data.append(d)
        rec += struct.pack(">hI", cid, len(d))
    rec += b"8BIM" + b"norm" + bytes([255, 0, 0, 2 if hidden else 0])
    nm = name.encode("ascii"); pascal = bytes([len(nm)]) + nm
    extra = struct.pack(">I", 0) + struct.pack(">I", 0) + pascal + b"\x00" * ((4 - len(pascal) % 4) % 4)
    rec += struct.pack(">I", len(extra)) + extra
    return rec, b"".join(data)

def write_psd(out, layers, merged):   # layers bottom -> top: (name, rgba, hidden)
    h, w = merged.shape[:2]
    recs, datas = [], []
    for name, rgba, hidden in layers:
        r, d = layer(name, rgba, hidden); recs.append(r); datas.append(d)
    li = struct.pack(">h", len(recs)) + b"".join(recs) + b"".join(datas)
    if len(li) % 2: li += b"\x00"
    lm = struct.pack(">I", len(li)) + li + struct.pack(">I", 0)
    header = b"8BPS" + struct.pack(">H", 1) + b"\x00" * 6 + struct.pack(">HIIHH", 4, h, w, 8, 3)
    body = struct.pack(">II", 0, 0) + struct.pack(">I", len(lm)) + lm
    flat = struct.pack(">H", 0) + b"".join(np.ascontiguousarray(merged[..., c]).tobytes() for c in range(3))
    with open(out, "wb") as f:
        f.write(header + body + flat)

def main():
    name, x, y = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    size = int(sys.argv[4]) if len(sys.argv) > 4 else 2048
    x0, y0 = (x // T) * T, (y // T) * T
    if (x0, y0) != (x, y): print(f"origin rounded to 512 multiple: {x},{y} -> {x0},{y0}")
    new = tiles_crop(os.path.join(REPO, "public", "tiles_painted_ring", "5"), x0, y0, size)
    old = tiles_crop(os.path.join(REPO, "_work", "ring_old", "public", "tiles_painted_ring", "5"), x0, y0, size)
    layers = [("old", old, False), ("new", new, False)]
    model_dir = os.path.join(REPO, "public", "tiles", "5")
    if os.path.isdir(model_dir):
        layers.insert(0, ("model", tiles_crop(model_dir, x0, y0, size), True))
    else:
        print("no model tiles in public/tiles/5: model layer skipped")
    os.makedirs(SP, exist_ok=True)
    write_psd(os.path.join(SP, f"{name}.psd"), layers, new)
    idx_p = os.path.join(SP, "spots.json")
    idx = json.load(open(idx_p)) if os.path.exists(idx_p) else {}
    idx[name] = {"x0": x0, "y0": y0, "size": size}
    json.dump(idx, open(idx_p, "w"), indent=1)
    print("wrote", name, "origin", x0, y0, "size", size, "layers", [l[0] for l in layers])

if __name__ == "__main__":
    if len(sys.argv) < 4: sys.exit(__doc__)
    main()
