"""Indexed, quantized layout for the 9-float surface/wall files (format 'IDX1').

The plain layout stores every triangle corner as 9 float32 (108 bytes per triangle); most corners are shared
by 6 triangles. IDX1 stores each vertex once and the triangles as indices:

  magic   'IDX1'                         4 bytes
  M, T, P uint32 (vertices, triangles, palette colours)       12 bytes
  palette P x 3 float32 (rgb, exact)
  positions M x 3 float32 (exact)
  normals   M x 2 int16 (octahedral, 1/32767 step, error < 0.0001)
  colours   M x uint16 (index into palette)     (padded to 4 bytes)
  indices   T x 3 uint32

Positions, colours and triangle order are exact; only normals are quantized. The viewer decodes IDX1 back to the
plain interleaved buffer in src/loader.js, so the rest of the viewer does not change. Files that do not start
with 'IDX1' are read as before.

Usage: python scripts/index_layers.py IN_DIR OUT_DIR file.bin [file.bin ...]
"""
import os, struct, sys
import numpy as np


def oct_encode(n):
    nl = np.linalg.norm(n, axis=1, keepdims=True)
    n = np.where(nl > 1e-12, n / np.maximum(nl, 1e-12), np.array([[0.0, 1.0, 0.0]]))   # zero normal -> up
    l1 = np.abs(n).sum(1, keepdims=True)
    p = n / l1
    x, y, z = p[:, 0], p[:, 1], p[:, 2]
    neg = z < 0
    ox = np.where(neg, (1 - np.abs(y)) * np.where(x >= 0, 1.0, -1.0), x)
    oy = np.where(neg, (1 - np.abs(x)) * np.where(y >= 0, 1.0, -1.0), y)
    return np.round(np.stack([ox, oy], 1) * 32767).clip(-32767, 32767).astype(np.int16)


def encode(a):
    """a: (N,3,9) float32 -> bytes of the IDX1 layout."""
    rows = np.ascontiguousarray(a.reshape(-1, 9))                 # one row per triangle corner
    keyed = rows.view(np.dtype((np.void, 36))).ravel()
    uniq, inv = np.unique(keyed, return_inverse=True)
    V = np.frombuffer(uniq.tobytes(), np.float32).reshape(-1, 9)   # unique vertices (exact values)
    idx = inv.ravel().astype(np.uint32).reshape(-1, 3)
    col = np.ascontiguousarray(V[:, 6:9]).view(np.dtype((np.void, 12))).ravel()
    pal, cidx = np.unique(col, return_inverse=True)
    if len(pal) > 65536:
        raise ValueError(f"palette too large: {len(pal)}")
    palette = np.frombuffer(pal.tobytes(), np.float32).reshape(-1, 3)
    M, T, P = len(V), len(idx), len(palette)
    head = b"IDX1" + struct.pack("<III", M, T, P)
    pos = np.ascontiguousarray(V[:, 0:3], np.float32).tobytes()
    nrm = oct_encode(V[:, 3:6].astype(np.float64)).astype("<i2").tobytes()
    colb = cidx.astype("<u2").tobytes()
    if len(colb) % 4: colb += b"\0\0"
    ind = idx.astype("<u4").tobytes()
    return head + palette.astype("<f4").tobytes() + pos + nrm + colb + ind, V


def decode(buf):
    """inverse of encode, for checks: returns (N,3,9) float32 with normals and colours rebuilt."""
    assert buf[:4] == b"IDX1"
    M, T, P = struct.unpack_from("<III", buf, 4)
    o = 16
    palette = np.frombuffer(buf, "<f4", P * 3, o).reshape(-1, 3); o += P * 12
    pos = np.frombuffer(buf, "<f4", M * 3, o).reshape(-1, 3); o += M * 12
    q = np.frombuffer(buf, "<i2", M * 2, o).reshape(-1, 2).astype(np.float64) / 32767.0; o += M * 4
    cidx = np.frombuffer(buf, "<u2", M, o); o += M * 2 + (M * 2) % 4
    ind = np.frombuffer(buf, "<u4", T * 3, o).reshape(-1, 3)
    x, y = q[:, 0], q[:, 1]; z = 1 - np.abs(x) - np.abs(y)
    t = np.maximum(-z, 0)
    x = x + np.where(x >= 0, -t, t); y = y + np.where(y >= 0, -t, t)
    n = np.stack([x, y, z], 1); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    V = np.zeros((M, 9), np.float32)
    V[:, 0:3] = pos; V[:, 3:6] = n; V[:, 6:9] = palette[cidx]
    return V[ind]


if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    os.makedirs(dst, exist_ok=True)
    for name in sys.argv[3:]:
        a = np.fromfile(os.path.join(src, name), np.float32).reshape(-1, 3, 9)
        buf, V = encode(a)
        open(os.path.join(dst, name), "wb").write(buf)
        print(name, "tris", len(a), "verts", len(V), "bytes", len(buf), "MB", round(len(buf) / 1e6, 2), flush=True)
