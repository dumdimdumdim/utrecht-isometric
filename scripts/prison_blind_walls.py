"""Prison (0344100000073654): walls facing the canals are blind (owner rule, no windows/doors there).
Wall segments of the building are taken from its wall triangles in cell_1_-4_w.bin; a segment is
canal-facing when probes 12 & 16 m or 14 & 18 m out along its outward normal both lie on water triangles (water.bin).
Writes meta 'blind' = [[x1,z1,x2,z2,nx,nz], ...] (n = outward normal) (scene coordinates) for that building only."""
import json, os
import numpy as np
D = os.environ.get('DATA_DIR', 'public/data')   # build dir when run by prison_patches.py
BID = 'NL.IMBAG.Pand.0344100000073654'
meta = json.load(open(f'{D}/buildings_meta.json'))
b = next(x for x in meta if x['id'] == BID)
a = np.fromfile(f'{D}/cell_{b["cell"]}_w.bin', dtype=np.float32).reshape(-1, 3, 9)
sl = a[b['w0']: b['w0'] + b['wn']]
W = np.fromfile(f'{D}/water.bin', dtype=np.float32).reshape(-1, 3, 9)[:, :, [0, 2]]
def in_water(px, pz):
    inside = np.zeros(px.shape, bool)
    for (x1, z1), (x2, z2), (x3, z3) in W:
        d = (z2 - z3) * (x1 - x3) + (x3 - x2) * (z1 - z3)
        if abs(d) < 1e-9: continue
        u = ((z2 - z3) * (px - x3) + (x3 - x2) * (pz - z3)) / d
        v = ((z3 - z1) * (px - x3) + (x1 - x3) * (pz - z3)) / d
        inside |= (u >= 0) & (v >= 0) & (1 - u - v >= 0)
    return inside
segs = []
for t in sl:
    nrm = t[:, 3:6].mean(0)
    if abs(nrm[1]) > 0.3: continue
    p = t[:, [0, 2]]
    L = float(np.linalg.norm(p[1] - p[0]))
    if L < 0.05: continue
    nh = np.array([nrm[0], nrm[2]]); nn = np.linalg.norm(nh)
    if nn < 1e-6: continue
    nh /= nn
    mid = p.mean(0)
    segs.append((mid[0], mid[1], nh[0], nh[1], L))
segs = np.array(segs)
wet12 = in_water(segs[:, 0] + 12 * segs[:, 2], segs[:, 1] + 12 * segs[:, 3])
wet16 = in_water(segs[:, 0] + 16 * segs[:, 2], segs[:, 1] + 16 * segs[:, 3])
wet14 = in_water(segs[:, 0] + 14 * segs[:, 2], segs[:, 1] + 14 * segs[:, 3])
wet18 = in_water(segs[:, 0] + 18 * segs[:, 2], segs[:, 1] + 18 * segs[:, 3])
wet = (wet12 & wet16) | (wet14 & wet18)   # water at two probes along the normal (wider quays need 14/18 m)
print('water only at 16 m (not blind, check manually):', int((wet16 & ~wet12).sum()))
blind = []
for mx, mz, nx, nz, L in segs[wet]:
    dx, dz = -nz, nx                     # tangent of the segment
    blind.append([round(mx - dx * L / 2, 2), round(mz - dz * L / 2, 2), round(mx + dx * L / 2, 2), round(mz + dz * L / 2, 2),
                  round(nx, 3), round(nz, 3)])
b['blind'] = blind
json.dump(meta, open(f'{D}/buildings_meta.json', 'w'), separators=(',', ':'))
print('blind segments', len(blind), 'length', round(float(segs[wet, 4].sum()), 1), 'm of', round(float(segs[:, 4].sum()), 1))
