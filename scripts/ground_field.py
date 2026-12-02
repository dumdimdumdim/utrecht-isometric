"""Round 2 (item 3): street-level ground height field, NAP metres, scene grid (x, z) at 4 m.
Source 1: AHN 0.5 m DTM (Oudegracht strip only) -- street-level ground pixels (NAP >= 2.2, so
werf and water are left out), median over 4 m cells.  Source 2 (everywhere): the ground height
3DBAG stores per building (b3_h_maaiveld = 'base' in buildings_meta), spread by inverse distance.
AHN wins inside its strip and fades into source 2 over 40 m. Smoothed (sigma 6 m), clamped 1.5..8.
Writes public/data/ground.bin (float32, row = z) + ground.json (origin, cell, size)."""
import json, numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree
OX, OY = 136680.0, 455680.0; C = 4.0
m = json.load(open('public/data/buildings_meta.json'))
xs = np.array([b['cx'] for b in m]); zs = np.array([b['cz'] for b in m]); bs = np.array([b['base'] for b in m])
x0, x1 = min(b['minx'] for b in m) - 200, max(b['maxx'] for b in m) + 200
z0, z1 = min(b['minz'] for b in m) - 200, max(b['maxz'] for b in m) + 200
nx, nz = int((x1 - x0) / C) + 1, int((z1 - z0) / C) + 1
gx, gz = np.meshgrid(x0 + np.arange(nx) * C, z0 + np.arange(nz) * C)
ok = (bs > 0.0) & (bs < 9.0)
tree = cKDTree(np.c_[xs[ok], zs[ok]]); d, i = tree.query(np.c_[gx.ravel(), gz.ravel()], k=8)
w = 1.0 / np.maximum(d, 2.0) ** 2
B = (np.sum(w * bs[ok][i], axis=1) / np.sum(w, axis=1)).reshape(nz, nx)
dtm = np.load('/private/tmp/claude-502/-Users-Kos-projects-utrecht-isometric-map/7ee5eceb-3b5e-4d4c-a417-0a93d67f01f5/scratchpad/ahn_npy/dtm.npy').astype(np.float64); dtm[dtm > 1e30] = np.nan
X0, Y1 = 136400.0, 456750.0; AH, AW = dtm.shape
A = np.full((nz, nx), np.nan)
for r in range(nz):
    for c in range(nx):
        sx, sz = gx[r, c], gz[r, c]; rx, ry = sx + OX, OY - sz
        i0, j0 = int((Y1 - ry - C / 2) * 2), int((rx - X0 - C / 2) * 2)
        if i0 < 0 or j0 < 0 or i0 + 8 > AH or j0 + 8 > AW: continue
        blk = dtm[i0:i0 + 8, j0:j0 + 8]; v = blk[(blk >= 2.2) & (blk < 9)]
        if v.size >= 6: A[r, c] = np.median(v)
has = ~np.isnan(A)
dist = ndimage.distance_transform_edt(~has) * C
Af = A.copy(); idx = ndimage.distance_transform_edt(~has, return_distances=False, return_indices=True)
Af = A[idx[0], idx[1]]
wa = np.clip(1.0 - dist / 40.0, 0.0, 1.0)
G = wa * Af + (1 - wa) * B
G = ndimage.gaussian_filter(G, 1.5)
G = np.clip(G, 1.5, 8.0).astype(np.float32)
G.tofile('public/data/ground.bin')
json.dump({'x0': x0, 'z0': z0, 'cell': C, 'nx': nx, 'nz': nz, 'source': 'AHN DTM street pixels (Oudegracht strip) blended into 3DBAG per-building ground heights'}, open('public/data/ground.json', 'w'))
print('ground grid', nx, 'x', nz, 'AHN cells', int(has.sum()), 'min/median/max', round(float(G.min()), 2), round(float(np.median(G)), 2), round(float(G.max()), 2))
