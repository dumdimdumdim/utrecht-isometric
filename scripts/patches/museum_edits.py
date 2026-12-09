"""Patch: Centraal Museum block and the courtyard ring around it (owner note 2026-12-09, owner 3D reference).

Buildings (3DBAG pand ids, tail match in buildings_meta.json). Addresses from PDOK locatieserver, checked
inside the footprints with scene x = RD_x - 136680, z = 455680 - RD_y:
  0344100000029906  Agnietenstraat 1 and Nicolaaskerkhof 10 both fall inside it: Centraal Museum, L-shape
  0344100000154560  Agnietenstraat 2 falls inside it: Nijntje Museum strip along the courtyard
  0344100000065575  courtyard wing with the round tower at its corner (no address point; taken as part of the complex)
  0344100000158922  modern glass cube at the south end of the courtyard (BAG year 2023)

Per building:
  roof     old roof triangles are collapsed to zero area (invisible); a new roof is appended: dark slate,
           height = top + min(0.9 * distance to the eave, 9 m), so the wings get a ridge; small gable dormers
           on the long eaves (Centraal, Nijntje, ring). The cube gets a flat pale-glass roof.
  walls    recoloured dark red-brown brick (cube: pale glass). Colours only, the wall geometry is unchanged.
  windows  tall narrow dark windows on the brick walls (appended triangles, cube excluded).
  tower    the round tower of 0344100000065575 gets a conical slate roof; the circle is fitted to its footprint.

Meta: only r0/rn of these four buildings change (w0/wn unchanged). Writes only into --out-dir, never
public/data. Idempotent: applied.json records the step; a second run does nothing.

Usage:
  python3 scripts/patches/museum_edits.py --src-dir public/data --out-dir _sample/museum/data_museum \
      --log review/museum/log.md
"""
import argparse, json, os, shutil, sys
import numpy as np
from scipy.spatial import Delaunay
from shapely.geometry import Polygon, Point, MultiPolygon
from shapely.ops import unary_union
import shapely

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from building_edits import wall_windows  # noqa: E402  (same window generator as the other patches)

BRICK = np.array([0.46, 0.25, 0.20], np.float32)        # dark red-brown brick walls
BRICK_LIGHT = np.array([0.60, 0.42, 0.33], np.float32)  # dormer cheeks
SLATE = np.array([0.30, 0.32, 0.35], np.float32)        # dark slate roofs
CONE = np.array([0.20, 0.22, 0.25], np.float32)         # conical tower roof
GLASS_DARK = np.array([0.10, 0.13, 0.17], np.float32)   # tall window glass
GLASS_CUBE = np.array([0.50, 0.68, 0.74], np.float32)   # cube walls
GLASS_CUBE_ROOF = np.array([0.66, 0.80, 0.84], np.float32)

ROLES = [("0344100000029906", "centraal"), ("0344100000154560", "nijntje"),
         ("0344100000065575", "ring"), ("0344100000158922", "cube")]
SLOPE = 0.9      # roof rise per metre of horizontal distance from the eave (~42 deg)
HMAX = 9.0       # ridge limit above the eave, m
TOWER_XZ = (364.5, 546.0)


# ---------- geometry helpers ----------

def face(p0, p1, p2, hint):
    """Triangle with the plane normal, flipped to point along hint (outward)."""
    p0, p1, p2 = (np.asarray(p, float) for p in (p0, p1, p2))
    n = np.cross(p1 - p0, p2 - p0)
    L = np.linalg.norm(n)
    if L < 1e-9:
        return None
    n = n / L
    if np.dot(n, hint) < 0:
        n = -n
        p1, p2 = p2, p1          # winding must agree with the normal (front face = normal side)
    return np.array([[*p0, *n, *col_cur[0]], [*p1, *n, *col_cur[0]], [*p2, *n, *col_cur[0]]], np.float32)


col_cur = [SLATE]   # colour used by face(); set before each batch


def quad_f(a, b, c, d, hint, col):
    col_cur[0] = col
    t1 = face(a, b, c, hint); t2 = face(a, c, d, hint)
    return [t for t in (t1, t2) if t is not None]


def footprint_parts(R):
    polys = [Polygon(t[:, [0, 2]]).buffer(0) for t in R]
    U = unary_union([p for p in polys if p.area > 1e-6]).buffer(0.05).buffer(-0.05)
    parts = list(U.geoms) if isinstance(U, MultiPolygon) else [U]
    return [p for p in parts if p.area > 4.0]


def hip_roof(poly, top, col, slope=SLOPE, hmax=HMAX, dens=1.2, grid=1.6):
    """Triangulated roof over one footprint part: height = top + min(slope * dist_to_eave, hmax)."""
    ext = poly.exterior
    L = ext.length
    k = max(8, int(L / dens))
    bpts = np.array([ext.interpolate(i * L / k).coords[0] for i in range(k)])
    minx, miny, maxx, maxy = poly.bounds
    GX, GZ = np.meshgrid(np.arange(minx + grid / 2, maxx, grid), np.arange(miny + grid / 2, maxy, grid))
    G = np.stack([GX.ravel(), GZ.ravel()], 1)
    inner = poly.buffer(-0.8)
    if len(G) and not inner.is_empty:
        G = G[shapely.contains_xy(inner, G[:, 0], G[:, 1])]
    else:
        G = np.zeros((0, 2))
    pts = np.concatenate([bpts, G]) if len(G) else bpts
    if len(pts) < 4:
        return np.zeros((0, 3, 9), np.float32)
    d = shapely.distance(ext, shapely.points(pts))
    h = np.full(len(pts), float(top)) + (np.minimum(slope * d, hmax) if slope > 0 else 0.0)
    P3 = np.stack([pts[:, 0], h, pts[:, 1]], 1)
    tr = Delaunay(pts).simplices
    cen = pts[tr].mean(1)
    keep = shapely.contains_xy(poly.buffer(0.25), cen[:, 0], cen[:, 1])
    col_cur[0] = col
    out = []
    for s in tr[keep]:
        t = face(P3[s[0]], P3[s[1]], P3[s[2]], (0, 1, 0))
        if t is not None:
            out.append(t)
    return np.array(out, np.float32).reshape(-1, 3, 9)


def dormer(c, u, nin, y0, W=2.0, D=2.2, H=1.6, Rr=1.4, col=BRICK_LIGHT, roof=SLATE):
    """Gable dormer centred at horizontal point c; u along the eave, nin pointing into the roof.
    Walls up to the eave height H, then a gable roof whose ridge runs from the eave side (outer) to the inner side."""
    out = []
    cx = np.array([c[0], 0.0, c[1]])
    U = np.array([u[0], 0.0, u[1]]); N = np.array([nin[0], 0.0, nin[1]])
    def P(su, sn, y):
        return cx + U * su + N * sn + np.array([0.0, y, 0.0])
    yb, ye, yr = y0, y0 + H, y0 + H + Rr
    outer, inner = -D / 2, D / 2
    hint_out = -N; hint_in = N; hint_side = U
    # cheeks (sides) and the front/back walls
    for su, hs in ((-W / 2, -U), (W / 2, U)):
        out += quad_f(P(su, outer, yb), P(su, inner, yb), P(su, inner, ye), P(su, outer, ye), hs, col)
    out += quad_f(P(-W / 2, outer, yb), P(W / 2, outer, yb), P(W / 2, outer, ye), P(-W / 2, outer, ye), hint_out, col)
    out += quad_f(P(-W / 2, inner, yb), P(W / 2, inner, yb), P(W / 2, inner, ye), P(-W / 2, inner, ye), hint_in, col)
    # roof planes: eave -> ridge (ridge at su = 0 along the nin direction)
    for su, hs in ((-W / 2, -U + np.array([0, 1, 0])), (W / 2, U + np.array([0, 1, 0]))):
        rA = P(0.0, outer, yr); rB = P(0.0, inner, yr)
        out += quad_f(P(su, outer, ye), P(su, inner, ye), rB, rA, hs, roof)
    # gable triangles at the outer and inner ends
    col_cur[0] = roof
    t = face(P(-W / 2, outer, ye), P(W / 2, outer, ye), P(0.0, outer, yr), hint_out)
    if t is not None: out.append(t)
    t = face(P(-W / 2, inner, ye), P(W / 2, inner, ye), P(0.0, inner, yr), hint_in)
    if t is not None: out.append(t)
    return out


def dormers(poly, top, slope=SLOPE, spacing=7.5):
    """Dormers on the eaves: edges longer than 8 m get one every `spacing` m, starting 2 m from a corner."""
    out = []
    coords = np.array(poly.exterior.coords)
    for a, b in zip(coords[:-1], coords[1:]):
        seg = b - a; L = np.linalg.norm(seg)
        if L < 8.0:
            continue
        u = seg / L
        nin = np.array([-u[1], u[0]])
        mid = a + u * L / 2
        if not poly.contains(Point(*(mid + nin * 0.5))):
            nin = -nin
        n_d = int((L - 4.0) // spacing) + 1
        for i in range(n_d):
            s = 2.0 + i * spacing + 1.0
            if s > L - 2.0:
                break
            c = a + u * s + nin * (1.2 + 1.1)
            # roof height at the dormer's base (on the hip roof, distance from the eave)
            d = 1.2 + 1.1
            y0 = top + min(slope * d, HMAX) - 0.6
            out += dormer(c, u, nin, y0)
    if not out:
        return np.zeros((0, 3, 9), np.float32)
    return np.array(out, np.float32).reshape(-1, 3, 9)


def circle_fit(P):
    x, y = P[:, 0], P[:, 1]
    A = np.stack([x, y, np.ones_like(x)], 1)
    c, *_ = np.linalg.lstsq(A, x * x + y * y, rcond=None)
    cx, cy = c[0] / 2, c[1] / 2
    r = float(np.sqrt(c[2] + cx * cx + cy * cy))
    return cx, cy, r, float(np.abs(np.hypot(x - cx, y - cy) - r).max())


def cone(cx, cz, r, y0, apex, col, n=28):
    out = []
    col_cur[0] = col
    for i in range(n):
        a0 = 2 * np.pi * i / n; a1 = 2 * np.pi * (i + 1) / n
        p0 = (cx + r * np.cos(a0), y0, cz + r * np.sin(a0))
        p1 = (cx + r * np.cos(a1), y0, cz + r * np.sin(a1))
        t = face(p0, p1, (cx, apex, cz), (0, 1, 0))
        if t is not None:
            out.append(t)
    return np.array(out, np.float32).reshape(-1, 3, 9)


# ---------- files ----------

def find(meta, tail):
    hits = [b for b in meta if b["id"].endswith(tail)]
    if len(hits) != 1:
        raise SystemExit(f"id tail {tail}: {len(hits)} matches, expected 1")
    return hits[0]


def write_cell(out, key, kind, T):
    p = os.path.join(out, f"cell_{key}_{kind}.bin")
    T.reshape(-1, 9).astype("<f4").tofile(p)
    return os.path.getsize(p) // 36


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src-dir", default="public/data")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    src = os.path.realpath(a.src_dir)
    out = os.path.realpath(a.out_dir)
    if out.endswith(os.path.join("public", "data")):
        raise SystemExit("refusing to write into public/data; use a sample dir")
    os.makedirs(out, exist_ok=True)
    applied_path = os.path.join(out, "applied.json")
    applied = json.load(open(applied_path)) if os.path.exists(applied_path) else {}
    if "museum" in applied:
        print("already applied (applied.json), nothing changed")
        return

    # copy the whole data set first, so the sample dir is complete; only cell_1_2 and meta/manifest change
    for fn in os.listdir(src):
        sp = os.path.join(src, fn)
        if os.path.isfile(sp):
            shutil.copy2(sp, os.path.join(out, fn))

    meta = json.load(open(os.path.join(src, "buildings_meta.json"), encoding="utf-8"))
    manifest = json.load(open(os.path.join(src, "manifest.json"), encoding="utf-8"))
    key = "1_2"
    R = np.fromfile(os.path.join(src, f"cell_{key}_r.bin"), "<f4").reshape(-1, 3, 9).copy()
    W = np.fromfile(os.path.join(src, f"cell_{key}_w.bin"), "<f4").reshape(-1, 3, 9).copy()
    log = ["# Музейный блок: кирпич, сланцевые крыши, окна, башня, стеклянный куб", ""]
    new_roofs = []
    tower = None
    for tail, role in ROLES:
        b = find(meta, tail)
        assert b["cell"] == key, (tail, b["cell"])
        wt = W[b["w0"]: b["w0"] + b["wn"]]
        r_old = R[b["r0"]: b["r0"] + b["rn"]].copy()
        # eave = top of this building's walls (the roof must sit on them; b["top"] can be above the walls)
        eave = float(wt[:, :, 1].max()) if len(wt) else float(b["top"])
        parts = footprint_parts(r_old)
        # walls: recolour the vertical faces (geometry unchanged)
        horiz = np.abs(wt[:, 0, 4]) < 0.25
        wt[horiz, :, 6:9] = GLASS_CUBE if role == "cube" else BRICK
        # old roof: collapse to zero area
        for i in range(b["r0"], b["r0"] + b["rn"]):
            R[i, 1] = R[i, 0]; R[i, 2] = R[i, 0]
        new = []
        cen_w = wt[:, :, [0, 2]].mean(1) if len(wt) else np.zeros((0, 2))
        def part_eave(poly):
            """Eave of one footprint part: top of the walls whose centre lies on that part (fallback: building eave)."""
            if not len(cen_w):
                return eave
            from shapely.geometry import Point as _P
            ins = np.array([poly.buffer(1.0).contains(_P(c[0], c[1])) for c in cen_w])
            if not ins.any():
                return eave
            pe_ = float(wt[ins][:, :, 1].max())
            return pe_ if pe_ >= 0.75 * eave else eave   # a part whose walls are far lower is a mis-assigned footprint
        for poly in parts:
            pe = part_eave(poly)
            if role == "cube":
                new.append(hip_roof(poly, pe, GLASS_CUBE_ROOF, slope=0.0))
                continue
            if role == "ring":
                ext = np.array(poly.exterior.coords)
                near = ext[np.hypot(ext[:, 0] - TOWER_XZ[0], ext[:, 1] - TOWER_XZ[1]) < 14.0]
                if len(near) >= 8:
                    cx, cz, rr, res = circle_fit(near)
                    if 3.0 < rr < 12.0 and res < 0.6:
                        tower = (cx, cz, rr, res)
                        disk = Point(cx, cz).buffer(rr, 48)
                        if poly.intersects(disk):
                            q = poly.difference(disk).buffer(0)
                            if isinstance(q, MultiPolygon):
                                q = max(q.geoms, key=lambda g: g.area)
                            poly = q
            new.append(hip_roof(poly, pe, SLATE))
            new.append(dormers(poly, pe))
        if role == "ring" and tower:
            cx, cz, rr, _ = tower
            # top of the tower walls only (triangles whose centre is within the tower radius + 1.5 m)
            cen = wt[:, :, [0, 2]].mean(1)
            on_tower = np.hypot(cen[:, 0] - cx, cen[:, 1] - cz) < rr + 1.5
            wall_top = float(wt[on_tower][:, :, 1].max()) if on_tower.any() else b["top"]
            new.append(cone(cx, cz, rr * 1.04, wall_top - 0.2, wall_top + rr * 1.1, CONE))
        newR = np.concatenate([x for x in new if len(x)]).astype(np.float32).reshape(-1, 3, 9)
        # windows on the brick walls (cube excluded)
        if role != "cube":
            add = wall_windows(wt, b["base"] + 0.8, eave - 0.8, 1.3, 3.2, 3.6, 4.6, GLASS_DARK)
            if len(add):
                W = np.concatenate([W, add])
        else:
            add = np.zeros((0, 3, 9), np.float32)
        new_roofs.append((b, newR))
        log.append(f"- {b['id'][-10:]} ({role}): стены {'стекло' if role == 'cube' else 'кирпич'}, "
                   f"старая крыша {b['rn']} тр. схлопнута, новая {len(newR)} тр., окна +{len(add)} тр.")
    # append the new roofs and point the meta ranges at them
    for b, newR in new_roofs:
        start = len(R)
        R = np.concatenate([R, newR]) if len(newR) else R
        b["r0"], b["rn"] = start, len(newR)
    if tower:
        log.append(f"- башня: круг центр ({tower[0]:.1f}, {tower[1]:.1f}), радиус {tower[2]:.2f} м, отклонение {tower[3]:.2f} м, конус")
    else:
        log.append("- башня: круг не найден, конуса нет")
    manifest["cells"][key]["r"] = write_cell(out, key, "r", R)
    manifest["cells"][key]["w"] = write_cell(out, key, "w", W)
    write_cell_w = None
    json.dump(meta, open(os.path.join(out, "buildings_meta.json"), "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(manifest, open(os.path.join(out, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False)
    applied["museum"] = [key]
    json.dump(applied, open(applied_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if a.log:
        os.makedirs(os.path.dirname(os.path.abspath(a.log)), exist_ok=True)
        open(a.log, "w", encoding="utf-8").write("\n".join(log) + "\n")
    print("\n".join(log))


if __name__ == "__main__":
    main()
