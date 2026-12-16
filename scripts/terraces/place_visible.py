"""Café terraces, visible placement (redo of place_street.py).

Fixes two errors of the earlier steps:
  * scene z is -(RD y - 455680) (src/config.js, scripts/bank_sample.py); osm_cafes.py and
    place_street.py used +(RD y - 455680), so every venue was mirrored north-south and the
    'inside the Singel' test ran on mirrored points;
  * depth grows towards the camera (motion.js hides a boat where depth > expected);
    place_street.py had the sign the other way round.

For each OSM venue with outdoor_seating=yes inside the Singel (the SAMPLE nearest the start
view), candidate spots are pavement cells (BGT voetpad / voetgangersgebied / woonerf) within
MAX_R m of the venue. A spot is kept only if a sprite standing there is fully visible: rays
from points of the sprite (both sides, three heights) towards the camera (+frame.d) must not
pass below any occluder: 3DBAG roofs (b3_h_dak_70p), the street level (+3.0 m NAP) seen from
the wharf (+0.8), and street-tree canopies (bomen, 3..12 m). Up to GROUPS table groups per
venue, nearest the venue first, at least SPACING m apart.

Writes: public/data/terraces.json        (items in scene coords, ground y, sprite file)
        data/processed/terraces_visible.json (per-venue report)
Run:    python3 scripts/terraces/place_visible.py   (numpy, PIL, shapely, pyproj)
"""
import glob, gzip, json, math, os
import numpy as np
from PIL import Image, ImageDraw
from pyproj import Transformer
from shapely.geometry import shape, Point, Polygon, LineString
from shapely.ops import unary_union
from shapely.prepared import prep

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.chdir(ROOT)
OX, OY = 136680.0, 455680.0
SAMPLE = 15
START = (97.5, -175.0)          # painted.html start view (scene x, z)
STREET_Y, WERF_Y, WATER_Y = 3.0, 0.8, 0.5
MAX_R = 25.0                    # m from the venue point
GROUPS, SPACING = 3, 3.2
RES = 0.5                       # raster cell, m
HALF_W = 1.3                    # half sprite width on screen, m
TOPS = (0.3, 1.5, 2.8)
LOW_TOPS = (0.3, 1.4)          # wharf: tables without parasols (low, so more of them stay visible)          # heights above ground tested along each ray, m
CLEAR = 0.7                     # free radius around a spot (no building / water / wharf edge)


def sc(x, y):
    return x - OX, -(y - OY)


def sc_geom(g):
    from shapely.affinity import affine_transform
    return affine_transform(g, [1, 0, 0, -1, -OX, OY])


# --- venues -------------------------------------------------------------
to_rd = Transformer.from_crs(4326, 28992, always_xy=True)
edge = Polygon(json.load(open('data/processed/singel_inner_edge_auto.geojson'))['geometry']['coordinates'][0])
venues = []
for e in json.load(open('data/processed/osm_cafes_raw.json'))['elements']:
    t = e['tags']
    if t.get('outdoor_seating') != 'yes':
        continue
    lat = e.get('lat', e.get('center', {}).get('lat')); lon = e.get('lon', e.get('center', {}).get('lon'))
    x, z = sc(*to_rd.transform(lon, lat))
    if edge.contains(Point(x, z)):
        venues.append(dict(id=f"{e['type']}/{e['id']}", name=t.get('name', ''), amenity=t['amenity'], x=x, z=z))
print('outdoor venues inside the Singel:', len(venues))
venues.sort(key=lambda v: math.hypot(v['x'] - START[0], v['z'] - START[1]))
venues = venues[:SAMPLE]
# wharf venues (owner, 2026-12-16): cafés and restaurants in the Oudegracht wharf cellars,
# address 'Oudegracht aan de Werf'; nearly all have a wharf terrace, tagged or not.
# Their tables go on the wharf itself (+0.8 m NAP), never up on the street.
seen = {v['id'] for v in venues}
for e in json.load(open('data/processed/osm_cafes_raw.json'))['elements']:
    t = e['tags']
    if 'aan de werf' not in (t.get('addr:street') or '').lower() or f"{e['type']}/{e['id']}" in seen:
        continue
    lat = e.get('lat', e.get('center', {}).get('lat')); lon = e.get('lon', e.get('center', {}).get('lon'))
    x, z = sc(*to_rd.transform(lon, lat))
    venues.append(dict(id=f"{e['type']}/{e['id']}", name=t.get('name', ''), amenity=t['amenity'], x=x, z=z, werf=True))
# big terrace areas named by the owner (2026-12-16): filled with rows of tables.
#   neude: the west half of the Neude square (BGT voetpad 2000 m2, x -106..-67), Kalis / Luifel side
#   tolsteeg: between the Herman Berkien statue and café Ledig Erf (Tolsteegbrug)
#   archief: the courtyard of Expo Het Utrechts Archief (Hamburgerstraat 28); open ground, any BGT class
#   (Domtoren - Sweet Bledi corner: Sweet Bledi not found in OSM / Nominatim, waiting for the owner)
AREAS = [
    # behind the Domtoren seen from the camera, towards the houses on its left (owner's mark):
    # mostly hidden by the tower, so spots only need SOME visible part; the depth tiles here
    # hide the rest per pixel in the browser
    dict(name='Domtoren (Sweet Bledi corner)', x=80.0, z=-198.0, r=24.0, half=None, any_ground=False, occluded_ok=True),
    # Tolsteeg: the two outlines the owner drew on the live map (2026-12-16), screen -> ground at
    # street level through the zoom-40 capture (scale 1.27, matched on the awnings and the bridge post)
    dict(name='Tolsteeg (Herman Berkien - Ledig Erf)', x=260.0, z=818.0, r=30.0, half=None, any_ground=True, roads_ok=True,
         masked=True, polys=[[(245.0, 814.0), (245.0, 810.6), (249.1, 806.5), (255.0, 802.9), (256.6, 804.3), (258.8, 809.2),
                              (256.0, 813.0), (249.8, 816.4), (246.6, 816.0)],
                             [(254.2, 830.2), (251.7, 824.1), (254.9, 819.8), (260.2, 816.2), (265.7, 816.5), (269.2, 818.9),
                              (273.9, 827.2), (269.5, 830.9), (263.7, 833.0), (257.5, 834.1)]]),
    # the broad bridge deck over the Oudegracht west of the Domtoren (owner's outline): street level
    # over the water, so the ground raster (water) is overridden; depth tiles hide the house on it
    dict(name='Bridge by the Domtoren', x=26.0, z=-204.0, r=14.0, half=None, any_ground=True, roads_ok=True,
         force_y=3.0, occluded_ok=True, polys=[[(18.9, -198.5), (15.8, -206.7), (17.6, -212.8), (25.3, -215.6), (32.0, -211.3),
                                                (36.4, -202.4), (33.8, -194.7), (28.5, -193.9), (23.3, -194.1)]]),
    # Louis Hartlooper cinema: one row on the pavement along its west facade, partly behind the building
    dict(name='Louis Hartlooper (cinema)', x=282.0, z=821.0, r=20.0, half=None, any_ground=True, roads_ok=True,
         masked=True, spacing=2.4, polys=[[(283.5, 830.1), (281.5, 825.0), (279.6, 818.3), (278.4, 813.3), (279.4, 811.8),
                                            (282.0, 813.0), (283.4, 816.6), (284.3, 821.2), (285.9, 826.7), (286.9, 830.6)]]),
    dict(name='Het Utrechts Archief - Expo', x=201.7, z=3.1, r=22.0, half=None, any_ground=True),
]
# the owner's red marks on screenshots (scripts/terraces/marks_to_ground.py): an outline is
# filled with tables on a 2.8 m grid, a stroke gets one row every 2.8 m; a band turns a stroke
# into a strip that wide (Neude: the strip along the house row, partly behind the houses).
MARK_FILES = {'neude': dict(name='Neude (Kalis)', band=4.5), 'werven': dict(name='Oudegracht wharves (marked)'),
              'stadhuis': dict(name='Stadhuisbrug square')}
from shapely.geometry import LineString as _LS
for fn, cfg in MARK_FILES.items():
    pth = f'data/processed/owner_marks/{fn}.json'
    if not os.path.exists(pth):
        continue
    cand = []
    for mk_ in json.load(open(pth))['marks']:
        pts = mk_['pts']
        if mk_['type'] == 'line' and (len(pts) < 2 or _LS(pts).length < 5.0):
            continue                                   # stray red pixels (red roofs), not a mark
        if mk_['type'] == 'line' and not cfg.get('band'):
            ln = _LS(pts); ys_ = mk_['ys']
            for t_ in np.arange(0.0, ln.length + 0.01, 2.8):
                q_ = ln.interpolate(t_)
                k_ = min(len(ys_) - 1, int(t_ / max(ln.length, 1e-6) * (len(ys_) - 1) + 0.5))
                cand.append((q_.x, q_.y, ys_[k_]))
        else:
            poly_ = Polygon(pts) if mk_['type'] == 'area' else _LS(pts).buffer(cfg['band'] / 2)
            x0_, z0_, x1_, z1_ = poly_.bounds
            yv = mk_.get('y') or float(np.median(mk_.get('ys', [3.0])))
            for gx_ in np.arange(x0_, x1_ + 0.01, 2.8):
                for gz_ in np.arange(z0_, z1_ + 0.01, 2.8):
                    if poly_.contains(Point(gx_, gz_)):
                        cand.append((gx_, gz_, yv))
    cx_ = float(np.mean([c[0] for c in cand])); cz_ = float(np.mean([c[1] for c in cand]))
    AREAS.append(dict(name=cfg['name'], x=cx_, z=cz_, r=0, half=None, any_ground=True, cand=cand))
for a in AREAS:
    venues.append(dict(id='area/' + a['name'], name=a['name'], amenity='area', x=a['x'], z=a['z'], werf=False, area=a))
for v in venues:
    v.setdefault('werf', False)
    v.setdefault('area', None)
print('venues:', len(venues), '| on the wharf:', sum(v['werf'] for v in venues))

# --- raster extent --------------------------------------------------------
vx = [v['x'] for v in venues]; vz = [v['z'] for v in venues]
X0, X1 = min(vx) - 60, max(vx) + 220
Z0, Z1 = min(vz) - 60, max(vz) + 220      # +d points to +x, +z: occluders lie that way
NX, NZ = int((X1 - X0) / RES) + 1, int((Z1 - Z0) / RES) + 1
print('raster', NX, 'x', NZ)


def to_img(coords):
    return [((x - X0) / RES, (z - Z0) / RES) for x, z in coords]


def fill(draw, g, val):
    for p in (g.geoms if hasattr(g, 'geoms') else [g]):
        if p.geom_type != 'Polygon' or p.is_empty:
            continue
        draw.polygon(to_img(p.exterior.coords), fill=val)
        for r in p.interiors:
            draw.polygon(to_img(r.coords), fill=None)  # holes are rare; ignored


box = Polygon([(X0, Z0), (X1, Z0), (X1, Z1), (X0, Z1)])

# ground level: street, then wharf, then water
ground = Image.new('F', (NX, NZ), STREET_Y); gd = ImageDraw.Draw(ground)
werf = sc_geom(shape(json.load(open('data/processed/werf.geojson'))['geometry']))
fill(gd, werf.intersection(box), WERF_Y)
water = []
for f in json.load(open('data/raw/bgt/waterdeel.geojson'))['features']:
    if f['properties'].get('eind_registratie') is not None:   # retired BGT versions
        continue
    g = sc_geom(shape(f['geometry']))
    if g.intersects(box):
        water.append(g); fill(gd, g.intersection(box), WATER_Y)
G = np.asarray(ground, np.float32).copy()

# buildings (3DBAG LoD0 footprints, roof 70th percentile)
bimg = Image.new('F', (NX, NZ), 0.0); bd = ImageDraw.Draw(bimg)
blds = []
for fn in sorted(glob.glob('data/raw/3dbag/*.city.json.gz')):
    j = json.load(gzip.open(fn))
    s, tr = j['transform']['scale'], j['transform']['translate']
    V = j['vertices']
    for o in j['CityObjects'].values():
        if o['type'] != 'Building':
            continue
        a = o.get('attributes', {})
        h = a.get('b3_h_dak_max')
        if h is None:
            continue
        for geo in o.get('geometry', []):
            if geo['type'] != 'MultiSurface':
                continue
            for surf in geo['boundaries']:
                ring = [sc(V[i][0] * s[0] + tr[0], V[i][1] * s[1] + tr[1]) for i in surf[0]]
                if len(ring) < 3:
                    continue
                xs = [p[0] for p in ring]; zs = [p[1] for p in ring]
                if max(xs) < X0 or min(xs) > X1 or max(zs) < Z0 or min(zs) > Z1:
                    continue
                blds.append((h, ring))
blds.sort(key=lambda b: b[0])
for h, ring in blds:
    bd.polygon(to_img(ring), fill=float(h))
B = np.asarray(bimg, np.float32).copy()
print('buildings in raster:', len(blds))

# street trees: canopy 3..12 m, radius by age
tree_lo = np.full((NZ, NX), np.inf, np.float32); tree_hi = np.zeros((NZ, NX), np.float32)
for f in json.load(open('data/raw/bomen/bomen.geojson'))['features']:
    x, z = sc(*f['geometry']['coordinates'][:2])
    if not (X0 <= x <= X1 and Z0 <= z <= Z1):
        continue
    try:
        yr = int(f['properties'].get('Plantjaar') or 1990)
    except ValueError:
        yr = 1990
    r = 1.5 if yr >= 2010 else (2.0 if yr >= 1995 else 2.5)   # painted trees are small
    ci, cj = int((x - X0) / RES), int((z - Z0) / RES); rr = int(r / RES)
    j0, j1, i0, i1 = max(0, cj - rr), min(NZ, cj + rr + 1), max(0, ci - rr), min(NX, ci + rr + 1)
    jj, ii = np.mgrid[j0:j1, i0:i1]
    m = (ii - ci) ** 2 + (jj - cj) ** 2 <= rr * rr
    sub_lo = tree_lo[j0:j1, i0:i1]; sub_hi = tree_hi[j0:j1, i0:i1]
    sub_lo[m] = np.minimum(sub_lo[m], STREET_Y + 2.5); sub_hi[m] = np.maximum(sub_hi[m], STREET_Y + 9.0)

# --- visibility -----------------------------------------------------------
FR = json.load(open('public/tiles_painted_ring/manifest.json'))['frame']
d = np.array(FR['d']); right = np.array(FR['right'])
TS = np.arange(0.4, 130.0 / d[1], RES * 0.8)          # ray up to ~130 m above
STEP = d[None, :] * TS[:, None]


def cell(x, z):
    i = np.floor((x - X0) / RES).astype(int); j = np.floor((z - Z0) / RES).astype(int)
    ok = (i >= 0) & (i < NX) & (j >= 0) & (j < NZ)
    return np.clip(i, 0, NX - 1), np.clip(j, 0, NZ - 1), ok


# depth tiles of the 3D model (the painting's base), level 5, only around the Dom:
# where they exist they decide, with the same rule as the boats and the JS layer.
MAN = json.load(open('public/tiles_painted_ring/manifest.json'))
DM = MAN['depth']; DL = 5; DK = 2 ** DL; DS = FR['s0'] * DK; DW, DH = FR['W0'] * DK, FR['H0'] * DK
C = np.array(FR['C']); UP = np.array(FR['up'])
_dcache = {}


def depth_px(px, py):
    tx, ty = int(px // 512), int(py // 512)
    if (tx, ty) not in _dcache:
        fn = f'public/tiles/depth/{DL}/{tx}_{ty}.png'
        if [tx, ty] in DM['levels'][str(DL)]['tiles'] and os.path.exists(fn):
            a = np.asarray(Image.open(fn).convert('RGB')).astype(np.int64)
            v = a[..., 0] * 65536 + a[..., 1] * 256 + a[..., 2]
            _dcache[(tx, ty)] = np.where(v >= 16777215, -np.inf, DM['min'] + v / 16777215 * (DM['max'] - DM['min']))
        else:
            _dcache[(tx, ty)] = None
    t = _dcache[(tx, ty)]
    return None if t is None else t[int(py) - ty * 512, int(px) - tx * 512]


def visible_depth(x, z, y0, tops=TOPS):
    """True/False from the depth tiles, None where they are missing"""
    for side in (-HALF_W, 0.0, HALF_W):
        for dy in tops:
            p = np.array([x + right[0] * side, y0 + dy, z + right[2] * side]) - C
            px, py = DW / 2 + p @ right * DS, DH / 2 - p @ UP * DS
            sd = depth_px(px, py)
            if sd is None or sd <= DM['min'] + 1e-6:   # 0 = clamped: beyond the encoded range, unknown
                return None
            if sd > p @ d + 0.8:
                return False
    return True


def visible(x, z, y0, tops=None):
    tops = tops or TOPS
    vd = visible_depth(x, z, y0, tops)
    if vd is not None:
        return vd
    for side in (-HALF_W, 0.0, HALF_W):
        for dy in tops:
            p = np.array([x + right[0] * side, y0 + dy, z + right[2] * side])
            q = p[None, :] + STEP
            i, j, ok = cell(q[:, 0], q[:, 2])
            y = q[:, 1]
            hit = ok & ((y < B[j, i]) | (y < G[j, i] - 0.05) | ((y > tree_lo[j, i]) & (y < tree_hi[j, i])))
            if hit.any():
                return False
            # the spot itself under a canopy
    i, j, _ = cell(np.array([x]), np.array([z]))
    if tree_hi[j[0], i[0]] > 0:
        return False
    return True


def clear(x, z, y0):
    """no building, water or level change within CLEAR m"""
    rr = int(CLEAR / RES)
    ci, cj = int((x - X0) / RES), int((z - Z0) / RES)
    sb = B[cj - rr:cj + rr + 1, ci - rr:ci + rr + 1]; sg = G[cj - rr:cj + rr + 1, ci - rr:ci + rr + 1]
    return sb.size and (sb <= 0).all() and (np.abs(sg - y0) < 0.1).all()


# pavement
PAVE = {'voetpad', 'voetgangersgebied', 'woonerf', 'rijbaan lokale weg', 'parkeervlak'}
pave = []
for f in json.load(open('data/raw/bgt/wegdeel.geojson'))['features']:
    if f['properties'].get('functie') not in PAVE or f['properties'].get('eind_registratie') is not None:
        continue
    g = sc_geom(shape(f['geometry']))
    if g.intersects(box):
        pave.append(g)
for f in json.load(open('data/raw/bgt/onbegroeidterreindeel.geojson'))['features']:
    if f['properties'].get('fysiek_voorkomen') not in ('open verharding', 'gesloten verharding', 'erf') \
            or f['properties'].get('eind_registratie') is not None:
        continue
    g = sc_geom(shape(f['geometry']))
    if g.intersects(box):
        pave.append(g)
pave.append(werf.intersection(box))   # Oudegracht wharves: the classic terraces
pave_u = prep(unary_union(pave).difference(unary_union(water)))
road_u = prep(unary_union([sc_geom(shape(f['geometry'])) for f in json.load(open('data/raw/bgt/wegdeel.geojson'))['features']
                           if f['properties'].get('eind_registratie') is None and shape(f['geometry']).intersects(
                               Polygon([(X0 + OX, -Z0 + OY), (X1 + OX, -Z0 + OY), (X1 + OX, -Z1 + OY), (X0 + OX, -Z1 + OY)]))]))
print('pavement polygons:', len(pave))

idx = json.load(open('public/sprites/terraces/index.json'))
PARASOL = list(range(31, 49))
PEOPLE = list(range(13, 31))
WAITER = list(range(49, 55))

# one row along the facade: a street group stands within FACADE_M of a building, so the
# tables never fill a street (owner, 2026-12-16)
from scipy.ndimage import distance_transform_edt
FD = distance_transform_edt(B <= 0) * RES
FACADE_M = 2.8
# narrow streets: tables along one wall only (owner, 2026-12-16). Street width at a spot =
# distance to its own wall + free run across, away from that wall, to the next building.
NARROW_M = 10.0
ALLEY_M = 5.5          # very narrow alleys: no tables at all (owner, 2026-12-16)
GZ, GX = np.gradient(FD)


def across(gx, gz):
    """(width m, unit vector away from the nearest wall)"""
    ci, cj, _ = cell(np.array([gx]), np.array([gz]))
    ax, az = GX[cj[0], ci[0]], GZ[cj[0], ci[0]]
    n = math.hypot(ax, az)
    if n < 1e-6:
        return 99.0, (0.0, 0.0)
    ax, az = ax / n, az / n
    for t in np.arange(0.5, 20.0, RES):
        i2, j2, ok = cell(np.array([gx + ax * t]), np.array([gz + az * t]))
        if not ok[0]:
            break
        if B[j2[0], i2[0]] > 0:
            return FD[cj[0], ci[0]] + t, (ax, az)
    return 99.0, (ax, az)
# Baked occlusion where there are no depth tiles: a billboard grid around the anchor, MASK_CELL
# metres, u along the screen right, v up the screen; a cell is hidden when the ray from it to the
# camera passes below a 3DBAG roof (b3_h_dak_max). Decoded in terraces.js.
MASK_CELL, MASK_U, MASK_V = 0.1, (-1.7, 1.7), (-0.3, 3.9)
import base64


def occl_mask(x, z, y0):
    us = np.arange(MASK_U[0] + MASK_CELL / 2, MASK_U[1], MASK_CELL)
    vs = np.arange(MASK_V[1] - MASK_CELL / 2, MASK_V[0], -MASK_CELL)     # rows top to bottom
    P = np.array([x, y0, z])
    hid = np.zeros((len(vs), len(us)), bool)
    for r, vv in enumerate(vs):
        for c, uu in enumerate(us):
            q = (P + right * uu + UP * vv)[None, :] + STEP
            i, j, ok = cell(q[:, 0], q[:, 2])
            y = q[:, 1]
            hid[r, c] = bool((ok & (y < B[j, i])).any())   # roofs only: cells below the anchor would 'hit' the street
    return dict(w=len(us), h=len(vs), cell=MASK_CELL, u0=MASK_U[0], v1=MASK_V[1],
                bits=base64.b64encode(np.packbits(hid.ravel()).tobytes()).decode()), float(hid.mean()), \
        bool((~hid[: int(len(vs) * 0.45), 8:-8]).mean() > 0.35)


# animation variants (owner: every ~5 s a table changes, as if guests come and go).
# Parasol tables only swap within one parasol colour; tables without parasol swap
# among the people tables and the empty furnished ones.
PARASOL_SETS = [[31, 38, 40, 47], [32, 36, 41, 45], [33, 42], [34, 43], [35, 44], [37, 46], [39, 48]]
PEOPLE_ALTS = PEOPLE + [4, 5, 6]
FILE = lambda i: idx[i]['file']

items, report = [], []
for vi, v in enumerate(venues):
    if v['area']:
        a = v['area']; chosen = []
        if a.get('poly_at'):
            a['poly'] = next(g for g in pave if g.contains(Point(*a['poly_at'])))
        if a.get('cand'):                       # owner's red marks (marks_to_ground.py)
            for gx, gz, y0 in a['cand']:
                i, j, ok = cell(np.array([gx]), np.array([gz]))
                if not ok[0] or G[j[0], i[0]] < 0.6:
                    continue                     # off the raster or on the water
                rr = int(0.8 / RES)
                if (B[j[0] - rr:j[0] + rr + 1, i[0] - rr:i[0] + rr + 1] > 0).any():
                    continue
                if any(math.hypot(gx - it['x'], gz - it['z']) < a.get('spacing', 2.6) for it in items) or \
                        any(math.hypot(gx - c[1], gz - c[2]) < a.get('spacing', 2.6) for c in chosen):
                    continue
                vd = [visible_depth(gx + right[0] * s_, gz + right[2] * s_, y0, (2.0 if y0 < 2 else 2.6,)) for s_ in (-1.2, 0, 1.2)]
                if all(q is not None for q in vd):
                    if any(vd):
                        chosen.append((0.0, gx, gz, y0))
                else:
                    mk = occl_mask(gx, gz, y0)
                    if mk[2]:
                        chosen.append((0.0, gx, gz, y0, mk[0]))
        else:
            for gx in np.arange(a['x'] - a['r'], a['x'] + a['r'] + 0.01, 2.8):
                for gz in np.arange(a['z'] - a['r'], a['z'] + a['r'] + 0.01, 2.8):
                    if math.hypot(gx - a['x'], gz - a['z']) > a['r']:
                        continue
                    if a['half'] and (-0.3549 * (gx - a['half'][1]) - 0.4235 * (gz - a['half'][2])) >= 0:
                        continue                     # keep the half nearer the screen bottom (owner's mark)
                    if a.get('polys') and not any(Polygon(pp).buffer(a.get('grow', 0.0)).contains(Point(gx, gz)) for pp in a['polys']):
                        continue
                    if a.get('poly_at') and not a['poly'].contains(Point(gx, gz)):
                        continue                     # only the square itself
                    if not a['any_ground'] and not pave_u.contains(Point(gx, gz)):
                        continue
                    if a['any_ground'] and not a.get('roads_ok') and road_u.contains(Point(gx, gz)):
                        continue                     # courtyard: off the streets
                    i, j, ok = cell(np.array([gx]), np.array([gz]))
                    if not ok[0] or B[j[0], i[0]] > 0:
                        continue
                    y0 = a.get('force_y') or float(G[j[0], i[0]])
                    if y0 < 2 or any(math.hypot(gx - it['x'], gz - it['z']) < a.get('spacing', 2.6) for it in items):
                        continue
                    if a.get('force_y'):
                        rr = int(CLEAR / RES)
                        if (B[j[0] - rr:j[0] + rr + 1, i[0] - rr:i[0] + rr + 1] > 0).any():
                            continue
                    elif not clear(gx, gz, y0):
                        continue
                    if a.get('near_bld') and FD[j[0], i[0]] > a['near_bld']:
                        continue
                    if a.get('edge_of'):
                        sq = a.setdefault('sq', next(g for g in pave if g.contains(Point(*a['edge_of']))))
                        if sq.exterior.distance(Point(gx, gz)) > a['edge_m']:
                            continue
                    if a.get('masked'):
                        mk = occl_mask(gx, gz, y0)
                        if mk[2]:                        # some of the top (parasol / heads) visible
                            chosen.append((0.0, gx, gz, y0, mk[0]))
                    elif a.get('occluded_ok'):
                        if any(visible_depth(gx + right[0] * sd_, gz + right[2] * sd_, y0, (2.6,)) for sd_ in (-1.2, 0, 1.2)):
                            chosen.append((0.0, gx, gz, y0))
                    elif visible(gx, gz, y0):
                        chosen.append((0.0, gx, gz, y0))
        masks = [c[4] if len(c) > 4 else None for c in chosen]
        chosen = [c[:4] for c in chosen]
        for k, (_, gx, gz, y0) in enumerate(chosen):
            if (k + vi) % 3 == 0 and not (a.get('cand') and y0 < 2):
                alts = PARASOL_SETS[(k * 5 + vi) % len(PARASOL_SETS)]
            else:
                alts = PEOPLE_ALTS[(k * 7) % len(PEOPLE_ALTS):] + PEOPLE_ALTS[:(k * 7) % len(PEOPLE_ALTS)]
            items.append(dict(venue=v['name'], kind='table', werf=False, x=round(gx, 2), y=round(y0, 2), z=round(gz, 2),
                              file=FILE(alts[0]), alts=[FILE(q) for q in alts]))
            if masks[k] is not None:
                items[-1]['mask'] = masks[k]
        for w in range(min(3, len(chosen) // 6)):   # waiters walking among the tables
            stops = [[round(c[1] + right[0] * 1.4, 2), round(c[2] + right[2] * 1.4, 2)] for c in chosen[w::max(1, len(chosen) // 4)]][:5]
            stops = [st for st in stops if clear(st[0], st[1], chosen[0][3]) and visible(st[0], st[1], chosen[0][3])]
            if len(stops) >= 2:
                items.append(dict(venue=v['name'], kind='waiter', x=stops[0][0], y=round(chosen[0][3], 2), z=stops[0][1],
                                  file=FILE(WAITER[(vi + w) % len(WAITER)]), path=stops))
        report.append(dict(venue=v['name'], amenity='area', x=v['x'], z=v['z'], candidates=0, groups=len(chosen),
                           nearest_m=0, wharf_venue=False, on_wharf=False))
        print(f"  AREA {v['name'][:40]:40s} tables {len(chosen)}")
        continue
    cands = []
    for gx in np.arange(v['x'] - MAX_R, v['x'] + MAX_R + 0.01, 1.0):
        for gz in np.arange(v['z'] - MAX_R, v['z'] + MAX_R + 0.01, 1.0):
            dist = math.hypot(gx - v['x'], gz - v['z'])
            if dist > MAX_R + (5 if v['werf'] else 0) or not pave_u.contains(Point(gx, gz)):
                continue
            i, j, ok = cell(np.array([gx]), np.array([gz]))
            if not ok[0]:
                continue
            y0 = float(G[j[0], i[0]])
            if v['werf'] != (y0 < 2.0):          # wharf venues on the wharf, street venues on the street
                continue
            cands.append((dist, gx, gz, y0))
    cands.sort()
    chosen, tested, n_vis = [], 0, 0
    for dist, gx, gz, y0 in cands:
        if len(chosen) >= GROUPS:
            break
        if any(math.hypot(gx - c[1], gz - c[2]) < SPACING for c in chosen) or \
                any(math.hypot(gx - it['x'], gz - it['z']) < SPACING for it in items):
            continue
        tested += 1
        ci, cj, _ = cell(np.array([gx]), np.array([gz]))
        if not v['werf']:
            if FD[cj[0], ci[0]] > FACADE_M:
                continue
            wid, (ax, az) = across(gx, gz)
            if wid < ALLEY_M:
                continue
            if wid < NARROW_M and any(it.get('kind') == 'table' and not it.get('werf') and
                                      math.hypot(it['x'] - gx, it['z'] - gz) < 16 and
                                      (it['x'] - gx) * ax + (it['z'] - gz) * az > 2.5 for it in items):
                continue                          # the other wall of a narrow street is taken
            if wid < NARROW_M and any(math.hypot(c[1] - gx, c[2] - gz) < 16 and
                                      (c[1] - gx) * ax + (c[2] - gz) * az > 2.5 for c in chosen):
                continue
        if not clear(gx, gz, y0) or not visible(gx, gz, y0, LOW_TOPS if v['werf'] else None):
            continue
        n_vis += 1
        chosen.append((dist, gx, gz, y0))
    for k, (dist, gx, gz, y0) in enumerate(chosen):
        if k % 2 == 0 and not v['werf']:
            alts = PARASOL_SETS[(vi * 3 + k) % len(PARASOL_SETS)]
        else:
            alts = PEOPLE_ALTS[(vi * 7 + k * 5) % len(PEOPLE_ALTS):] + PEOPLE_ALTS[:(vi * 7 + k * 5) % len(PEOPLE_ALTS)]
        items.append(dict(venue=v['name'], kind='table', werf=v['werf'], x=round(gx, 2), y=round(y0, 2), z=round(gz, 2),
                          file=FILE(alts[0]), alts=[FILE(a) for a in alts]))
    if chosen and vi % 2 == 0:            # a waiter at every second venue, walking between its tables
        stops = []
        for _, gx, gz, y0 in chosen:
            for ox, oz in ((right[0] * 1.6, right[2] * 1.6), (-right[0] * 1.6, -right[2] * 1.6),
                           (d[0] * 1.3, d[2] * 1.3), (-d[0] * 1.3, -d[2] * 1.3)):
                wx, wz = gx + ox, gz + oz
                if pave_u.contains(Point(wx, wz)) and clear(wx, wz, y0) and visible(wx, wz, y0):
                    stops.append([round(wx, 2), round(wz, 2)])
        if len(stops) >= 2:
            stops = stops[:5]
            items.append(dict(venue=v['name'], kind='waiter', x=stops[0][0], y=round(chosen[0][3], 2), z=stops[0][1],
                              file=FILE(WAITER[vi % len(WAITER)]), path=stops))
    report.append(dict(venue=v['name'], amenity=v['amenity'], x=round(v['x'], 1), z=round(v['z'], 1),
                       candidates=len(cands), groups=len(chosen),
                       nearest_m=round(chosen[0][0], 1) if chosen else None,
                       wharf_venue=v['werf'], on_wharf=bool(chosen and chosen[0][3] < 2)))
    print(f"  {v['name'][:34]:34s} cands {len(cands):4d}  groups {len(chosen)}  "
          f"{'at ' + str(round(chosen[0][0], 1)) + ' m' if chosen else 'NONE visible'}")

os.makedirs('public/data', exist_ok=True)
SHEET_PX_PER_M = 143 / 2.2      # the waiter (143 sheet px) as tall as a door, 2.2 m: true 1.8 m read too small on the painting
json.dump({'pxPerM': round(SHEET_PX_PER_M, 2), 'base': 'sprites/terraces/', 'items': items},
          open('public/data/terraces.json', 'w'), ensure_ascii=False, indent=1)
json.dump(report, open('data/processed/terraces_visible.json', 'w'), ensure_ascii=False, indent=1)
wr = [r for r in report if r['wharf_venue']]
print('wharf venues with tables:', sum(1 for r in wr if r['groups']), 'of', len(wr))
print('items:', len(items), '| venues with a terrace:', sum(1 for r in report if r['groups']), 'of', len(report))
