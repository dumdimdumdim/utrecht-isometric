#!/usr/bin/env python3
"""Regenerate the WATER / TERRAIN / BRIDGE surface assets from BGT, fixing the
Hoog Catharijne / station-area defects without touching scripts/process.py or the
other surface bins (streets/green) and building cells owned by other agents.

Fixes (all grounded in data/raw/bgt):
  1. Bridges: dedup overbruggingsdeel by lokaal_id (latest publication), drop ended
     registrations (ghost/historical versions), keep only the deck (type=dek), drop
     viaducts/fly-overs and unclassified decks that lie over dry land, clip to the
     city boundary (removes detached outer fragments).
  2. Bridge-ground-river junction: a canal-width water corridor is unioned under every
     kept deck so the span crosses water and the deck ends meet the banks.
  3. Dry canal segment NW of the station: the bend connecting the northern
     Catharijnesingel pond to the Oudegracht is re-flooded with a corridor traced
     through the real water polygons on both sides and under the current brug.
  4. Terrain is rebuilt as boundary MINUS water so no ground hides the new water.

Surface mesh logic (colours, levels, triangulation, wharf corridor) replicates
scripts/process.py exactly so the load-time recolor in src/loader.js still matches.
Writes ONLY: public/data/water.bin, terrain.bin, bridges.bin (+ bridge_report.json).
Run: python scripts/water.py
"""
import json, os, math, hashlib
import numpy as np
import mapbox_earcut as earcut
from shapely.geometry import shape, Polygon, MultiPolygon, Point, box, LineString
from shapely.ops import unary_union

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROC = os.path.join(ROOT, "data", "processed")
OUT = os.path.join(ROOT, "public", "data"); os.makedirs(OUT, exist_ok=True)
# raw BGT lives in the primary worktree (data/raw is gitignored in this worktree)
RAW = os.path.join(ROOT, "data", "raw")
if not os.path.isdir(os.path.join(RAW, "bgt")):
    cand = os.path.join(os.path.dirname(ROOT), "utrecht-isometric", "data", "raw")
    if os.path.isdir(os.path.join(cand, "bgt")): RAW = cand
OX, OY, OZ = 136680.0, 455680.0, 0.0
GROUND_Z = 3.0; WATER_Z = 0.5

def hseed(s): return int(hashlib.md5(s.encode()).hexdigest()[:8], 16)

class Mesh:
    def __init__(self): self.v = []
    def add(self, tris, n, col):
        for t in tris:
            for p in t:
                self.v.extend([float(p[0]), float(p[1]), float(p[2]),
                               float(n[0]), float(n[1]), float(n[2]), col[0], col[1], col[2]])
    def write(self, path):
        a = np.array(self.v, dtype=np.float32); a.tofile(path); return len(a) // 9

def to_scene(pts_rd):
    out = np.empty_like(pts_rd)
    out[:, 0] = pts_rd[:, 0] - OX; out[:, 1] = pts_rd[:, 2] - OZ; out[:, 2] = -(pts_rd[:, 1] - OY)
    return out

B = shape(json.load(open(os.path.join(PROC, "boundary.geojson")))['geometry'])

def load_layer(name):
    p = os.path.join(RAW, "bgt", name + ".geojson")
    if not os.path.exists(p): return []
    gj = json.load(open(p)); out = []
    for f in gj['features']:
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

def surface_mesh(layers, z, color, color2=None, clip=True, simp=0.4, minarea=2.0):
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
        for ext, holes in poly_tris(g):
            flat = ext[:, :2].astype(np.float64)
            verts = [flat]; ringlens = [len(flat)]
            for h in holes:
                hh = h[:, :2].astype(np.float64); verts.append(hh); ringlens.append(len(hh))
            allv2d = np.vstack(verts).astype(np.float64)
            # earcut wants CUMULATIVE ring end-indices, not per-ring lengths.
            rings = np.cumsum(ringlens).astype(np.uint32)
            try: idx = np.array(earcut.triangulate_float64(allv2d, rings), dtype=np.int32).reshape(-1, 3)
            except Exception: continue
            allpts = np.column_stack([allv2d[:, 0], allv2d[:, 1], np.full(len(allv2d), z)])
            tris = allpts[idx]; n = np.array([0, 1, 0])
            ts = to_scene(tris.reshape(-1, 3)).reshape(-1, 3, 3)
            col = color
            if color2 and (hseed(props.get('lokaal_id', 'x')) % 5 == 0): col = color2
            m.add(ts, n, col)
    return m

def layer_footprint(layers, clip=True, simp=0.4, minarea=2.0):
    """Union of the SAME clip+simplify+minarea polygons surface_mesh renders.
    Used to cut terrain so ground edges match the rendered water exactly (no
    overlap, no gap)."""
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

# ---------- water union (replicate process.py: ALL versions, area>5, unclipped) ----------
_wlayers = load_layer("waterdeel") + load_layer("ondersteunendwaterdeel")
_wpolys = [g for g, _p in _wlayers if not g.is_empty and g.area > 5]
WATER_UNION = unary_union(_wpolys) if _wpolys else None
_pilot_axis_rd = LineString([(136714, 455826), (136703, 455881), (136659, 455957)])
_pilot_corridor_rd = _pilot_axis_rd.buffer(5.5, resolution=8)
PILOT_WATER = WATER_UNION.union(_pilot_corridor_rd) if WATER_UNION is not None else _pilot_corridor_rd

# ---------- pilot reconciliation (replicate process.py for an identical wharf cut) ----------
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
PILOT_CORRIDOR = None
try:
    line = [[p[0] - OX, -(p[1] - OY)] for p in OUDE_RD[2:5]]
    fr2, tot2 = _sample(_smooth(line, 12), 1.6)
    xs = [f["x"] for f in fr2]; zs = [f["z"] for f in fr2]
    _span_rd = LineString([(f["x"] + OX, -f["z"] + OY) for f in fr2]).buffer(3.6, resolution=8)
    PILOT_CORRIDOR = PILOT_WATER.buffer(2.8 + 0.6).intersection(_span_rd)
except Exception as e:
    print("pilot reconciliation skipped:", e)

# ---------- bridge cleanup ----------
def dedup_alive(layers):
    best = {}
    for g, p in layers:
        lid = p.get('lokaal_id'); key = (p.get('lv_publicatiedatum') or '', p.get('tijdstip_registratie') or '')
        if lid not in best or key > best[lid][2]: best[lid] = (g, p, key)
    return [(g, p) for g, p, k in best.values() if not p.get('eind_registratie')]

def span_axis(g):
    """longest edge of the minimum rotated rectangle = bridge span (across the canal)."""
    r = g.minimum_rotated_rectangle; cs = list(r.exterior.coords)
    edges = [(cs[i], cs[i + 1]) for i in range(4)]
    e = max(edges, key=lambda ab: math.hypot(ab[1][0] - ab[0][0], ab[1][1] - ab[0][1]))
    (x0, y0), (x1, y1) = e
    L = math.hypot(x1 - x0, y1 - y0) or 1.0
    short = min(math.hypot(edges[i][1][0] - edges[i][0][0], edges[i][1][1] - edges[i][0][1]) for i in range(4))
    return (x0, y0), (x1, y1), L, short

_br_raw = load_layer("overbruggingsdeel")
_br_alive = dedup_alive(_br_raw)
# supporting structures (piers / abutments) — a real spanning deck rests on these
_sup_geoms = [g for g, p in _br_alive
              if p.get('type_overbruggingsdeel') in ('pijler', 'landhoofd', 'sloof')]
_sup_union = unary_union(_sup_geoms) if _sup_geoms else None
_lh_geoms = [g for g, p in _br_alive if p.get('type_overbruggingsdeel') == 'landhoofd']
_lh_union = unary_union(_lh_geoms) if _lh_geoms else None
kept = []; dropped = []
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
    # A long, unnamed deck lying entirely over open water (>98% of its area) with NO
    # pier/abutment within 3 m reaches neither bank — it is not a spanning bridge but
    # a quay/road surface misregistered as 'dek'. e.g. G0344..e537d9a6a126 (52.5 m,
    # 100% over the NW junction pond, 0 supports, span ends 0.2/4.9 m short of land).
    real_wet = (gc.intersection(WATER_UNION).area / gc.area) if WATER_UNION is not None else 0.0
    if L > 30 and not p.get('brug_naam') and not has_sup and real_wet > 0.98:
        dropped.append((lid, sc, 'floating deck fully over water, no supports (quay/road misregistered as dek)')); continue
    # Where the land approaches are registered separately as 'landhoofd', the dek
    # polygon should not also include them. Trim such a mostly-wet deck back to its
    # water-spanning core (+2 m onto the bank for the abutment). Fixes the inflated
    # 2025 registration of G0344..40207a539f35 (199->328 m² of land approach wings;
    # functional carriageway ~13 m wide) that rendered as an over-wide plaza slab.
    if _lh_union is not None and _lh_union.distance(g) < 3.0 and wet >= 5:
        trimmed = gc.intersection(PILOT_WATER.buffer(2.0))
        if not trimmed.is_empty and trimmed.area >= 8:
            gc = trimmed
            a, b, L, short = span_axis(gc)
    kept.append((gc, p, a, b, L, short))

# ---------- water corridors: dry NW bend + under every kept deck ----------
# NW bend: northern Catharijnesingel pond -> Oudegracht, under the current brug
# G0344.cef0b91b... (scene ~(-100,-290)). Traced through real alive water on both sides.
_nw_rd = LineString([(136478, 455986), (136512, 455982), (136548, 455976),
                     (136580, 455970), (136612, 455961), (136643, 455954), (136672, 455930)])
NW_CORRIDOR = _nw_rd.buffer(6.0, resolution=8)

deck_corridors = []
for gc, p, a, b, L, short in kept:
    c = gc.centroid
    sx, sy = (b[0] - a[0]) / L, (b[1] - a[1]) / L     # span direction (across canal)
    cx, cy = -sy, sx                                  # canal flow direction (along short axis)
    half = short / 2 + 4                              # extend along canal to reach both banks
    line = LineString([(c.x - cx * half, c.y - cy * half), (c.x + cx * half, c.y + cy * half)])
    deck_corridors.append(line.buffer(5.0, resolution=8))

EXTRA_WATER = unary_union([NW_CORRIDOR] + deck_corridors)
FINAL_WATER = PILOT_WATER.union(EXTRA_WATER)

# ---------- water mesh layers + the exact footprint they render ----------
gap_fill = EXTRA_WATER.difference(WATER_UNION) if WATER_UNION is not None else EXTRA_WATER
water_layers = _wlayers + [(_pilot_corridor_rd, {}), (gap_fill, {})]
# Rendered water footprint (same clip/simplify/minarea as surface_mesh below).
WATER_FOOTPRINT = layer_footprint(water_layers, clip=True, simp=0.25, minarea=5)

# ---------- terrain (boundary minus RENDERED water minus wharf corridor) ----------
# Cut by the simplified rendered footprint, not the raw FINAL_WATER: otherwise
# simplification nudges water edges past the cut and ground overlaps water.
_corridor = LineString(OUDE_RD).buffer(6.0 + 2.8, resolution=8)
if PILOT_CORRIDOR is not None and not PILOT_CORRIDOR.is_empty:
    _corridor = PILOT_CORRIDOR
_cut = WATER_FOOTPRINT if WATER_FOOTPRINT is not None else FINAL_WATER
# recede ground 2 cm from the rendered water edge so triangulation noise can
# never leave ground overlapping water (gap << 0.3 m, hidden under the wharf)
ground_poly = B.difference(_cut.buffer(0.02)).difference(_corridor)
gm = Mesh()
for ext, holes in poly_tris(ground_poly):
    flat = ext[:, :2].astype(np.float64); verts = [flat]; ringlens = [len(flat)]
    for h in holes:
        hh = h[:, :2].astype(np.float64); verts.append(hh); ringlens.append(len(hh))
    allv2d = np.vstack(verts).astype(np.float64); rings = np.cumsum(ringlens).astype(np.uint32)
    try: idx = np.array(earcut.triangulate_float64(allv2d, rings), dtype=np.int32).reshape(-1, 3)
    except Exception: continue
    allpts = np.column_stack([allv2d[:, 0], allv2d[:, 1], np.full(len(allv2d), GROUND_Z - 0.05)])
    tris = allpts[idx]; ts = to_scene(tris.reshape(-1, 3)).reshape(-1, 3, 3)
    gm.add(ts, np.array([0, 1, 0]), (0.930, 0.890, 0.800))
nt = gm.write(os.path.join(OUT, "terrain.bin"))

# ---------- water mesh (BGT layers + corridors that fill the dry gaps) ----------
water = surface_mesh(water_layers, WATER_Z, (0.420, 0.720, 0.720), clip=True, simp=0.25, minarea=5)
nw = water.write(os.path.join(OUT, "water.bin"))

# ---------- bridge mesh (kept decks only) ----------
bridges = surface_mesh([(g, p) for g, p, a, b, L, s in kept], GROUND_Z + 0.35,
                       (0.800, 0.769, 0.702), clip=False, simp=0.3, minarea=2)
nb = bridges.write(os.path.join(OUT, "bridges.bin"))

# ---------- report ----------
def water_frac(a, b):
    return sum(1 for t in np.linspace(0.1, 0.9, 9)
               if FINAL_WATER.contains(Point(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))) / 9.0
report = {
    "raw_bridge_features": len(_br_raw),
    "alive_dedup_bridge_features": len(_br_alive),
    "kept_decks": len(kept),
    "dropped": [{"id": lid, "scene": sc, "reason": r} for lid, sc, r in dropped],
    "bridges": [],
    "water_area_before_m2": round(WATER_UNION.area if WATER_UNION else 0),
    "water_area_after_m2": round(FINAL_WATER.area),
    "verts": {"water": nw, "terrain": nt, "bridges": nb},
}
for gc, p, a, b, L, short in kept:
    c = gc.centroid
    report["bridges"].append({
        "id": p.get('lokaal_id'),
        "scene": [round(c.x - OX, 1), round(-(c.y - OY), 1)],
        "rd": [round(c.x, 1), round(c.y, 1)],
        "area_m2": round(gc.area),
        "span_m": round(L, 1),
        "hoort_bij": p.get('hoort_bij_typeoverbrugging'),
        "span_water_fraction": round(water_frac(a, b), 2),
        "span_ends_scene": [[round(a[0] - OX, 1), round(-(a[1] - OY), 1)],
                            [round(b[0] - OX, 1), round(-(b[1] - OY), 1)]],
    })
json.dump(report, open(os.path.join(OUT, "bridge_report.json"), "w"), indent=1)
print("RAW bridge features:", len(_br_raw), "| alive dedup:", len(_br_alive),
      "| kept decks:", len(kept), "| dropped:", len(dropped))
print("water area before/after m2:", report["water_area_before_m2"], "->", report["water_area_after_m2"])
print("verts water/terrain/bridges:", nw, nt, nb)
print("\nKEPT BRIDGES (scene coords, span water fraction):")
for b in sorted(report["bridges"], key=lambda r: r["scene"][0]):
    print(f"  {b['id']} scene={b['scene']} span={b['span_m']}m hoort={b['hoort_bij']} wet={b['span_water_fraction']}")
print("\nDROPPED near station (scene x[-400,120] z[-400,120]):")
for lid, sc, reason in dropped:
    x, z = sc
    if -400 <= x <= 120 and -400 <= z <= 120:
        print(f"  {lid} scene={sc} reason={reason}")
