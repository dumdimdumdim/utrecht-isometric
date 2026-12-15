"""Patch: remove two stray glass-roof triangles at the south end of the Oude Hortus orangery (owner 2026-12-09:
"the polygon sticks out at the greenhouse"). They are outside every meta range in cell 1_1, colour (0.55, 0.70, 0.80),
centre inside x 405-470, z 410-470 (an older glass-roof attempt). Collapsed to zero area. Idempotent.
Usage (repo root): python3 scripts/patches/orangery_stray_roof.py
"""
import json
import numpy as np
D = "public/data"
meta = json.load(open(f"{D}/buildings_meta.json", encoding="utf-8"))
T = np.fromfile(f"{D}/cell_1_1_r.bin", "<f4").reshape(-1, 3, 9).copy()
inr = np.zeros(len(T), bool)
for b in meta:
    if b["cell"] == "1_1" and b.get("rn") is not None:
        inr[b["r0"]: b["r0"] + b["rn"]] = True
cen = T[:, :, [0, 2]].mean(1)
col = np.abs(T[:, 0, 6:9] - np.array([0.55, 0.70, 0.80])).max(1) < 0.01
m = ~inr & col & (cen[:, 0] > 405) & (cen[:, 0] < 470) & (cen[:, 1] > 410) & (cen[:, 1] < 470)
T[m, 1] = T[m, 0]; T[m, 2] = T[m, 0]
T.reshape(-1, 9).astype("<f4").tofile(f"{D}/cell_1_1_r.bin")
print("collapsed", int(m.sum()))
