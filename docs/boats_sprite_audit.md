# Boat sprite sheets: audit (2026-12-12)

Sheets: `assets/boat_sheets/{tour,kater,cargo}_a.png` (4×5 cells, label a = -90..90 step 10),
cut by `scripts/cut_boat_sheet_a.py` into `public/sprites/boats/<kind>/`.
Script: `python3 scripts/boats_audit/sprite_audit.py` → `docs/boats_sprite_audit.json`,
`docs/boats_sprite_contact.png` (all 19 cells per sheet at one scale, pivot = cross,
red = bow as in index.json, green = length expected at the sheet's scale,
grey label = cell the runtime does not use, FLIP = cell cut with FLIP).

## 1. Bow direction: OK
Cells drawn stern-first (tour a=10..70, cargo a=-40..-20) were cut with `FLIP`; index.json stores
the real bow heading (tour a10 = 190.6, cargo a-30 = 195.8), confirmed by eye (wheelhouse/flag,
tiller). No boat sails backwards because of the sheets. (Correction: the first version of this
report missed the FLIP and listed them as reversed.)

## 2. Missing headings (main defect)
Used set with mirrors (180-h); the runtime rotates a drawing by at most 25°:
- tour: **no bow-away view between h 0 and 84** (and 96..180 mirrored): the flipped a=10..70 are all
  bow-towards drawings. Up-right/up-left headings get a horizontal or vertical drawing turned 25°
  and still off by up to ~17°. Also 220→250, 290→320 (31°).
- kater: 44→87, 93→136 (44°); 209→247, 293→331 (38°). a=40..70 were drawn at almost one angle
  (h 36..44 instead of 25..57).
- cargo: 28→90, 90→152 (62°); 211→265, 275→329 (54°). a=50..70 drawn too flat (h 23..28 instead of 33..57).
Needed drawings: bow up-right at screen h ≈ 20, 35, 50, 65, 75 for the tour boat; h ≈ 50, 65, 75
for kater and cargo; bow down-right h ≈ 295..310 for all three.

## 3. Scale between cells
Box-model fit per sheet (hull l, beam b, height z, one scale; `box_lbz_px` in the json).
Drawn size / model size per used cell: tour 0.87..1.23, kater 0.88..1.21, cargo 0.88..1.13.
The ±80/±90 tour and kater cells are drawn ~20 % too big; tour a=-20/10 and cargo a=-10..10 are
±10 % off. The runtime (f1a2aa1) uses one scale per sheet, which stops scale noise from the
measurement but keeps these drawn differences: they are the remaining size jumps on a switch.
Cargo ±80/90 are not mis-scaled: the barge is drawn wide (beam/length 0.43) and the camera
foreshortens a bow-on view to 55 %, so it reads as a stubby box. A narrower hull fixes the look.

## 4. Pivot
Runtime pivot = alpha centroid. Offset from hull mid-point: within 2 % of length, except tour
±80/90 (5 %) and cargo ±80/90 (3..5 %) — a 0.3..0.5 m hop on a switch.

## Proposed fix
In the cutter (script only, no runtime change; runtime reads h/axisPx/cx/cy from index.json):
1. (FLIP already applied; keep it.)
2. Per-cell resize by 1/scale_rel from the box fit, so all cells share one true scale.
3. Write the hull mid-point as cx, cy (pivot), not the centroid.
4. Keep cells at least ~10° apart in h (now: cargo uses 7 cells between h 0 and 28).
Redraw (owner): the headings listed in §2. Without them the tour boat has no up-right view at all.
