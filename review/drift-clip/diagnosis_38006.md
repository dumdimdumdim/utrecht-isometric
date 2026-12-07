# Drift: gable house standing on the road (2026-12-07)

Owner's view on :5182 (Drift, near Drift 25-27, north of Janskerkhof): a 4-storey gable
house covers the canal-side road up to the canal edge.

Picked on :5182 by raycast from the owner's view (target 240,3,-600):
- Object: NL.IMBAG.Pand.0344100000038006, cell 1_-3, walls tris 2722+146, roofs 1636+104.
  Not 82348 / 20313 (those are Drift 1-3 at z ~ -408, ~200 m south; already clipped).
- 38006 is a large block (x 243.9..282.5, z -609.2..-584.7). Its house-side facade runs at
  x ~ 248.5-250. A ~5.6 x 7 m full-height part (top y 17.9) sticks out west to x 243.87
  between z -602.1 and -609.2, across the road strip (streets mesh x ~245-251) and ~1 m
  over the canal (water x ~236-245).
- Road, water and terrain meshes are not shifted; the viewer loads the right bins.

Proposed point fix (not applied, waiting for owner's yes): cut 38006 at the house-side road
edge (line through (249.50,-603.56)-(250.04,-607.68)), closing with cap walls, as
scripts/drift_clip2.py does for 82348; log in drift_clip_log.json; sample only.
