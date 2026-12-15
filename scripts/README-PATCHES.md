# Patches on top of the published state

The published state is `public/data` on main, commit 928d557. It is treated as the frozen baseline.

Rule for any new data edits:
1. An edit is a separate script, idempotent: running it again changes nothing.
2. The script is recorded in `scripts/patches/manifest.json` in order of application.
3. The script changes only what is listed in its documentation. Other files are not touched.

What `scripts/baseline_meta.json` freezes: per-building metadata fields (base, h, top, ghost, blind, domes, fort_raise, nofacade, style). `scripts/apply_baseline.py` restores them. The script has been verified: on the published data it changes nothing, and the file matches byte for byte.

Important: metadata does not cover geometry. Walls and roofs are in `cell_*_w.bin` and `cell_*_r.bin`. Restoring `baseline_meta.json` alone will not bring back the published geometry if it has been rebuilt. Full reproduction also needs the published binary files (they are in main 928d557).

The manifest `patches/manifest.json` is an ordering record, not an executor. There is no automatic run.
