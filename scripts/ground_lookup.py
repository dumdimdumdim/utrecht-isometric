"""Shared ground-height lookup for the round 2 scripts (scene x, z -> NAP), from public/data/ground.bin."""
import json, os, numpy as np
_g = json.load(open('public/data/ground.json')); _G = np.fromfile('public/data/ground.bin', dtype=np.float32).reshape(_g['nz'], _g['nx'])
def ground_at(x, z):
    fx = min(max((x - _g['x0']) / _g['cell'], 0), _g['nx'] - 1.001); fz = min(max((z - _g['z0']) / _g['cell'], 0), _g['nz'] - 1.001)
    i, j = int(fx), int(fz); tx, tz = fx - i, fz - j
    return float(_G[j, i] * (1 - tx) * (1 - tz) + _G[j, i + 1] * tx * (1 - tz) + _G[j + 1, i] * (1 - tx) * tz + _G[j + 1, i + 1] * tx * tz)
