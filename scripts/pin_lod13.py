"""Round 2 (item 4): buildings whose 3DBAG LoD2.2 is broken (val3dity errors) are swapped for their
valid LoD1.3 solid: the old wall/roof triangles are collapsed, the LoD1.3 ones appended at the end of
the cell bins and the meta ranges pointed at them. Run on the cell bins BEFORE pin_houses.py (skirts
must stay the last triangles of each wall bin)."""
import gzip, json, numpy as np, mapbox_earcut as earcut
D = 'public/data'; OX, OY = 136680.0, 455680.0
RAW = '/Users/Kos/projects/utrecht isometric map/utrecht-isometric/data/raw/3dbag/'
SWAP = {'NL.IMBAG.Pand.0344100000014155': '10-492-592.city.json.gz',   # Nicolaikerk, broken tower (pin ec3b0e70)
        'NL.IMBAG.Pand.0344100000029906': '10-494-592.city.json.gz'}   # broken roof (pin fe18f7c0)
m = json.load(open(f'{D}/buildings_meta.json')); byid = {b['id']: b for b in m}
def tri_surface(ring_pts):
    P = np.array(ring_pts[0]); n = np.zeros(3)
    for i in range(len(P)): a, b = P[i], P[(i + 1) % len(P)]; n += np.array([(a[1] - b[1]) * (a[2] + b[2]), (a[2] - b[2]) * (a[0] + b[0]), (a[0] - b[0]) * (a[1] + b[1])])
    n /= (np.linalg.norm(n) or 1); u = np.cross(n, [0, 0, 1] if abs(n[2]) < 0.9 else [1, 0, 0]); u /= np.linalg.norm(u); v = np.cross(n, u)
    allp = np.vstack([np.array(r) for r in ring_pts]); o = allp[0]
    v2 = np.c_[(allp - o) @ u, (allp - o) @ v]
    idx = np.array(earcut.triangulate_float64(v2, np.cumsum([len(r) for r in ring_pts]).astype(np.uint32)), dtype=np.int64).reshape(-1, 3)
    return allp[idx]
report = {}
for bid, f in SWAP.items():
    b = byid[bid]; d = json.load(gzip.open(RAW + f)); sc, tr = d['transform']['scale'], d['transform']['translate']
    V = np.array(d['vertices'], dtype=np.float64) * sc + tr
    part = d['CityObjects'][bid + '-0']; g = next(x for x in part['geometry'] if x['lod'] == '1.3')
    sem = g['semantics']; vals = sem['values'][0]
    W = np.fromfile(f"{D}/cell_{b['cell']}_w.bin", dtype=np.float32).reshape(-1, 27)
    R = np.fromfile(f"{D}/cell_{b['cell']}_r.bin", dtype=np.float32).reshape(-1, 27)
    wcol = W[b['w0'], 6:9].copy() if b['wn'] else np.array([0.85, 0.78, 0.66], np.float32)
    rcol = R[b['r0'], 6:9].copy() if b['rn'] else np.array([0.61, 0.61, 0.61], np.float32)
    walls, roofs = [], []
    for si, surf in enumerate(g['boundaries'][0]):
        typ = sem['surfaces'][vals[si]]['type'] if vals[si] is not None else 'WallSurface'
        if typ == 'GroundSurface': continue
        T = tri_surface([[V[i] for i in ring] for ring in surf])
        S = np.stack([T[:, :, 0] - OX, T[:, :, 2], -(T[:, :, 1] - OY)], 2)       # RD -> scene
        # (3DBAG rings are outward CCW; the x, z, -y mapping keeps them outward-facing in scene space)
        (roofs if typ == 'RoofSurface' else walls).append(S)
    def pack(lst, col):
        if not lst: return np.zeros((0, 27), np.float32)
        S = np.concatenate(lst); n = np.cross(S[:, 1] - S[:, 0], S[:, 2] - S[:, 0]); n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
        out = np.zeros((len(S), 27), np.float32)
        for k in range(3): out[:, k * 9:k * 9 + 3] = S[:, k]; out[:, k * 9 + 3:k * 9 + 6] = n; out[:, k * 9 + 6:k * 9 + 9] = col
        return out
    nw, nr = pack(walls, wcol), pack(roofs, rcol)
    for A, s0, n0 in ((W, b['w0'], b['wn']), (R, b['r0'], b['rn'])):
        seg = A[s0:s0 + n0]; seg[:, 9:12] = seg[:, 0:3]; seg[:, 18:21] = seg[:, 0:3]          # collapse old triangles
    b['w0'], b['wn'] = len(W), len(nw); b['r0'], b['rn'] = len(R), len(nr); b['lod'] = '1.3'
    np.vstack([W, nw]).tofile(f"{D}/cell_{b['cell']}_w.bin"); np.vstack([R, nr]).tofile(f"{D}/cell_{b['cell']}_r.bin")
    report[bid[-10:]] = {'walls': len(nw), 'roofs': len(nr), 'cell': b['cell']}
json.dump(m, open(f'{D}/buildings_meta.json', 'w'), separators=(',', ':'))
print(report)
