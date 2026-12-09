"""Plush Gino (the cuddly 3D look of his videos, gino/static/plush.html): his round body and big head as smooth
distance fields -> marching cubes -> a small binary the page loads (gino/static/plush/gino.bin + gino.json).
Coords (three.js): x forward (nose at +x), y up, z to his side. Feet on y=0; he is about 1.35 tall.
Run: python3 models/gino-plush/sdf_plush.py gino/static/plush/gino   (needs numpy + scikit-image)
Positions are stored as int16 (1/8000 units), triangles as uint16; the page works out the normals."""
import numpy as np, json, sys
from skimage.measure import marching_cubes

def ell(p, c, r):
    q = (p - np.asarray(c, np.float32)); r = np.asarray(r, np.float32)
    k0 = np.linalg.norm(q / r, axis=1); k1 = np.linalg.norm(q / (r * r), axis=1)
    return k0 * (k0 - 1) / np.maximum(k1, 1e-6)
def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1); return b + (a - b) * h - k * h * (1 - h)
def sub(a, b, k): return -smin(-a, b, k)

def body(p):
    d = ell(p, (-0.05, 0.42, 0), (0.50, 0.37, 0.40))          # round barrel
    d = smin(d, ell(p, (-0.30, 0.45, 0), (0.30, 0.33, 0.37)), 0.15)   # rump
    d = smin(d, ell(p, (0.22, 0.50, 0), (0.28, 0.30, 0.33)), 0.15)    # chest
    d = smin(d, ell(p, (0.30, 0.68, 0), (0.17, 0.17, 0.2)), 0.12)     # neck
    return d

def head(p):
    h = ell(p, (0.42, 0.98, 0), (0.33, 0.31, 0.34))           # big round head
    h = smin(h, ell(p, (0.58, 0.88, 0), (0.21, 0.20, 0.27)), 0.10)    # chubby muzzle
    for s in (-1, 1):
        h = smin(h, ell(p, (0.50, 0.82, s * 0.18), (0.15, 0.13, 0.13)), 0.08)   # puffy cheeks
    h = smin(h, ell(p, (0.71, 0.91, 0), (0.12, 0.13, 0.20)), 0.08)    # blunt round nose end
    return h

def mesh(f, lo, hi, step):
    xs = [np.arange(lo[i], hi[i], step, dtype=np.float32) for i in range(3)]
    G = np.stack(np.meshgrid(*xs, indexing='ij'), -1).reshape(-1, 3)
    v = f(G).reshape(len(xs[0]), len(xs[1]), len(xs[2]))
    verts, faces, normals, _ = marching_cubes(v, 0.0, spacing=(step, step, step))
    verts += np.asarray(lo, np.float32)
    # smooth normals from the field gradient
    e = step * 0.5; n = np.zeros_like(verts)
    for i in range(3):
        o = np.zeros(3, np.float32); o[i] = e
        n[:, i] = f(verts + o) - f(verts - o)
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    return verts.astype(np.float32), n.astype(np.float32), faces.astype(np.uint32)   # flip winding

Q = 8000.0
out, blob = {"scale": 1 / Q}, bytearray()
for name, f, lo, hi in (('body', body, (-0.7, 0.0, -0.5), (0.65, 0.95, 0.5)),
                        ('head', head, (0.0, 0.5, -0.55), (1.0, 1.35, 0.55))):
    v, n, fc = mesh(f, lo, hi, 0.016)
    assert len(v) < 65536
    q = np.round(v * Q).astype(np.int16)
    ent = {}
    for key, arr in (('pos', q), ('idx', fc.astype(np.uint16))):
        while len(blob) % 4: blob += b'\0'
        ent[key] = [len(blob), arr.size]; blob += arr.tobytes()
    out[name] = ent; print(name, len(v), 'verts', len(fc), 'tris')
open(sys.argv[1] + '.bin', 'wb').write(blob)
json.dump(out, open(sys.argv[1] + '.json', 'w'))
