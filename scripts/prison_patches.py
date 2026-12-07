"""Prison patches as a build step: run after bank_profile.py on its output folder.

Runs, in this order, the three prison scripts on OUT_DIR (they read and write DATA_DIR):
  prison_blind_walls.py  -> canal-facing walls of the prison become blind (meta 'blind', replaces it)
  prison_base_fix.py     -> bottom wall vertices of the Wolvenplein building follow the local ground
  prison_blind_extra.py  -> five extra blind openings appended (needs the walls step first)

bank_profile.py hard-links the untouched files to the source folder and these scripts write in place, so
every hard-linked file in OUT is copied first (otherwise public/data would change too).

Then applies scripts/pins.json (hand-set bases and blind segments that earlier seat runs left in public/data).

Usage: python scripts/prison_patches.py OUT_DIR
"""
import json, os, shutil, subprocess, sys
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.abspath(sys.argv[1])

for f in os.listdir(OUT):                                 # break hard links to the source folder before any write
    p = os.path.join(OUT, f)
    if os.path.isfile(p) and os.stat(p).st_nlink > 1:
        shutil.copy(p, p + ".tmp"); os.replace(p + ".tmp", p)

env = dict(os.environ, DATA_DIR=OUT)
for s in ["prison_blind_walls.py", "prison_base_fix.py", "prison_blind_extra.py"]:
    subprocess.run([sys.executable, os.path.join(ROOT, "scripts", s)], cwd=ROOT, env=env, check=True)

# ---- pins: hand-set bases and blind segments (scripts/pins.json) ----
pins = json.load(open(os.path.join(ROOT, "scripts", "pins.json")))
meta = json.load(open(os.path.join(OUT, "buildings_meta.json")))
byid = {b["id"]: b for b in meta}
cells = {}
def cell_arr(cell, kind):
    key = (cell, kind)
    if key not in cells:
        f = os.path.join(OUT, f"cell_{cell}_{kind}.bin")
        cells[key] = (f, np.fromfile(f, np.float32).reshape(-1, 3, 9))
    return cells[key][1]
for pin in pins["buildings"]:
    b = byid[pin["id"]]
    new = float(pin["base"])
    for kind, k0, kn in (("w", "w0", "wn"), ("r", "r0", "rn")):
        a = cell_arr(b["cell"], kind)
        sl = a[b[k0]: b[k0] + b[kn]]
        if pin["mode"] == "shift":
            sl[:, :, 1] += new - b["base"]
        elif kind == "w":                              # seat: only wall bottoms on the old base move
            bot = np.abs(sl[:, :, 1] - b["base"]) < 0.05
            sl[:, :, 1][bot] = new
    if pin["mode"] == "shift":
        dy = round(new - b["base"], 3)
        b["base"] = round(b["base"] + dy, 3); b["top"] = round(b["top"] + dy, 3)
    else:
        b["base"] = round(new, 3); b["h"] = round(b["top"] - new, 2)
for pin in pins["blind"]:
    byid[pin["id"]]["blind"] = byid[pin["id"]].get("blind", []) + [[round(v, 2) if i < 4 else round(v, 3) for i, v in enumerate(seg)] for seg in pin["segments"]]
for (cell, kind), (f, a) in cells.items():
    a.tofile(f)
json.dump(meta, open(os.path.join(OUT, "buildings_meta.json"), "w"), separators=(",", ":"))
print("pins applied", len(pins["buildings"]), "buildings,", sum(len(p["segments"]) for p in pins["blind"]), "blind segments")

