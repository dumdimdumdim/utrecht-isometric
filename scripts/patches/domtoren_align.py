"""Patch: align the Domtoren to its real 3DBAG footprint orientation (coordinator decision, 2026-12-08 20:59 UTC).

Owner: "align the tower". The stylized tower (src/pilot.js, createDomtoren) takes its axis from
pilot.json domtoren.axis. Until now the axis was snapped to the Maartensbrug deck (9.35 deg RD), 8.95 deg
away from the real 3DBAG footprint (18.3 deg RD, pand NL.IMBAG.Pand.0344100000039864).

This patch writes a copy of pilot.json whose domtoren.axis is the real footprint angle, in the same
convention as the existing axis: axis = [cos θ, −sin θ] with θ the RD bearing in degrees (9.35 deg gives
[0.9867, −0.1624], the current value). The centre pos is not changed (it is the real footprint centroid
[97.5, −175.0]); XY of the tower stays where it is.

Consequence (logged, not hidden): the passage axis is no longer parallel to the Maartensbrug deck
(angle 8.95 deg) and is 81.05 deg to the canal tangent instead of 90 deg. tests/test_pilot.mjs is updated
to the new reference (PILOT_JSON env override added so the test can check this copy).

Idempotent: the output is a function of the frozen base; values are set absolutely.
Writes only into --out-dir (never public/data).

Usage:
  python3 scripts/patches/domtoren_align.py --src public/data/pilot.json --out-dir _sample/river-fix/data_dom \
      --log _sample/river-fix/review/domtoren_align_log.md
"""
import argparse, json, math, os

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, "..", ".."))
FROZEN = os.path.realpath(os.path.join(ROOT, "public", "data"))


def axis_from_rd(theta_deg):
    t = math.radians(theta_deg)
    return [round(math.cos(t), 4), round(-math.sin(t), 4)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=os.path.join(FROZEN, "pilot.json"))
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--log", default=None)
    a = ap.parse_args()
    src = os.path.realpath(a.src)
    out = os.path.realpath(a.out_dir)
    if out == FROZEN or out.startswith(FROZEN + os.sep) or os.path.dirname(src) == out:
        raise SystemExit("refusing to write into the frozen base (public/data) or onto the source")
    os.makedirs(out, exist_ok=True)
    P = json.load(open(src, encoding="utf-8"))
    dom = P["domtoren"]
    ref = dom["axis_ref"]
    before = dom["axis"][:]
    theta = float(ref["real_footprint_rd_deg"])
    dom["axis"] = axis_from_rd(theta)
    ref["axis_rd_deg"] = theta
    ref["aligned_to"] = "real_footprint"
    ref["snap_from_previous_deg"] = round(theta - float(ref.get("axis_rd_deg_previous", 9.35)), 2)
    ref["axis_rd_deg_previous"] = 9.35
    json.dump(P, open(os.path.join(out, "pilot.json"), "w", encoding="utf-8"), ensure_ascii=False)
    tan = float(ref["tangent_rd_deg"])
    lines = ["# Log: alignment of Domtoren to the 3DBAG footprint (patch domtoren_align.py)", "",
             f"- axis: {before} → {dom['axis']} (RD {theta}°, was 9.35°)",
             f"- pos unchanged: {dom['pos']} (centroid of the real Domtoren)",
             f"- angle between axis and canal tangent: {abs(theta - tan):.2f}°, deviation from perpendicular {abs(abs(theta - tan) - 90):.2f}° (was 0.00°)",
             "- bridge: passage axis no longer parallel to the Maartensbrug deck (8.95°)",
             "- test tests/test_pilot.mjs updated to the new reference (PILOT_JSON env for checking the copy)"]
    if a.log:
        os.makedirs(os.path.dirname(os.path.abspath(a.log)), exist_ok=True)
        open(a.log, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
