"""Round 2 (item 3): objects that stood on the flat NAP 3.0 street get the real ground height.
- trees.json: every tree gets 'y' (ground under it; trees on the werf keep the werf level in trees.js)
- pilot.json: levels.street = median ground along the pilot Oudegracht frames (pilot walls, stairs,
  bollards and street people use that one value); domtoren base likewise.
Run after scripts/water.py (which rewrites trees.json and pilot.json)."""
import json, os, sys, statistics
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ground_lookup import ground_at
t = json.load(open('public/data/trees.json'))
for tr in t: tr['y'] = round(ground_at(tr['x'], tr['z']), 2)
json.dump(t, open('public/data/trees.json', 'w'))
p = json.load(open('public/data/pilot.json'))
hs = [ground_at(f['x'], f['z']) for f in p['frames']]
p['levels']['street'] = round(statistics.median(hs), 2)
dt = p.get('domtoren', {}); pos = dt.get('pos')
if pos: dt['base'] = round(ground_at(pos[0], pos[1] if len(pos) == 2 else pos[2]), 2)
json.dump(p, open('public/data/pilot.json', 'w'))
print('trees', len(t), 'pilot street level', p['levels']['street'], 'range along pilot', round(min(hs), 2), round(max(hs), 2), 'domtoren base', dt.get('base'))
