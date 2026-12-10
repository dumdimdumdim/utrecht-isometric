"""Nano Banana 3 repaint of centre windows (recipe owner 2026-12-09: NB3 2K, PROMPT_v8, common style ref 3_style_reference.png).
Usage: python3 run_nb.py MAX_CALLS WINDOW [WINDOW...]   (WINDOW 'all' = every window in windows.json)
Reads GEMINI_API_KEY from the environment (never printed). Inputs big/<w>_render.png + big/<w>_height.png.
Skips windows already in out/. Stops after MAX_CALLS requests (hard cost cap, $0.05 each). Writes state.json for composite.py."""
import base64, json, os, sys, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
NB = "/Users/Kos/projects/utrecht isometric map/nanobanana-test"
MODEL = "gemini-nano-banana-3"
key = os.environ.get("GEMINI_API_KEY") or sys.exit("GEMINI_API_KEY is not set in this terminal")
cap = int(sys.argv[1]); names = sys.argv[2:]
if names == ["all"]: names = [w["name"] for w in json.load(open(os.path.join(HERE, "windows.json")))["windows"]]
os.makedirs(os.path.join(HERE, "out"), exist_ok=True); os.makedirs(os.path.join(HERE, "out_alt"), exist_ok=True)
prompt = open(os.path.join(NB, "PROMPT_v8.txt"), encoding="utf-8").read()
EXTRA = os.environ.get("NB_EXTRA"); TAG = os.environ.get("NB_TAG")  # variant run: extra prompt text, outputs to out_alt/, state untouched
if EXTRA: prompt += "\n\n" + open(os.path.join(HERE, EXTRA), encoding="utf-8").read()
b64 = lambda p: base64.b64encode(open(p, "rb").read()).decode()
style = b64(os.path.join(NB, "3_style_reference.png"))
sp = os.path.join(HERE, "state.json"); st = json.load(open(sp)) if os.path.exists(sp) else {"req": 0, "done": {}}
calls = 0
for w in names:
    out = os.path.join(HERE, "out", f"{w}_nb3.png") if not TAG else os.path.join(HERE, "out_alt", f"{w}_nb3_{TAG}.png")
    if os.path.exists(out):
        if not TAG: st["done"][w] = {"out": out, "pass": True}
        continue
    if calls >= cap: print("cap reached, stop before", w); break
    body = {"contents": [{"parts": [{"text": prompt},
            {"inline_data": {"mime_type": "image/png", "data": b64(os.path.join(HERE, "big", f"{w}_render.png"))}},
            {"inline_data": {"mime_type": "image/png", "data": b64(os.path.join(HERE, "big", f"{w}_height.png"))}},
            {"inline_data": {"mime_type": "image/png", "data": style}}]}],
            "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"imageSize": "2K"}}}
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": key})
    calls += 1; st["req"] = st.get("req", 0) + 1
    try:
        with urllib.request.urlopen(req, timeout=600) as r: resp = json.load(r)
    except Exception as e:
        print("API error", w, str(e)[:200]); json.dump(st, open(sp, "w"), indent=1); continue
    saved = False
    for cand in resp.get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            d = part.get("inlineData") or part.get("inline_data")
            if d and not saved:
                open(out, "wb").write(base64.b64decode(d["data"])); saved = True
    if saved:
        if not TAG: st["done"][w] = {"out": out, "pass": True}
        print("saved", out)
    else: print("no image for", w, json.dumps(resp)[:300])
    json.dump(st, open(sp, "w"), indent=1)
print(f"requests this run: {calls} (~${calls*0.05:.2f})")
