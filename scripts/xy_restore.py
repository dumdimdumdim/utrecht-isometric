"""XY restore + guard for built layers (heights are never touched).

Modes:
  measure            print per-layer table: points, moved (>0.5 m off BGT), median/max shift
  restore --box X0 Y0 X1 Y1   snap XY of vertices inside RD box to nearest BGT contour point
                     (only where shift > 0.5 m); writes .bin, appends a line to data/xy_changes.log
  guard --base REF   fail (exit 1) if any XY differs from git REF without a matching log entry

Vertex layout: 9 float32 per vertex: x, y(height), z, nx, ny, nz, r, g, b.
Scene->RD: rd_x = x + OX, rd_y = -z + OY.  Only columns 0 and 2 are written.
"""
import json, os, sys, subprocess, datetime
import numpy as np
from scipy.spatial import cKDTree
from shapely.geometry import shape

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "public", "data")
LOG = os.path.join(ROOT, "data", "xy_changes.log")
BGT = os.path.join(ROOT, "data", "raw", "bgt")
if not os.path.isdir(BGT):
    BGT = "/Users/Kos/projects/utrecht isometric map/utrecht-isometric/data/raw/bgt"
OX, OY = 136680.0, 455680.0
TOL = 0.5
# layer file -> BGT sources
LAYERS = {
    "water.bin": ["waterdeel"],
    "streets.bin": ["wegdeel", "ondersteunendwegdeel"],
    "green.bin": ["begroeidterreindeel", "onbegroeidterreindeel"],
    "bridges.bin": ["overbruggingsdeel"],
}

def contour_pts(names, step=0.05):
    pts = []
    for n in names:
        d = json.load(open(os.path.join(BGT, n + ".geojson")))
        for f in d["features"]:
            g = shape(f["geometry"])
            if g.is_empty:
                continue
            for p in getattr(g, "geoms", [g]):
                for ln in [p.exterior, *p.interiors]:
                    L = ln.length
                    for t in np.linspace(0, L, max(2, int(L / step) + 1)):
                        c = ln.interpolate(t)
                        pts.append((c.x, c.y))
    return np.array(pts)

def load(fn):
    a = np.fromfile(os.path.join(OUT, fn), dtype=np.float32).reshape(-1, 9)
    return a

def rd_xy(a):
    return np.c_[a[:, 0].astype(float) + OX, -a[:, 2].astype(float) + OY]

def measure(box=None):
    rows = []
    for fn, names in LAYERS.items():
        a = load(fn)
        xy = rd_xy(a)
        sel = np.ones(len(xy), bool) if box is None else (
            (xy[:, 0] >= box[0]) & (xy[:, 0] <= box[2]) & (xy[:, 1] >= box[1]) & (xy[:, 1] <= box[3]))
        d, _ = cKDTree(contour_pts(names)).query(xy[sel])
        moved = d > TOL
        rows.append((fn, int(sel.sum()), int(moved.sum()),
                     float(np.median(d)) if len(d) else 0.0,
                     float(d.max()) if len(d) else 0.0))
    print(f"{'layer':12s} {'points':>8s} {'>0.5m':>7s} {'median':>8s} {'max':>8s}")
    for r in rows:
        print(f"{r[0]:12s} {r[1]:8d} {r[2]:7d} {r[3]:8.3f} {r[4]:8.2f}")
    return rows

def restore(box):
    total = 0
    for fn, names in LAYERS.items():
        a = load(fn)
        xy = rd_xy(a)
        inside = (xy[:, 0] >= box[0]) & (xy[:, 0] <= box[2]) & (xy[:, 1] >= box[1]) & (xy[:, 1] <= box[3])
        idx = np.where(inside)[0]
        if len(idx) == 0:
            continue
        d, j = cKDTree(contour_pts(names)).query(xy[idx])
        C = contour_pts(names)
        fix = idx[d > TOL]
        if len(fix) == 0:
            continue
        near = C[j[d > TOL]]
        shift = np.hypot(near[:, 0] - xy[fix, 0], near[:, 1] - xy[fix, 1])
        a[fix, 0] = (near[:, 0] - OX).astype(np.float32)
        a[fix, 2] = (-(near[:, 1] - OY)).astype(np.float32)
        a.tofile(os.path.join(OUT, fn))
        total += len(fix)
        xy_log(fn, len(fix), float(shift.max()), float(np.median(shift)), box)
    return total

def xy_log(fn, n, smax, smed, box):
    rec = {"utc": datetime.datetime.utcnow().isoformat() + "Z", "file": "public/data/" + fn,
           "moved_vertices": n, "max_shift_m": round(smax, 3), "median_shift_m": round(smed, 3),
           "box_rd": list(box),
           "why": "restore XY to BGT source contour (sample box, prison/Singel). Heights untouched. "
                  "Procedural bank/quay geometry that sat >0.5 m off BGT contour was snapped back."}
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a") as f:
        f.write(json.dumps(rec) + "\n")

def guard(base):
    """Compare XY of each layer against git REF; every changed vertex count must be logged."""
    logged = {}
    if os.path.exists(LOG):
        for line in open(LOG):
            r = json.loads(line)
            logged[r["file"]] = logged.get(r["file"], 0) + r["moved_vertices"]
    bad = 0
    for fn in LAYERS:
        rel = "public/data/" + fn
        old = subprocess.run(["git", "-C", ROOT, "show", f"{base}:{rel}"], capture_output=True).stdout
        new = open(os.path.join(ROOT, rel), "rb").read()
        if old == new:
            continue
        o = np.frombuffer(old, np.float32).reshape(-1, 9)
        n = np.frombuffer(new, np.float32).reshape(-1, 9)
        if o.shape != n.shape:
            print(f"FAIL {fn}: vertex count changed"); bad += 1; continue
        changed = int(np.sum((o[:, 0] != n[:, 0]) | (o[:, 2] != n[:, 2])))
        if changed > logged.get(rel, 0):
            print(f"FAIL {fn}: {changed} XY changes vs {base}, logged {logged.get(rel,0)}"); bad += 1
        else:
            print(f"ok   {fn}: {changed} XY changes, logged")
    sys.exit(1 if bad else 0)

if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["measure"]:
        measure(None if len(args) == 1 else [float(v) for v in args[1:5]])
    elif args[:1] == ["restore"]:
        print("moved vertices:", restore([float(v) for v in args[1:5]]))
    elif args[:1] == ["guard"]:
        guard(args[2])
    else:
        print(__doc__)
