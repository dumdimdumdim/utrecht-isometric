#!/usr/bin/env python3
"""One NB3 call: repaint the Spoorwegmuseum area (owner runs it, GEMINI_API_KEY in env, never printed).
Usage (repo root): python3 scripts/repaint/run_museum.py [dir]   (dir default _work/nb/west-outline/museum; rails: _work/nb/west-outline/rails)"""
import base64, json, os, sys, urllib.request
O = sys.argv[1] if len(sys.argv) > 1 else "_work/nb/west-outline/museum"; NB = "/Users/Kos/projects/utrecht isometric map/nanobanana-test"
key = os.environ.get("GEMINI_API_KEY") or sys.exit("GEMINI_API_KEY is not set in this terminal")
b64 = lambda p: base64.b64encode(open(p, "rb").read()).decode()
img = lambda p: {"inline_data": {"mime_type": "image/jpeg" if p.endswith(".jpg") else "image/png", "data": b64(p)}}
import glob
parts = [{"text": open(glob.glob(f"{O}/PROMPT_*.txt")[0], encoding="utf-8").read()}, img(f"{O}/input.png")] + ([img(f"{O}/mask_in.png")] if os.path.exists(f"{O}/mask_in.png") else []) + [img(f"{NB}/3_style_reference.png")] + [img(p) for p in sorted(glob.glob(f"{O}/ref*.jpg"))]
for size in ("4K", "2K"):
    body = {"contents": [{"parts": parts}], "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"imageSize": size, "aspectRatio": "16:9"}}}
    req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models/gemini-nano-banana-3:generateContent",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=900) as r: resp = json.load(r)
    except Exception as e:
        print("API error", size, str(e)[:200]); continue
    for c in resp.get("candidates", []):
        for part in c.get("content", {}).get("parts", []):
            d = part.get("inlineData") or part.get("inline_data")
            if d:
                n = 1
                while os.path.exists(f"{O}/out{n}.png"): n += 1
                open(f"{O}/out{n}.png", "wb").write(base64.b64decode(d["data"])); print("saved", f"{O}/out{n}.png", size); sys.exit(0)
    print("no image", size)
