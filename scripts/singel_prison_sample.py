"""Sample: Singel by the former prison Wolvenplein (scene x 413, z -897), RD bbox below.

Step 1 (this file so far): read BGT water / roads / vegetation / bridges and the AHN DTM/DSM
clipped to the sample box, and print a summary. Nothing is written to public/data yet.

Run: ../utrecht-isometric/.venv/bin/python scripts/singel_prison_sample.py
"""
import json
from shapely.geometry import shape, box
from shapely.ops import unary_union

BGT = "/Users/Kos/projects/utrecht isometric map/utrecht-isometric/data/raw/bgt"
OX, OY = 136680.0, 455680.0           # scene origin (manifest origin_rd)
# RD box of the sample: scene x 413 +/- 150, z -897 +/- 150  ->  rd_x = x + OX, rd_y = OY - z
CX, CY, R = 413 + OX, OY + 897, 150.0
BOX = box(CX - R, CY - R, CX + R, CY + R)

def load(name):
    d = json.load(open(f"{BGT}/{name}.geojson"))
    out = []
    for f in d["features"]:
        g = shape(f["geometry"])
        if g.is_empty or not g.intersects(BOX):
            continue
        out.append((g.intersection(BOX), f["properties"]))
    return out

if __name__ == "__main__":
    for name in ["waterdeel", "overbruggingsdeel", "ondersteunendwaterdeel",
                 "wegdeel", "ondersteunendwegdeel", "begroeidterreindeel", "onbegroeidterreindeel"]:
        items = load(name)
        area = sum(g.area for g, _ in items)
        print(f"{name:26s} n={len(items):4d} area={area:9.0f} m2")


# ---------------------------------------------------------------------------
# Step 2: rasters + masks + bank zones for the sample box.
import math
import numpy as np
from PIL import Image as _Image
from shapely import contains_xy
from shapely.geometry import MultiPolygon, Polygon
from shapely.prepared import prep

AHN = "data/raw/ahn_prison"
RES = 0.5                     # m per pixel (AHN 0.5 m, WCS request)
X0, Y1 = 137000.0, 456760.0   # top-left corner of the WCS window (x min, y max)
WATER_Z = 0.5                 # manifest water_z, scene y = NAP
SLOPE_W = 12.0                # m: max width of the grass slope on the prison side (stops at the 1 m setback)
LIP = 0.30                    # m: lip at the water edge (owner rule)
SETBACK = 1.0                 # m: keep 1 m from paths and objects
KERB = 0.12                   # m: low kerb on the brick quay

def raster(name):
    a = np.array(_Image.open(f"{AHN}/{name}"), dtype=np.float64)
    a[a > 1e30] = np.nan
    return a

def pix_xy(shape):
    h, w = shape
    xs = X0 + (np.arange(w) + 0.5) * RES
    ys = Y1 - (np.arange(h) + 0.5) * RES
    return np.meshgrid(xs, ys)

def to_scene(x, y):
    return x - OX, -(y - OY)       # scene x, scene z (z = -(rd_y - OY))

def mask_from(items, shape, X, Y):
    m = np.zeros(shape, bool)
    for g, _ in items:
        for p in getattr(g, "geoms", [g]):
            if p.geom_type != "Polygon": continue
            pp = prep(p)
            sub = p.bounds
            ix = (X >= sub[0]) & (X <= sub[2]) & (Y >= sub[1]) & (Y <= sub[3])
            if not ix.any(): continue
            hit = np.zeros(shape, bool)
            hit[ix] = contains_xy(p, X[ix], Y[ix])
            m |= hit
    return m


def dilate(m, k):
    """Binary dilation by k px (square), numpy only (scipy is not in the venv)."""
    if k <= 0: return m.copy()
    out = m.copy()
    for _ in range(k):
        o = out.copy()
        o[1:, :] |= out[:-1, :]; o[:-1, :] |= out[1:, :]
        o[:, 1:] |= out[:, :-1]; o[:, :-1] |= out[:, 1:]
        out = o
    return out

def flood(seed, allowed):
    """4-connected flood fill of `allowed` from seed (row, col)."""
    seen = np.zeros_like(allowed)
    stack = [seed]; seen[seed] = True
    h, w = allowed.shape
    while stack:
        r, c = stack.pop()
        for rr, cc in ((r+1, c), (r-1, c), (r, c+1), (r, c-1)):
            if 0 <= rr < h and 0 <= cc < w and allowed[rr, cc] and not seen[rr, cc]:
                seen[rr, cc] = True; stack.append((rr, cc))
    return seen

def water_distance(water, kmax):
    """Distance in metres from the water edge for land pixels, up to kmax px (inf beyond)."""
    dist = np.full(water.shape, np.inf)
    cur = water.copy()
    for k in range(1, kmax + 1):
        nxt = dilate(water, k)
        dist[nxt & ~water & ~np.isfinite(dist)] = k * RES
    return dist

def build():
    dtm = raster("dtm_05m_prison.tif"); dsm = raster("dsm_05m_prison.tif")
    shp = dtm.shape
    X, Y = pix_xy(shp)
    water = mask_from(load("waterdeel") + load("ondersteunendwaterdeel"), shp, X, Y)
    roads = mask_from(load("wegdeel") + load("ondersteunendwegdeel") + load("overbruggingsdeel"), shp, X, Y)
    obj = np.nan_to_num(dsm - dtm, nan=0.0) > 1.5            # buildings, walls, trees
    obj_d = dilate(obj, int(round(SETBACK / RES)))           # 1 m setback from objects
    blocked = water | roads | obj_d
    # prison side: the land inside the canal loop, seeded at the middle of the box (the prison block)
    seed = (shp[0] // 2, shp[1] // 2)
    prison = flood(seed, ~blocked)
    land = ~water & ~roads & ~obj
    dist = water_distance(water, int(round((SLOPE_W + 2) / RES)))
    near = np.isfinite(dist) & (dist <= SLOPE_W)
    # quay: full brick pavement down to the water; trees stay on it (no crown subtraction)
    # prison side = everything inside the roads and water loop, objects ignored (the setback
    # band between the wall and the water is still prison land, so it gets grass, not brick)
    inside = flood(seed, ~(water | roads))
    grass = near & inside & ~roads & ~obj
    quay = near & ~water & ~roads & ~inside
    print("water px", water.sum(), "roads", roads.sum(), "objects", obj.sum(),
          "prison-side land px", prison.sum(), "grass px", grass.sum(), "quay px", quay.sum())
    return dict(dtm=dtm, dsm=dsm, water=water, roads=roads, obj=obj, prison=prison,
                grass=grass, quay=quay, dist=dist, X=X, Y=Y)

def export(g):
    """Write the grass-slope and brick-quay zones as scene-coordinate polygons plus a height grid."""
    import json as _json
    from shapely.ops import unary_union as _union
    dtm, X, Y, dist = g["dtm"], g["X"], g["Y"], g["dist"]
    grass, quay = g["grass"], g["quay"]
    # the slope runs from the lip up to the AHN ground just inside the grass band (prison side)
    ring = dilate(grass, 4) & ~grass & g["prison"] & ~g["obj"]
    z_top = float(np.nanmedian(dtm[ring]))
    z_w = WATER_Z + LIP                              # water edge: 30 cm lip above the water
    dmax = float(np.nanmax(dist[grass]))
    z = np.full(dtm.shape, np.nan)
    t = np.clip(dist / dmax, 0, 1)
    z[grass] = (z_w + (z_top - z_w) * t)[grass]
    z[quay] = z_w                                    # flat herringbone paving, no slope
    print(f"grass: lip {z_w:.2f}, top {z_top:.2f} at {dmax:.1f} m (NAP); grass px {grass.sum()}, quay px {quay.sum()}")
    feats = []
    for name, m, zz in (("grass_slope", grass, z), ("brick_quay", quay, z)):
        boxes = []
        for r, c in zip(*np.nonzero(m)):
            x, y = X[r, c], Y[r, c]
            boxes.append(box(x - RES/2, y - RES/2, x + RES/2, y + RES/2))
        geom = _union(boxes).buffer(0.01).buffer(-0.01).simplify(0.25)
        geoms = list(getattr(geom, "geoms", [geom]))
        vals = z[m]
        for gp in geoms:
            if gp.is_empty or gp.area < 1.0: continue
            sx, sz = [], []
            cx, cy = np.array(gp.exterior.coords).T
            feats.append({"type": "Feature",
                          "properties": {"kind": name, "z_min": round(float(np.nanmin(vals)), 2),
                                         "z_max": round(float(np.nanmax(vals)), 2)},
                          "geometry": {"type": "Polygon",
                                       "coordinates": [[[round(float(a - OX), 2), round(float(-(b - OY)), 2)]
                                                        for a, b in gp.exterior.coords]]}})
    out = {"type": "FeatureCollection", "crs": "scene (x, z); RD = scene x + 136680, RD y = 455680 - scene z",
           "features": feats}
    _json.dump(out, open("data/processed/singel_prison_zones.geojson", "w"))
    print("zones written:", len(feats), "features")
    np.savez_compressed("data/processed/singel_prison_heights.npz", z=z, grass=grass, quay=quay)


if __name__ == "__main__":
    import sys
    if "--grid" in sys.argv:
        g = build()
        np.savez_compressed("data/processed/singel_prison_grid.npz",
                            **{k: g[k] for k in ["water", "roads", "obj", "prison", "grass", "quay", "dist"]})
        print("grid saved")
    if "--export" in sys.argv:
        export(build())
