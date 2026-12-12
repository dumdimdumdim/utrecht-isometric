# Boats audit (2026-12-12)

Checked on the local build (`dist`, :8134), last boat commit 5126d9f.
Tools: `scripts/boats_audit/audit.mjs` (one boat every 60 m on every route, 129 frames),
`track.mjs` (boat stepped 1 m at a time, motion-canvas pixels, sprite picks),
`strip.mjs` (close-up strips, `docs/boats_audit_strips.png`).

## Problems found

1. **Sprite jumps (worst).** On a straight stretch the boat changes drawing, size and
   heading every few metres. Oudegracht d=250..500: 30 sprite switches in 250 m, at
   d=290..303 seven switches in 13 m (cells 207.7/211.4/215.1/216.9/219.6 are a few degrees
   apart but are different drawings of different scale). Singel_p3 d=520..556: the tour
   boat turns diagonal -> horizontal -> vertical in 36 m of straight canal (strip, row 2).
2. **Route zigzags.** 33 places where the route heading swings >25 deg and back within
   20 m (Singel 11, Singel_p3 12, Oudegracht 6, others 4). Example Singel_p3 d=532..548:
   -101 -> -33 -> -130 deg. The heading is taken over +-5 m, so each zigzag turns the boat.
3. **Missing angles in the sprite sheets.** With mirrors, tour has two 85 deg gaps
   (0..84 and 96..181, bow up-right / up-left), cargo 62 and 54 deg gaps, kater 45 deg.
   Rotation is capped at 25 deg, so tour boats on diagonal Singel stretches are 15..20 deg
   off the canal (audit frames singel 6..11, singel_p3 8..20).
4. **Boats cut by the quay.** Keep-right offset puts boats against the quay wall; the
   painted-water pixel mask then cuts the hull (singel_p3 d=190, singel d=70).
5. **Traffic.** Opposite boats on Nieuwegracht are only 0.8 m apart (lat 0.4) and overlap;
   same-direction boats with different speeds drive through each other; boats are drawn in
   route order, not by depth.
6. **Sparse.** Oudegracht ~1 boat / 230 m, Singel ~1 / 530 m: usually 0..1 boat on screen.
   Below 14 css px boats are not drawn, so at the opening zoom there are none at all.
7. **Per-frame readback.** Each boat reads the base map canvas with getImageData every frame
   (water mask). 0.5..0.6 ms headless at dpr 1, but a GPU readback per boat per frame is a
   stutter risk on retina.

Fine: hidden under bridges 6..7 m (Oudegracht d=264, 359, 491), no boats on roofs found,
toggle button works, no JS errors.

## Fix plan

1. Routes: smooth centrelines (fit to the water centre, spline), heading over +-12 m,
   automatic check = zero zigzags.
2. Sprites: hysteresis (switch cell only when >8 deg better), smoothed screen heading, one
   scale per boat kind; then owner redraws: uniform angle step (every 15 deg) per kind.
3. Traffic: one direction per narrow canal or one boat; equal speed per lane or follow
   distance; draw sorted by depth.
4. Occlusion: lateral offset limited by half-width minus half beam; depth tiles + fade under
   bridges instead of the pixel water mask; water mask cached per tile, no readback per frame.
5. Density: more boats on Oudegracht and Singel (owner decides).
6. QA script run after every change: zigzags, sprite switches per 10 m, on/off toggles.
