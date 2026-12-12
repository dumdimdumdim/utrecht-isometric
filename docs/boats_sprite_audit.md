# Boat sprite sheets: audit (2026-12-12)

Sheets: `assets/boat_sheets/{tour,kater,cargo}_a.png` (4×5 cells, label a = -90..90 step 10),
cut by `scripts/cut_boat_sheet_a.py` into `public/sprites/boats/<kind>/`.
Script: `python3 scripts/boats_audit/sprite_audit.py` → `docs/boats_sprite_audit.json`,
`docs/boats_sprite_contact.png` (all 19 cells per sheet at one scale, pivot = cross,
red = bow as the cutter assigns it, green = length expected at the sheet's scale,
grey label = cell the runtime does not use, REV = drawn stern-first).

## 1. Boats sailing backwards (main defect)
The cutter decides the bow from the label only. Checked by eye (wheelhouse/flag, tiller):
- **tour a=10..70 (7 cells, 4 used: 10, 20, 40, 60)** are drawn bow down-left (towards the viewer),
  but are assigned bow up-right (h 11..40). Every tour boat heading up-right or (mirrored) up-left
  is shown stern-first.
- **cargo a=-40, -30, -20 (used: -30, -20)** are drawn bow down-left, assigned up-right (h 10..16),
  next to the correct a=20/30 (h 12/18): a barge going up-right alternates between a correct and a
  reversed drawing.
- kater: all correct.

## 2. Missing headings
Drawn screen headings cluster: a=40..70 all land at h 35..44 (tour/kater) or 22..28 (cargo), then
jump to 84..90 for a=80. Gaps in the used set (with mirrors 180-h), runtime rotates at most 25°:
- tour: 40→84 and 96→140 (44°); after fixing §1 there is **no bow-away view at all** between h 0 and 84
- kater: 44→87, 93→136 (44°); 293→331 (38°)
- cargo: 28→90, 90→152 (62°): headings 53..65 get a drawing rotated by the full 25° and still miss
Needed drawings: bow up-right at screen h ≈ 50, 65, 75 (a ≈ 65, 75, 82) for all three; tour also
h ≈ 15..40 (a ≈ 20..55); tour/kater bow down-right h ≈ 300..315 (a ≈ -65..-75).

## 3. Scale between cells
Box-model fit per sheet (hull l, beam b, height z, one scale; `box_lbz_px` in the json).
Drawn size / model size per used cell: tour 0.87..1.23, kater 0.88..1.21, cargo 0.88..1.13.
The ±80/±90 tour and kater cells are drawn ~20 % too big; tour a=-20/10 and cargo a=-10..10 are
±10 % off. With one scale per sheet these are the size jumps on a switch.
Cargo ±80/90 are not mis-scaled: the barge is drawn wide (beam/length 0.43) and the camera
foreshortens a bow-on view to 55 %, so it reads as a stubby box. A narrower hull fixes the look.

## 4. Pivot
Runtime pivot = alpha centroid. Offset from hull mid-point: within 2 % of length, except tour
±80/90 (5 %) and cargo ±80/90 (3..5 %) — a 0.3..0.5 m hop on a switch.

## Proposed fix
In the cutter (script only, no runtime change; runtime reads h/axisPx/cx/cy from index.json):
1. Recut with `FLIP` (tour 10..70, cargo -40,-30,-20). The flipped cells fill the down-right side.
2. Per-cell resize by 1/scale_rel from the box fit, so all cells share one true scale.
3. Write the hull mid-point as cx, cy (pivot), not the centroid.
4. Keep cells at least ~10° apart in h (now: cargo uses 7 cells between h 0 and 28).
Redraw (owner): the headings listed in §2. Without them the tour boat cannot go up-right correctly.
