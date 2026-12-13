#!/usr/bin/env python3
"""Way back from Pixelmator Pro: take the window you exported (flattened PNG/JPG, same 2048 px crop) and run the usual
replace_source step for that window (backup, replace, rebuild tiles, commit; no push).
Usage: python3 scripts/repaint/pixelmator/from_export.py <exported_file> <window c00..c40>"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import replace_source
if len(sys.argv) != 3:
    sys.exit(__doc__)
replace_source.main([sys.argv[1], sys.argv[2]])
