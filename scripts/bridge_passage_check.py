"""Ray test: for every werf passage in reports/bridge_passages.json, cast rays along the werf
under the bridge at several heights and lateral offsets; report the first blocking layer."""
import sys, os, json, glob
import numpy as np
D = sys.argv[1]; WERF_Z = 0.8
P = json.load(open(os.path.join(D, "..", "reports", "bridge_passages.json")))
L = {}
for f in ["bridges", "terrain", "streets", "green"] + [os.path.basename(x)[:-4] for x in glob.glob(os.path.join(D, "cell_*_w.bin"))]:
    L[f] = np.fromfile(os.path.join(D, f + ".bin"), np.float32).reshape(-1, 3, 9)[:, :, :3].astype(float)
def hits(T, o, d):
    e1 = T[:, 1] - T[:, 0]; e2 = T[:, 2] - T[:, 0]; h = np.cross(d, e2); a = (e1 * h).sum(1)
    ok = np.abs(a) > 1e-9; f = np.where(ok, 1 / np.where(ok, a, 1), 0); s = o - T[:, 0]
    u = f * (s * h).sum(1); q = np.cross(s, e1); v = f * (q * d).sum(1); t = f * (q * e2).sum(1)
    return ok & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 0) & (t < 1)
res = []
for p in P:
    a = np.array([p["a"][0], 0, p["a"][1]]); b = np.array([p["b"][0], 0, p["b"][1]])
    mid = (a + b) / 2; side = np.cross(b - a, [0, 1, 0]); side /= np.linalg.norm(side)
    blocked = []
    for dh in (0.3, 1.0, 1.7):
        for off in (-0.6, 0.0, 0.6):
            o = a + side * off + [0, WERF_Z + dh, 0]; d = (b - a)
            for k, T in L.items():
                c = T.mean(1); m = np.linalg.norm(c[:, [0, 2]] - mid[[0, 2]], axis=1) < 30
                hm = hits(T[m], o, d)
                for t in T[m][hm]:
                    along = float(np.dot(t.mean(0)[[0, 2]] - a[[0, 2]], d[[0, 2]]) / np.dot(d[[0, 2]], d[[0, 2]]))
                    blocked.append((dh, off, k, round(along, 2), round(float(t[:, 1].min()), 2), round(float(t[:, 1].max()), 2), [round(float(x), 1) for x in t.mean(0)]))
    res.append(dict(at=[round(mid[0], 1), round(mid[2], 1)], length=round(float(np.linalg.norm(b - a)), 1), blocked=blocked))
    print(res[-1])
