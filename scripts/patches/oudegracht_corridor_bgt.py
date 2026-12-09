"""Build the Oudegracht corridor from BGT, for scripts/patches/oudegracht_werven_deep.py.

BGT waterdeel (newest, not ended) narrow polygons (mean width < 25 m) lying within 3 m of the
Oudegracht axis (scripts/bank_sample.py OUDE_RD) or of the comments #40-42 chain are the canal.
Their union, buffered by BUFFER m (werf width), is written as scene-coordinate GeoJSON.
The Singel (wide water) is excluded by the width rule.

Bridges: BGT overbruggingsdeel polygons touching the corridor are written with their scene
footprint, so the clearance check can read the bridge deck from bridges.bin.

Usage (BGT raw data lives in the main repo, data/raw/bgt):
  python3 scripts/patches/oudegracht_corridor_bgt.py \
      --bgt-dir "<main repo>/data/raw/bgt" --out scripts/patches/oudegracht_corridor.geojson
"""
import argparse, json, os
import numpy as np
import shapely
from shapely.geometry import shape, LineString, mapping
from shapely.ops import unary_union

OUDE_RD = [(136778, 455600), (136748, 455720), (136714, 455826), (136703, 455881),
           (136659, 455957), (136612, 456050), (136560, 456150)]
OUDE_SCENE = [(x - 136680.0, -(y - 455680.0)) for x, y in OUDE_RD]
CHAIN_SCENE = [(498.0, 409.0), (371.0, 140.0), (309.0, 41.0)]   # comments #40-42
NEAR = 3.0          # m from the axis / chain
MAX_WIDTH = 25.0    # m, mean width: narrower than the Singel
BUFFER = 12.0       # m, the werf / bank width around the canal water


def to_scene(g):
    return shapely.transform(g.buffer(0), lambda c: np.column_stack([c[:, 0] - 136680.0, -(c[:, 1] - 455680.0)]))


def load_latest(path):
    d = json.load(open(path, encoding="utf-8"))
    out = []
    for f in d["features"]:
        if f["properties"].get("eind_registratie"):
            continue
        out.append(to_scene(shape(f["geometry"])))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bgt-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    axis = LineString(OUDE_SCENE)
    chain = LineString(CHAIN_SCENE)
    cand, seen = [], set()
    for g in load_latest(os.path.join(a.bgt_dir, "waterdeel.geojson")):
        if g.area < 1 or g.length == 0 or 2 * g.area / g.length >= MAX_WIDTH:
            continue
        if min(g.distance(axis), g.distance(chain)) >= NEAR:
            continue
        key = (round(g.area, 1), round(g.centroid.x, 1), round(g.centroid.y, 1))  # BGT repeats versions
        if key in seen:
            continue
        seen.add(key); cand.append(g)
    canal = unary_union(cand)
    corridor = canal.buffer(BUFFER)
    bridges = []
    for g in load_latest(os.path.join(a.bgt_dir, "overbruggingsdeel.geojson")):
        if g.intersects(corridor):
            bridges.append(g)
    fc = {"type": "FeatureCollection", "features": [
        {"type": "Feature", "properties": {"role": "corridor", "canal_polys": len(cand),
                                           "buffer_m": BUFFER},
         "geometry": mapping(corridor)}] + [
        {"type": "Feature", "properties": {"role": "bridge"}, "geometry": mapping(b)} for b in bridges]}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(fc, open(a.out, "w", encoding="utf-8"))
    comps = list(corridor.geoms) if hasattr(corridor, "geoms") else [corridor]
    print(f"canal polygons {len(cand)}, corridor parts {len(comps)}, bridges {len(bridges)} -> {a.out}")


if __name__ == "__main__":
    main()
