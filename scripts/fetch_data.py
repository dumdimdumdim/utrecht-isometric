#!/usr/bin/env python3
"""Acquire open geodata for Utrecht Oude Binnenstad isometric scene.
Sources: 3DBAG v2025.09.03 (CC BY 4.0), PDOK BGT (CC0), Utrecht Bomenkaart.
All XY in RD New EPSG:28992 (3DBAG via EPSG:7415 = RD+NAP). Pure stdlib.
Reproducible: python3 scripts/fetch_data.py
"""
import urllib.request, ssl, json, os, gzip, shutil, time, sys, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
CTX = ssl.create_default_context()
try:
    urllib.request.urlopen("https://api.pdok.nl/", timeout=15, context=CTX).close()
except Exception:
    CTX = ssl._create_unverified_context()
ACQ_BBOX = (135750, 454550, 137600, 456800)  # RD New, generous around singel ring

def log(*a):
    print(datetime.datetime.now().strftime("%H:%M:%S"), *a, flush=True)

def get(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "utrecht-isometric/1.0"})
    return urllib.request.urlopen(req, timeout=timeout, context=CTX)

def get_json(url, timeout=120):
    return json.load(get(url, timeout))

# ---- 3DBAG tiles (quadtree covering ring + margin) ----
TILES = [
    "9/488/592", "10/488/590", "10/488/596", "10/488/598",
    "10/490/590", "9/492/588", "10/490/596", "10/490/598",
    "10/492/592", "10/492/594", "10/492/596", "10/492/598",
    "10/494/592", "10/494/594", "10/494/596", "10/494/598",
]
def fetch_3dbag():
    out = os.path.join(RAW, "3dbag"); os.makedirs(out, exist_ok=True)
    for t in TILES:
        z, x, y = t.split("/")
        fn = f"{z}-{x}-{y}.city.json.gz"
        url = f"https://3dbag.fsn1.your-objectstorage.com/v20250903/tiles/{z}/{x}/{y}/{fn}"
        dst = os.path.join(out, fn)
        if os.path.exists(dst) and os.path.getsize(dst) > 1000:
            log("3dbag skip", t); continue
        for attempt in range(4):
            try:
                with get(url) as r, open(dst, "wb") as f:
                    shutil.copyfileobj(r, f)
                log("3dbag", t, os.path.getsize(dst), "bytes"); break
            except Exception as e:
                log("3dbag retry", t, attempt, repr(e)[:80]); time.sleep(3 * (attempt + 1))
        else:
            log("3dbag FAILED", t)

# ---- BGT OGC API features ----
BGT_BASE = "https://api.pdok.nl/kadaster/bgt/ogc/v1/collections"
BGT_LAYERS = ["waterdeel", "ondersteunendwaterdeel", "wegdeel", "ondersteunendwegdeel",
              "overbruggingsdeel", "begroeidterreindeel", "onbegroeidterreindeel"]
CRS = "http://www.opengis.net/def/crs/EPSG/0/28992"
def fetch_bgt_layer(layer):
    out = os.path.join(RAW, "bgt"); os.makedirs(out, exist_ok=True)
    xmin, ymin, xmax, ymax = ACQ_BBOX
    url = (f"{BGT_BASE}/{layer}/items?bbox={xmin},{ymin},{xmax},{ymax}"
           f"&bbox-crs={CRS}&crs={CRS}&limit=1000&f=json")
    feats = []; page = 0
    while url:
        page += 1
        d = get_json(url)
        fs = d.get("features", [])
        feats += fs
        nxt = None
        for l in d.get("links", []):
            if l.get("rel") == "next":
                nxt = l.get("href")
        log("bgt", layer, "page", page, "+", len(fs), "total", len(feats))
        url = nxt
        if page > 200: break
    gj = {"type": "FeatureCollection", "features": feats}
    dst = os.path.join(out, f"{layer}.geojson")
    json.dump(gj, open(dst, "w"))
    log("bgt saved", layer, len(feats), os.path.getsize(dst))
    return len(feats)

# ---- Bomenkaart (ArcGIS FeatureServer) ----
def fetch_trees():
    out = os.path.join(RAW, "bomen"); os.makedirs(out, exist_ok=True)
    # RD bbox -> request outSR=28992 directly
    xmin, ymin, xmax, ymax = ACQ_BBOX
    base = ("https://services-eu1.arcgis.com/SMnoOtmU2UWf0vRp/ArcGIS/rest/services/"
            "Bomenkaart/FeatureServer/0/query")
    feats = []; offset = 0
    while True:
        params = (f"?where=1%3D1&geometry={xmin},{ymin},{xmax},{ymax}"
                  f"&geometryType=esriGeometryEnvelope&inSR=28992&spatialRel=esriSpatialRelIntersects"
                  f"&outFields=*&returnGeometry=true&outSR=28992&f=json"
                  f"&resultRecordCount=1000&resultOffset={offset}")
        try:
            d = get_json(base + params)
        except Exception as e:
            log("trees ERR", repr(e)[:120]); break
        if "error" in d:
            log("trees API error", json.dumps(d["error"])[:200]); break
        fs = d.get("features", [])
        feats += fs
        log("trees offset", offset, "+", len(fs), "total", len(feats),
            "exceeded", d.get("exceededTransferLimit"))
        if not d.get("exceededTransferLimit") or not fs:
            break
        offset += len(fs)
        if offset > 50000: break
    gj = {"type": "FeatureCollection",
          "features": [{"type": "Feature", "properties": f.get("attributes", {}),
                        "geometry": {"type": "Point",
                                     "coordinates": [f["geometry"]["x"], f["geometry"]["y"]]}}
                       for f in feats if f.get("geometry")]}
    dst = os.path.join(out, "bomen.geojson")
    json.dump(gj, open(dst, "w"))
    log("trees saved", len(gj["features"]), os.path.getsize(dst))
    return len(gj["features"])

def main():
    os.makedirs(RAW, exist_ok=True)
    meta = {"acquired_utc": datetime.datetime.utcnow().isoformat() + "Z",
            "acq_bbox_rd": ACQ_BBOX, "crs_xy": "EPSG:28992", "vertical_datum": "NAP (EPSG:7415 for 3DBAG)",
            "sources": {
                "3dbag": {"version": "v2025.09.03", "license": "CC BY 4.0",
                          "attribution": "3DBAG by the 3D geoinformation research group and 3DGI is licensed under CC BY 4.0",
                          "tiles": TILES, "lod": "LoD2.2 (fallback LoD1.3/1.2)"},
                "bgt": {"service": "PDOK BGT OGC API v1", "license": "CC0 1.0",
                        "layers": BGT_LAYERS, "crs": "EPSG:28992"},
                "bomenkaart": {"service": "Utrecht Bomenkaart ArcGIS FeatureServer/0",
                               "license": "see municipality open data terms", "outSR": "28992"}}}
    log("=== 3DBAG ==="); fetch_3dbag()
    log("=== BGT ==="); bgt_counts = {l: fetch_bgt_layer(l) for l in BGT_LAYERS}
    log("=== TREES ==="); ntree = fetch_trees()
    meta["counts"] = {"bgt": bgt_counts, "trees": ntree}
    json.dump(meta, open(os.path.join(RAW, "acquisition_meta.json"), "w"), indent=2)
    log("=== DONE ===", json.dumps(meta["counts"]))

if __name__ == "__main__":
    main()