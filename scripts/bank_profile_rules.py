"""Deterministic canal-bank profile rules (owner rules 1-7), v2 with vertical ribbons.

Works in scene coordinates (x = rd_x - OX, z = OY - rd_y, y = height). Existing vertices keep
their x and z bit-for-bit; only heights change. New vertices lie on the existing seam lines
(BGT waterdeel boundary, and the wharf outline of data/processed/werf.geojson).

Profile per waterline point P (inward normal n), s = distance from the water edge along n:
  wharf (werf covers the bank start): lip 0.5 -> 0.8 at s=0, platform 0.8 on the wharf, city 3.0
                                      beyond the wharf outline (wall 0.8 -> 3.0 along the outline)
  d <= 1 m (edge of road/path/building at d): wall 0.5 -> 3.0 at s=0; 3.0 for s > 0
  d > 1 m: lip 0.5 -> 0.8 at s=0; slope 0.8 -> 3.0 over s in [0, d-1]; 3.0 for s >= d-1

Seams: triangles that cross the waterline or the wharf outline are clipped into pieces
(water 0.5 / wharf 0.8 / city by profile). Vertical faces are ribbon quads on the seam with
the lower side at the lower height. Walls are real triangles now; nothing is left to
interpolation on the seams. Cases that still fall back are written to the log.

Usage (sample boxes only; never public/data):
  .venv/bin/python scripts/bank_profile_rules.py --box X0 Y0 X1 Y1 --name NAME --out DIR [--src DIR] [--report F]
"""
import argparse, json, os, sys, datetime
import numpy as np
import shapely
from scipy.spatial import cKDTree
from shapely.geometry import shape, box as sbox, LineString, MultiLineString, Polygon, MultiPolygon
from shapely.ops import unary_union
from shapely.affinity import affine_transform
from shapely import contains_xy

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC = os.path.join(ROOT, "public", "data")
BGT = os.path.join(ROOT, "data", "raw", "bgt")
if not os.path.isdir(BGT):
    BGT = "/Users/Kos/projects/utrecht isometric map/utrecht-isometric/data/raw/bgt"
WERF = os.path.join(ROOT, "data", "processed", "werf.geojson")
LOG = os.path.join(ROOT, "data", "bank_rules_manual.log")
OX, OY = 136680.0, 455680.0
WATER_Z, LIP_TOP, CITY_Z = 0.5, 0.8, 3.0
SETBACK = 1.0
RMAX = 40.0
STEP = 0.5
RAY = 0.05
T_MAX = 3.0
LAYERS = ["terrain.bin", "green.bin", "streets.bin"]   # ribbons go into terrain.bin
RIBBON_LAYER = "terrain.bin"
MARGIN = 60.0
BAND = 0.05                           # m, waterline band where objects take the rule top level
EPS = 1e-4


def to_scene(g):
    # RD -> scene: x' = x - OX, z' = OY - y  (matrix a,b,d,e,xoff,yoff)
    return affine_transform(g, [1, 0, 0, -1, -OX, OY])


def load_bgt(name):
    d = json.load(open(os.path.join(BGT, name + ".geojson")))
    return [to_scene(shape(f["geometry"])) for f in d["features"] if f["geometry"]]


def load_buildings_scene(bx, layer_dir):
    out = []
    for b in json.load(open(os.path.join(layer_dir, "buildings_meta.json"))):
        if b.get("ghost"):
            continue
        g = sbox(b["minx"], b["minz"], b["maxx"], b["maxz"])
        if g.intersects(bx):
            out.append(g)
    return out


def waterline(water, bx):
    lines = water.boundary.intersection(bx)
    lines = list(lines.geoms) if isinstance(lines, MultiLineString) else [lines]
    P, N, T = [], [], []
    for ln in lines:
        if not isinstance(ln, LineString) or ln.length < STEP:
            continue
        ts = np.arange(0, ln.length, STEP)
        pts = np.array([ln.interpolate(t).coords[0] for t in ts])
        d = np.gradient(pts, axis=0)
        d /= np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)
        n = np.c_[-d[:, 1], d[:, 0]]
        in_w = contains_xy(water, *(pts + 0.3 * n).T)
        n[in_w] *= -1
        P.append(pts); N.append(n); T.append(d)
    if not P:
        return None
    P, N, T = np.vstack(P), np.vstack(N), np.vstack(T)
    keep = (P[:, 0] >= bx.bounds[0]) & (P[:, 0] <= bx.bounds[2]) & \
           (P[:, 1] >= bx.bounds[1]) & (P[:, 1] <= bx.bounds[3])
    return P[keep], N[keep], T[keep]


def ray_profiles(P, N, objs, werf):
    S = np.arange(0.0, RMAX + RAY, RAY)
    X = (P[:, 0, None] + N[:, 0, None] * S[None, :]).ravel()
    Y = (P[:, 1, None] + N[:, 1, None] * S[None, :]).ravel()
    inobj = contains_xy(objs, X, Y).reshape(len(P), len(S)) if objs is not None else np.zeros((len(P), len(S)), bool)
    inwerf = contains_xy(werf, X, Y).reshape(len(P), len(S)) if werf is not None else np.zeros((len(P), len(S)), bool)
    mode = np.full(len(P), 3, int)
    val = np.full(len(P), np.nan)
    for i in range(len(P)):
        if inwerf[i, :3].any():
            mode[i] = 0
            out = np.where(~inwerf[i])[0]
            val[i] = S[out[0]] if len(out) else RMAX
        elif inobj[i].any():
            d = S[np.argmax(inobj[i])]
            val[i] = d
            mode[i] = 1 if d <= SETBACK else 2
    return mode, val


def top_at_waterline(mode):
    """Height of the land side at s=0: 0.8 lip for wharf and slope, 3.0 for a wall."""
    return np.where(mode == 1, CITY_Z, np.where(mode == 3, np.nan, LIP_TOP))


def city_height(mode, val, s):
    """Height on the city side of the wharf outline, or on land beside a waterline."""
    h = np.full(np.shape(s), np.nan)
    h = np.where((mode == 0) | (mode == 1), CITY_Z, h)
    sl = mode == 2
    frac = np.clip(s / np.maximum(val - SETBACK, 1e-6), 0, 1)
    h = np.where(sl, LIP_TOP + (CITY_Z - LIP_TOP) * frac, h)
    h = np.where(sl & (s >= val - SETBACK), CITY_Z, h)
    return h


class Profile:
    def __init__(self, P, N, T, mode, val, objs, water, werf_land):
        self.P, self.N, self.T, self.mode, self.val = P, N, T, mode, val
        self.tree = cKDTree(P)
        self.objs, self.water, self.werf_land = objs, water, werf_land
        # boundary points are land-side seam points: test water with a 0.1 mm inset
        self.water_in = water.buffer(-EPS) if not water.is_empty else water

    def height(self, XY):
        """New heights for points XY (n,2): nan where the rule does not apply (keep old)."""
        XY = np.asarray(XY, float).reshape(-1, 2)
        out = np.full(len(XY), np.nan)
        if len(XY) == 0:
            return out
        dist, k = self.tree.query(XY, distance_upper_bound=RMAX + T_MAX)
        valid = np.isfinite(dist)
        k = np.where(valid, k, 0)
        rel = XY - self.P[k]
        s = (rel * self.N[k]).sum(1)
        t = (rel * self.T[k]).sum(1)
        ok = valid & (s >= -BAND) & (s <= RMAX) & (np.abs(t) <= T_MAX) & (self.mode[k] != 3)
        h = city_height(self.mode[k], self.val[k], np.maximum(s, 0.0))
        ok &= np.isfinite(h)
        out[ok] = h[ok]
        if self.objs is not None:
            on_obj = contains_xy(self.objs, XY[:, 0], XY[:, 1])
            out[on_obj] = np.nan
            # waterline band (s <= BAND): road/building vertices take the rule top level as well
            band = valid & (s >= -BAND) & (s <= BAND) & (np.abs(t) <= T_MAX) & (self.mode[k] != 3)
            top = top_at_waterline(self.mode[k])
            fix = on_obj & band & np.isfinite(top)
            out[fix] = top[fix]
        if self.werf_land is not None and not self.werf_land.is_empty:
            # wharf platform: 0.8 everywhere on the wharf, including buildings and objects on it
            inz = contains_xy(self.werf_land, XY[:, 0], XY[:, 1])
            out[inz] = LIP_TOP
        out[contains_xy(self.water_in, XY[:, 0], XY[:, 1])] = np.nan
        return out


def bary_interp(tri_xy, tri_val, p):
    """Interpolate per-vertex values (3,k) of a triangle with 2D vertices tri_xy (3,2) at point p."""
    a, b, c = tri_xy
    den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
    if abs(den) < 1e-12:
        return tri_val.mean(0)
    w0 = ((b[1] - c[1]) * (p[0] - c[0]) + (c[0] - b[0]) * (p[1] - c[1])) / den
    w1 = ((c[1] - a[1]) * (p[0] - c[0]) + (a[0] - c[0]) * (p[1] - c[1])) / den
    w2 = 1 - w0 - w1
    return w0 * tri_val[0] + w1 * tri_val[1] + w2 * tri_val[2]


def iter_polys(g):
    if g.is_empty:
        return []
    return [pg for pg in getattr(g, "geoms", [g]) if isinstance(pg, Polygon) and pg.area > 1e-9]


def triangulate(poly):
    tris = shapely.constrained_delaunay_triangles(poly)
    return [np.array(t.exterior.coords)[:3] for t in getattr(tris, "geoms", [tris]) if t.area > 1e-10]


def build_layer(layer, A, prof, bx, water, werf_land, objs, seam, stats, cl_log):
    A_orig_tri = A.reshape(-1, 3, 9).copy()
    T = A.reshape(-1, 3, 9).copy()
    XY = T[:, :, [0, 2]].astype(float)
    polys = shapely.polygons(XY)
    cand = np.where(shapely.intersects(polys, bx))[0]
    # zero-area triangles are vertical faces of the source data: never touched
    cand = cand[shapely.area(polys[cand]) > 1e-9]
    touch = shapely.intersects(polys[cand], seam)
    # triangles that straddle the box edge are cut there too: the outside part keeps its plane
    straddle = ~shapely.within(polys[cand], bx)
    clip_idx = cand[touch | straddle]
    plain_idx = cand[~(touch | straddle)]
    # plain triangles: update the vertices in place
    V = XY[plain_idx].reshape(-1, 2)
    newh = prof.height(V).reshape(-1, 3)
    yy = T[plain_idx, :, 1].astype(float)
    m = np.isfinite(newh)
    yy = np.where(m, newh, yy)
    T[plain_idx, :, 1] = yy.astype(np.float32)
    stats["plain_triangles"] = int(len(plain_idx))
    stats["plain_vertices_changed"] = int(m.sum())
    new_tris = []
    outside_recs = []
    for i in clip_idx:
        full = polys[i]
        txy = XY[i]
        tval = T[i, :, 1].astype(float)
        tcol = T[i, :, 6:9].astype(float)
        # outside part of the box: original plane (heights and colours unchanged)
        for pg in iter_polys(full.difference(bx)):
            for tri_xy in triangulate(pg):
                v2 = tri_xy[:, :2]
                yv = np.array([bary_interp(txy, tval[:, None], p)[0] for p in v2])
                cv = np.array([bary_interp(txy, tcol, p) for p in v2])
                outside_recs.append((np.c_[v2, yv], cv))
        tri = full.intersection(bx)
        if tri.is_empty:
            continue
        wat = tri.intersection(water)
        land = tri.difference(water)
        hpart = land.intersection(werf_land) if not werf_land.is_empty else land.intersection(Polygon())
        cpart = land.difference(werf_land) if not werf_land.is_empty else land
        for zone, g in (("w", wat), ("h", hpart), ("c", cpart)):
            if g.is_empty:
                continue
            for pg in iter_polys(g):
                for tri_xy in triangulate(pg):
                    stats["pieces"] = stats.get("pieces", 0) + 1
                    v2 = tri_xy[:, :2]
                    yv = np.zeros(3)
                    colv = np.zeros((3, 3))
                    yv_old = np.array([bary_interp(txy, tval[:, None], p)[0] for p in v2])
                    col_old = np.array([bary_interp(txy, tcol, p) for p in v2])
                    if zone == "w":
                        yv[:] = WATER_Z
                    elif zone == "h":
                        h = prof.height(v2)
                        yv = np.where(np.isfinite(h), LIP_TOP, yv_old)
                    else:
                        h = prof.height(v2)
                        yv = np.where(np.isfinite(h), h, yv_old)
                    colv = col_old
                    p3 = np.c_[v2, yv]
                    new_tris.append((p3, colv))
    # build the output in the same column layout: x, y(height), z, nx, ny, nz, r, g, b
    out_tris = []
    for j, (p3, colv) in enumerate(new_tris):
        e1, e2 = p3[1] - p3[0], p3[2] - p3[0]
        nrm = np.cross([e1[0], e1[1], e1[2]], [e2[0], e2[1], e2[2]])
        if nrm[1] < 0:
            p3 = p3[[0, 2, 1]]; colv = colv[[0, 2, 1]]; nrm = -nrm
        nrm = nrm / max(np.linalg.norm(nrm), 1e-12)
        rec = np.zeros((3, 9), np.float32)
        for k in range(3):
            rec[k] = [p3[k, 0], p3[k, 2], p3[k, 1], nrm[0], nrm[1], nrm[2], colv[k, 0], colv[k, 1], colv[k, 2]]
        out_tris.append(rec)
    for p3, colv in outside_recs:
        p3 = p3.copy(); colv = colv.copy()
        e1, e2 = p3[1] - p3[0], p3[2] - p3[0]
        nrm = np.cross(e1, e2)
        if nrm[1] < 0:
            p3 = p3[[0, 2, 1]]; colv = colv[[0, 2, 1]]; nrm = -nrm
        nrm = nrm / max(np.linalg.norm(nrm), 1e-12)
        rec = np.zeros((3, 9), np.float32)
        for k in range(3):
            rec[k] = [p3[k, 0], p3[k, 2], p3[k, 1], nrm[0], nrm[1], nrm[2], colv[k, 0], colv[k, 1], colv[k, 2]]
        out_tris.append(rec)
    stats["outside_box_pieces"] = len(outside_recs)
    new_arr = np.stack(out_tris) if out_tris else np.zeros((0, 3, 9), np.float32)
    keep = np.ones(len(T), bool)
    keep[clip_idx] = False
    kept = T[keep]
    # XY guard: every kept (unclipped) triangle keeps its exact x and z, row for row
    guard_ok = bool(np.array_equal(kept[:, :, [0, 2]], np.asarray(A_orig_tri)[keep][:, :, [0, 2]]))
    stats["xy_guard_kept_triangles_exact"] = guard_ok
    out = np.concatenate([kept, new_arr])
    stats["clipped_triangles"] = int(len(clip_idx))
    stats["new_triangles_from_clip"] = int(len(new_arr))
    return out.reshape(-1, 9), int(keep.sum())


def ribbons(P, N, mode, water_b, werf_land, bx, cols_xy, cols):
    """Vertical quads on the waterline (0.5 -> top) and on the wharf outline (0.8 -> 3.0)."""
    tree = cKDTree(cols_xy)
    out = []
    kinds = {"waterline": 0, "wharf_wall": 0, "skipped_no_edge": 0}
    top = top_at_waterline(mode)

    def quad(a, b, low, ta, tb, D):
        col = cols[tree.query(((a + b) / 2))[1]] if len(cols) else np.array([0.6, 0.55, 0.5])
        p = [(a[0], WATER_Z if low is None else low[0], a[1]), (b[0], low[1] if low is not None else WATER_Z, b[1]),
             (b[0], tb, b[1]), (a[0], ta, a[1])]
        # quad as two triangles (0,1,2) and (0,2,3); orientation so the face looks along D
        t1 = np.array([p[0], p[1], p[2]]); t2 = np.array([p[0], p[2], p[3]])
        res = []
        for tri in (t1, t2):
            e1, e2 = tri[1] - tri[0], tri[2] - tri[0]
            c = np.cross(e1, e2)
            if c[0] * D[0] + c[2] * D[1] < 0:
                tri = tri[[0, 2, 1]]
            rec = np.zeros((3, 9), np.float32)
            nn = np.array([D[0], 0.0, D[1]])
            for k in range(3):
                rec[k] = [tri[k, 0], tri[k, 1], tri[k, 2], nn[0], nn[1], nn[2], col[0], col[1], col[2]]
            res.append(rec)
        return res

    seg = []
    for i in range(len(P) - 1):
        a, b = P[i], P[i + 1]
        if np.linalg.norm(b - a) > 1.0:
            continue
        seg.append((i, i + 1))
    for i, j in seg:
        if np.isnan(top[i]) or np.isnan(top[j]):
            kinds["skipped_no_edge"] += 1
            continue
        D = -(N[i] + N[j]) / 2
        D = D / max(np.linalg.norm(D), 1e-9)
        out += quad(P[i], P[j], None, top[i], top[j], D)
        kinds["waterline"] += 1
    if werf_land is not None and not werf_land.is_empty:
        ring = werf_land.boundary.intersection(bx)
        lines = list(ring.geoms) if isinstance(ring, MultiLineString) else [ring]
        for ln in lines:
            if not isinstance(ln, LineString):
                continue
            c = np.array(ln.coords)
            for a, b in zip(c[:-1], c[1:]):
                mid = (a + b) / 2
                if np.linalg.norm(b - a) < 1e-6 or water_b.buffer(0.05).contains(shapely.Point(mid)):
                    continue
                d = (b - a) / np.linalg.norm(b - a)
                perp = np.array([-d[1], d[0]])
                wharf_side = perp if werf_land.contains(shapely.Point(mid + 0.2 * perp)) else -perp
                out += quad_wall(a, b, wharf_side, tree, cols)
                kinds["wharf_wall"] += 1
    return out, kinds


def quad_wall(a, b, D, tree, cols):
    col = cols[tree.query((a + b) / 2)[1]] if len(cols) else np.array([0.6, 0.55, 0.5])
    p = [(a[0], LIP_TOP, a[1]), (b[0], LIP_TOP, b[1]), (b[0], CITY_Z, b[1]), (a[0], CITY_Z, a[1])]
    res = []
    for tri in (np.array([p[0], p[1], p[2]]), np.array([p[0], p[2], p[3]])):
        e1, e2 = tri[1] - tri[0], tri[2] - tri[0]
        c = np.cross(e1, e2)
        if c[0] * D[0] + c[2] * D[1] < 0:
            tri = tri[[0, 2, 1]]
        rec = np.zeros((3, 9), np.float32)
        for k in range(3):
            rec[k] = [tri[k, 0], tri[k, 1], tri[k, 2], D[0], 0.0, D[1], col[0], col[1], col[2]]
        res.append(rec)
    return res


def spanning_check(A, seam, bx):
    """Count triangles whose interior the seam passes through (should be 0)."""
    T = A.reshape(-1, 3, 9)
    XY = T[:, :, [0, 2]].astype(float)
    polys = shapely.polygons(XY)
    cand = np.where(shapely.intersects(polys, bx))[0]
    n = 0
    for i in cand:
        shr = polys[i].buffer(-EPS)
        if not shr.is_empty and shapely.intersects(shr, seam) and shr.intersection(seam).length > EPS:
            n += 1
    return n, len(cand)


def process(name, bx_rd, out_dir, src_dir, report):
    bx = sbox(bx_rd.bounds[0] - OX, OY - bx_rd.bounds[3], bx_rd.bounds[2] - OX, OY - bx_rd.bounds[1])
    rd_margin = sbox(bx.bounds[0] - MARGIN, bx.bounds[1] - MARGIN, bx.bounds[2] + MARGIN, bx.bounds[3] + MARGIN)
    water = unary_union(load_bgt("waterdeel")).intersection(rd_margin)
    wl = waterline(water, bx)
    log = []
    if wl is None:
        log.append(f"[{name}] no waterline in box")
        return log
    P, N, T = wl
    roads = [g for n_ in ["wegdeel", "ondersteunendwegdeel"] for g in load_bgt(n_)]
    objs_list = [g.intersection(rd_margin) for g in roads if g.intersects(rd_margin)]
    blds = load_buildings_scene(rd_margin, SRC)
    objs_list += blds
    objs = unary_union(objs_list) if objs_list else None
    werf_all = to_scene(shape(json.load(open(WERF))["geometry"]))
    werf = werf_all.intersection(rd_margin)
    werf_land = werf.difference(water)
    mode, val = ray_profiles(P, N, objs, werf_land if not werf_land.is_empty else None)
    prof = Profile(P, N, T, mode, val, objs, water, werf_land)
    seam_geom = unary_union([water.boundary, werf_land.boundary]).intersection(bx)
    log.append(f"[{name}] waterline points={len(P)} wharf={int((mode==0).sum())} "
               f"wall(d<=1)={int((mode==1).sum())} slope(d>1)={int((mode==2).sum())} no-edge={int((mode==3).sum())}")
    rep = {"box_scene": list(bx.bounds), "waterline_points": int(len(P)),
           "mode_counts": {"wharf": int((mode==0).sum()), "wall": int((mode==1).sum()),
                           "slope": int((mode==2).sum()), "no_edge": int((mode==3).sum())}, "layers": {}}
    # colours of the land triangles near the seams, used for the ribbons
    orig = source_xy_set(src_dir)
    base = np.fromfile(os.path.join(src_dir, RIBBON_LAYER), dtype=np.float32).reshape(-1, 9)
    cxy = np.c_[base[:, 0], base[:, 2]].astype(float)
    ccols = base[:, 6:9].astype(float)
    rib_all = []
    kinds = {}
    outs = {}
    for layer in LAYERS:
        A = np.fromfile(os.path.join(src_dir, layer), dtype=np.float32).reshape(-1, 9)
        st = {}
        out, _ = build_layer(layer, A.copy(), prof, bx, water, werf_land, objs, seam_geom, st, log)
        if layer == RIBBON_LAYER:
            rib, kinds = ribbons(P, N, mode, water, werf_land, bx, cxy, ccols)
            if rib:
                out = np.concatenate([out, np.concatenate(rib).reshape(-1, 9)])
            st["ribbon_triangles"] = len(rib)
        Ao = out.reshape(-1, 9)
        outs[layer] = Ao
        os.makedirs(out_dir, exist_ok=True)
        Ao.astype(np.float32).tofile(os.path.join(out_dir, layer))
        span, ncand = spanning_check(Ao.astype(np.float32), seam_geom, bx)
        st["triangles_spanning_seam_after"] = span
        st["triangles_checked_in_box"] = ncand
        rep["layers"][layer] = st
    rep["ribbon_kinds"] = kinds
    measure_xy(name, bx, outs, orig, water, werf_land, rep, log, src_dir)
    # manual-review cases: undefined profiles, buildings on the wharf, seam vertices that keep old heights
    for lo, hi in runs_of(np.where(mode == 3)[0]):
        log.append(f"CASE no-edge-within-40m from scene ({P[lo,0]:.1f},{P[lo,1]:.1f}) to "
                   f"({P[hi,0]:.1f},{P[hi,1]:.1f}) n={hi-lo+1}: profile undefined, left at old heights")
    if not werf_land.is_empty and blds:
        for b in blds:
            if b.intersects(werf_land):
                c = b.centroid
                log.append(f"CASE building on wharf at scene ({c.x:.1f},{c.y:.1f}): base not moved, check manually")
    out_path = os.path.join(out_dir, RIBBON_LAYER)
    if os.path.exists(out_path):
        O = np.fromfile(out_path, dtype=np.float32).reshape(-1, 9)
        ox, oz, oy = O[:, 0].astype(float), O[:, 2].astype(float), O[:, 1].astype(float)
        inb = (ox >= bx.bounds[0]) & (ox <= bx.bounds[2]) & (oz >= bx.bounds[1]) & (oz <= bx.bounds[3])
        land = ~contains_xy(water, ox, oz)
        d, _ = cKDTree(P).query(np.c_[ox, oz])
        band = inb & land & (d <= 0.05)
        allowed = np.isclose(oy, LIP_TOP, atol=1e-3) | np.isclose(oy, CITY_Z, atol=1e-3) | np.isclose(oy, WATER_Z, atol=1e-3)
        odd = band & ~allowed
        rep["waterline_band_old_heights"] = int(odd.sum())
        if odd.any():
            log.append(f"CASE {int(odd.sum())} land vertices at the waterline keep old road/building heights "
                       f"(values {sorted(set(np.round(oy[odd],2).tolist()))[:8]}); not raised to the rule level, check manually")
    report.setdefault("boxes", {})[name] = rep
    return log


def source_xy_set(src_dir):
    """Set of (x, z) of every vertex of the source layers, read before anything is written."""
    orig = set()
    for L in LAYERS:
        A0 = np.fromfile(os.path.join(src_dir, L), dtype=np.float32).reshape(-1, 9)
        orig.update(map(tuple, A0[:, [0, 2]].tolist()))
    return orig


def measure_xy(name, bx, outs, orig, water, werf_land, rep, log, src_dir):
    """XY of every new seam vertex (not present in the source layers) against the BGT waterline
    and the wharf outline of the same box, in mm. Reported and logged; > 1 mm is a CASE."""
    bgt_lines = water.boundary.intersection(bx)
    wharf_lines = werf_land.boundary.intersection(bx) if not werf_land.is_empty else None
    pts = []
    for L, Ao in outs.items():
        xy = Ao[:, [0, 2]].astype(float)
        inb = (xy[:, 0] >= bx.bounds[0]) & (xy[:, 0] <= bx.bounds[2]) & (xy[:, 1] >= bx.bounds[1]) & (xy[:, 1] <= bx.bounds[3])
        new = np.array([tuple(p) not in orig for p in Ao[:, [0, 2]].tolist()]) & inb
        pts.append(xy[new])
    P = np.vstack(pts) if pts else np.zeros((0, 2))
    if len(P) == 0:
        rep["xy_new_vertices"] = 0
        return
    # new vertices on the box edge must lie on an original triangle edge
    on_box = shapely.distance(shapely.points(P), bx.boundary) < 2e-4
    Q = P[on_box]; P = P[~on_box]
    rep["box_edge_new_vertices"] = int(len(Q))
    if len(Q):
        edges = []
        for L in LAYERS:
            V = np.fromfile(os.path.join(src_dir, L), dtype=np.float32).reshape(-1, 3, 9)[:, :, [0, 2]].astype(float)
            near = shapely.intersects(shapely.polygons(V), bx.buffer(5.0))
            for t in np.where(near)[0]:
                for a_, b_ in ((0, 1), (1, 2), (2, 0)):
                    edges.append(shapely.linestrings([V[t, a_], V[t, b_]]))
        E = np.array(edges, dtype=object)
        tree = shapely.STRtree(E)
        res = tree.query_nearest(shapely.points(Q), return_distance=False)
        d = shapely.distance(shapely.points(Q[res[0]]), E[res[1]])
        dq = np.full(len(Q), np.inf)
        np.minimum.at(dq, res[0], d)
        dq = dq * 1000.0
        rep["box_edge_dev_mm_max"] = float(dq.max()); rep["box_edge_dev_mm_p99"] = float(np.percentile(dq, 99))
        log.append(f"XY new box-edge vertices n={len(Q)} on original triangle edges: "
                   f"max={dq.max():.3f} mm p99={np.percentile(dq,99):.3f} mm")
    G = shapely.points(P)
    dbgt = shapely.distance(G, bgt_lines) if not bgt_lines.is_empty else np.full(len(P), np.inf)
    dwh = shapely.distance(G, wharf_lines) if wharf_lines is not None and not wharf_lines.is_empty else np.full(len(P), np.inf)
    dmin = np.minimum(dbgt, dwh)
    mm = dmin * 1000.0
    rep["xy_new_vertices"] = int(len(P))
    rep["xy_dev_mm_max"] = float(np.max(mm)); rep["xy_dev_mm_p99"] = float(np.percentile(mm, 99))
    rep["xy_dev_mm_vs_bgt_max"] = float(np.max(dbgt) * 1000.0)
    rep["xy_dev_mm_vs_wharf_max"] = float(np.max(dwh) * 1000.0) if np.isfinite(dwh).any() else None
    log.append(f"XY new seam vertices n={len(P)}: deviation from BGT waterline / wharf outline "
               f"max={rep['xy_dev_mm_max']:.3f} mm p99={rep['xy_dev_mm_p99']:.3f} mm")
    bad = np.where(mm > 1.0)[0]
    if len(bad):
        log.append(f"CASE {len(bad)} new vertices more than 1 mm from any seam line "
                   f"(first at scene ({P[bad[0],0]:.3f},{P[bad[0],1]:.3f})): check manually")


def runs_of(idx):
    out = []
    if len(idx) == 0:
        return out
    st = pv = idx[0]
    for i in list(idx[1:]) + [None]:
        if i is None or i != pv + 1:
            out.append((st, pv))
            if i is not None:
                st = i
        if i is not None:
            pv = i
    return out


def write_log(name, lines):
    head = ("# bank_profile_rules manual-review log. Cases that still use interpolation or need manual "
            "review: undefined profiles, buildings on a wharf, unconfirmed wharves.\n")
    old = open(LOG).read().split("\n") if os.path.exists(LOG) else []
    blocks, cur = {}, None
    for ln in old:
        if ln.startswith("## box "):
            cur = ln[len("## box "):].strip(); blocks.setdefault(cur, [])
        elif cur is not None and ln:
            blocks[cur].append(ln)
    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat()
    blocks[name] = [f"generated {stamp}"] + lines
    with open(LOG, "w") as f:
        f.write(head)
        for k, v in blocks.items():
            f.write(f"## box {k}\n")
            for ln in v:
                f.write(ln + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--box", nargs=4, type=float, required=True, metavar=("X0", "Y0", "X1", "Y1"),
                    help="RD bounding box")
    ap.add_argument("--name", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--src", default=SRC)
    ap.add_argument("--report", default=None)
    ap.add_argument("--write-live", action="store_true", help="allow --out public/data (owner-approved runs only)")
    a = ap.parse_args()
    if os.path.realpath(a.out) == os.path.realpath(SRC) and not a.write_live:
        sys.exit("refusing to write into public/data without --write-live")
    report = {}
    bx_rd = sbox(*a.box)
    lines = process(a.name, bx_rd, a.out, a.src, report)
    write_log(a.name, lines)
    for ln in lines:
        print(ln)
    print(json.dumps(report, indent=1))
    if a.report:
        json.dump(report, open(a.report, "w"), indent=1)
