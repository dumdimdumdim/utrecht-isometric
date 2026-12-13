#!/usr/bin/env python3
"""Centre PSD per NB3 window: cNN.psd, layer 'new' (top) = raw NB3 window (repaint/... _work/centre_sample/raw/cNN_final.png:
the NB3 bytes resized to the input size and cropped to the window, nothing else), layer 'old' (bottom) = previous painting
of the same window (_work/centre_sample/cNN_old.png). Output: repaint/pixelmator/cNN.psd."""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT = os.path.join(REPO, "repaint", "pixelmator")
W = json.load(open(os.path.join(REPO, "repaint", "sources", "windows.json")))["windows"]
for w in W:
    n = w["name"]
    new = os.path.join(REPO, "_work", "centre_sample", "raw", f"{n}_final.png")
    old = os.path.join(REPO, "_work", "centre_sample", f"{n}_old.png")
    subprocess.run([sys.executable, os.path.join(HERE, "make_layers_psd.py"), n, old, new,
                    os.path.join(OUT, f"{n}.psd")], check=True)
print("centre PSDs", len(W))
