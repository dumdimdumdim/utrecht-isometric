"""Sonnenborgh telescope domes (owner annotation, Dec 2026).
1. Removes the add-on domes and discs that pin_landmarks.py appended to cell 2_1 roof bin (the tail after
   the last building range: 312 triangles = white dome on the west wing, two flat disc sets in the middle).
2. Adds two grey metal hemispheres on the two round telescope roofs of the observatory (photo: the drum
   roofs that were flat in the 3DBAG mesh). Centres are read from the owner's photo and the roof grid.
Idempotent: step 1 truncates to the building range before step 2 appends.
Run from the repo root: python3 scripts/pin_sonnenborgh_domes.py"""
import json, math, os, numpy as np
D = 'public/data'; CELL = '2_1'
METAL = (0.62, 0.64, 0.66)
m = json.load(open(f'{D}/buildings_meta.json'))
bmax = max(b['r0'] + b['rn'] for b in m if b['cell'] == CELL)
f = f'{D}/cell_{CELL}_r.bin'
A = np.fromfile(f, dtype=np.float32).reshape(-1, 27)
print('roof rows before', len(A), 'building end', bmax)
A = A[:bmax]
rows = []
def tri(a, b, c, col):
    n = np.cross(np.subtract(b, a), np.subtract(c, a)); n = n / (np.linalg.norm(n) or 1)
    rows.append([*a, *n, *col, *b, *n, *col, *c, *n, *col])
def dome(cx, cz, y0, r, col, seg=20, rings=6):
    P = lambda p, a: (cx + r * math.cos(p) * math.cos(a), y0 + r * math.sin(p), cz + r * math.cos(p) * math.sin(a))
    for k in range(rings):
        p0, p1 = math.pi / 2 * k / rings, math.pi / 2 * (k + 1) / rings
        for i in range(seg):
            a0, a1 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
            tri(P(p0, a0), P(p1, a0), P(p1, a1), col); tri(P(p0, a0), P(p1, a1), P(p0, a1), col)
def roof_y(x, z):
    best = None
    for t in A:
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = t[0:3], t[9:12], t[18:21]
        d = (z1 - z2) * (x0 - x2) + (x2 - x1) * (z0 - z2)
        if abs(d) < 1e-9: continue
        l0 = ((z1 - z2) * (x - x2) + (x2 - x1) * (z - z2)) / d; l1 = ((z2 - z0) * (x - x2) + (x0 - x2) * (z - z2)) / d; l2 = 1 - l0 - l1
        if min(l0, l1, l2) >= -1e-6:
            y = l0 * y0 + l1 * y1 + l2 * y2; best = y if best is None else max(best, y)
    return best
DOMES = [(642.5, 397.5, 3.5), (643.0, 404.5, 3.5)]   # (x, z, radius m): north drum, middle drum
for cx, cz, r in DOMES:
    y = roof_y(cx, cz); assert y is not None, (cx, cz)
    dome(cx, cz, y - 0.3, r, METAL)
    print('dome at', cx, cz, 'base y', round(y, 2), 'r', r)
A = np.vstack([A, np.array(rows, np.float32)]) if rows else A
A.astype(np.float32).tofile(f)
man = json.load(open(f'{D}/manifest.json'))
for key in man['cells']:
    for s_ in ('w', 'r'): man['cells'][key][s_] = os.path.getsize(f'{D}/cell_{key}_{s_}.bin') // 36
json.dump(man, open(f'{D}/manifest.json', 'w'))
print('roof rows after', len(A), 'added tris', len(rows))
