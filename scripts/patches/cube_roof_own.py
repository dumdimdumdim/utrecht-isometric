"""Patch: the glass annex behind the Nijntje entrance (0344100000158922) gets its own 3DBAG roof back.

museum_walls_public.py put one flat glass plate at the highest wall top (17.5 m) over the whole footprint, but
the annex has roof levels from 11.7 to 17.5 m, so the plate floated above most walls (owner 2026-12-09).
Here: current roof collapsed, the roof from git 75ac9b3 appended, recoloured in the glass roof colour.
Usage (repo root): python3 scripts/patches/cube_roof_own.py
"""
import json, os, subprocess, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from museum_edits import GLASS_CUBE_ROOF  # noqa: E402
D, TAIL, REF = "public/data", "0344100000158922", "75ac9b3"
show = lambda p: subprocess.run(["git", "show", f"{REF}:{p}"], capture_output=True, check=True).stdout
meta = json.load(open(f"{D}/buildings_meta.json", encoding="utf-8"))
man = json.load(open(f"{D}/manifest.json", encoding="utf-8"))
b = [x for x in meta if x["id"].endswith(TAIL)][0]
o = [x for x in json.loads(show(f"{D}/buildings_meta.json")) if x["id"].endswith(TAIL)][0]
R = np.fromfile(f"{D}/cell_1_2_r.bin", "<f4").reshape(-1, 3, 9).copy()
old = np.frombuffer(show(f"{D}/cell_1_2_r.bin"), "<f4").reshape(-1, 3, 9)[o["r0"]: o["r0"] + o["rn"]].copy()
old[:, :, 6:9] = GLASS_CUBE_ROOF
R[b["r0"]: b["r0"] + b["rn"], 1] = R[b["r0"]: b["r0"] + b["rn"], 0]
R[b["r0"]: b["r0"] + b["rn"], 2] = R[b["r0"]: b["r0"] + b["rn"], 0]
b["r0"], b["rn"] = len(R), len(old)
R = np.concatenate([R, old]).astype("<f4")
R.reshape(-1, 9).tofile(f"{D}/cell_1_2_r.bin")
man["cells"]["1_2"]["r"] = os.path.getsize(f"{D}/cell_1_2_r.bin") // 36
json.dump(meta, open(f"{D}/buildings_meta.json", "w", encoding="utf-8"), ensure_ascii=False)
json.dump(man, open(f"{D}/manifest.json", "w", encoding="utf-8"), ensure_ascii=False)
print(f"cube roof: {len(old)} tris from {REF}")
