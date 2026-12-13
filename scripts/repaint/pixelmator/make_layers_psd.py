#!/usr/bin/env python3
"""Layered PSD for one centre window, for Pixelmator Pro: layer 'old' (previous painting) below, layer 'new'
(full NB3 render) on top, same crop and size. Uncompressed RGB+alpha PSD (Pixelmator Pro opens it with layers).
Usage: make_layers_psd.py <window> <old.png> <new.png> <out.psd>"""
import struct, sys
import numpy as np
from PIL import Image


def layer_record(name, h, w, planes):
    rec = struct.pack(">iiii", 0, 0, h, w) + struct.pack(">H", 4)
    chans = []
    for cid, plane in zip((-1, 0, 1, 2), planes):  # alpha, R, G, B
        data = struct.pack(">H", 0) + plane.tobytes()
        chans.append(data)
        rec += struct.pack(">hI", cid, len(data))
    rec += b"8BIM" + b"norm" + bytes([255, 0, 0, 0])   # opacity, clipping, flags, filler
    nm = name.encode("ascii")
    pascal = bytes([len(nm)]) + nm
    pad = (4 - (len(pascal) % 4)) % 4
    extra = struct.pack(">I", 0) + struct.pack(">I", 0) + pascal + b"\x00" * pad
    rec += struct.pack(">I", len(extra)) + extra
    return rec, b"".join(chans)


def main():
    win, old_p, new_p, out = sys.argv[1:5]
    old = np.asarray(Image.open(old_p).convert("RGBA"))
    new = np.asarray(Image.open(new_p).convert("RGBA"))
    h, w = new.shape[:2]
    if old.shape[:2] != (h, w):
        raise SystemExit(f"size mismatch {old.shape} vs {new.shape}")

    def planes(a):
        return [np.ascontiguousarray(a[..., 3]), np.ascontiguousarray(a[..., 0]),
                np.ascontiguousarray(a[..., 1]), np.ascontiguousarray(a[..., 2])]

    records, data = [], []
    for name, arr in (("old", old), ("new", new)):   # PSD stores the bottom layer first
        r, d = layer_record(name, h, w, planes(arr))
        records.append(r); data.append(d)
    layer_info = struct.pack(">h", len(records)) + b"".join(records) + b"".join(data)
    if len(layer_info) % 2:
        layer_info += b"\x00"
    lm = struct.pack(">I", len(layer_info)) + layer_info + struct.pack(">I", 0)
    header = b"8BPS" + struct.pack(">H", 1) + b"\x00" * 6 + struct.pack(">HIIHH", 4, h, w, 8, 3)
    body = struct.pack(">I", 0) + struct.pack(">I", 0) + struct.pack(">I", len(lm)) + lm
    merged = struct.pack(">H", 0) + b"".join(np.ascontiguousarray(new[..., c]).tobytes() for c in range(3))
    with open(out, "wb") as f:
        f.write(header + body + merged)
    print("wrote", out, w, "x", h)


if __name__ == "__main__":
    main()
