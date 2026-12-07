"""Check that ground changes only inside the Singel strip.

For every output triangle with a vertex outside the strip (STRIP m of the
Singel water), that vertex must exist unchanged in the 7ed7e95 base: same x, z
and y. Prints the count of violations per layer and the Oudegracht check.
Usage: python3 scripts/strip_check.py <base dir>
"""
import sys, numpy as np
sys.path.insert(0, 'scripts')
import bank_sample as bs
from shapely import contains_xy, distance, points
from shapely.geometry import LineString
from scipy.spatial import cKDTree
BASE = sys.argv[1]
STRIP = 15.0
strip = bs.singel_water(bs.ring_geom()).buffer(STRIP)
oude = LineString(bs.OUDE_SCENE)
tot_bad = 0
for f in ["terrain.bin", "streets.bin", "green.bin", "bridges.bin"]:
    B = np.fromfile(BASE + "/" + f, dtype=np.float32).reshape(-1, 9)
    O = np.fromfile("public/data/" + f, dtype=np.float32).reshape(-1, 9)
    tree = cKDTree(np.c_[B[:, 0], B[:, 2]])
    d, idx = tree.query(np.c_[O[:, 0], O[:, 2]])
    same = (d < 1e-3) & (np.abs(B[idx, 1] - O[:, 1]) < 1e-3)
    outside = ~contains_xy(strip, O[:, 0], O[:, 2])
    bad = int((outside & ~same).sum())
    tot_bad += bad
    near_o = distance(oude, points(np.c_[O[:, 0], O[:, 2]][::7])) < 40
    print(f, "outside-strip vertices changed:", bad, "| Oudegracht 40 m sampled changed:", int(((~same)[::7] & near_o).sum()))
print("TOTAL outside-strip changes:", tot_bad)
