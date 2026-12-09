"""Prison (0344100000073654): extra blind openings, added by world coordinates of the openings.
Five openings on the east end that still sat on canal-facing walls (water 12-18 m out along the
normal by the same test as scripts/prison_blind_walls.py). Each is a 1 m blind segment at the
opening's position, with the opening's facing normal. Writes meta 'blind' (appends) for that building."""
import json, os
import math
D = os.environ.get('DATA_DIR', 'public/data')   # build dir when run by prison_patches.py
BID = 'NL.IMBAG.Pand.0344100000073654'
EXTRA = [  # (x, z, ry) of the openings, world coordinates from the facade generator
    (450.11, -892.82, 1.278), (449.61, -891.14, 1.278), (449.10, -889.46, 1.278),
    (448.59, -887.77, 1.278), (444.97, -894.39, 0.716),
]
meta = json.load(open(f'{D}/buildings_meta.json'))
b = next(x for x in meta if x['id'] == BID)
for x, z, ry in EXTRA:
    nx, nz = math.sin(ry), math.cos(ry)
    tx, tz = -nz, nx
    seg = [round(x - tx * 0.5, 2), round(z - tz * 0.5, 2), round(x + tx * 0.5, 2), round(z + tz * 0.5, 2), round(nx, 3), round(nz, 3)]
    if seg not in b['blind']:   # idempotent: a rerun on already patched data adds nothing
        b['blind'].append(seg)
json.dump(meta, open(f'{D}/buildings_meta.json', 'w'), separators=(',', ':'))
print('blind entries', len(b['blind']))
