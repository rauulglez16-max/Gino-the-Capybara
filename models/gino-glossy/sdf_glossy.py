"""Glossy kids-show Gino (dad's pick "A: Glossy 3D", 2026-12-16): an upright, chubby capybara with a big head, a long
blunt snout, small ears, short arms and legs, as smooth distance fields -> meshes for gino/static/glossy/.
Coords (three.js style): y up, he faces +z, feet on y=0, about 2.45 tall (glossy/world.js scales him down).
Run: python models/gino-glossy/sdf_glossy.py   (needs numpy + scikit-image; writes gino/static/glossy/gino.json + .bin)"""
import json, pathlib
import numpy as np
from skimage.measure import marching_cubes


def ell(p,c,r):
    q=p-np.asarray(c,np.float32); r=np.asarray(r,np.float32)
    k0=np.linalg.norm(q/r,axis=1); k1=np.linalg.norm(q/(r*r),axis=1)
    return k0*(k0-1)/np.maximum(k1,1e-6)
def cap(p,a,b,r):
    a=np.asarray(a,np.float32); b=np.asarray(b,np.float32); pa=p-a; ba=b-a
    h=np.clip((pa@ba)/(ba@ba),0,1); return np.linalg.norm(pa-h[:,None]*ba,axis=1)-r
def smin(a,b,k):
    h=np.clip(0.5+0.5*(b-a)/k,0,1); return b+(a-b)*h-k*h*(1-h)
def sub(a,b,k): return -smin(-a,b,k)

# ---------- Gino
def body(p):
    d=ell(p,(0,0.78,0),(0.56,0.62,0.50))
    d=smin(d,ell(p,(0,0.55,0.04),(0.60,0.45,0.52)),0.2)
    return d
def body_m(p):  # belly mask
    q=(p-[0,0.72,0.45])/[0.42,0.48,0.35]; return np.clip(1.6-np.linalg.norm(q,axis=1)*1.6,0,1)
def head(p):
    h=ell(p,(0,1.78,-0.02),(0.64,0.56,0.56))
    h=smin(h,ell(p,(0,1.63,0.42),(0.39,0.28,0.42)),0.16)     # long capybara snout
    h=smin(h,ell(p,(0,1.65,0.70),(0.30,0.23,0.17)),0.10)     # blunt flat nose end
    for s in(-1,1):
        h=smin(h,ell(p,(s*0.33,1.55,0.30),(0.22,0.18,0.18)),0.12)  # cheeks
        h=smin(h,ell(p,(s*0.47,2.16,-0.22),(0.12,0.11,0.08)),0.05)  # small capybara ears
        h=sub(h,ell(p,(s*0.49,2.17,-0.15),(0.075,0.07,0.045)),0.02)   # ear hollow
    return h
def head_m(p):
    a=np.clip(1.5-np.linalg.norm((p-[0,1.52,0.66])/[0.42,0.25,0.45],axis=1)*1.5,0,1)  # muzzle light
    e=np.zeros(len(p))
    for s in(-1,1): e=np.maximum(e,np.clip(1.4-np.linalg.norm((p-[s*0.49,2.17,-0.12])/[0.08,0.075,0.06],axis=1)*1.4,0,1))
    return np.stack([a,e],1)  # (light, pink)
def arm(p): return smin(cap(p,(0,0,0),(0,-0.36,0.04),0.13),ell(p,(0,-0.40,0.06),(0.15,0.13,0.15)),0.08)
def leg(p): return smin(cap(p,(0,0,0),(0,-0.14,0.02),0.17),ell(p,(0,-0.22,0.08),(0.19,0.11,0.25)),0.08)
def nose(p):
    d=ell(p,(0,1.78,0.835),(0.19,0.085,0.06))
    return d


def mesh(f, lo, hi, step=0.019, mask=None):
    xs = [np.arange(lo[i], hi[i], step, dtype=np.float32) for i in range(3)]
    G = np.stack(np.meshgrid(*xs, indexing='ij'), -1).reshape(-1, 3)
    V, F, _, _ = marching_cubes(f(G).reshape(len(xs[0]), len(xs[1]), len(xs[2])), 0.0, spacing=(step,) * 3)
    V = (V + np.asarray(lo, np.float32)).astype(np.float32)
    nrm = np.zeros_like(V)  # smooth normals straight from the shape (no faceted look up close)
    for i in range(3):
        o = np.zeros(3, np.float32)
        o[i] = step * 0.5
        nrm[:, i] = f(V + o) - f(V - o)
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9
    m = None if mask is None else mask(V)
    if m is not None and m.ndim == 1:
        m = m[:, None]
    return V, F.astype(np.uint32), m, nrm


OUT = pathlib.Path(__file__).resolve().parents[2] / "gino" / "static" / "glossy"
SCALE = 1 / 10000  # positions as int16 (x 10000)
parts = {
    'body': mesh(body, (-0.7, -0.05, -0.6), (0.7, 1.45, 0.65), mask=body_m),
    'head': mesh(head, (-0.75, 1.1, -0.65), (0.75, 2.45, 1.05), mask=head_m),
    'arm': mesh(arm, (-0.2, -0.6, -0.2), (0.2, 0.2, 0.25)),
    'leg': mesh(leg, (-0.25, -0.38, -0.25), (0.25, 0.2, 0.38)),
    'nose': mesh(nose, (-0.25, 1.65, 0.7), (0.25, 1.92, 0.95), step=0.012),
}
blob, meta = bytearray(), {"scale": SCALE}
for name, (V, F, m, nrm) in parts.items():
    ent = {}
    for key, arr in (("pos", np.round(V / SCALE).astype(np.int16)), ("idx", F.reshape(-1)),
                     ("nrm", np.round(nrm * 127).astype(np.int8)),
                     ("mask", None if m is None else np.round(np.clip(m, 0, 1) * 255).astype(np.uint8))):
        if arr is None:
            continue
        while len(blob) % 4:
            blob.append(0)
        ent[key] = [len(blob), int(arr.size)]
        blob += arr.tobytes()
    if m is not None:
        ent["mw"] = int(m.shape[1])
    meta[name] = ent
    print(name, len(V), "points", len(F), "triangles")
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "gino.bin").write_bytes(bytes(blob))
(OUT / "gino.json").write_text(json.dumps(meta))
