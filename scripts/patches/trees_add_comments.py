"""Patch: add trees at the points listed in trees_add_comments.json (scene x,z).

Idempotent: a point that already has a tree of the same species within 0.5 m is skipped.
Writes only trees.json into --out (never public/data). Appends one line per addition to --log.

Usage:
  python3 scripts/patches/trees_add_comments.py --src public/data/trees.json \
      --out _sample/river-fix/data_trees/trees.json --log _sample/river-fix/review/trees_log.md
"""
import argparse, hashlib, json, os
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = os.path.join(HERE, "trees_add_comments.json")
FROZEN = os.path.realpath(os.path.join(HERE, "..", "..", "public", "data"))

def seed_for(x, z):
    return int(hashlib.md5(f"{x:.1f},{z:.1f}".encode()).hexdigest()[:8], 16) & 0x7FFFFFFF

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join(HERE, "..", "..", "public", "data", "trees.json"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    out = os.path.realpath(a.out)
    if out == os.path.join(FROZEN, "trees.json") or out.startswith(FROZEN + os.sep):
        raise SystemExit("refusing to write inside public/data (frozen base)")
    cfg = json.load(open(CFG))
    sp = cfg["species"]
    trees = json.load(open(a.src))
    T = np.array([[t["x"], t["z"]] for t in trees if t.get("sp") == sp["sp"]]) if trees else np.zeros((0, 2))
    added, log = [], []
    for p in cfg["points"]:
        x, z = float(p["x"]), float(p["z"])
        if len(T) and np.hypot(T[:, 0] - x, T[:, 1] - z).min() < 0.5:
            log.append(f"- skip #{p['comment']} ({x}, {z}): tree of {sp['sp']} already within 0.5 m")
            continue
        t = {"x": x, "z": z, "sp": sp["sp"], "nl": sp["nl"], "pj": sp["pj"], "s": sp["s"],
             "h": sp["h"], "r": sp["r"], "form": sp["form"], "seed": seed_for(x, z), "y": 3.0}
        added.append(t)
        log.append(f"- add #{p['comment']} at scene ({x}, {z}): {sp['sp']} h={sp['h']} r={sp['r']}, BGT onbegroeidterreindeel, not road")
    res = trees + added
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(res, open(out, "w"), ensure_ascii=False)
    if a.log:
        os.makedirs(os.path.dirname(a.log), exist_ok=True)
        with open(a.log, "w", encoding="utf-8") as f:
            f.write("# Лог добавления деревьев (патч trees_add_comments.py)\n\n" + "\n".join(log) + "\n")
    print(f"src {len(trees)} | added {len(added)} | out {len(res)} -> {out}")

if __name__ == "__main__":
    main()
