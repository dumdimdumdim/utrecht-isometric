#!/usr/bin/env python3
"""r13: drop buildings that stand outside the map boundary (floating with no ground)
from the already-baked cell bins, without re-running the heavy process.py.

Same rule as process.py (OUTSIDE_KEEP_M): a building is kept when its centre is inside
the boundary or at most 12 m beyond it. Rewrites cell_<c>_{w,r}.bin and the w0/wn/r0/rn
triangle ranges in buildings_meta.json. Idempotent.
Run: python scripts/trim_outside.py
"""
import json, os, collections
import numpy as np
from shapely.geometry import shape, Point

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "public", "data")
OX, OY = 136680.0, 455680.0
OUTSIDE_KEEP_M = 12.0
B = shape(json.load(open(os.path.join(ROOT, "data", "processed", "boundary.geojson")))['geometry'])

def keep(b):
    p = Point(b['cx'] + OX, -b['cz'] + OY)
    return B.contains(p) or B.exterior.distance(p) <= OUTSIDE_KEEP_M

meta = json.load(open(os.path.join(OUT, "buildings_meta.json")))
cells = collections.defaultdict(list)
for b in meta: cells[b['cell']].append(b)
dropped = []
for c, bs in cells.items():
    if all(keep(b) for b in bs): continue
    for k in ('w', 'r'):
        path = os.path.join(OUT, f"cell_{c}_{k}.bin")
        a = np.fromfile(path, dtype=np.float32).reshape(-1, 27)   # one row = one triangle
        parts, cur = [], 0
        for b in sorted(bs, key=lambda b: b[k + '0']):
            if not keep(b): continue
            s, n = b[k + '0'], b[k + 'n']
            parts.append(a[s:s + n]); b[k + '0'] = cur; cur += n
        (np.concatenate(parts) if parts else np.zeros((0, 27), np.float32)).astype(np.float32).tofile(path)
    dropped += [b['id'] for b in bs if not keep(b)]
meta = [b for b in meta if keep(b)]
json.dump(meta, open(os.path.join(OUT, "buildings_meta.json"), "w"))
print(f"dropped {len(dropped)} buildings outside boundary; kept {len(meta)}")

# keep manifest in sync: per-cell vertex counts and building / LoD totals
mp = os.path.join(OUT, "manifest.json"); man = json.load(open(mp))
for c, v in man['cells'].items():
    for k in ('w', 'r'):
        f = os.path.join(OUT, f"cell_{c}_{k}.bin")
        if os.path.exists(f): v[k] = os.path.getsize(f) // 36
man['counts']['buildings'] = len(meta)
_lc = collections.Counter(b['lod'] for b in meta)
man['counts']['lod'] = {k: _lc.get(k, 0) for k in set(man['counts']['lod']) | set(_lc)}
json.dump(man, open(mp, "w"), indent=1)
print("manifest counts:", man['counts']['buildings'], man['counts']['lod'])
