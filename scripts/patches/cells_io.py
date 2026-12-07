"""Read/write one baked cell file in either layout the viewer accepts.

Plain: float32 stride 27 (3 corners x 9 floats) per triangle.
IDX1 (scripts/index_layers.py, what main ships): decoded to the same plain triangles and
re-encoded the same way, so triangle order and the r0/rn/w0/wn offsets in buildings_meta.json stay valid.
Normals come back through the octahedral quantisation (error < 0.0001), vertices and colours are exact.
"""
import os, sys
import numpy as np
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(_HERE, '..'))
import index_layers as IL


def load27(path):
    raw = open(path, 'rb').read()
    if raw[:4] == b'IDX1':
        return IL.decode(raw).reshape(-1, 27).copy(), True
    return np.frombuffer(raw, np.float32).reshape(-1, 27).copy(), False


def save27(path, A27, indexed):
    tri = np.ascontiguousarray(A27, np.float32).reshape(-1, 3, 9)
    if indexed:
        buf, _ = IL.encode(tri)
        open(path, 'wb').write(buf)
    else:
        tri.tofile(path)
