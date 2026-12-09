"""Restore the frozen per-building metadata of the published state (scripts/baseline_meta.json).

Sets base, h, top, ghost, blind, domes, fort_raise, nofacade, style from the baseline for every
building listed in it. Idempotent: a second run changes nothing.
It does NOT touch the geometry binaries (cell_*_w.bin / _r.bin): those follow the build.

Usage: DATA_DIR=public/data python3 scripts/apply_baseline.py
"""
import json, os
D = os.environ.get('DATA_DIR', 'public/data')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
base = json.load(open(os.path.join(ROOT, 'scripts', 'baseline_meta.json')))['buildings']
path = os.path.join(D, 'buildings_meta.json')
meta = json.load(open(path))
n = 0
for b in meta:
    rec = base.get(b['id'])
    if rec is None:
        continue
    for k in ['base', 'h', 'top', 'ghost', 'blind', 'domes', 'fort_raise', 'nofacade', 'style']:
        if k in rec and b.get(k) != rec[k]:
            b[k] = rec[k]; n += 1
        elif k not in rec and k in b and k in ('blind', 'domes', 'fort_raise', 'nofacade', 'style'):
            del b[k]; n += 1
json.dump(meta, open(path, 'w'))
print('baseline applied, fields changed:', n)
