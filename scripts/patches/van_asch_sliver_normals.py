"""Patch: Van Asch van Wijckskade 20 (0344100000018367), blank 18 m panel on the canal front (owner 2026-12-09).

Cause: two zero-area sliver wall triangles at the cornice line (y 18.8-18.9, 1.4 m behind the facade) fall
into the same plane bucket in src/facades.js collectFaces as the big facade quad x 72-89. The face offset is
the plain mean of triangle centroids, so the slivers pull it 0.7 m inward and every window of that panel is
emitted inside the wall (hidden). They also lift the face top to 18.9, so a 5th row was placed above the wall.

Fix: for this building only, wall triangles with area < 0.2 m2 and height span < 0.3 m get a vertical stored
normal (0, 1, 0). collectFaces then skips them as roof/ground. Vertices unchanged, triangle count and the
w0/wn offsets unchanged; a zero-area triangle draws nothing, so no visible change besides the windows.
Idempotent: a second run finds no such triangles. Edits public/data/cell_<cell>_w.bin in place.
Usage (repo root): python3 scripts/patches/van_asch_sliver_normals.py
"""
import json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cells_io as C

D = "public/data"
TAIL = "0344100000018367"
meta = json.load(open(f"{D}/buildings_meta.json", encoding="utf-8"))
b = [x for x in meta if x["id"].endswith(TAIL)]
assert len(b) == 1, len(b)
b = b[0]
path = f"{D}/cell_{b['cell']}_w.bin"
A, indexed = C.load27(path)
T = A.reshape(-1, 3, 9)
sl = slice(b["w0"], b["w0"] + b["wn"])
W = T[sl]
area = 0.5 * np.linalg.norm(np.cross(W[:, 1, :3] - W[:, 0, :3], W[:, 2, :3] - W[:, 0, :3]), axis=1)
dy = W[:, :, 1].max(1) - W[:, :, 1].min(1)
ny = np.abs(W[:, :, 4].mean(1))
m = (ny < 0.35) & (area < 0.2) & (dy < 0.3)
idx = np.nonzero(m)[0] + b["w0"]
for t in idx:
    T[t, :, 3:6] = (0.0, 1.0, 0.0)
if len(idx):
    C.save27(path, T.reshape(-1, 27), indexed)
print(f"{TAIL}: sliver wall triangles set to vertical normal: {len(idx)} {list(map(int, idx))}")
