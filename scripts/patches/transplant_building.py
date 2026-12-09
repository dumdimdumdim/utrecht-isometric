"""Patch: copy the geometry of chosen buildings from another git ref into public/data.

Used to bring back fixes that live in another branch (e.g. work/combined) without copying whole data files.
For each building id and each kind:
  w / r            own range (meta w0/wn, r0/rn): current range collapsed to zero area, source range appended,
                   meta range moved to it.
  w_tail / r_tail  triangles outside every meta range in the building's cell whose centre falls in this
                   building's bbox (smallest bbox wins): current ones collapsed, source ones appended.
Meta keys other than the ranges are not touched. Manifest w/r counts of the cell are rewritten.
Re-running gives the same picture (old copies are collapsed, the source is appended again).

Usage (repo root): python3 scripts/patches/transplant_building.py --from-ref work/combined \
    --item 0344100000115439:r_tail --item 0344100000040699:r_tail
"""
import argparse, json, os, subprocess
import numpy as np

DATA = "public/data"


def show(ref, path):
    return subprocess.run(["git", "show", f"{ref}:{path}"], capture_output=True, check=True).stdout


def tail_mask(T, meta, cell, o, n, bid):
    bs = [b for b in meta if b["cell"] == cell]
    inr = np.zeros(len(T), bool)
    for b in bs:
        if b.get(n) is not None:
            inr[b[o]: b[o] + b[n]] = True
    cen = T[:, :, [0, 2]].mean(1)
    owner = np.full(len(T), -1); area = np.full(len(T), 1e18)
    for i, b in enumerate(bs):
        ins = (cen[:, 0] >= b["minx"] - 1) & (cen[:, 0] <= b["maxx"] + 1) & (cen[:, 1] >= b["minz"] - 1) & (cen[:, 1] <= b["maxz"] + 1)
        ar = (b["maxx"] - b["minx"]) * (b["maxz"] - b["minz"])
        sel = ins & (ar < area); owner[sel] = i; area[sel] = ar
    me = [i for i, b in enumerate(bs) if b["id"] == bid][0]
    return (~inr) & (owner == me)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-ref", required=True)
    ap.add_argument("--item", action="append", required=True, help="pand_id:kind, kind in w,r,w_tail,r_tail")
    a = ap.parse_args()
    meta = json.load(open(f"{DATA}/buildings_meta.json", encoding="utf-8"))
    man = json.load(open(f"{DATA}/manifest.json", encoding="utf-8"))
    smeta = json.loads(show(a.from_ref, f"{DATA}/buildings_meta.json"))
    cur, src = {}, {}
    def C(cell, t):
        if (cell, t) not in cur:
            cur[(cell, t)] = np.fromfile(f"{DATA}/cell_{cell}_{t}.bin", "<f4").reshape(-1, 3, 9).copy()
        return cur[(cell, t)]
    def S(cell, t):
        if (cell, t) not in src:
            src[(cell, t)] = np.frombuffer(show(a.from_ref, f"{DATA}/cell_{cell}_{t}.bin"), "<f4").reshape(-1, 3, 9)
        return src[(cell, t)]
    for it in a.item:
        tail, kind = it.split(":")
        b = [x for x in meta if x["id"].endswith(tail)][0]
        sb = [x for x in smeta if x["id"].endswith(tail)][0]
        assert b["cell"] == sb["cell"]
        cell, t = b["cell"], kind[0]
        o, n = f"{t}0", f"{t}n"
        T = C(cell, t); ST = S(cell, t)
        if kind in ("w", "r"):
            T[b[o]: b[o] + b[n], 1] = T[b[o]: b[o] + b[n], 0]
            T[b[o]: b[o] + b[n], 2] = T[b[o]: b[o] + b[n], 0]
            new = ST[sb[o]: sb[o] + sb[n]]
            b[o], b[n] = len(T), len(new)
        else:
            m = tail_mask(T, meta, cell, o, n, b["id"])
            T[m, 1] = T[m, 0]; T[m, 2] = T[m, 0]
            new = ST[tail_mask(ST, smeta, cell, o, n, sb["id"])]
        cur[(cell, t)] = np.concatenate([T, new]).astype(np.float32)
        print(f"{tail[-6:]} {kind}: {len(new)} tris from {a.from_ref}")
    for (cell, t), T in cur.items():
        p = f"{DATA}/cell_{cell}_{t}.bin"
        T.reshape(-1, 9).astype("<f4").tofile(p)
        man["cells"][cell][t] = os.path.getsize(p) // 36
    json.dump(meta, open(f"{DATA}/buildings_meta.json", "w", encoding="utf-8"), ensure_ascii=False)
    json.dump(man, open(f"{DATA}/manifest.json", "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()
