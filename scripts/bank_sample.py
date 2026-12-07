"""Singel banks: grass slope from the water up to the old ground, tiled along the Singel ring.

Owner rules for the Singel (approved 2026-12-03, "делай остальное"):
  - lip 0.30 m above the rendered water (NAP 0.8),
  - the ground rises from the lip to the old ground over BANK_W = 12 m (smoothstep: flat at both ends),
  - roads and paths stay flat at their level. The slope starts 1 m from the road edge (or building bbox)
    toward the water, on the grass strip; where that strip is narrower than MIN_STRIP = 3 m there is
    no slope (the quay wall stays),
  - the former prison block with a 12 m margin keeps its old ground (steep wall),
  - bridges: the old ground within BRIDGE_KEEP = 4 m of a bridge deck (abutments stay on ground),
  - brick paving under the trees along the prison quay (--paving, appended to streets.bin).

bank = LIP + (G - LIP) * s, G = old ground (data/ground.bin); s = smoothstep(dW / (dW + w)), where
dW = distance to the rendered water of the Singel band and w = distance to the setback line
(obstacle distance - SETBACK). s = 1 on the setback line (old ground), s = 0 at the water (lip).

Tiles: CELL = 200 m squares that meet the Singel band; each patch covers its tile plus PAD = 40 m, so
neighbouring patches overlap. water.py blends overlapping patches by the distance to their edges, and
each patch tapers to the old ground at its own edge, so the ground stays continuous.

Writes (public/data):
  bank.json             patch list: id, x0, z0, cell, nx, nz, file, zone_file, tile
  bank_<id>.bin         float32, rows = z, 1 m cells, scene coordinates (x, z)
  bank_zone_<id>.bin    uint8: 2 = slope zone, 1 = ring of RING m around it, 0 = elsewhere

Run order (project venv, from the repo root):
  python3 scripts/bank_sample.py            # patches (needs water.bin, ground.bin, buildings_meta, bridges.bin)
  python3 scripts/water.py                  # reads the patches: blended ground, finer triangles in the zone
  python3 scripts/bank_sample.py --trees    # trees on the bank move with the ground
  python3 scripts/bank_sample.py --paving   # brick paving under the prison-quay trees (streets.bin)
  python3 scripts/seat_buildings.py --all --maxd=3
"""
import json, os, sys
import numpy as np
from shapely.geometry import Polygon, Point, box
from shapely.ops import unary_union
from shapely import contains_xy, dwithin, distance, points, delaunay_triangles, MultiPoint, segmentize

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "public", "data")
CELL = 200.0                    # tile size, m
PAD = 40.0                      # patch overlap beyond the tile, m
GRID = 1.0                      # patch cell, m
BAND = 35.0                     # water within this distance of the ring is the Singel
LIP_Z = 0.8                     # water NAP 0.5 + 0.30 m lip
BANK_W = 12.0                   # m, slope width from the water edge
RING = 25.0                     # m, ring where triangles are split finer
SETBACK = 1.0                   # m, slope starts this far from a road edge or building bbox
MIN_STRIP = 3.0                 # m, narrower grass strip: no slope
BRIDGE_KEEP = 4.0               # m, old ground around bridge decks
PRISON_ID = "NL.IMBAG.Pand.0344100000073654"
PRISON_MARGIN = 12.0            # m
TAPER = 20.0                    # m, slope fades to old ground at each patch edge


def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def load_surface(name):
    return np.fromfile(os.path.join(OUT, name + ".bin"), dtype=np.float32).reshape(-1, 3, 9)


def ring_geom():
    d = json.load(open(os.path.join(ROOT, "data", "processed", "singel_inner_edge_auto.geojson")))
    return Polygon(d["geometry"]["coordinates"][0])


# Oudegracht axis (RD, as in water.py) -> scene; its werf and banks are not part of the Singel
OUDE_RD = [(136778, 455600), (136748, 455720), (136714, 455826), (136703, 455881), (136659, 455957), (136612, 456050), (136560, 456150)]
OUDE_SCENE = [(x - 136680.0, -(y - 455680.0)) for x, y in OUDE_RD]


def singel_water(ring):
    a = load_surface("water")
    w = unary_union([Polygon([(float(v[0]), float(v[2])) for v in t]).buffer(0.01) for t in a])
    from shapely.geometry import LineString
    return w.intersection(ring.buffer(BAND)).difference(LineString(OUDE_SCENE).buffer(40.0))


def old_ground():
    g = json.load(open(os.path.join(OUT, "ground.json")))
    G = np.fromfile(os.path.join(OUT, "ground.bin"), dtype=np.float32).reshape(g["nz"], g["nx"]).astype(np.float64)
    return g, G


def bilin(A, gm, x, z):
    fx = np.clip((x - gm["x0"]) / gm["cell"], 0, gm["nx"] - 1.001); fz = np.clip((z - gm["z0"]) / gm["cell"], 0, gm["nz"] - 1.001)
    i = np.floor(fx).astype(int); j = np.floor(fz).astype(int); tx = fx - i; tz = fz - j
    return A[j, i] * (1 - tx) * (1 - tz) + A[j, i + 1] * tx * (1 - tz) + A[j + 1, i] * (1 - tx) * tz + A[j + 1, i + 1] * tx * tz


def tiles(band):
    x0, z0, x1, z1 = band.bounds
    out = []
    for cx in np.arange(np.floor(x0 / CELL) * CELL, x1, CELL):
        for cz in np.arange(np.floor(z0 / CELL) * CELL, z1, CELL):
            if box(cx, cz, cx + CELL, cz + CELL).intersects(band): out.append((float(cx), float(cz)))
    return out


def build():
    ring = ring_geom()
    band = singel_water(ring)
    g, G = old_ground()
    m = json.load(open(os.path.join(OUT, "buildings_meta.json")))
    p = [b for b in m if b["id"] == PRISON_ID][0]
    bboxes = unary_union([box(b["minx"], b["minz"], b["maxx"], b["maxz"]) for b in m])
    br = load_surface("bridges")
    bridge_xy = unary_union([Polygon([(float(v[0]), float(v[2])) for v in t]).buffer(0.01) for t in br]).buffer(BRIDGE_KEEP)
    road = unary_union([Polygon([(float(v[0]), float(v[2])) for v in t]).buffer(0.01) for t in load_surface("streets")])
    meta = []
    for k, (cx, cz) in enumerate(tiles(band)):
        ex0, ez0 = cx - PAD, cz - PAD
        nx = int(round((CELL + 2 * PAD) / GRID)) + 1; nz = nx
        xs = ex0 + np.arange(nx) * GRID; zs = ez0 + np.arange(nz) * GRID
        X, Z = np.meshgrid(xs, zs)
        P = points(X.ravel(), Z.ravel())
        Gg = bilin(G, g, X, Z)
        wl = band.intersection(box(ex0 - BANK_W - RING, ez0 - BANK_W - RING, ex0 + CELL + 2 * PAD + BANK_W + RING, ez0 + CELL + 2 * PAD + BANK_W + RING))
        inside = contains_xy(wl, X.ravel(), Z.ravel()).reshape(X.shape) if not wl.is_empty else np.zeros(X.shape, bool)
        near = dwithin(wl, P, BANK_W + RING).reshape(X.shape) if not wl.is_empty else np.zeros(X.shape, bool)
        dist = np.full(X.shape, np.inf)
        idx = np.nonzero(near.ravel() & ~inside.ravel())[0]
        if len(idx) and not wl.is_empty: dist.ravel()[idx] = distance(wl.boundary, P[idx])
        land = ~inside
        exempt = (X >= p["minx"] - PRISON_MARGIN) & (X <= p["maxx"] + PRISON_MARGIN) & (Z >= p["minz"] - PRISON_MARGIN) & (Z <= p["maxz"] + PRISON_MARGIN)
        exempt |= contains_xy(bridge_xy, X.ravel(), Z.ravel()).reshape(X.shape)
        slope = land & (dist < BANK_W) & ~exempt
        s = smooth(dist / BANK_W)
        # obstacles: road/path surfaces (streets.bin, drawn flat) and building bboxes
        dO = np.full(X.shape, 99.0)
        sel = np.nonzero(slope.ravel())[0]
        if len(sel):
            dO.ravel()[sel] = np.minimum(distance(road, P[sel]) if not road.is_empty else 99.0,
                                          distance(bboxes, P[sel]))
        dO = np.minimum(dO, 99.0)
        w = np.maximum(dO - SETBACK, 0.0)
        L = w + dist
        s_strip = smooth(dist / np.maximum(L, 1e-6))
        s_free = smooth(dist / BANK_W)                       # no obstacle near: plain rise over BANK_W
        s = np.where(dO >= 50.0, s_free, s_strip)
        slope = slope & (dO >= SETBACK) & ((dO >= 50.0) | (L >= MIN_STRIP))
        bank = np.where(slope, LIP_Z + (Gg - LIP_Z) * s, Gg)
        bank = np.where(inside & ~exempt, LIP_Z, bank)
        edge = np.minimum.reduce([X - ex0, ex0 + (nx - 1) * GRID - X, Z - ez0, ez0 + (nz - 1) * GRID - Z])
        bank = Gg + (bank - Gg) * smooth(edge / TAPER)
        zone = np.zeros(X.shape, np.uint8)
        zone[slope] = 2
        zone[(zone == 0) & land & (dist < BANK_W + RING)] = 1
        bank.astype(np.float32).tofile(os.path.join(OUT, f"bank_{k}.bin"))
        zone.tofile(os.path.join(OUT, f"bank_zone_{k}.bin"))
        meta.append({"id": k, "x0": round(ex0, 3), "z0": round(ez0, 3), "cell": GRID, "nx": nx, "nz": nz,
                     "file": f"bank_{k}.bin", "zone_file": f"bank_zone_{k}.bin", "tile": [cx, cz],
                     "zone_cells": int((zone == 2).sum())})
    keep = {q["file"] for q in meta} | {q["zone_file"] for q in meta}
    for f in os.listdir(OUT):
        if f.startswith("bank_") and f.endswith(".bin") and f not in keep: os.remove(os.path.join(OUT, f))
    json.dump({"lip_z": LIP_Z, "bank_w": BANK_W, "ring": RING, "setback": SETBACK, "bridge_keep": BRIDGE_KEEP,
               "taper": TAPER, "tile": CELL, "pad": PAD, "prison_id": PRISON_ID, "patches": meta,
               "source": "rendered water.bin (Singel band); old ground data/ground.bin; buildings_meta bboxes; bridges.bin"},
              open(os.path.join(OUT, "bank.json"), "w"))
    print("patches", len(meta), "zone cells", sum(q["zone_cells"] for q in meta))


def patches():
    bj = json.load(open(os.path.join(OUT, "bank.json")))
    out = []
    for q in bj["patches"]:
        B = np.fromfile(os.path.join(OUT, q["file"]), dtype=np.float32).reshape(q["nz"], q["nx"]).astype(np.float64)
        out.append((q, B))
    return bj, out


def bank_value(x, z, pats):
    """blended bank height at scene points; NaN where no patch covers them"""
    x = np.asarray(x, float); z = np.asarray(z, float)
    num = np.zeros(x.shape); den = np.zeros(x.shape)
    for q, B in pats:
        fx = (x - q["x0"]) / q["cell"]; fz = (z - q["z0"]) / q["cell"]
        ins = (fx >= 0) & (fx <= q["nx"] - 1.001) & (fz >= 0) & (fz <= q["nz"] - 1.001)
        if not np.any(ins): continue
        v = bilin(B, {"x0": q["x0"], "z0": q["z0"], "cell": q["cell"], "nx": q["nx"], "nz": q["nz"]}, x, z)
        ed = np.minimum.reduce([fx, q["nx"] - 1 - fx, fz, q["nz"] - 1 - fz]) * q["cell"]
        w = np.where(ins, smooth(ed / PAD), 0.0)
        num += w * v; den += w
    return np.where(den > 1e-9, num / np.maximum(den, 1e-9), np.nan)


def trees_pass():
    bj, pats = patches()
    t = json.load(open(os.path.join(OUT, "trees.json")))
    g, G = old_ground()
    x = np.array([tr["x"] for tr in t]); z = np.array([tr["z"] for tr in t])
    bnk = bank_value(x, z, pats); gold = bilin(G, g, x, z)
    n = 0
    for i, tr in enumerate(t):
        if np.isnan(bnk[i]) or abs(tr["y"] - gold[i]) > 0.2 or abs(bnk[i] - gold[i]) < 1e-3: continue  # seated on the old ground only
        tr["y"] = round(float(bnk[i] + (tr["y"] - gold[i])), 2); n += 1
    json.dump(t, open(os.path.join(OUT, "trees.json"), "w"))
    print("trees moved to the bank:", n)


def paving_pass():
    """Brick paving under the trees along the prison quay: crown disc (+0.5 m) on the land next to the
    Singel band, at the bank height + 0.02 m. Appended to streets.bin; the length before the append is kept
    in bank.json so a rerun replaces it instead of adding it again."""
    bj, pats = patches()
    ring = ring_geom(); band = singel_water(ring)
    p = [b for b in json.load(open(os.path.join(OUT, "buildings_meta.json"))) if b["id"] == PRISON_ID][0]
    t = json.load(open(os.path.join(OUT, "trees.json")))
    near = [tr for tr in t if p["minx"] - 25 <= tr["x"] <= p["maxx"] + 25 and p["minz"] - 25 <= tr["z"] <= p["maxz"] + 25]
    tb = band.buffer(BANK_W)
    sel = [tr for tr in near if tb.distance(Point(tr["x"], tr["z"])) < 1.0]
    discs = [Point(tr["x"], tr["z"]).buffer(tr.get("r", 1.5) + 0.5, resolution=8) for tr in sel]
    # restore streets.bin to the state before an earlier paving run
    path = os.path.join(OUT, "streets.bin")
    base = bj.get("streets_base_floats")
    if base is None:
        base = os.path.getsize(path) // 4
        bj["streets_base_floats"] = base
        json.dump(bj, open(os.path.join(OUT, "bank.json"), "w"))
    os.truncate(path, base * 4)
    if not discs:
        print("paving: no trees by the prison quay"); return
    area = unary_union(discs).difference(band.buffer(0.3))   # land only, not on the water
    tris = []
    for pg in getattr(area, "geoms", [area]):
        if pg.geom_type != "Polygon" or pg.area < 0.5: continue
        bnd = segmentize(pg.boundary, 1.0)
        bpts = np.array([c for ls in getattr(bnd, "geoms", [bnd]) for c in np.array(ls.coords)])
        x0, z0, x1, z1 = pg.bounds
        gx, gz = np.meshgrid(np.arange(x0, x1 + 1, 1.0), np.arange(z0, z1 + 1, 1.0))
        gp = np.c_[gx.ravel(), gz.ravel()]
        gp = gp[contains_xy(pg, gp[:, 0], gp[:, 1])]
        T = delaunay_triangles(MultiPoint(np.vstack([bpts, gp])))
        for tri in getattr(T, "geoms", [T]):
            c = np.array(tri.exterior.coords)[:3]
            if pg.contains(Point(c.mean(0))): tris.append(c)
    if not tris:
        print("paving: no triangles"); return
    V = np.array(tris)                                    # (N, 3, 2) scene x, z
    g, G = old_ground()
    zb = bilin(G, g, V[..., 0], V[..., 1]) + 0.02        # paving stays flat, as roads do
    col = (0.700, 0.330, 0.280)                           # brick, as in water.py
    rows = np.zeros((V.shape[0], 3, 9), np.float32)
    rows[..., 0] = V[..., 0]; rows[..., 1] = zb; rows[..., 2] = V[..., 1]
    rows[..., 4] = 1.0; rows[..., 6:9] = col
    with open(path, "ab") as f: rows.tofile(f)
    print("paving triangles", V.shape[0], "under", len(sel), "trees")


if __name__ == "__main__":
    if "--trees" in sys.argv: trees_pass()
    elif "--paving" in sys.argv: paving_pass()
    else: build()
