# Watergevels check

Compares Utrecht's WATERGEVELS layer (building walls standing in the water) with the r13 build.

Input: `data/raw/watergevels.geojson` (ignored by git), downloaded with
`curl -o data/raw/watergevels.geojson 'https://geodata.utrecht.nl/geoserver/UtrechtOpen/wfs?request=GetFeature&typeName=UtrechtOpen:WATERGEVELS&outputFormat=application/json'`

Run from the repo root with the geo venv (shapely, numpy, pillow):

    PY=../utrecht-isometric/.venv/bin/python
    $PY -I scripts/watergevels/analyze.py "$PWD" ../utrecht-isometric/data/raw/bgt /tmp/wg_rows.json
    $PY -I scripts/watergevels/render.py  "$PWD" /tmp/wg_rows.json data/raw/watergevels_overlay
    $PY -I scripts/watergevels/singel.py  "$PWD" data/raw/watergevels_overlay

`rows.json` is the per-line output of analyze.py at 933a38d; the merged table is `data/processed/watergevels_check.json`.
