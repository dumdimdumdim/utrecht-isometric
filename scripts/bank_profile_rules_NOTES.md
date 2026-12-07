# bank_profile_rules.py: notes for review (2026-12-04)

## What the script does
- Reads the owner's `public/data` layers (terrain, green, streets) and the BGT water edge.
- Applies the owner's bank rules by height only: water +0.5 m, lip top +0.8 m, city +3.0 m.
  - Wharf: lip to +0.8, platform at +0.8, wall +0.8 to +3.0.
  - No wharf and edge distance d <= 1 m: vertical wall +0.5 to +3.0.
  - No wharf and d > 1 m: 1 m flat strip at +3.0, straight slope to +0.8, 0.3 m lip to water.
- XY is never changed. New vertices lie on original triangle edges. Deviation from BGT is logged in mm (max 0.033 mm prison, 0.027 mm wharf).
- Cases that cannot be built go to `data/bank_rules_manual.log`.

## What was written to the map (commit 0c04924, now reverted)
- Triangles straddling a box edge were cut there. The inside got rule heights. The outside kept its original plane.
- Vertical ribbons (walls and lip) were appended to the end of `terrain.bin` as new triangles.
- Result: terrain grew from 12.86 MB to 13.76 MB, green from 8.44 MB to 8.47 MB, streets from 10.82 MB to 10.92 MB.
- Outside the two boxes, original vertices were unchanged (numeric check only).

## Why it likely looked bad (not confirmed visually)
1. **Ribbons added as separate triangles.** The renderer may shade these wrongly (normals, colours, or depth). Dark wedges on the east bank fit that.
2. **Cut pieces get barycentric colours.** Clipped triangles were given interpolated colours from the source. Where the source was grass or road, the pieces may now mismatch the neighbouring surface, which gives patchy ground.
3. **Height steps inside one triangle.** Many clipped triangles straddle a rule boundary (e.g. 0.8 to 3.0). Interpolation across one triangle can make slopes that look torn.
4. **Box-edge seams.** Cut edges are exact in XY but the two sides may shade differently, so the box edge shows as a line.
5. **Two-layer mismatch.** Terrain, green and streets were changed by different amounts, so their surfaces may not line up at the same height.

Points 1 and 2 are the most likely. Treat these as hypotheses until checked in the app at close range.

## Not done
- No visual check of before/after close-up (the camera hook was not available).
- Wharf outline comes from `data/processed/werf.geojson`, not BGT.
- Buildings on the wharf were not moved.
- 3 no-edge runs (35 points) and some water-edge land vertices keep old heights (logged).

## Next step (for review, not started)
- Build the lip and walls as proper ribbon meshes that share the terrain's colour and normal format, instead of appending them as raw triangles.
- Check one small sample visually at close range before any further run.
