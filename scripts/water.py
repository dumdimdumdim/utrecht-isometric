#!/usr/bin/env python3
"""Regenerate WATER / TERRAIN / BRIDGE / STREETS / GREEN surfaces from BGT with a
SYSTEMATIC water-network topology (r9), fixing the defects the user still sees:
dry isthmuses under/between bridges, ground/greenery painted over water, floating
or ring-shaped decks, isolated puddles in plazas, and canal cut-offs at the
boundary edges.

Doctrine of continuity:
  1. Rendered water = union(BGT water, gap-fill along canal axes). Every bridge
     deck gets a canal-width connector that reaches the real water on BOTH sides
     (ray-cast), so water runs continuously UNDER bridges and road crossings.
     Small collinear culvert gaps are closed automatically; the big NW bend, the
     north arm and the west Catharijnesingel station culvert get explicit axes.
  2. streets / green / terrain subtract the RENDERED water footprint everywhere
     (decks sit ABOVE water and cover it visually — that is intended). So
     green/streets/terrain ∩ water == 0 outside the deck platforms.
  3. Isolated water clots not connected to the network and not reaching the
     boundary are removed (no puddle-with-a-tree in a plaza).
  4. Decks are solidified (interior rings dropped), trimmed to their water core
     when over-wide, extended so their ends meet the bank (+0.3 m), and dropped
     when they lie over dry land (wet < 0.3 after flooding).
  5. Every layer is clipped by the SAME boundary polygon; water reaches the edge.
  6. Pilot wharf banks are re-measured against the rendered water footprint so
     banks / terrain / water share one edge (fixes the ragged west-of-station edge).

Surface mesh logic (colours, levels, triangulation, wharf corridor) replicates
scripts/process.py exactly so the load-time recolor in src/loader.js still matches.
Writes ONLY: water.bin, terrain.bin, bridges.bin, streets.bin, green.bin,
bridge_report.json and pilot.json (banks/centerline only).
Run: python scripts/water.py
"""
import json, os, math, hashlib
import numpy as np
import mapbox_earcut as earcut
from shapely.geometry import shape, Polygon, MultiPolygon, Point, box, LineString, MultiPoint, mapping
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from shapely import prepared

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROC = os.path.join(ROOT, "data", "processed")
OUT = os.environ.get("WATER_OUT") or os.path.join(ROOT, "public", "data"); os.makedirs(OUT, exist_ok=True)   # WATER_OUT: sample runs, keeps public/data untouched
RAW = os.path.join(ROOT, "data", "raw")
RAW = "/Users/Kos/projects/utrecht isometric map/utrecht-isometric/data/raw"   # temp copy: project raw data
if not os.path.isdir(os.path.join(RAW, "bgt")):
    cand = os.path.join(os.path.dirname(ROOT), "utrecht-isometric", "data", "raw")
    if os.path.isdir(os.path.join(cand, "bgt")): RAW = cand
OX, OY, OZ = 136680.0, 455680.0, 0.0
GROUND_Z = 3.0; WATER_Z = 1.3 - 0.5   # pin fixes: water 0.5 m below the werf top (WHARF_Z 1.3) = NAP 0.8

def hseed(s): return int(hashlib.md5(s.encode()).hexdigest()[:8], 16)

class Mesh:
    def __init__(self): self.v = []
    def add(self, tris, n, col):
        for t in tris:
            for p in t:
                self.v.extend([float(p[0]), float(p[1]), float(p[2]),
                               float(n[0]), float(n[1]), float(n[2]), col[0], col[1], col[2]])
    def write(self, path, drop_degenerate=False):
        a = np.array(self.v, dtype=np.float32).reshape(-1, 27)
        if not drop_degenerate: a.tofile(path); return a.size // 9
        # drop degenerate (zero-area) triangles: they carry no surface and confuse
        # point-in-triangle tests (r13 street opening can leave collapsed slivers)
        p0, p1, p2 = a[:, 0:3], a[:, 9:12], a[:, 18:21]
        a = a[np.linalg.norm(np.cross(p1 - p0, p2 - p0), axis=1) > 1e-6]
        a.tofile(path); return a.size // 9

def to_scene(pts_rd):
    out = np.empty_like(pts_rd)
    out[:, 0] = pts_rd[:, 0] - OX; out[:, 1] = pts_rd[:, 2] - OZ; out[:, 2] = -(pts_rd[:, 1] - OY)
    return out

B = shape(json.load(open(os.path.join(PROC, "boundary.geojson")))['geometry'])

# ---------- round 2 (item 3): street-level ground height field (scripts/ground_field.py) ----------
GROUND_FIELD = None
_gj = os.path.join(OUT, "ground.json")
if os.path.exists(_gj):
    _gm = json.load(open(_gj))
    GROUND_FIELD = (_gm, np.fromfile(os.path.join(OUT, "ground.bin"), dtype=np.float32).reshape(_gm["nz"], _gm["nx"]))
# ---------- sample: Singel bank by the prison (scripts/bank_sample.py) ----------
# ---------- Singel banks (scripts/bank_sample.py) ----------
# bank.json lists patches: bank_<id>.bin (ground, 1 m cells) and bank_zone_<id>.bin (2 = slope zone,
# 1 = ring around it). Overlapping patches are blended by the distance to their edges; outside all
# patches the old ground field (ground.bin) is used.
PAD_BLEND = 40.0
BANK = []
_bj = os.path.join(OUT, "bank.json")
if GROUND_FIELD is not None and os.path.exists(_bj):
    _bm = json.load(open(_bj))
    for _q in _bm["patches"]:
        BANK.append((_q,
                     np.fromfile(os.path.join(OUT, _q["file"]), dtype=np.float32).reshape(_q["nz"], _q["nx"]),
                     np.fromfile(os.path.join(OUT, _q["zone_file"]), dtype=np.uint8).reshape(_q["nz"], _q["nx"])))
def _smooth01(t):
    t = np.clip(t, 0.0, 1.0); return t * t * (3.0 - 2.0 * t)
def _bank_blend(x, z):
    """blended bank height (NaN where no patch covers the point) and the highest zone code (0..2)"""
    x = np.asarray(x, dtype=np.float64); z = np.asarray(z, dtype=np.float64)
    num = np.zeros(x.shape); den = np.zeros(x.shape); zc = np.zeros(x.shape, dtype=np.int8)
    for q, B, Zn in BANK:
        fx = (x - q["x0"]) / q["cell"]; fz = (z - q["z0"]) / q["cell"]
        ins = (fx >= 0) & (fx <= q["nx"] - 1.001) & (fz >= 0) & (fz <= q["nz"] - 1.001)
        if not np.any(ins): continue
        bx = np.clip(fx, 0, q["nx"] - 1.001); bz = np.clip(fz, 0, q["nz"] - 1.001)
        bi = np.floor(bx).astype(int); bj_ = np.floor(bz).astype(int); ux = bx - bi; uz = bz - bj_
        v = B[bj_, bi] * (1 - ux) * (1 - uz) + B[bj_, bi + 1] * ux * (1 - uz) + B[bj_ + 1, bi] * (1 - ux) * uz + B[bj_ + 1, bi + 1] * ux * uz
        ed = np.minimum.reduce([fx, q["nx"] - 1 - fx, fz, q["nz"] - 1 - fz]) * q["cell"]
        w = np.where(ins, _smooth01(ed / PAD_BLEND), 0.0)
        num += w * v; den += w
        ii = np.clip(np.round(bx).astype(int), 0, q["nx"] - 1); jj = np.clip(np.round(bz).astype(int), 0, q["nz"] - 1)
        zc = np.where(ins, np.maximum(zc, Zn[jj, ii]), zc)
    bank = np.where(den > 1e-9, num / np.maximum(den, 1e-9), np.nan)
    return bank, zc
def gz(x_rd, y_rd):
    """ground height (NAP) at RD points (arrays ok); GROUND_Z when no field"""
    x = np.asarray(x_rd, dtype=np.float64) - OX; z = -(np.asarray(y_rd, dtype=np.float64) - OY)
    if GROUND_FIELD is None: return np.full(np.shape(x), GROUND_Z)
    g, G = GROUND_FIELD
    fx = np.clip((x - g["x0"]) / g["cell"], 0, g["nx"] - 1.001); fz = np.clip((z - g["z0"]) / g["cell"], 0, g["nz"] - 1.001)
    i0 = np.floor(fx).astype(int); j0 = np.floor(fz).astype(int); tx = fx - i0; tz = fz - j0
    base = (G[j0, i0] * (1 - tx) * (1 - tz) + G[j0, i0 + 1] * tx * (1 - tz) + G[j0 + 1, i0] * (1 - tx) * tz + G[j0 + 1, i0 + 1] * tx * tz)
    if not BANK: return base
    bank, _ = _bank_blend(x, z)
    return np.where(np.isnan(bank), base, bank)
def grid_pieces(g, cell=24.0):
    """cut a polygon into pieces no larger than one grid cell, so draped triangles stay small"""
    import shapely
    x0, y0, x1, y1 = g.bounds
    xs = np.arange(np.floor(x0 / cell) * cell, x1 + cell, cell); ys = np.arange(np.floor(y0 / cell) * cell, y1 + cell, cell)
    boxes = [box(x, y, x + cell, y + cell) for x in xs[:-1] for y in ys[:-1]]
    if len(boxes) <= 1: return [g]
    out = []
    for q in shapely.intersection(np.array(boxes, dtype=object), g):
        if q.is_empty: continue
        for c in getattr(q, 'geoms', [q]):
            if c.geom_type == 'Polygon' and c.area > 0.01: out.append(c)
    return out
def drape(tris_rd, off, maxe=40.0):
    """split triangles (N,3,3 RD) until every edge <= maxe, then set z = ground + off"""
    T = np.asarray(tris_rd, dtype=np.float64)[:, :, :2]
    for _ in range(16):
        e = np.stack([np.linalg.norm(T[:, 1] - T[:, 0], axis=1), np.linalg.norm(T[:, 2] - T[:, 1], axis=1), np.linalg.norm(T[:, 0] - T[:, 2], axis=1)], 1)
        lim = np.full(len(T), maxe)
        if BANK and len(T):
            # Singel bank: split to ~2.5 m in the slope zone and ~8 m in its ring, so the slope is followed
            P = np.concatenate([T, T.mean(1, keepdims=True)], 1)
            _, zc = _bank_blend(P[..., 0] - OX, -(P[..., 1] - OY))
            lim = np.where((zc == 2).any(1), 2.5, np.where((zc > 0).any(1), 8.0, maxe))
        big = e.max(1) > lim
        if not big.any(): break
        keep = T[~big]; S = T[big]; k = e[big].argmax(1)
        S = np.stack([np.roll(S[i], -k[i], axis=0) for i in range(len(S))]) if len(S) else S   # longest edge = v0->v1
        mid = (S[:, 0] + S[:, 1]) / 2
        A = np.stack([S[:, 0], mid, S[:, 2]], 1); Bq = np.stack([mid, S[:, 1], S[:, 2]], 1)
        T = np.concatenate([keep, A, Bq])
    z = gz(T[:, :, 0], T[:, :, 1]) + off
    return np.concatenate([T, z[:, :, None]], 2)

def load_layer(name):
    p = os.path.join(RAW, "bgt", name + ".geojson")
    if not os.path.exists(p): return []
    gj = json.load(open(p)); out = []
    # r13: the PDOK OGC download holds EVERY version of each object. Keep only the
    # newest version per lokaal_id, and only if it is still current (no
    # eind_registratie); retired versions drew old roads/water/green on top of the
    # current ones (z-fighting patches, roads in canals, phantom water).
    best = {}
    for f in gj['features']:
        pr = f.get('properties', {})
        lid = pr.get('lokaal_id') or id(f)
        key = (pr.get('tijdstip_registratie') or '', pr.get('lv_publicatiedatum') or '')
        if lid not in best or key > best[lid][0]: best[lid] = (key, f)
    for _, f in best.values():
        if f.get('properties', {}).get('eind_registratie'): continue
        g = shape(f['geometry'])
        if g.is_empty: continue
        if not g.is_valid: g = g.buffer(0)
        out.append((g, f.get('properties', {})))
    return out

def poly_tris(g):
    rings = []
    polys = g.geoms if g.geom_type == 'MultiPolygon' else [g]
    for pg in polys:
        if pg.geom_type != 'Polygon': continue
        ext = np.array(pg.exterior.coords)
        rings.append((ext, [np.array(h.coords) for h in pg.interiors]))
    return rings

def surface_mesh(layers, z, color, color2=None, clip=True, simp=0.4, minarea=2.0, drape_off=None):
    m = Mesh()
    for g, props in layers:
        if clip:
            try: g = g.intersection(B)
            except Exception: pass
        if g.is_empty: continue
        if simp > 0:
            try: g = g.simplify(simp, preserve_topology=True)
            except Exception: pass
        if g.area < minarea: continue
        if drape_off is not None and GROUND_FIELD is not None:
            _pcs = grid_pieces(g); g = MultiPolygon(_pcs) if len(_pcs) > 1 else g
        for ext, holes in poly_tris(g):
            flat = ext[:, :2].astype(np.float64)
            verts = [flat]; ringlens = [len(flat)]
            for h in holes:
                hh = h[:, :2].astype(np.float64); verts.append(hh); ringlens.append(len(hh))
            allv2d = np.vstack(verts).astype(np.float64)
            rings = np.cumsum(ringlens).astype(np.uint32)   # earcut cumulative ring ends
            try: idx = np.array(earcut.triangulate_float64(allv2d, rings), dtype=np.int32).reshape(-1, 3)
            except Exception: continue
            allpts = np.column_stack([allv2d[:, 0], allv2d[:, 1], np.full(len(allv2d), z)])
            tris = allpts[idx]; n = np.array([0, 1, 0])
            if drape_off is not None and GROUND_FIELD is not None: tris = drape(tris, drape_off)
            ts = to_scene(tris.reshape(-1, 3)).reshape(-1, 3, 3)
            col = color
            if color2 and (hseed(props.get('lokaal_id', 'x')) % 5 == 0): col = color2
            m.add(ts, n, col)
    return m

def layer_footprint(layers, clip=True, simp=0.4, minarea=2.0):
    polys = []
    for g, _props in layers:
        if clip:
            try: g = g.intersection(B)
            except Exception: pass
        if g.is_empty: continue
        if simp > 0:
            try: g = g.simplify(simp, preserve_topology=True)
            except Exception: pass
        if g.area < minarea: continue
        polys.append(g)
    return unary_union(polys) if polys else None

def comps(g):
    if g is None or g.is_empty: return []
    if g.geom_type == 'Polygon': return [g]
    if g.geom_type == 'MultiPolygon': return list(g.geoms)
    return []

def solidify(g):
    """Drop interior rings so a deck renders as a SOLID slab, never a frame."""
    out = []
    for pg in comps(g):
        if pg.geom_type == 'Polygon' and len(pg.interiors) > 0:
            out.append(Polygon(pg.exterior))
        else:
            out.append(pg)
    if not out: return g
    return out[0] if len(out) == 1 else unary_union(out)

def oriented_box(cx, cy, ux, uy, length, width):
    vx, vy = -uy, ux
    hl, hw = length / 2.0, width / 2.0
    pts = [(cx + ux*hl + vx*hw, cy + uy*hl + vy*hw),
           (cx + ux*hl - vx*hw, cy + uy*hl - vy*hw),
           (cx - ux*hl - vx*hw, cy - uy*hl - vy*hw),
           (cx - ux*hl + vx*hw, cy - uy*hl + vy*hw)]
    return Polygon(pts)

def rd_line(scene_pts):
    return LineString([(x + OX, -z + OY) for x, z in scene_pts])

# ---------- water union (replicate process.py: ALL versions, area>5, unclipped) ----------
_wlayers = load_layer("waterdeel") + load_layer("ondersteunendwaterdeel")
_wpolys = [g for g, _p in _wlayers if not g.is_empty and g.area > 5]
WATER_UNION = unary_union(_wpolys) if _wpolys else None
_pilot_axis_rd = LineString([(136714, 455826), (136703, 455881), (136659, 455957)])
_pilot_corridor_rd = _pilot_axis_rd.buffer(5.5, resolution=8)
# r13: the straight 5.5 m corridor along the pilot axis is NOT unioned into the water any
# more. Where the real Oudegracht bends (Lijnmarktbrug -> Stadhuisbrug) it added ~625 m2 of
# fake water under the west-bank houses, so they appeared to stand in the canal.
PILOT_WATER = WATER_UNION if WATER_UNION is not None else _pilot_corridor_rd

# ---------- pilot reconciliation helpers (replicate process.py) ----------
OUDE_RD = [(136778, 455600), (136748, 455720), (136714, 455826), (136703, 455881),
           (136659, 455957), (136612, 456050), (136560, 456150)]
def _cr(p0, p1, p2, p3, t):
    t2, t3 = t * t, t * t * t
    return [0.5 * ((2 * p1[k]) + (-p0[k] + p2[k]) * t + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * t2
                   + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * t3) for k in range(2)]
def _smooth(pts, per=10):
    if len(pts) < 3: return [list(p) for p in pts]
    e = [pts[0]] + list(pts) + [pts[-1]]; out = []
    for i in range(len(pts) - 1):
        for j in range(per): out.append(_cr(e[i], e[i + 1], e[i + 2], e[i + 3], j / per))
    out.append(list(pts[-1])); return out
def _sample(pts, sp=1.6):
    cum = [0.0]
    for i in range(1, len(pts)): cum.append(cum[-1] + math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
    total = cum[-1]; n = max(2, int(total / sp)); out = []; j = 0
    for i in range(n + 1):
        s = total * i / n
        while j < len(cum) - 2 and cum[j + 1] < s: j += 1
        seg = cum[j + 1] - cum[j] or 1.0; t = (s - cum[j]) / seg
        a, b = pts[j], pts[j + 1]
        x = a[0] + (b[0] - a[0]) * t; z = a[1] + (b[1] - a[1]) * t
        dx, dz = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dz) or 1.0
        tx, tz = dx / L, dz / L
        out.append({"x": round(x, 2), "z": round(z, 2), "tx": round(tx, 4), "tz": round(tz, 4),
                    "nx": round(-tz, 4), "nz": round(tx, 4), "s": round(s, 2)})
    return out, total

# ---------- bridge cleanup ----------
def dedup_alive(layers):
    best = {}
    for g, p in layers:
        lid = p.get('lokaal_id'); key = (p.get('lv_publicatiedatum') or '', p.get('tijdstip_registratie') or '')
        if lid not in best or key > best[lid][2]: best[lid] = (g, p, key)
    return [(g, p) for g, p, k in best.values() if not p.get('eind_registratie')]

def span_axis(g):
    r = g.minimum_rotated_rectangle; cs = list(r.exterior.coords)
    edges = [(cs[i], cs[i + 1]) for i in range(4)]
    e = max(edges, key=lambda ab: math.hypot(ab[1][0] - ab[0][0], ab[1][1] - ab[0][1]))
    (x0, y0), (x1, y1) = e
    L0 = math.hypot(x1 - x0, y1 - y0) or 1.0
    ux, uy = (x1 - x0) / L0, (y1 - y0) / L0
    short = min(math.hypot(edges[i][1][0] - edges[i][0][0], edges[i][1][1] - edges[i][0][1]) for i in range(4))
    # use the deck's ACTUAL extent along the span direction (not the rotated-rect
    # corners, which overshoot the deck into land and deflate the wet fraction)
    c = g.centroid
    coords = []
    for pg in comps(g):
        if pg.geom_type == 'Polygon': coords.extend(pg.exterior.coords)
    ts = [(px - c.x) * ux + (py - c.y) * uy for px, py in coords]
    if ts:
        tmin, tmax = min(ts), max(ts)
        a = (c.x + ux * tmin, c.y + uy * tmin)
        b = (c.x + ux * tmax, c.y + uy * tmax)
        return a, b, (tmax - tmin) or L0, short
    return (x0, y0), (x1, y1), L0, short

_br_raw = load_layer("overbruggingsdeel")
_br_raw_n = len(json.load(open(os.path.join(RAW, "bgt", "overbruggingsdeel.geojson")))["features"])   # all versions, for the report
_br_alive = dedup_alive(_br_raw)
_sup_geoms = [g for g, p in _br_alive if p.get('type_overbruggingsdeel') in ('pijler', 'landhoofd', 'sloof')]
_sup_union = unary_union(_sup_geoms) if _sup_geoms else None
_lh_geoms = [g for g, p in _br_alive if p.get('type_overbruggingsdeel') == 'landhoofd']
_lh_union = unary_union(_lh_geoms) if _lh_geoms else None

candidates = []; dropped = []
for g, p in _br_alive:
    lid = p.get('lokaal_id'); typ = p.get('type_overbruggingsdeel'); hb = p.get('hoort_bij_typeoverbrugging')
    c = g.centroid; sc = (round(c.x - OX, 1), round(-(c.y - OY), 1))
    if typ != 'dek':
        dropped.append((lid, sc, 'support:' + str(typ))); continue
    if hb in ('viaduct', 'fly-over'):
        dropped.append((lid, sc, 'viaduct/fly-over')); continue
    gc = g.intersection(B)
    if gc.is_empty or gc.area < 8:
        dropped.append((lid, sc, 'outside-boundary')); continue
    a, b, L, short = span_axis(gc)
    wet = sum(1 for t in np.linspace(0.1, 0.9, 9)
              if PILOT_WATER.contains(Point(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)))
    if hb is None and wet == 0:
        dropped.append((lid, sc, 'unclassified deck over dry land')); continue
    if wet == 0 and L > 80:
        dropped.append((lid, sc, 'long deck over dry land (viaduct)')); continue
    has_sup = _sup_union is not None and _sup_union.distance(g) < 3.0
    real_wet = (gc.intersection(WATER_UNION).area / gc.area) if WATER_UNION is not None else 0.0
    # pin fixes (bridges): decks fully over water without BGT supports are real bridges
    # (pins 'where is the bridge', long covered stretch); only drop them when longer than 90 m
    if L > 90 and not p.get('brug_naam') and not has_sup and real_wet > 0.98:
        dropped.append((lid, sc, 'floating deck fully over water, no supports')); continue
    candidates.append((gc, p, a, b, L, short, has_sup))

# ---------- gap-fill connectors ----------
PREP_PILOT = prepared.prep(PILOT_WATER)

def ray_water(W, c, dx, dy, reach=80.0, step=1.5):
    """first point along ray from c that lies inside water W; returns (dist, point).
    W may be a prepared geometry for fast contains."""
    cont = W.contains
    d = step
    while d <= reach:
        pt = Point(c.x + dx * d, c.y + dy * d)
        if cont(pt): return d, pt
        d += step
    return None, None

def width_along(W, pt, dx, dy, reach=30.0):
    cont = W.contains
    wr = wl = 0.0
    d = 0.5
    while d <= reach:
        if not cont(Point(pt.x + dx * d, pt.y + dy * d)): wr = d; break
        d += 1.0
    d = 0.5
    while d <= reach:
        if not cont(Point(pt.x - dx * d, pt.y - dy * d)): wl = d; break
        d += 1.0
    return wl + wr

def deck_connector(gc, W):
    """Canal-width water connector under a deck, reaching real water on BOTH sides."""
    a, b, L, short = span_axis(gc)
    c = gc.centroid
    sx, sy = (b[0] - a[0]) / L, (b[1] - a[1]) / L   # span (across canal)
    fx, fy = -sy, sx                                # flow (along canal)
    dm, pm = ray_water(W, c, -fx, -fy)
    dp, pp = ray_water(W, c, fx, fy)
    if dm is None or dp is None:
        return None                                 # deck over dry land -> no fake flood
    w = min(width_along(W, pm, sx, sy), width_along(W, pp, sx, sy))
    # pin fixes (bridges): the connector is the canal itself under the deck, as wide as the
    # canal on both sides and with FLAT ends, so no round pools bulge out next to bridges
    hw = max(2.0, min(10.0, w / 2.0 if w > 0 else 4.0))
    return LineString([(pm.x, pm.y), (pp.x, pp.y)]).buffer(hw, cap_style=2, join_style=2)

# explicit canal axes for big culvert gaps (scene coords -> RD), traced through
# the real water polygons on both sides.
NW_CORRIDOR = rd_line([(-202, -306), (-168, -302), (-132, -296), (-100, -290),
                       (-68, -281), (-37, -274), (-8, -250)]).buffer(6.0, resolution=8)
# north arm: connect the diagonal singel arm to the network and out to the boundary
NORTH_CORRIDOR = rd_line([(-120, 985), (-60, 1045), (0, 1100), (60, 1145),
                          (120, 1195), (150, 1255)]).buffer(5.5, resolution=8)
# west Catharijnesingel: full diagonal arm west of the station, including the
# ~100 m dry station culvert (z -200..-100) and the split branches at z 150..250.
WEST_CORRIDOR = rd_line([(-725, -352), (-735, -325), (-770, -300), (-820, -275),
                         (-833, -250), (-838, -222), (-852, -175), (-865, -125),
                         (-870, -75), (-874, -40), (-872, -10), (-866, 15),
                         (-858, 40), (-848, 62), (-836, 82), (-818, 102),
                         (-796, 124), (-762, 148), (-738, 172), (-722, 198),
                         (-744, 224), (-790, 248), (-700, 274), (-655, 300),
                         (-642, 326), (-636, 352), (-616, 376), (-602, 402)]).buffer(6.0, resolution=8)
# outer parallel branch of the west singel (x ~ -857, z 150..250)
WEST_BRANCH = rd_line([(-857, 150), (-867, 175), (-873, 200), (-857, 225),
                       (-820, 248)]).buffer(5.0, resolution=8)
# east bridge chain (Oudegracht north/east arm): guarantee water under every deck
EAST_CHAIN = rd_line([(-168, -302), (-100.5, -290.2), (-20.7, -276.9), (22.7, -200.8),
                      (34.6, -145.6), (87.1, -13.1), (107.3, 75.3)]).buffer(5.0, resolution=8)
# Oudegracht south bend: pilot end -> west arm (fills the culvert notch at the junction)
SOUTH_BEND = rd_line([(-21, -277), (-60, -288), (-122, -300), (-180, -312),
                      (-207, -325), (-210, -360), (-205, -400)]).buffer(5.0, resolution=8)
# Oudegracht south arm continues SW to the boundary edge (no dry stub at the south edge)
SOUTH_ARM = rd_line([(-205, -400), (-220, -520), (-226, -600), (-229, -660),
                     (-239, -720), (-261, -800), (-296, -850), (-330, -900),
                     (-350, -950), (-362, -1000), (-368, -1031)]).buffer(5.0, resolution=8)

deck_corridors = []
conn_skipped = []
for gc, p, a, b, L, short, has_sup in candidates:
    con = deck_connector(gc, PREP_PILOT)
    if con is not None:
        deck_corridors.append(con)
    else:
        conn_skipped.append(p.get('lokaal_id'))

# pin fixes (quays, pin 347b4118 'no canal here for a long time'): the hand-drawn west
# corridor drew ~0.9 km of canal over dry land west of the station. Keep only the parts that
# lie on real (BGT) water; drop the dry pieces within 150 m of the pin.
_pin_station = Point(-762 + OX, OY + 311)
_wc_dry = WEST_CORRIDOR.difference(WATER_UNION.buffer(0.5))
_wc_drop = unary_union([p for p in comps(_wc_dry) if p.distance(_pin_station) < 150])
WEST_CORRIDOR_DROPPED_M2 = round(_wc_drop.area) if not _wc_drop.is_empty else 0
if not _wc_drop.is_empty: WEST_CORRIDOR = WEST_CORRIDOR.difference(_wc_drop.buffer(0.3))
print("west corridor: dropped dry canal m2", WEST_CORRIDOR_DROPPED_M2)
EXTRA_WATER = unary_union([NW_CORRIDOR, NORTH_CORRIDOR, WEST_CORRIDOR, WEST_BRANCH, EAST_CHAIN, SOUTH_BEND, SOUTH_ARM] + deck_corridors)
FINAL_WATER = PILOT_WATER.union(EXTRA_WATER)

# ---------- close small collinear culvert gaps automatically ----------
def long_axis(pg):
    r = pg.minimum_rotated_rectangle; cs = list(r.exterior.coords)
    edges = [(cs[i], cs[i + 1]) for i in range(4)]
    e = max(edges, key=lambda ab: math.hypot(ab[1][0] - ab[0][0], ab[1][1] - ab[0][1]))
    L = math.hypot(e[1][0] - e[0][0], e[1][1] - e[0][1]) or 1.0
    short = min(math.hypot(edges[i][1][0] - edges[i][0][0], edges[i][1][1] - edges[i][0][1]) for i in range(4))
    return ((e[1][0] - e[0][0]) / L, (e[1][1] - e[0][1]) / L), short

def close_small_gaps(W, maxgap=20.0):
    cs = comps(W)
    if len(cs) < 2: return W, 0
    axes = [long_axis(c) for c in cs]
    bnds = [c.bounds for c in cs]
    add = []; n = 0
    for i in range(len(cs)):
        bi = bnds[i]
        for j in range(i + 1, len(cs)):
            bj = bnds[j]
            # cheap bbox reject before expensive distance/nearest_points
            if (bi[0] - bj[2] > maxgap or bj[0] - bi[2] > maxgap or
                bi[1] - bj[3] > maxgap or bj[1] - bi[3] > maxgap):
                continue
            d = cs[i].distance(cs[j])
            if d <= 0 or d > maxgap: continue
            from shapely.ops import nearest_points
            p, q = nearest_points(cs[i], cs[j])
            seg = math.hypot(q.x - p.x, q.y - p.y) or 1.0
            ux, uy = (q.x - p.x) / seg, (q.y - p.y) / seg
            (ax_i, ay_i), w_i = axes[i]; (ax_j, ay_j), w_j = axes[j]
            # collinear canal segments (gap along the canal), NOT parallel canals
            if abs(ux * ax_i + uy * ay_i) < 0.55 or abs(ux * ax_j + uy * ay_j) < 0.55:
                continue
            hw = max(2.5, min(6.0, min(w_i, w_j) / 2.0))
            add.append(LineString([p, q]).buffer(hw, resolution=6)); n += 1
    if add:
        return W.union(unary_union(add)), n
    return W, 0

FINAL_WATER, n_closed = close_small_gaps(FINAL_WATER, maxgap=60.0)

# ---------- remove isolated puddles (not network, not boundary, small) ----------
def remove_puddles(W, minarea=600.0):
    cs = comps(W)
    if not cs: return W, []
    main = max(cs, key=lambda c: c.area)
    keep = [main]; removed = []
    for c in cs:
        if c is main: continue
        touches_edge = c.distance(B.boundary) < 1.0 or B.boundary.distance(c) < 1.0
        if c.area >= minarea or touches_edge:
            keep.append(c)
        else:
            cc = c.centroid
            removed.append({"scene": [round(cc.x - OX, 1), round(-(cc.y - OY), 1)],
                            "area_m2": round(c.area, 1)})
    return unary_union(keep), removed

FINAL_WATER, puddles_removed = remove_puddles(FINAL_WATER, minarea=1500.0)
# pin fixes (quays, pin 347b4118): leftover stub of the filled station canal
_fw = comps(FINAL_WATER); _main = max(_fw, key=lambda c: c.area)
_stub = [c for c in _fw if c is not _main and c.area < 2000 and c.distance(_pin_station) < 150]
if _stub: FINAL_WATER = unary_union([c for c in _fw if all(c is not x for x in _stub)]); print("station canal stub removed m2", round(sum(c.area for c in _stub)))
print("FINAL_WATER comps:", [(round(c.area), round(c.centroid.x - OX), round(-(c.centroid.y - OY))) for c in comps(FINAL_WATER)])
PREP_WATER = prepared.prep(FINAL_WATER)
FINAL_BUF2 = FINAL_WATER.buffer(2.0)   # precomputed once (deck trim/core)
FINAL_BUF05 = FINAL_WATER.buffer(0.5)  # tighter core for stubborn low-wet decks

def water_frac(a, b, W=None):
    W = W if W is not None else PREP_WATER
    return sum(1 for t in np.linspace(0.1, 0.9, 9)
               if W.contains(Point(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))) / 9.0

# ---------- deck re-evaluation: solidify / trim / extend / drop ----------
def extend_ends(gc, W):
    a, b, L, short = span_axis(gc)
    c = gc.centroid
    sx, sy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    # water edge distances along span both sides
    dm, _ = ray_water(W, c, -sx, -sy, reach=60.0, step=0.5)
    dp, _ = ray_water(W, c, sx, sy, reach=60.0, step=0.5)
    if dm is None or dp is None:
        return gc
    # deck extent along span line
    line = LineString([(c.x - sx * (L + 40), c.y - sy * (L + 40)),
                       (c.x + sx * (L + 40), c.y + sy * (L + 40))])
    it = gc.intersection(line)
    pts = list(it.geoms) if it.geom_type in ('MultiPoint', 'GeometryCollection') else [it]
    ts = []
    for g in pts:
        if g.geom_type == 'Point': ts.append((g.x - c.x) * sx + (g.y - c.y) * sy)
        elif g.geom_type == 'LineString':
            for co in g.coords: ts.append((co[0] - c.x) * sx + (co[1] - c.y) * sy)
    if not ts: return gc
    tmin, tmax = min(ts), max(ts)
    target_min = min(tmin, -dm - 0.3); target_max = max(tmax, dp + 0.3)
    if target_min >= tmin - 0.3 and target_max <= tmax + 0.3:
        return gc   # already reaches both banks
    length = target_max - target_min
    mid = (target_max + target_min) / 2.0
    bx = oriented_box(c.x + sx * mid, c.y + sy * mid, sx, sy, length, max(short, 4.0))
    return solidify(gc.union(bx))

kept = []
for gc, p, a, b, L, short, has_sup in candidates:
    lid = p.get('lokaal_id'); c0 = gc.centroid
    sc = (round(c0.x - OX, 1), round(-(c0.y - OY), 1))
    gc = solidify(gc)
    sw = water_frac(*span_axis(gc)[:2])
    real_wet = gc.intersection(FINAL_WATER).area / gc.area if gc.area else 0
    if sw < 0.3 and real_wet < 0.3:
        dropped.append((lid, sc, 'deck over dry land after flooding (wet<0.3)')); continue
    # trim over-wide decks with separate landhoofd approaches back to water core
    if _lh_union is not None and _lh_union.distance(gc) < 3.0 and sw >= 0.5:
        trimmed = gc.intersection(FINAL_BUF2)
        if not trimmed.is_empty and trimmed.area >= 8:
            gc = solidify(trimmed)
    gc = extend_ends(gc, PREP_WATER)
    gc = gc.intersection(B)
    if gc.is_empty or gc.area < 8:
        dropped.append((lid, sc, 'empty after clip')); continue
    a, b, L, short = span_axis(gc)
    sw = water_frac(a, b)
    if sw < 0.6:
        core = gc.intersection(FINAL_BUF2)
        if not core.is_empty and core.area >= 8:
            gc = solidify(core); a, b, L, short = span_axis(gc); sw = water_frac(a, b)
    if sw < 0.6:
        # tighter water core + re-extend ends to the bank; removes land approaches
        core = gc.intersection(FINAL_BUF05)
        if not core.is_empty and core.area >= 8:
            gc = extend_ends(solidify(core), PREP_WATER).intersection(B)
            if not gc.is_empty and gc.area >= 8:
                a, b, L, short = span_axis(gc); sw = water_frac(a, b)
    if sw < 0.6:
        dropped.append((lid, sc, 'deck cannot reach wet>=0.6 (over land / longitudinal quay)')); continue
    kept.append((gc, p, a, b, L, short))

# ---------- round 2 (item 2): bridge decks from OSM bridge outlines ----------
# BGT stores some bridges as several overlapping/odd deck pieces (cross shapes, gaps between
# pieces). Where OSM maps the bridge as a man_made=bridge outline, every kept deck that lies
# mostly inside it is replaced by that one outline.
OSM_BRIDGES = "/private/tmp/claude-502/-Users-Kos-projects-utrecht-isometric-map/7ee5eceb-3b5e-4d4c-a417-0a93d67f01f5/scratchpad/osm_bridges_rd.json"
OSM_DECKS_REPLACED = 0; OSM_DECKS_NEW = 0
USE_OSM_BRIDGES = False   # tried: the outlines match BGT almost 1:1 (86 for 87) and skew decks lost their arches
if USE_OSM_BRIDGES and os.path.exists(OSM_BRIDGES):
    _ob = []
    for e in json.load(open(OSM_BRIDGES))["elements"]:
        g = e.get("geometry") or []
        if len(g) >= 4 and g[0]["lat"] == g[-1]["lat"] and g[0]["lon"] == g[-1]["lon"]:
            pg = Polygon([(q["x"], q["y"]) for q in g]).buffer(0)
            if pg.area >= 8: _ob.append((pg, e.get("tags", {}).get("name")))
    for pg, nm in _ob:
        hit = [i for i, k in enumerate(kept) if k[0].intersection(pg).area > 0.5 * k[0].area]
        if not hit: continue
        gc = pg.intersection(B)
        if gc.is_empty or gc.area < 8: continue
        if water_frac(*span_axis(gc)[:2]) < 0.3: continue        # outline over land: keep BGT decks
        p0 = dict(kept[hit[0]][1]); p0['osm_outline'] = nm or True
        a, b, L, short = span_axis(gc)
        for i in sorted(hit, reverse=True): kept.pop(i)
        kept.append((gc, p0, a, b, L, short))
        OSM_DECKS_REPLACED += len(hit); OSM_DECKS_NEW += 1
print("bridge decks from OSM outlines:", OSM_DECKS_NEW, "outlines replace", OSM_DECKS_REPLACED, "BGT decks")
# round 2 (item 2): BGT decks with scalloped / notched outlines (rounded pier bumps, small cut-outs)
# become their clean minimum rectangle when that rectangle is at most 20 % larger than the deck
DECKS_SQUARED = 0
for i, (gc, p, a, b, L, short) in enumerate(kept):
    r = gc.minimum_rotated_rectangle
    if gc.area > 0 and 0.80 <= gc.area / r.area < 0.985:
        g2 = r.intersection(B)
        if not g2.is_empty and g2.area >= 8:
            a2, b2, L2, s2 = span_axis(g2); kept[i] = (g2, p, a2, b2, L2, s2); DECKS_SQUARED += 1
print("bridge decks squared to clean rectangles:", DECKS_SQUARED)
# ---------- rendered water = topology-cleaned union (puddles already removed) ----------
# Render directly from FINAL_WATER so water.bin, the subtracted footprint and the
# pilot banks all share ONE edge; removed puddles are gone from every layer.
WATER_FOOTPRINT = layer_footprint([(FINAL_WATER, {})], clip=True, simp=0.25, minarea=5)

# ---------- pilot wharf corridor + banks re-measured on RENDERED water ----------
PILOT_CORRIDOR = None; PILOT_FRAMES = None; PILOT_BANKS = None; NEW_CL = None
_cut = WATER_FOOTPRINT if WATER_FOOTPRINT is not None else FINAL_WATER
try:
    line = [[p[0] - OX, -(p[1] - OY)] for p in OUDE_RD[2:5]]
    fr2, tot2 = _sample(_smooth(line, 12), 1.6)
    NEW_CL = [[round(f["x"], 2), round(f["z"], 2)] for f in fr2]
    _span_rd = LineString([(f["x"] + OX, -f["z"] + OY) for f in fr2]).buffer(3.6, resolution=8)
    PILOT_CORRIDOR = _cut.buffer(2.8 + 0.6).intersection(_span_rd)
    edge = _cut.boundary
    banks = []
    for f in fr2:
        rd = (f["x"] + OX, -f["z"] + OY); nrd = (f["nx"], -f["nz"])
        bb = []
        for sgn in (1, -1):
            ray = LineString([rd, (rd[0] + nrd[0] * sgn * 25, rd[1] + nrd[1] * sgn * 25)])
            it = edge.intersection(ray)
            pts = list(it.geoms) if it.geom_type == 'MultiPoint' else ([it] if it.geom_type == 'Point' else [])
            if pts:
                q = max(pts, key=lambda g: Point(rd).distance(g))
                bb.append(round(Point(rd).distance(q), 2))
            else:
                bb.append(6.0)
        banks.append(bb)
    PILOT_FRAMES = fr2; PILOT_BANKS = banks
except Exception as e:
    print("pilot reconciliation skipped:", e)

# ---------- r13: Oudegracht werf (lower wharf) from AHN heights ----------
# BGT stores the werf at street level (and in places inside the water polygon), so the
# two-level canal cannot be read from it. AHN 0.5 m (data/raw/ahn, PDOK WCS dtm_05m /
# dsm_05m) shows it clearly: water ~NAP 0.6, werf ~NAP 0.8-1.6, street ~NAP 3.5-6.
# A werf = ground-classified (DTM) low strip that touches the Oudegracht water AND the
# street-level ground behind its wall. Result: WERF polygon. Water, terrain, streets and
# green are cut by it; a terrace is drawn at wharf level; quay walls and werfkelder
# arches go on its land edge (the werfmuur).
WERF = None; WERF_STATS = {}
OUDE_AXIS_RD = [(136870, 455200), (136840, 455450), (136810, 455600), (136790, 455680),
                (136748, 455720), (136714, 455826), (136703, 455881), (136659, 455957),
                (136630, 455975), (136520, 455980), (136470, 456030), (136455, 456150),
                (136440, 456350), (136430, 456490)]
AHN_DIR = "/Users/Kos/projects/utrecht isometric map/ahn"   # temp copy: AHN lives in the project root
def _ahn_arr(name):
    # AHN 0.5 m grid (dtm/dsm of Oudegracht), read once from the GeoTIFF with rasterio and cached
    # as .npy under data/processed/ahn_cache (replaces the old scratchpad cache that no longer exists)
    cache = os.path.join(PROC, "ahn_cache", name + ".npy")
    if not os.path.exists(cache):
        import rasterio
        with rasterio.open(os.path.join(AHN_DIR, "%s_05m_oudegracht.tif" % name)) as ds:
            arr = ds.read(1).astype(np.float32)
        os.makedirs(os.path.dirname(cache), exist_ok=True); np.save(cache, arr)
    return np.load(cache)
def _werf_from_ahn():
    try:
        import tifffile
        from scipy import ndimage
        from rasterio import features as rfeat
        from rasterio.transform import from_origin
    except ImportError as e:
        print("werf: missing python package (%s), skipping AHN werf" % e); return None
    fd, fs = os.path.join(AHN_DIR, "dtm_05m_oudegracht.tif"), os.path.join(AHN_DIR, "dsm_05m_oudegracht.tif")
    if not os.path.exists(fd):
        print("werf: no AHN tiles in", AHN_DIR, "- skipping"); return None
    pg0 = tifffile.TiffFile(fd).pages[0]
    sx, sy = pg0.tags['ModelPixelScaleTag'].value[:2]; tp = pg0.tags['ModelTiepointTag'].value
    T = from_origin(tp[3], tp[4], sx, sy)
    dtm = _ahn_arr("dtm").astype(np.float64); dtm[dtm > 1e30] = np.nan
    shp = dtm.shape
    oude = _cut.intersection(LineString(OUDE_AXIS_RD).buffer(40))
    wat = rfeat.rasterize([(mapping(oude), 1)], out_shape=shp, transform=T).astype(bool)
    near = ndimage.distance_transform_edt(~wat) * sx <= 9.0           # within 9 m of the canal
    low = ~np.isnan(dtm) & (dtm > 0.6) & (dtm < 1.9) & near
    if os.path.exists(fs):
        # DTM drops werf pixels under terraces/furniture; take the DSM there, but only on
        # land (outside the canal polygon) so moored boats never grow the werf into the water
        dsm = _ahn_arr("dsm").astype(np.float64); dsm[dsm > 1e30] = np.nan
        low |= np.isnan(dtm) & ~np.isnan(dsm) & (dsm > 0.6) & (dsm < 1.9) & near & ~wat
    high = ~np.isnan(dtm) & (dtm >= 2.6)
    low = ndimage.binary_closing(low, iterations=2) & near
    low = ndimage.binary_opening(low, iterations=1)
    low = ndimage.binary_fill_holes(low)
    lab, n = ndimage.label(low)
    wat_d = ndimage.binary_dilation(wat, iterations=3)                  # touches water (1.5 m)
    high_d = ndimage.binary_dilation(high, iterations=3)               # touches the wall/street
    keep = np.zeros(n + 1, bool)
    idx = np.arange(1, n + 1)
    area = ndimage.sum(np.ones(shp), lab, idx) * sx * sy
    tw = ndimage.maximum(wat_d, lab, idx) > 0
    th = ndimage.maximum(high_d, lab, idx) > 0
    keep[1:] = (area >= 15) & tw & th
    mask = keep[lab]
    # inside the canal polygon only pixels the lidar actually classified as ground count
    # (closing/hole-filling must not grow the werf over open water)
    mask &= ~wat | ~np.isnan(dtm)
    mask = ndimage.binary_opening(mask, iterations=1)
    polys = [shape(g) for g, v in rfeat.shapes(mask.astype(np.uint8), mask=mask, transform=T) if v == 1]
    if not polys: return None
    # quay fix: round closing + 0.5 m simplify removes the 0.5 m AHN pixel stair steps that
    # made the werf edge (and the water edge cut by it) zigzag
    W = unary_union(polys).buffer(0.8, join_style=1).buffer(-0.8, join_style=1)
    W = W.simplify(0.5, preserve_topology=True).intersection(B)
    # never take the canal core UNDER BRIDGES: there the lidar sees the water surface
    # (~NAP 0.8) right across the canal, which would cut the water network in two.
    # quay fix: the core cut used to apply along the whole canal and removed werf strips
    # that BGT stores inside the water polygon (>4 m from its edge); now only near decks.
    core = _cut.buffer(-4.0)
    _decks = unary_union([g for g, p in _br_alive if p.get('type_overbruggingsdeel') == 'dek'])
    if not core.is_empty and not _decks.is_empty: core = core.intersection(_decks.buffer(6.0))
    if not core.is_empty: W = W.difference(core)
    W = unary_union([g for g in comps(W) if g.area >= 15])
    return W

def _polys_only(g):   # difference() may return a GeometryCollection with slivers/lines
    if g.geom_type in ('Polygon', 'MultiPolygon'): return g
    return unary_union([x for x in getattr(g, 'geoms', []) if x.geom_type in ('Polygon', 'MultiPolygon')])
WERF = _werf_from_ahn()
# ---------- pin fixes (quays): werf contours from OSM '... aan de Werf' paths ----------
# The AHN strip ends at RD y 455200 and misses werf under terraces; OSM maps the werf paths
# ('Oudegracht / Nieuwegracht / Twijnstraat aan de Werf') along every werf. Each path runs
# roughly along the middle of its werf, so the werf is the band from the water edge to the
# same distance on the land side of the path (only where the path is within 7 m of water).
OSM_WERF_FILE = "/private/tmp/claude-502/-Users-Kos-projects-utrecht-isometric-map/7ee5eceb-3b5e-4d4c-a417-0a93d67f01f5/scratchpad/osm_werf_locks_rd.json"   # OSM werf paths + lock gates, pre-projected to RD (EPSG:28992)
WERF_OSM_STATS = {}
if os.path.exists(OSM_WERF_FILE):
    _tr = None
    _osm = json.load(open(OSM_WERF_FILE))["elements"]
    _wpaths = [LineString([(q["x"], q["y"]) for q in e["geometry"]]) for e in _osm
               if e.get("tags", {}).get("name", "").endswith("aan de Werf") and len(e.get("geometry", [])) > 1]
    _wedge = _cut.boundary
    _pieces = []
    for _ln in _wpaths:
        n = max(2, int(_ln.length // 2) + 1)
        for i in range(n - 1):
            seg = LineString([_ln.interpolate(i / (n - 1), normalized=True), _ln.interpolate((i + 1) / (n - 1), normalized=True)])
            if seg.length < 0.05: continue
            d = seg.centroid.distance(_wedge)
            if _cut.contains(seg.centroid) or d > 7.0: continue
            _pieces.append(seg.buffer(d + 0.4, cap_style=1))
    if _pieces:
        _wo = unary_union(_pieces).buffer(0.6).buffer(-0.6).simplify(0.4).intersection(B)
        # the werf never reaches beyond 2x its half-width from the water (no street on top of it)
        WERF_OSM_STATS = {"paths": len(_wpaths), "area_m2": round(_wo.area),
                          "new_m2": round(_wo.difference(WERF).area) if WERF is not None and not WERF.is_empty else round(_wo.area)}
        WERF = _wo if WERF is None or WERF.is_empty else unary_union([WERF, _wo])
    print("werf from OSM paths:", WERF_OSM_STATS)
if WERF is not None and not WERF.is_empty:
    inside = WERF.intersection(_cut).area
    WERF_STATS = {"area_m2": round(WERF.area), "parts": len(comps(WERF)),
                  "inside_bgt_water_m2": round(inside)}
    print("werf from AHN:", WERF_STATS)
    json.dump({"type": "Feature", "properties": WERF_STATS, "geometry": mapping(WERF)},
              open(os.path.join(PROC, "werf.geojson"), "w"))
    # the werf is land: carve it out of the rendered water everywhere downstream
    # a werf part may only take water from the canal if that does not split the network
    _base = len(comps(_cut)); _fb = len(comps(FINAL_WATER)); _parts = []
    for _p in comps(WERF):
        _in = _p.intersection(_cut)
        if _in.area > 0.5 and (len(comps(_polys_only(_cut.difference(_p)))) > _base or
                               len(comps(_polys_only(FINAL_WATER.difference(_p)))) > _fb):
            _p = _polys_only(_p.difference(_cut.buffer(0.02)))
        _parts += [x for x in comps(_p) if x.area >= 15]
    WERF = unary_union(_parts)
    print("water comps before werf cut:", _base, _fb)
    _cut = _polys_only(_cut.difference(WERF))
    FINAL_WATER = _polys_only(FINAL_WATER.difference(WERF))
    print("water after werf cut:", len(comps(_cut)), len(comps(FINAL_WATER)), sorted([(round(c.area), round(c.centroid.x - OX), round(-(c.centroid.y - OY))) for c in comps(FINAL_WATER)])[:3])
    WERF_STATS.update({"area_m2": round(WERF.area), "parts": len(comps(WERF))})
    json.dump({"type": "Feature", "properties": WERF_STATS, "geometry": mapping(WERF)},
              open(os.path.join(PROC, "werf.geojson"), "w"))
    PILOT_CORRIDOR = None          # the hand-built pilot corridor is replaced by the AHN werf
    # trees standing on the werf (BGT/gemeente points inside the AHN terrace) are seated
    # at the wharf level instead of floating at street height
    from shapely.prepared import prep as _prep
    _tp = os.path.join(OUT, "trees.json"); _wp = _prep(WERF)
    if os.path.exists(_tp):
        _trees = json.load(open(_tp)); _nw = 0
        for _t in _trees:
            _t.pop("lv", None)
            if _wp.contains(Point(_t["x"] + 136680.0, 455680.0 - _t["z"])): _t["lv"] = "wharf"; _nw += 1
        json.dump(_trees, open(_tp, "w"))
        WERF_STATS["trees_on_werf"] = _nw

# ---------- round 3: sloped banks from AHN (Singel and other canals inside the AHN strip) ----------
# Where AHN shows the ground climbing from the water to the street over more than 3 m (a grass
# bank, not a wall), the vertical quay wall is replaced by a sloped green bank, and the ground
# surfaces are cut back over that strip so the slope is visible.
SLOPE_SEGS = set(); SLOPE_QUADS = []; SLOPE_ZONE = None; SLOPE_M = 0.0
_dtm_s = _ahn_arr("dtm").astype(np.float64); _dtm_s[_dtm_s > 1e30] = np.nan
_AX0, _AY1 = 136400.0, 456750.0; _AH, _AW = _dtm_s.shape
def _ahn(x, y):
    r, c = int((_AY1 - y) * 2), int((x - _AX0) * 2)
    return _dtm_s[r, c] if 0 <= r < _AH and 0 <= c < _AW else np.nan
_wp = WERF.buffer(1.5) if WERF is not None and not WERF.is_empty else None
_slope_polys = []
for pg in comps(_cut):
    pg = orient(pg, 1.0)
    for ring in [pg.exterior] + list(pg.interiors):
        c = np.array(ring.coords)
        for i in range(len(c) - 1):
            a, b = c[i], c[i + 1]; dx, dy = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dy)
            if L < 0.05: continue
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            if _wp is not None and _wp.contains(Point(mx, my)): continue
            nx, ny = dy / L, -dx / L                         # right normal = into the land (water on the left)
            prof = [(t, _ahn(mx + nx * t, my + ny * t)) for t in np.arange(0.0, 12.5, 0.5)]
            vals = [v for t, v in prof if not np.isnan(v) and v < 9]
            if len(vals) < 8: continue
            top = float(np.percentile(vals, 90))
            if top - WATER_Z < 1.0: continue
            lo = next((t for t, v in prof if not np.isnan(v) and v > WATER_Z + 0.5), None)
            hi = next((t for t, v in prof if not np.isnan(v) and v > top - 0.5), None)
            if lo is None or hi is None or hi - lo <= 3.0: continue
            run = float(min(max(hi, 2.0), 8.0))
            SLOPE_SEGS.add((round(mx, 2), round(my, 2)))
            A2 = (a[0] + nx * run, a[1] + ny * run); B2 = (b[0] + nx * run, b[1] + ny * run)
            SLOPE_QUADS.append((tuple(a), tuple(b), B2, A2)); SLOPE_M += L
            _slope_polys.append(Polygon([tuple(a), tuple(b), B2, A2]).buffer(0.05))
if _slope_polys:
    SLOPE_ZONE = unary_union(_slope_polys)
print(f"sloped banks: {SLOPE_M:.0f} m of bank")
# ---------- terrain (boundary minus RENDERED water minus wharf corridor) ----------
_corridor = LineString(OUDE_RD).buffer(6.0 + 2.8, resolution=8)
if PILOT_CORRIDOR is not None and not PILOT_CORRIDOR.is_empty:
    _corridor = PILOT_CORRIDOR
if WERF is not None and not WERF.is_empty:
    _corridor = WERF
ground_poly = B.difference(_cut.buffer(0.02)).difference(_corridor)
if SLOPE_ZONE is not None: ground_poly = _polys_only(ground_poly.difference(SLOPE_ZONE))   # round 3: the bank slope replaces the flat ground there
gm = Mesh()
_gp = MultiPolygon([q for pg in comps(ground_poly) for q in grid_pieces(pg)]) if GROUND_FIELD is not None else ground_poly
for ext, holes in poly_tris(_gp):
    flat = ext[:, :2].astype(np.float64); verts = [flat]; ringlens = [len(flat)]
    for h in holes:
        hh = h[:, :2].astype(np.float64); verts.append(hh); ringlens.append(len(hh))
    allv2d = np.vstack(verts).astype(np.float64); rings = np.cumsum(ringlens).astype(np.uint32)
    try: idx = np.array(earcut.triangulate_float64(allv2d, rings), dtype=np.int32).reshape(-1, 3)
    except Exception: continue
    allpts = np.column_stack([allv2d[:, 0], allv2d[:, 1], np.full(len(allv2d), GROUND_Z - 0.05)])
    tris = allpts[idx]
    if GROUND_FIELD is not None: tris = drape(tris, -0.30)   # base sheet well below streets/green: no poke-through on slopes
    ts = to_scene(tris.reshape(-1, 3)).reshape(-1, 3, 3)
    gm.add(ts, np.array([0, 1, 0]), (0.930, 0.890, 0.800))
# ---------- r13: vertical quay walls along every water edge ----------
# Water sits at WATER_Z and the ground at GROUND_Z; without a wall between them the
# 2.5 m step is a see-through slit (black seams in the tile export). Walls follow the
# RENDERED water edge, are skipped where the edge runs along the map boundary, and stop
# at the wharf level inside the pilot wharf corridor (the werf terrace sits there).
from shapely.geometry.polygon import orient
WHARF_Z = 1.3
WALL_COL = (0.612, 0.533, 0.471)      # LEGACY.werfmuur -> recoloured to PALETTE.werfmuur
_bnd = B.exterior
_pc = PILOT_CORRIDOR.buffer(0.3) if PILOT_CORRIDOR is not None and not PILOT_CORRIDOR.is_empty else None
if WERF is not None and not WERF.is_empty:
    _pc = WERF.buffer(0.3)
_pcp = prepared.prep(_pc) if _pc is not None else None
QUAY_WALL_M = 0.0
for pg in comps(_cut):
    pg = orient(pg, 1.0)                 # exterior CCW, holes CW -> water is always on the LEFT
    for ring in [pg.exterior] + list(pg.interiors):
        c = np.array(ring.coords)
        for i in range(len(c) - 1):
            a, b = c[i], c[i + 1]
            dx, dy = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dy)
            if L < 0.05: continue
            mid = Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            if _bnd.distance(mid) < 0.6: continue          # map edge, not a quay
            if (round(mid.x, 2), round(mid.y, 2)) in SLOPE_SEGS: continue   # round 3: sloped bank instead of a wall
            werfside = _pcp is not None and _pcp.contains(mid)
            ta = WHARF_Z if werfside else float(gz(a[0], a[1])) - 0.05
            tb = WHARF_Z if werfside else float(gz(b[0], b[1])) - 0.05
            nrd = (-dy / L, dx / L)                          # left normal = into the water
            n = np.array([nrd[0], 0.0, -nrd[1]])             # RD -> scene (z = -y)
            q = [(a[0], a[1], WATER_Z - 0.1), (b[0], b[1], WATER_Z - 0.1), (b[0], b[1], tb), (a[0], a[1], ta)]
            qs = to_scene(np.array(q))
            # both windings: whichever faces the camera survives FrontSide culling
            gm.add(np.array([[qs[0], qs[1], qs[2]], [qs[0], qs[2], qs[3]],
                             [qs[0], qs[2], qs[1]], [qs[0], qs[3], qs[2]]]), n, WALL_COL)
            QUAY_WALL_M += L
for (a, b, B2, A2) in SLOPE_QUADS:
    q = [(a[0], a[1], WATER_Z - 0.1), (b[0], b[1], WATER_Z - 0.1), (B2[0], B2[1], float(gz(B2[0], B2[1])) - 0.02), (A2[0], A2[1], float(gz(A2[0], A2[1])) - 0.02)]
    qs = to_scene(np.array(q)); e1 = qs[1] - qs[0]; e2 = qs[3] - qs[0]; nn = np.cross(e2, e1); nn = nn / (np.linalg.norm(nn) or 1)
    if nn[1] < 0: nn = -nn
    gm.add(np.array([[qs[0], qs[1], qs[2]], [qs[0], qs[2], qs[3]], [qs[0], qs[2], qs[1]], [qs[0], qs[3], qs[2]]]), nn, (0.659, 0.753, 0.565))
print(f"quay walls: {QUAY_WALL_M:.0f} m")

# ---------- r13: werf terrace + werfmuur + werfkelder arch placements ----------
WERF_ARCHES = []
if WERF is not None and not WERF.is_empty:
    WHARF_COL = (0.800, 0.753, 0.659)       # LEGACY.wharf -> PALETTE.wharf
    # the water mesh is built from FINAL_WATER with its own simplification; keep the terrace
    # strictly off that rendered footprint so no werf triangle covers water
    _wfp = layer_footprint([(FINAL_WATER, {})], clip=True, simp=0.25, minarea=5)
    _terr = WERF if _wfp is None else _polys_only(WERF.difference(_wfp.buffer(0.05)))
    for pg in comps(_terr):
        if pg.area < 0.5: continue
        for ext, holes in poly_tris(pg):
            flat = ext[:, :2].astype(np.float64); verts = [flat]; ringlens = [len(flat)]
            for hh in holes:
                hh2 = hh[:, :2].astype(np.float64); verts.append(hh2); ringlens.append(len(hh2))
            allv2d = np.vstack(verts); rings = np.cumsum(ringlens).astype(np.uint32)
            try: idx = np.array(earcut.triangulate_float64(allv2d, rings), dtype=np.int32).reshape(-1, 3)
            except Exception: continue
            allpts = np.column_stack([allv2d[:, 0], allv2d[:, 1], np.full(len(allv2d), WHARF_Z)])
            gm.add(to_scene(allpts[idx].reshape(-1, 3)).reshape(-1, 3, 3), np.array([0, 1, 0]), WHARF_COL)
    # werfmuur: werf edges that do NOT face the water, from the terrace up to the street
    _wnear = prepared.prep(_cut.buffer(0.4))
    WERFMUUR_M = 0.0; acc_s = 0.0
    for pg in comps(WERF):
        pg = orient(pg, 1.0)                  # werf on the LEFT of every ring
        for ring in [pg.exterior] + list(pg.interiors):
            c = np.array(ring.coords)
            for i in range(len(c) - 1):
                a, b = c[i], c[i + 1]
                dx, dy = b[0] - a[0], b[1] - a[1]; L = math.hypot(dx, dy)
                if L < 0.05: continue
                mid = Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                if _wnear.contains(mid) or _bnd.distance(mid) < 0.6: continue
                nrd = (-dy / L, dx / L)               # into the werf
                n = np.array([nrd[0], 0.0, -nrd[1]])
                q = [(a[0], a[1], WHARF_Z - 0.05), (b[0], b[1], WHARF_Z - 0.05), (b[0], b[1], float(gz(b[0], b[1])) - 0.05), (a[0], a[1], float(gz(a[0], a[1])) - 0.05)]
                qs = to_scene(np.array(q))
                gm.add(np.array([[qs[0], qs[1], qs[2]], [qs[0], qs[2], qs[3]],
                                 [qs[0], qs[2], qs[1]], [qs[0], qs[3], qs[2]]]), n, WALL_COL)
                WERFMUUR_M += L
                # werfkelder doors every ~6.5 m of wall, only on pieces long enough to hold one
                t = 6.5 - acc_s
                while t <= L:
                    if 0.0 <= t <= L:
                        px, py = a[0] + dx / L * t, a[1] + dy / L * t
                        ry = math.atan2(n[0], n[2])               # door faces the werf
                        WERF_ARCHES.append([round(px - OX + n[0] * 0.04, 2), round(-(py - OY) + n[2] * 0.04, 2), round(ry, 4)])
                    t += 6.5
                acc_s = (acc_s + L) % 6.5
    WERF_STATS["werfmuur_m"] = round(WERFMUUR_M); WERF_STATS["arches"] = len(WERF_ARCHES)
    print("werf terrace/walls:", WERF_STATS)
nt = gm.write(os.path.join(OUT, "terrain.bin"))

# ---------- water mesh ----------
# r13: triangulate the SAME footprint the terrain/streets/green subtract (_cut), with no
# second simplification, so water and land share one edge (no sliver overlaps)
water = surface_mesh([(_cut, {})], WATER_Z, (0.420, 0.720, 0.720), clip=False, simp=0.0, minarea=5)
nw = water.write(os.path.join(OUT, "water.bin"))

# ---------- streets / green: subtract RENDERED water so no ground hides water ----------
CUT_BUF = _cut.buffer(0.02) if _cut is not None else None   # precomputed once
if SLOPE_ZONE is not None and CUT_BUF is not None: CUT_BUF = CUT_BUF.union(SLOPE_ZONE)   # round 3: streets/green stay off the slopes
if WERF is not None and not WERF.is_empty and CUT_BUF is not None:
    CUT_BUF = CUT_BUF.union(WERF.buffer(0.02))                 # r13: streets/green stay off the werf

def cut_water(layers, simp=0.6, minarea=4.0, open_m=0.0):
    out = []
    for g, props in layers:
        try: g = g.intersection(B)
        except Exception: pass
        if g.is_empty: continue
        try: g = g.simplify(simp, preserve_topology=True)
        except Exception: pass
        if g.is_empty: continue
        if CUT_BUF is not None:
            try: g = g.difference(CUT_BUF)
            except Exception: pass
        if open_m > 0 and not g.is_empty:
            # r13: morphological opening drops kerb slivers and spikes narrower than
            # 2*open_m (they read as dark tears on the paving); terrain shows below
            try: g = g.buffer(-open_m, join_style=2).buffer(open_m, join_style=2).intersection(g)
            except Exception: pass
        if g.is_empty or g.area < minarea: continue
        out.append((g, props))
    return out

# r13 step 2: relatieve_hoogteligging. Level 0 = on the ground; >0 = on a bridge/viaduct
# (the deck is drawn in bridges.bin); <0 = under a bridge or in a cutting. Only ground-level
# pieces belong in the ground surface, otherwise an elevated road is painted on the canal bank
# and an underpass is painted over the street above it.
def _ground_only(layers):
    return [(g, p) for g, p in layers if int(p.get('relatieve_hoogteligging') or 0) == 0]
_roads_all = load_layer("wegdeel") + load_layer("ondersteunendwegdeel")
_roads_gnd = _ground_only(_roads_all)
print("road pieces: all", len(_roads_all), "ground-level", len(_roads_gnd))
streets_layers = cut_water(_roads_gnd, open_m=0.6)
green_layers = cut_water(_ground_only(load_layer("begroeidterreindeel")))
# pin fixes (other): one clean surface per street. The random second tint on every fifth BGT piece
# made a patchwork. Now the tint follows the real paving from BGT: asphalt / closed paving and
# cycle paths are the darker 'street2', brick, tiles and paving stones the lighter 'street'. Pieces
# of one class are merged and slits under 0.8 m are closed, so a street reads as one surface.
def _dark(p):
    # round 3: the carriageway (rijbaan, bus lane, crossings, entrances, parking) is flat dark asphalt
    f = (p.get('functie') or '')
    return f.startswith('rijbaan') or f in ('OV-baan', 'overweg', 'inrit', 'parkeervlak')
def _brick(p):
    # round 3: only cycle lanes are red-brown (flat); brick pavers on footpaths stay light paving
    return p.get('functie') == 'fietspad'
_cls = {True: [], False: []}; _bricks = []
for g, p in streets_layers:
    if _brick(p): _bricks.append(g)
    else: _cls[_dark(p)].append(g)
_light = unary_union(_cls[False]).buffer(0.4, join_style=2).buffer(-0.4, join_style=2)
_darkg = unary_union(_cls[True]).buffer(0.4, join_style=2).buffer(-0.4, join_style=2).difference(_light)
if CUT_BUF is not None: _light = _light.difference(CUT_BUF); _darkg = _darkg.difference(CUT_BUF)
streets = surface_mesh([(g, {}) for g in comps(_light) if g.area >= 4], GROUND_Z + 0.02, (0.800, 0.700, 0.620), None, clip=False, simp=0.0, minarea=4, drape_off=0.02)
_s2 = surface_mesh([(g, {}) for g in comps(_darkg) if g.area >= 4], GROUND_Z + 0.02, (0.400, 0.400, 0.420), None, clip=False, simp=0.0, minarea=4, drape_off=0.02)
streets.v.extend(_s2.v)
_brk = unary_union(_bricks).buffer(0.4, join_style=2).buffer(-0.4, join_style=2).difference(_light.union(_darkg).buffer(0.01))
if CUT_BUF is not None: _brk = _brk.difference(CUT_BUF)
_s3 = surface_mesh([(g, {}) for g in comps(_brk) if g.area >= 4], GROUND_Z + 0.02, (0.700, 0.330, 0.280), None, clip=False, simp=0.0, minarea=4, drape_off=0.02)
streets.v.extend(_s3.v)
print("streets: brick-red m2", round(_brk.area))
green = surface_mesh(green_layers, GROUND_Z + 0.01, (0.659, 0.753, 0.565),
                     None, clip=False, simp=0.0, minarea=4, drape_off=0.01)
print("streets: light m2", round(_light.area), "dark m2", round(_darkg.area))
ns = streets.write(os.path.join(OUT, "streets.bin"), drop_degenerate=True)
ng = green.write(os.path.join(OUT, "green.bin"))

# ---------- bridge mesh (kept decks only, solid) ----------
def _deck_y(a, b):
    return max(float(gz(a[0], a[1])), float(gz(b[0], b[1]))) + 0.35 if GROUND_FIELD is not None else GROUND_Z + 0.35
bridges = Mesh()
for g, p, a, b, L, s_ in kept:
    bridges.v.extend(surface_mesh([(g, p)], _deck_y(a, b), (0.800, 0.769, 0.702), clip=False, simp=0.05, minarea=2).v)
# r13: bridge spandrels + arches. Each kept deck gets a brick face on both long sides
# from the water up to the deck, with one (or, on wide canals, several) elliptical
# arch openings over the wet part of the span, and a barrel vault joining the two faces.
BRIDGE_COL = (0.612, 0.533, 0.471)          # LEGACY.werfmuur -> PALETTE.werfmuur
DECK_Y = GROUND_Z + 0.35
def _arch_outline(u0, u1, spring, apex, n=14):
    r = (u1 - u0) / 2; m = (u0 + u1) / 2; rise = apex - spring
    pts = [(u0, WATER_Z - 0.1), (u0, spring)]
    for k in range(1, n):
        a = math.pi - math.pi * k / n
        pts.append((m + r * math.cos(a), spring + rise * math.sin(a)))
    pts += [(u1, spring), (u1, WATER_Z - 0.1)]
    return pts
n_arches = 0
for gc, p, a, b, L, short in kept:
    c = gc.centroid
    DECK_Y = _deck_y(a, b)
    coords = [co for pg in comps(gc) if pg.geom_type == 'Polygon' for co in pg.exterior.coords]
    _W = _cut if _cut is not None else FINAL_WATER
    def _ext(ux, uy):
        us = [(x - c.x) * ux + (y - c.y) * uy for x, y in coords]
        return min(us), max(us)
    def _crosses(ux, uy):
        # the span axis is the one that lands on dry ground at BOTH ends of the deck
        u0, u1 = _ext(ux, uy)
        e0 = Point(c.x + ux * (u0 - 1.0), c.y + uy * (u0 - 1.0)); e1 = Point(c.x + ux * (u1 + 1.0), c.y + uy * (u1 + 1.0))
        return not _W.contains(e0) and not _W.contains(e1)
    sx, sy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    if not _crosses(sx, sy):
        if _crosses(-sy, sx): sx, sy = -sy, sx
        else: continue                                   # no clear bank-to-bank span: leave the slab plain
    tx, ty = -sy, sx                                     # deck width direction (along the canal)
    umin, umax = _ext(sx, sy); vmin, vmax = _ext(tx, ty)
    if vmax - vmin < 2.0: continue
    # r13 step 4: the spandrel faces are built on the deck's bounding box, so on a SKEW deck
    # (footprint long axis more than 15 deg off the span axis) they become the brown wedges.
    # Such decks keep the flat slab and get no spandrels/arches.
    _r = gc.minimum_rotated_rectangle; _cs = list(_r.exterior.coords)
    _e = max([(_cs[i], _cs[i + 1]) for i in range(4)], key=lambda ab: math.hypot(ab[1][0] - ab[0][0], ab[1][1] - ab[0][1]))
    _lx, _ly = _e[1][0] - _e[0][0], _e[1][1] - _e[0][1]
    _cos = abs(_lx * sx + _ly * sy) / (math.hypot(_lx, _ly) or 1.0)
    if _cos < math.cos(math.radians(15)):
        n_skew = globals().get('n_skew', 0) + 1; globals()['n_skew'] = n_skew
        # pin fixes (bridges): a skew deck keeps its flat slab but gets solid brick sides
        # along every outline edge that runs over water, so the slab no longer floats
        # with a see-through gap under it
        for pg in comps(gc):
            if pg.geom_type != 'Polygon': continue
            cc = np.array(pg.exterior.coords)
            for i in range(len(cc) - 1):
                a0, b0 = cc[i], cc[i + 1]; L0 = math.hypot(b0[0] - a0[0], b0[1] - a0[1])
                if L0 < 0.3: continue
                if not _W.contains(Point((a0[0] + b0[0]) / 2, (a0[1] + b0[1]) / 2)) and _W.distance(Point((a0[0] + b0[0]) / 2, (a0[1] + b0[1]) / 2)) > 0.5: continue
                nrd = ((b0[1] - a0[1]) / L0, -(b0[0] - a0[0]) / L0)
                q = to_scene(np.array([(a0[0], a0[1], WATER_Z - 0.1), (b0[0], b0[1], WATER_Z - 0.1), (b0[0], b0[1], DECK_Y), (a0[0], a0[1], DECK_Y)]))
                n3 = np.array([nrd[0], 0.0, -nrd[1]])
                bridges.add(np.array([[q[0], q[1], q[2]], [q[0], q[2], q[3]], [q[0], q[2], q[1]], [q[0], q[3], q[2]]]), n3, BRIDGE_COL)
                globals()['n_skew_side_m'] = globals().get('n_skew_side_m', 0.0) + L0
        continue
    # wet intervals along the span line (rendered water)
    line = LineString([(c.x + sx * umin, c.y + sy * umin), (c.x + sx * umax, c.y + sy * umax)])
    wet = line.intersection(_cut) if _cut is not None else line.intersection(FINAL_WATER)
    segs = []
    for w in (wet.geoms if hasattr(wet, 'geoms') else [wet]):
        if w.is_empty or w.geom_type != 'LineString' or w.length < 2.5: continue
        uu = [(x - c.x) * sx + (y - c.y) * sy for x, y in w.coords]
        segs.append((min(uu), max(uu)))
    if not segs: continue
    openings = []
    for w0, w1 in segs:
        span = w1 - w0
        k = max(1, math.ceil(span / 16.0))              # piers every <=16 m on wide water
        pier = 1.2 if k > 1 else 0.0
        ow = (span - 0.8 - pier * (k - 1)) / k
        if ow < 1.5: continue
        for j in range(k):
            o0 = w0 + 0.4 + j * (ow + pier)
            apex = DECK_Y - 0.55
            spring = max(WATER_Z + 0.3, apex - min(ow / 2, 1.8))
            openings.append(_arch_outline(o0, o0 + ow, spring, apex))
    if not openings: continue
    face = Polygon([(umin, WATER_Z - 0.1), (umax, WATER_Z - 0.1), (umax, DECK_Y), (umin, DECK_Y)])
    face = face.difference(unary_union([Polygon(o) for o in openings]))
    for side, vv in ((1, vmax), (-1, vmin)):
        n3 = np.array([tx * side, 0.0, -ty * side])   # RD (x, y) -> scene (x, -z)
        for pg in comps(face):
            if pg.geom_type != 'Polygon' or pg.area < 0.05: continue
            ext = np.array(pg.exterior.coords)[:, :2]; verts = [ext]; rl = [len(ext)]
            for hh in pg.interiors: h2 = np.array(hh.coords)[:, :2]; verts.append(h2); rl.append(len(h2))
            v2 = np.vstack(verts).astype(np.float64)
            try: idx = np.array(earcut.triangulate_float64(v2, np.cumsum(rl).astype(np.uint32)), dtype=np.int32).reshape(-1, 3)
            except Exception: continue
            P3 = np.column_stack([c.x + sx * v2[:, 0] + tx * vv, c.y + sy * v2[:, 0] + ty * vv, v2[:, 1]])
            tri = to_scene(P3[idx].reshape(-1, 3)).reshape(-1, 3, 3)
            bridges.add(tri, n3, BRIDGE_COL); bridges.add(tri[:, ::-1, :], n3, BRIDGE_COL)
    # barrel vault + jambs: quads between the two faces along each opening outline
    for o in openings:
        for (u0, h0), (u1, h1) in zip(o[:-1], o[1:]):
            mx, mh = (u0 + u1) / 2, (h0 + h1) / 2
            ex, eh = u1 - u0, h1 - h0; ln = math.hypot(ex, eh) or 1.0
            nu, nh = eh / ln, -ex / ln                  # inward normal of the outline (toward the opening)
            om = (o[0][0] + o[-1][0]) / 2
            if (om - mx) * nu + (DECK_Y - 1.5 - mh) * nh < 0: nu, nh = -nu, -nh
            Q = [(u0, h0, vmin), (u1, h1, vmin), (u1, h1, vmax), (u0, h0, vmax)]
            P3 = np.array([[c.x + sx * u + tx * v, c.y + sy * u + ty * v, h] for u, h, v in Q])
            S = to_scene(P3)
            n3 = np.array([sx * nu, nh, -sy * nu])
            for t in ([S[0], S[1], S[2]], [S[0], S[2], S[3]]):
                t = np.array([t]); bridges.add(t, n3, BRIDGE_COL); bridges.add(t[:, ::-1, :], n3, BRIDGE_COL)
        n_arches += 1
print("bridge arches:", n_arches, "| skew decks left flat:", globals().get("n_skew", 0), "| skew deck sides m:", round(globals().get("n_skew_side_m", 0.0)))
# pin fixes (quays): lock gates from OSM (waterway=lock_gate), dark timber across the canal
LOCKS = []
if os.path.exists(OSM_WERF_FILE):
    for e in json.load(open(OSM_WERF_FILE))["elements"]:
        if e.get("tags", {}).get("waterway") != "lock_gate" or len(e.get("geometry", [])) < 2: continue
        pts = [(q["x"], q["y"]) for q in e["geometry"]]
        for a0, b0 in zip(pts[:-1], pts[1:]):
            L0 = math.hypot(b0[0] - a0[0], b0[1] - a0[1])
            if L0 < 0.3: continue
            ux, uy = (b0[0] - a0[0]) / L0, (b0[1] - a0[1]) / L0; nx, ny = -uy * 0.2, ux * 0.2
            for side in (1, -1):
                aa = (a0[0] + nx * side, a0[1] + ny * side); bb = (b0[0] + nx * side, b0[1] + ny * side)
                q = to_scene(np.array([(aa[0], aa[1], WATER_Z - 0.3), (bb[0], bb[1], WATER_Z - 0.3), (bb[0], bb[1], WHARF_Z + 0.9), (aa[0], aa[1], WHARF_Z + 0.9)]))
                n3 = np.array([nx * side * 5, 0.0, -ny * side * 5])
                bridges.add(np.array([[q[0], q[1], q[2]], [q[0], q[2], q[3]], [q[0], q[2], q[1]], [q[0], q[3], q[2]]]), n3, (0.30, 0.24, 0.18))
        c = LineString(pts).centroid
        LOCKS.append({"osm": "way/%d" % e["id"], "scene": [round(c.x - OX, 1), round(-(c.y - OY), 1)], "name": e.get("tags", {}).get("name")})
print("lock gates:", len(LOCKS))
nb = bridges.write(os.path.join(OUT, "bridges.bin"))

# ---------- pilot.json: update banks/centerline only, preserve everything else ----------
try:
    pj_path = os.path.join(OUT, "pilot.json")
    pj = json.load(open(pj_path))
    if WERF is not None and not WERF.is_empty:
        pj["werf_source"] = "ahn+osm"; pj["werf_arches"] = WERF_ARCHES; pj["werf_stats"] = WERF_STATS; pj["locks"] = LOCKS
    else:
        for k in ("werf_source", "werf_arches", "werf_stats"): pj.pop(k, None)
    if PILOT_BANKS is not None:
        pj["banks"] = PILOT_BANKS
        pj["centerline"] = NEW_CL
        pj["frames"] = PILOT_FRAMES
        pj["note"] = (pj.get("note", "") + " | r9: banks re-measured on rendered water footprint").strip(" |")
        json.dump(pj, open(pj_path, "w"), indent=1)
except Exception as e:
    print("pilot.json update skipped:", e)

def deck_metrics(gc, a, b, L):
    """interior-ring count (solidity) and max end gap to the water edge along span."""
    holes = sum(len(pg.interiors) for pg in comps(gc) if pg.geom_type == 'Polygon')
    c = gc.centroid
    if L <= 0: return holes, 0.0
    sx, sy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    dm, _ = ray_water(PREP_WATER, c, -sx, -sy, reach=60.0, step=0.5)
    dp, _ = ray_water(PREP_WATER, c, sx, sy, reach=60.0, step=0.5)
    coords = []
    for pg in comps(gc):
        if pg.geom_type == 'Polygon': coords.extend(pg.exterior.coords)
    ts = [(px - c.x) * sx + (py - c.y) * sy for px, py in coords]
    if not ts or dm is None or dp is None: return holes, 0.0
    tmin, tmax = min(ts), max(ts)
    # deck must reach the water edge on both sides; gap = how far it falls short
    gap = max(0.0, (tmin + dm), (dp - tmax))
    return holes, round(gap, 2)

# ---------- report ----------
report = {
    "raw_bridge_features": _br_raw_n,
    "alive_dedup_bridge_features": len(_br_alive),
    "kept_decks": len(kept),
    "dropped": [{"id": lid, "scene": sc, "reason": r} for lid, sc, r in dropped],
    "bridges": [],
    "water_area_before_m2": round(WATER_UNION.area if WATER_UNION else 0),
    "water_area_after_m2": round(FINAL_WATER.area),
    "gap_connectors": len(deck_corridors),
    "connector_skipped_over_land": conn_skipped,
    "small_gaps_closed": n_closed,
    "puddles_removed": puddles_removed,
    "water_components": len(comps(_cut)),          # r13: the RENDERED network (clipped to the boundary)
    "water_touches_boundary": bool(FINAL_WATER.distance(B.boundary) < 0.5),
    "verts": {"water": nw, "terrain": nt, "bridges": nb, "streets": ns, "green": ng},
}
for gc, p, a, b, L, short in kept:
    c = gc.centroid
    holes, end_gap = deck_metrics(gc, a, b, L)
    report["bridges"].append({
        "id": p.get('lokaal_id'),
        "scene": [round(c.x - OX, 1), round(-(c.y - OY), 1)],
        "rd": [round(c.x, 1), round(c.y, 1)],
        "area_m2": round(gc.area),
        "span_m": round(L, 1),
        "hoort_bij": p.get('hoort_bij_typeoverbrugging'),
        "span_water_fraction": round(water_frac(a, b), 2),
        "holes": holes,
        "end_gap_m": end_gap,
        "span_ends_scene": [[round(a[0] - OX, 1), round(-(a[1] - OY), 1)],
                            [round(b[0] - OX, 1), round(-(b[1] - OY), 1)]],
    })
json.dump(report, open(os.path.join(OUT, "bridge_report.json"), "w"), indent=1)
print("RAW bridge features:", len(_br_raw), "| alive dedup:", len(_br_alive),
      "| kept decks:", len(kept), "| dropped:", len(dropped))
print("water area before/after m2:", report["water_area_before_m2"], "->", report["water_area_after_m2"])
print("gap connectors:", len(deck_corridors), "| small gaps closed:", n_closed,
      "| puddles removed:", len(puddles_removed))
print("verts water/terrain/bridges/streets/green:", nw, nt, nb, ns, ng)
low = [b for b in report["bridges"] if b["span_water_fraction"] < 0.6]
print("kept decks with wet<0.6:", len(low))
for b in low: print("  ", b["id"][-12:], b["scene"], "wet", b["span_water_fraction"])