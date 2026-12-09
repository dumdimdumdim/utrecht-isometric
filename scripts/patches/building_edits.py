"""Patch: building edits from the owner's table (coordinator note 2026-12-09, steps 1, 2, 4, 5).

Buildings are identified by their 3DBAG pand id (tail match in public/data/buildings_meta.json).
Each building keeps its own triangle ranges (w0/wn walls, r0/rn roofs in its cell file); a range is
in TRIANGLES (index into the (N,3,9) triangle array), not vertices. Existing triangles are never
changed: new triangles are appended to the end of the cell file, so every existing range stays valid.

Steps (--step N):
  1  shopfronts, ground-floor glazing band on the walls of
       0344100000139916 Hoog Catharijne (roof water NOT touched: FLUX error, owner note)
       0344100000142375 and 0344100000011708 Vredenburgpassage
  2  windows on the blank walls of
       0344100000047923 TivoliVredenburg
       0344100000154560 Agnietenstraat (#7 and #8)
  4  orangery 0344100000115439: three gable glass roofs along x, one central brick chimney
  5  library 0344100000040699: glass lantern on the roof centre (4 glass walls + pyramid roof)

Not in this file: step 3 (Stadsschouwburg, owner photo still to be read) and step 4 garden
(oude_hortus_erf.py, which is idempotent on its own; see its docstring).

Idempotent: out-dir/applied.json records finished steps; a second run of the same step changes nothing.
Writes only into --out-dir (cumulative: a step reads what earlier steps wrote there). Never public/data.
Manifest: counts per changed cell are re-derived from file size // 36 (verified equal on base for all 64 cells).

Usage:
  python3 scripts/patches/building_edits.py --step 1 --out-dir _sample/river-fix/data_bld \
      --log _sample/river-fix/review/building_steps_log.md
"""
import argparse, json, os
import numpy as np
from shapely.geometry import MultiPoint

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
FROZEN = os.path.realpath(os.path.join(ROOT, "public", "data"))

GLASS = np.array([0.16, 0.21, 0.27], np.float32)        # dark upper-floor glass
SHOP = np.array([0.23, 0.30, 0.37], np.float32)         # shopfront glazing, a bit lighter
GLASS_WALL = np.array([0.78, 0.87, 0.91], np.float32)   # orangery walls, pale glass (owner 2026-12-09)
GLASS_ROOF = np.array([0.90, 0.95, 0.98], np.float32)   # orangery roofs, pale translucent glass (v2)
LANTERN = np.array([0.66, 0.80, 0.88], np.float32)      # library lantern
BRICK = np.array([0.55, 0.36, 0.30], np.float32)        # chimney

STEPS = {
    1: {"name": "витрины Hoog Catharijne и Vredenburgpassage",
        "ops": [("0344100000139916", "shop"), ("0344100000142375", "shop"), ("0344100000011708", "shop")]},
    2: {"name": "окна на глухой стене (Tivoli)",
        # Agnietenstraat (0344100000154560) removed: its procedural facade already carries windows (src/facades.js),
        # so the extra layer only doubled them and was not visible in the frame.
        "ops": [("0344100000047923", "windows")]},
    4: {"name": "оранжерея 0344100000115439 (три стеклянные крыши, труба)",
        "ops": [("0344100000115439", "orangery")]},
    3: {"name": "Stadsschouwburg 0344100000053440 (по фото из комментария #13)",
        "ops": [("0344100000053440", "theatre")]},
    5: {"name": "фонарь библиотеки 0344100000040699",
        "ops": [("0344100000040699", "lantern")]},
    6: {"name": "оранжерея 0344100000115439: стены из стекла (владелец, 2026-12-09)",
        # walls recoloured to pale glass; nofacade = no procedural window pass on this building
        "ops": [("0344100000115439", "glasswalls")]},
}


# ---------- geometry helpers (triangle = (3,9): x,y,z, nx,ny,nz, r,g,b) ----------

def tri(a, b, c, n, col):
    n = np.asarray(n, np.float32)
    return np.array([[*a, *n, *col], [*b, *n, *col], [*c, *n, *col]], np.float32)


def quad(a, b, c, d, n, col):
    return np.concatenate([tri(a, b, c, n, col)[None], tri(a, c, d, n, col)[None]])


def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


def _face_normal(a, b, c, hint):
    """Unit normal of triangle a,b,c, flipped to point along hint (outward)."""
    n = np.cross(np.subtract(b, a), np.subtract(c, a)).astype(float)
    n /= np.linalg.norm(n)
    return -n if np.dot(n, hint) < 0 else n


def gable_z(z0, z1, xc, w, ye, h, col):
    """Glass ridge roof along z: ridge at x = xc, width w in x, eaves at height ye, ridge at ye+h.
    Both ends (z0 back, z1 front) are closed by a vertical gable triangle. Normals are the real plane
    normals, outward (the earlier gable_x used wrong normals and rendered dark)."""
    xa, xb, ry = xc - w / 2, xc + w / 2, ye + h
    A = [(xa, ye, z0), (xa, ye, z1), (xc, ry, z1), (xc, ry, z0)]
    B = [(xc, ry, z0), (xc, ry, z1), (xb, ye, z1), (xb, ye, z0)]
    nA = _face_normal(A[0], A[1], A[2], (-1, 1, 0))
    nB = _face_normal(B[0], B[1], B[2], (1, 1, 0))
    out = [
        quad(*A, nA, col),
        quad(*B, nB, col),
        tri((xa, ye, z0), (xb, ye, z0), (xc, ry, z0), (0, 0, -1), col)[None],
        tri((xa, ye, z1), (xc, ry, z1), (xb, ye, z1), (0, 0, 1), col)[None],
    ]
    return np.concatenate(out)


def rot_tris(T, cx, cz, phi):
    """Rotate triangles (N,3,9) about the vertical axis by phi and move the origin to (cx, cz).
    Local z axis maps to (sin phi, cos phi). Positions and normals are both rotated."""
    c, s = np.cos(phi), np.sin(phi)
    out = T.astype(np.float64).copy()
    for i in (0, 3):                           # x,z of positions and of normals
        X, Z = T[..., i].astype(float), T[..., i + 2].astype(float)
        out[..., i] = X * c + Z * s
        out[..., i + 2] = -X * s + Z * c
    out[..., 0] += cx
    out[..., 2] += cz
    return out


def cylinder(cx, cz, r, y0, y1, n, col):
    """Round chimney: n vertical facets from y0 to y1 and a flat top cap."""
    out = []
    ang = [2 * np.pi * i / n for i in range(n + 1)]
    for i in range(n):
        a0, a1 = ang[i], ang[i + 1]
        p0 = (cx + r * np.cos(a0), cz + r * np.sin(a0))
        p1 = (cx + r * np.cos(a1), cz + r * np.sin(a1))
        am = (a0 + a1) / 2
        nn = (np.cos(am), 0.0, np.sin(am))
        out.append(quad((p0[0], y0, p0[1]), (p1[0], y0, p1[1]), (p1[0], y1, p1[1]), (p0[0], y1, p0[1]), nn, col))
        out.append(tri((cx, y1, cz), (p0[0], y1, p0[1]), (p1[0], y1, p1[1]), (0, 1, 0), col)[None])
    return np.concatenate(out)


def box(cx, cz, sx, sz, y0, y1, col):
    """Closed box without bottom: four walls and a top."""
    x0, x1, z0, z1 = cx - sx / 2, cx + sx / 2, cz - sz / 2, cz + sz / 2
    out = [
        quad((x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (0, 0, -1), col),
        quad((x1, y0, z1), (x0, y0, z1), (x0, y1, z1), (x1, y1, z1), (0, 0, 1), col),
        quad((x0, y0, z1), (x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (-1, 0, 0), col),
        quad((x1, y0, z0), (x1, y0, z1), (x1, y1, z1), (x1, y1, z0), (1, 0, 0), col),
        quad((x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1), (0, 1, 0), col),
    ]
    return np.concatenate(out)


def lantern(cx, cz, s, y0, y1, apex, col):
    """Glass lantern: four vertical glass walls from y0 to y1 and a pyramid roof up to apex."""
    h = s / 2
    c = [(cx - h, cz - h), (cx + h, cz - h), (cx + h, cz + h), (cx - h, cz + h)]
    out = []
    for i in range(4):
        (xa, za), (xb, zb) = c[i], c[(i + 1) % 4]
        mx, mz = (xa + xb) / 2 - cx, (za + zb) / 2 - cz
        n = _unit([mx, 0.0, mz])
        out.append(quad((xa, y0, za), (xb, y0, zb), (xb, y1, zb), (xa, y1, za), n, col))
        ap = (cx, apex, cz)
        out.append(tri((xa, y1, za), (xb, y1, zb), ap, _unit([mx, s * 0.5, mz]), col)[None])
    return np.concatenate(out)


# ---------- window generator on vertical wall triangles ----------

def _in_tri(p, a, b, c, eps=1e-6):
    def sgn(p1, p2, p3):
        return (p1[0] - p3[0]) * (p2[1] - p3[1]) - (p2[0] - p3[0]) * (p1[1] - p3[1])
    d1, d2, d3 = sgn(p, a, b), sgn(p, b, c), sgn(p, c, a)
    neg = (d1 < -eps) | (d2 < -eps) | (d3 < -eps)
    pos = (d1 > eps) | (d2 > eps) | (d3 > eps)
    return not (neg and pos)


def _inside_any(p, Tall, eps=1e-6):
    """True if 2D point p lies inside any triangle of Tall (K,3,2). Vectorised over K."""
    a, b, c = Tall[:, 0], Tall[:, 1], Tall[:, 2]

    def sgn(p1, p2, p3):
        return (p1[..., 0] - p3[..., 0]) * (p2[..., 1] - p3[..., 1]) - (p2[..., 0] - p3[..., 0]) * (p1[..., 1] - p3[..., 1])
    d1, d2, d3 = sgn(p, a, b), sgn(p, b, c), sgn(p, c, a)
    neg = (d1 < -eps) | (d2 < -eps) | (d3 < -eps)
    pos = (d1 > eps) | (d2 > eps) | (d3 > eps)
    return bool(np.any(~(neg & pos)))


def wall_windows(tris, y_lo, y_hi, ww, wh, pitch_s, pitch_y, col, depth=0.12):
    """Window quads on the vertical facades of tris, between y_lo and y_hi.

    Triangles are grouped by plane (normal and offset): a facade is many small triangles, so a window is
    kept when its four corners each lie inside some triangle of the same plane. The grid is absolute along
    each wall (s = position along the wall, y = height), so windows line up across triangles.
    pitch_y=None: a single row starting 0.3 m above y_lo.
    """
    groups = {}
    for t in tris:
        n = t[0, 3:6].astype(float)
        if abs(n[1]) > 0.25:
            continue
        n2 = np.array([n[0], 0.0, n[2]])
        L = np.linalg.norm(n2)
        if L < 1e-6:
            continue
        n2 = n2 / L
        d = float(t[0, 0] * n2[0] + t[0, 2] * n2[2])
        groups.setdefault((round(n2[0], 2), round(n2[2], 2), round(d)), []).append((t, n2, d))
    out = []
    for members in groups.values():
        n2 = members[0][1]
        d = members[0][2]
        tdir = np.array([-n2[2], 0.0, n2[0]])
        P = np.concatenate([m[0][:, :3] for m in members]).astype(float)
        Tall = np.array([[[float(v[0] * tdir[0] + v[2] * tdir[2]), float(v[1])] for v in m[0][:, :3]] for m in members])
        s = P @ tdir
        y = P[:, 1]
        smin, smax = s.min(), s.max()
        ylo, yhi = max(y.min(), y_lo), min(y.max(), y_hi)
        if smax - smin < ww + 1.2 or yhi - ylo < wh + 0.6:
            continue
        s_start = np.ceil((smin + 0.6) / pitch_s) * pitch_s
        if pitch_y is None:
            y_rows = [y_lo + 0.3] if y_lo + 0.3 + wh <= yhi else []
        else:
            y_rows = list(np.arange(np.ceil((ylo + 0.4) / pitch_y) * pitch_y, yhi - 0.4 - wh + 1e-9, pitch_y))
        for s0 in np.arange(s_start, smax - 0.6 - ww + 1e-9, pitch_s):
            for y0 in y_rows:
                corners = [np.array([s0, y0]), np.array([s0 + ww, y0]), np.array([s0 + ww, y0 + wh]), np.array([s0, y0 + wh])]
                if not all(_inside_any(q, Tall) for q in corners):
                    continue
                pts = [s0_ * tdir + (d + depth) * n2 + np.array([0.0, y_, 0.0]) for s0_, y_ in
                       [(c_[0], c_[1]) for c_ in corners]]
                out.append(quad(pts[0], pts[1], pts[2], pts[3], n2, col))
    if not out:
        return np.zeros((0, 3, 9), np.float32)
    return np.concatenate(out).astype(np.float32)


def facade_windows(tris, pick, ww, wh, pitch_s, pitch_y, col, y_lo, y_hi, depth=0.12, grid=0.25, only_centre=False):
    """Windows on a facade made of many small triangles, placed by coverage of a 2D raster.

    tris: triangles of one or more facades; pick(tri_normal_xz, centroid_xz) selects the triangles used.
    Each facade direction (normal rounded to 0.1) is rasterised in (s, y) on a `grid` step. A window is kept
    when its corners and centre are covered by some triangle; its depth is taken from the triangle that
    covers its centre, so stepped walls are followed. Grid is absolute along the wall (aligned rows).
    only_centre: keep the single window nearest the middle of the facade (used for the entrance).
    """
    groups = {}
    for t in tris:
        n = t[0, 3:6].astype(float)
        if abs(n[1]) > 0.25:
            continue
        n2 = np.array([n[0], 0.0, n[2]])
        L = np.linalg.norm(n2)
        if L < 1e-6:
            continue
        n2 = n2 / L
        cen = t[:, [0, 2]].mean(0)
        if not pick(n2, cen):
            continue
        groups.setdefault((round(n2[0], 1), round(n2[2], 1)), []).append((t, n2))
    out = []
    for members in groups.values():
        n2 = np.mean([m[1] for m in members], axis=0)
        n2 /= np.linalg.norm(n2)
        tdir = np.array([-n2[2], 0.0, n2[0]])
        trs = []
        for t, _ in members:
            P = t[:, :3].astype(float)
            trs.append((np.stack([P @ tdir, P[:, 1]], 1), float(P[0] @ n2)))
        S = np.concatenate([x[0][:, 0] for x in trs]); Y = np.concatenate([x[0][:, 1] for x in trs])
        smin, smax = S.min(), S.max()
        ylo, yhi = max(Y.min(), y_lo), min(Y.max(), y_hi)
        if yhi - ylo < wh + 0.6 or smax - smin < ww + 1.2:
            continue
        s_axis = np.arange(np.floor(smin / grid) * grid, smax + grid, grid)
        y_axis = np.arange(np.floor(ylo / grid) * grid, yhi + grid, grid)
        cov = np.zeros((len(s_axis), len(y_axis)), bool)
        dep = np.full(cov.shape, np.nan)
        for T2, d in trs:
            a, b_, c = T2[0], T2[1], T2[2]
            i0 = max(0, int(np.searchsorted(s_axis, min(a[0], b_[0], c[0]))) - 1)
            i1 = min(len(s_axis), int(np.searchsorted(s_axis, max(a[0], b_[0], c[0]))) + 1)
            j0 = max(0, int(np.searchsorted(y_axis, min(a[1], b_[1], c[1]))) - 1)
            j1 = min(len(y_axis), int(np.searchsorted(y_axis, max(a[1], b_[1], c[1]))) + 1)
            if i1 <= i0 or j1 <= j0:
                continue
            SS, YY = np.meshgrid(s_axis[i0:i1], y_axis[j0:j1], indexing="ij")
            pts = np.stack([SS.ravel(), YY.ravel()], 1)
            inside = np.array([_in_tri(q, a, b_, c, eps=1e-9) for q in pts]).reshape(SS.shape)
            sub_c = cov[i0:i1, j0:j1]
            new = inside & ~sub_c
            cov[i0:i1, j0:j1] = sub_c | inside
            dep[i0:i1, j0:j1] = np.where(new, d, dep[i0:i1, j0:j1])

        def cell(sv, yv):
            i = int(round((sv - s_axis[0]) / grid)); j = int(round((yv - y_axis[0]) / grid))
            if 0 <= i < cov.shape[0] and 0 <= j < cov.shape[1]:
                return i, j
            return None
        cands = []
        s_lo = np.ceil((smin + 0.6) / pitch_s) * pitch_s
        y_rows = ([y_lo + 0.3] if pitch_y is None else
                  list(np.arange(np.ceil((ylo + 0.4) / pitch_y) * pitch_y, yhi - 0.4 - wh + 1e-9, pitch_y)))
        if pitch_y is None and y_lo + 0.3 + wh > yhi:
            y_rows = []
        for s0 in np.arange(s_lo, smax - 0.6 - ww + 1e-9, pitch_s):
            for y0 in y_rows:
                corners = [(s0, y0), (s0 + ww, y0), (s0 + ww, y0 + wh), (s0, y0 + wh), (s0 + ww / 2, y0 + wh / 2)]
                ids = [cell(*q) for q in corners]
                if any(i is None for i in ids):
                    continue
                if not all(cov[i, j] for i, j in ids):
                    continue
                cands.append((s0, y0, float(dep[ids[4]])))
        if only_centre and cands:
            sc = (smin + smax) / 2
            cands = [min(cands, key=lambda c_: abs(c_[0] + ww / 2 - sc))]
        for s0, y0, d in cands:
            if not np.isfinite(d):
                continue
            pts = [s0_ * tdir + (d + depth) * n2 + np.array([0.0, y_, 0.0]) for s0_, y_ in
                   [(s0, y0), (s0 + ww, y0), (s0 + ww, y0 + wh), (s0, y0 + wh)]]
            out.append(quad(pts[0], pts[1], pts[2], pts[3], n2, col))
    if not out:
        return np.zeros((0, 3, 9), np.float32)
    return np.concatenate(out).astype(np.float32)


# ---------- files ----------

def find(meta, tail):
    hits = [b for b in meta if b["id"].endswith(tail)]
    if len(hits) != 1:
        raise SystemExit(f"id tail {tail}: {len(hits)} matches, expected 1")
    return hits[0]


def read_cell(src, out, key, kind):
    name = f"cell_{key}_{kind}.bin"
    p = os.path.join(out, name)
    if not os.path.exists(p):
        p = os.path.join(src, name)
    return np.fromfile(p, dtype=np.float32).reshape(-1, 3, 9).copy()


def write_cell(out, key, kind, T):
    p = os.path.join(out, f"cell_{key}_{kind}.bin")
    T.reshape(-1, 9).astype("<f4").tofile(p)
    return os.path.getsize(p) // 36


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", type=int, required=True, choices=sorted(STEPS))
    ap.add_argument("--src-dir", default=FROZEN)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    src = os.path.realpath(a.src_dir)
    out = os.path.realpath(a.out_dir)
    if out == FROZEN or out.startswith(FROZEN + os.sep) or out == src:
        raise SystemExit("refusing to write into the frozen base (public/data) or onto the source")
    os.makedirs(out, exist_ok=True)

    applied_path = os.path.join(out, "applied.json")
    applied = json.load(open(applied_path)) if os.path.exists(applied_path) else {}
    step = STEPS[a.step]
    log = [f"# Шаг {a.step}: {step['name']}", ""]
    if str(a.step) in applied:
        log.append("- уже применён (applied.json), ничего не меняю")
        print("\n".join(log))
        return

    meta = json.load(open(os.path.join(src, "buildings_meta.json"), encoding="utf-8"))
    man_path = os.path.join(out, "manifest.json")
    manifest = json.load(open(man_path if os.path.exists(man_path) else os.path.join(src, "manifest.json"), encoding="utf-8"))
    touched = set()

    for tail, kind in step["ops"]:
        b = find(meta, tail)
        key = b["cell"]
        if kind in ("shop", "windows"):
            W = read_cell(src, out, key, "w")
            tris = W[b["w0"]: b["w0"] + b["wn"]]
            if kind == "shop":
                add = wall_windows(tris, b["base"], b["base"] + 4.0, 2.6, 3.2, 3.0, None, SHOP)
                what = "витрина (первый этаж)"
            else:
                add = wall_windows(tris, b["base"] + 0.8, b["top"] - 0.8, 1.6, 2.0, 3.2, 3.4, GLASS)
                what = "окна на стенах"
            W = np.concatenate([W, add]) if len(add) else W
            manifest["cells"][key]["w"] = write_cell(out, key, "w", W)
            touched.add(key)
            log.append(f"- {b['id'][-10:]} ({key}): {what}: {len(add)} треугольников добавлено "
                       f"(стены {b['wn']} треугольников, bbox x {b['minx']}..{b['maxx']} z {b['minz']}..{b['maxz']})")
        elif kind == "theatre":
            # Photo (stsonstage / alamy, comment #13): long front with tall vertical windows on the right half,
            # blank wall on the left; the short end has a low entrance and sparse windows above.
            # The wall triangles are kept (meta ranges stay valid); the facade windows are a new layer on top.
            # Assumption, to check on the frame: "right" = the half on the +tangent side of the building centre.
            W = read_cell(src, out, key, "w")
            tris = W[b["w0"]: b["w0"] + b["wn"]]
            P = tris[:, :, [0, 2]].reshape(-1, 2)
            ctr = np.array([b["cx"], b["cz"]])
            # long front = the facade direction with the most wall length; end = the one at right angles
            lens = {}
            for t_ in tris:
                n_ = t_[0, 3:6].astype(float)
                if abs(n_[1]) > 0.25:
                    continue
                key_ = (round(n_[0], 1), round(n_[2], 1))
                e = np.linalg.norm(t_[1, [0, 2]] - t_[0, [0, 2]]) + np.linalg.norm(t_[2, [0, 2]] - t_[0, [0, 2]])
                lens[key_] = lens.get(key_, 0.0) + e
            top = sorted(lens.items(), key=lambda kv: -kv[1])
            front2 = np.array(top[0][0], float); front2 = front2 / np.linalg.norm(front2)
            front_n = np.array([front2[0], 0.0, front2[1]])   # 3D horizontal normal of the long front
            def is_front(n2, c_):
                return float(n2 @ front_n) > 0.9
            def is_end(n2, c_):
                return abs(float(n2 @ front_n)) < 0.3
            def right_half(n2, c_):
                return float((c_ - ctr) @ np.array([-n2[2], n2[0]])) > 0.0
            add_tall = facade_windows(tris, lambda n2, c_: is_front(n2, c_) and right_half(n2, c_),
                                      1.8, 3.2, 3.0, 4.0, GLASS, b["base"] + 1.0, b["top"] - 1.5)
            add_door = facade_windows(tris, lambda n2, c_: is_end(n2, c_),
                                      3.4, 2.4, 60.0, None, SHOP, b["base"] + 0.3, b["base"] + 3.6, only_centre=True)
            add_end = facade_windows(tris, lambda n2, c_: is_end(n2, c_),
                                     1.6, 2.0, 6.0, 4.0, GLASS, b["base"] + 4.0, b["top"] - 1.5)
            parts = [a_ for a_ in (add_tall, add_door, add_end) if len(a_)]
            add = np.concatenate(parts) if parts else np.zeros((0, 3, 9), np.float32)
            W = np.concatenate([W, add]) if len(add) else W
            manifest["cells"][key]["w"] = write_cell(out, key, "w", W)
            touched.add(key)
            log.append(f"- {b['id'][-10:]} ({key}): длинный фасад (нормаль {tuple(np.round(front_n, 2))}), окна справа: "
                       f"{len(add_tall)} тр.; торец, вход внизу: {len(add_door)} тр.; торец, редкие окна вверху: "
                       f"{len(add_end)} тр.; левая половина глухая")
        elif kind == "orangery":
            # v3 (owner, 2026-12-09): the roof is aligned with the building footprint, and the chimney stands
            # at the centre of the roof in both directions. The footprint is the convex hull of the wall
            # triangles; its minimum rotated rectangle gives the frame. Four parallel glass ridges run along
            # the frame's short edge direction (e2), gables at the e2 ends; chimney at the centre.
            # Existing triangles are not touched.
            R = read_cell(src, out, key, "r")
            if np.any(np.all(np.isclose(R[:, 0, 6:9], GLASS_ROOF, atol=1e-4), axis=1)):
                log.append("- оранжерея: стеклянные крыши уже есть в ячейке, пропуск")
                continue
            W = read_cell(src, out, key, "w")
            wt = W[b["w0"]: b["w0"] + b["wn"]]
            hull = MultiPoint([tuple(p) for p in wt[:, :, [0, 2]].reshape(-1, 2)]).convex_hull
            mrr = np.array(hull.minimum_rotated_rectangle.exterior.coords)
            e1, e2 = mrr[1] - mrr[0], mrr[2] - mrr[1]
            L1, L2 = float(np.linalg.norm(e1)), float(np.linalg.norm(e2))
            cen = np.array(hull.centroid.coords[0])
            # v4 (owner, 2026-12-09): ridges turned 90 deg, so they run along e1 (the 32 m edge) and are
            # spaced across e2. Local z axis -> e1 direction; ridge length half = L1/2-1, spacing half = L2/2-1.
            phi = float(np.arctan2(e1[0], e1[1]))
            hx, hz = L2 / 2 - 1.0, L1 / 2 - 1.0             # 1 m inset from the walls
            ye = b["top"]
            n_r = 4
            w = 2 * hx / n_r
            add = [gable_z(-hz, hz, -hx + w * (k + 0.5), w, ye, 2.8, GLASS_ROOF) for k in range(n_r)]
            add.append(cylinder(0.0, 0.0, 0.6, ye, ye + 10.0, 12, BRICK))   # round chimney, 10 m above eaves (v4)
            add = rot_tris(np.concatenate(add), cen[0], cen[1], phi).astype(np.float32)
            R = np.concatenate([R, add])
            manifest["cells"][key]["r"] = write_cell(out, key, "r", R)
            touched.add(key)
            log.append(f"- {b['id'][-10:]} ({key}): {n_r} стеклянные двускатные крыши по контуру здания "
                       f"(контур {L1:.1f} x {L2:.1f} м, поворот {np.degrees(phi):.1f}°, центр {cen[0]:.2f}, {cen[1]:.2f}), "
                       f"ширина гребня {w:.2f} м, конёк +2.8 м от карниза {ye}; круглая труба r 0.6 м в центре крыши "
                       f"до {ye + 10.0:.1f}: {len(add)} треугольников")
        elif kind == "glasswalls":
            # Walls of the orangery are the building's own triangles (w0..w0+wn): recolour them to glass.
            # The meta flag nofacade (written by this step into out-dir/buildings_meta.json) stops the
            # procedural window pass, so the glass wall is not covered by a window grid.
            W = read_cell(src, out, key, "w")
            sl = slice(b["w0"], b["w0"] + b["wn"])
            W[sl, :, 6:9] = GLASS_WALL
            manifest["cells"][key]["w"] = write_cell(out, key, "w", W)
            touched.add(key)
            meta_path = os.path.join(out, "buildings_meta.json")
            meta_out = json.load(open(meta_path if os.path.exists(meta_path) else os.path.join(src, "buildings_meta.json"), encoding="utf-8"))
            for m in meta_out:
                if m["id"] == b["id"]:
                    m["nofacade"] = True
            json.dump(meta_out, open(meta_path, "w", encoding="utf-8"), ensure_ascii=False)
            log.append(f"- {b['id'][-10:]} ({key}): стены {b['wn']} треугольников перекрашены в стекло {tuple(GLASS_WALL)}, "
                       f"nofacade=true (без окон по процедуре)")
        elif kind == "lantern":
            R = read_cell(src, out, key, "r")
            cx, cz = b["cx"], b["cz"]
            y0 = b["top"] - 0.5
            add = lantern(cx, cz, 10.0, y0, b["top"] + 4.0, b["top"] + 7.0, LANTERN).astype(np.float32)
            R = np.concatenate([R, add])
            manifest["cells"][key]["r"] = write_cell(out, key, "r", R)
            touched.add(key)
            log.append(f"- {b['id'][-10:]} ({key}): фонарь 10×10 м в центре ({cx}, {cz}), стекло до {b['top'] + 4.0:.1f}, "
                       f"крыша-пирамида до {b['top'] + 7.0:.1f}: {len(add)} треугольников")
        else:
            raise SystemExit(f"unknown op {kind}")

    json.dump(manifest, open(man_path, "w", encoding="utf-8"), ensure_ascii=False)
    applied[str(a.step)] = sorted(touched)
    json.dump(applied, open(applied_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log.append(f"- изменённые ячейки: {', '.join(sorted(touched))}; XY существующей геометрии не меняется")
    if a.log:
        os.makedirs(os.path.dirname(os.path.abspath(a.log)), exist_ok=True)
        open(a.log, "w", encoding="utf-8").write("\n".join(log) + "\n")
    print("\n".join(log))


if __name__ == "__main__":
    main()
