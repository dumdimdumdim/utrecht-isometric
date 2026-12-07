"""Keep the committed city and take the rebuilt surfaces only inside the bank region.

water.py rebuilds every surface; in this environment that also changes parts of the city that have
nothing to do with the banks (triangulation and the AHN werf on the Oudegracht). This script keeps the
old triangles outside the region and takes the rebuilt triangles inside it, so only the Singel band
changes. The region is the Singel water plus the slope and its ring plus 10 m; outside it the bank equals
the old ground, so the seam is at the old heights.

Usage: python3 scripts/splice_bank_region.py <dir with the committed bins> <dir with rebuilt bins>
Layers: streets.bin, green.bin, terrain.bin, bridges.bin (stride 9 triangles), trees.json.
Output goes to public/data. water.bin and buildings_meta.json are not touched here.
"""
import json, os, sys
import numpy as np
from shapely.geometry import box
from shapely.ops import unary_union
from shapely import contains_xy

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "public", "data")
OLD, NEW = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bank_sample as bs
# bank triangles can only differ within BANK_W + RING of the Singel water (where the slope and its ring are)
STRIP = 15.0   # m from the Singel water: the only place where ground heights may change
strip = bs.singel_water(bs.ring_geom()).buffer(STRIP)
def inside_all(tris):
    # a triangle counts as inside only if all three vertices are inside the strip
    v = tris[:, :, [0, 2]].reshape(-1, 2)
    return contains_xy(strip, v[:, 0], v[:, 1]).reshape(-1, 3).all(1)
for f in ["streets.bin", "green.bin", "terrain.bin", "bridges.bin"]:
    H = np.fromfile(os.path.join(OLD, f), dtype=np.float32).reshape(-1, 3, 9)
    N = np.fromfile(os.path.join(NEW, f), dtype=np.float32).reshape(-1, 3, 9)
    kn = inside_all(N)                 # rebuilt triangles only where fully inside the strip
    kh = ~inside_all(H)
    out = np.concatenate([H[kh], N[kn]]).astype(np.float32)
    out.tofile(os.path.join(OUT, f))
    print(f, "old kept", int(kh.sum()), "rebuilt inside", int(kn.sum()), "total tris", len(out))
H = json.load(open(os.path.join(OLD, "trees.json"))); N = json.load(open(os.path.join(NEW, "trees.json")))
inr = lambda t: contains_xy(strip, np.array([t["x"]]), np.array([t["z"]]))[0]
json.dump([t for t in H if not inr(t)] + [t for t in N if inr(t)], open(os.path.join(OUT, "trees.json"), "w"))
print("trees ok")
