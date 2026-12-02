"""Gino's duck friend (a mallard drake) as a signed distance field -> marching cubes -> high-res mesh (.npz).
Same coords as Gino: x forward (bill at +x), y left, z up, feet on z=0. Units match the site (Gino is ~2.6 long).
Also writes per-vertex colour (sRGB) so build_duck.py can bake it."""
import numpy as np, sys
from skimage.measure import marching_cubes
from scipy.spatial import cKDTree
sys.path.insert(0, __import__('os').path.join(__import__('os').path.dirname(__import__('os').path.abspath(__file__)), '..', 'gino'))
from sdf_gino import ell, cap, rbox, smin, sub, rotm, local

# ---------- feather cells (voronoi) used for both the bumps and the colours ----------
rs = np.random.RandomState(11)
def cells(n, lo, hi, stretch):
    pts = rs.uniform(lo, hi, size=(n, 3)).astype(np.float32)
    return cKDTree(pts * stretch), np.asarray(stretch, np.float32)
LO, HI = np.array([-0.62, -0.3, -0.02]), np.array([0.62, 0.3, 0.92])
WING = cells(9000, LO, HI, (0.45, 1.0, 1.0))          # long overlapping feathers on wings / back
SMALL = cells(26000, LO, HI, (1.0, 1.0, 1.0))         # small round feathers on the body

def feather(p, tree):
    t, st = tree; d, i = t.query(p * st, k=2)
    edge = np.clip((d[:, 1] - d[:, 0]) / 0.012, 0, 1)   # 0 at the boundary between two feathers
    return edge, i[:, 0]

WY = 0.128     # wing sideways offset
def wing(p, s):
    w = ell(p, (-0.07, s * WY, 0.355), (0.27, 0.06, 0.105), (s * 8, 9, s * -4))        # folded wing
    w = smin(w, ell(p, (-0.33, s * 0.075, 0.425), (0.15, 0.045, 0.04), (s * 4, 14, s * -10)), 0.03)   # primaries crossing over the tail
    return w

DZ = 0.035
def body(p):
    p0 = p; p = p + np.array([0, 0, DZ], np.float32)
    d = ell(p, (-0.03, 0, 0.30), (0.30, 0.175, 0.15), (0, -8, 0))                    # body, front slightly raised
    d = smin(d, ell(p, (0.14, 0, 0.32), (0.16, 0.155, 0.155)), 0.08)                 # full chest
    d = smin(d, ell(p, (-0.27, 0, 0.36), (0.17, 0.12, 0.1), (0, 12, 0)), 0.07)        # rear tapering up to the tail
    d = smin(d, ell(p, (-0.42, 0, 0.42), (0.11, 0.075, 0.022), (0, 22, 0)), 0.03)      # tail fan
    # the drake's little curl on top of the tail
    a = np.linspace(0, 1.6 * np.pi, 9); cx, cz, r = -0.36, 0.47, 0.018
    pts = [(cx + np.sin(t) * r * (1 - t / 12), 0, cz + (1 - np.cos(t)) * r * (1 - t / 12) - 0.02) for t in a]
    for i in range(len(pts) - 1): d = smin(d, cap(p, pts[i], pts[i + 1], 0.009, 0.007), 0.014)
    for s in (-1, 1): d = smin(d, wing(p, s), 0.025)
    # neck and head
    d = smin(d, cap(p, (0.16, 0, 0.38), (0.235, 0, 0.56), 0.085, 0.058), 0.07)
    d = smin(d, ell(p, (0.255, 0, 0.625), (0.1, 0.07, 0.083), (0, -6, 0)), 0.05)        # head
    d = smin(d, ell(p, (0.29, 0, 0.6), (0.075, 0.072, 0.06)), 0.04)                    # cheeks
    bill = ell(p, (0.395, 0, 0.594), (0.098, 0.046, 0.024), (0, 12, 0))
    bill = smin(bill, ell(p, (0.44, 0, 0.583), (0.05, 0.052, 0.017), (0, 14, 0)), 0.02)  # wider spatula tip
    bill = sub(bill, ell(p, (0.405, 0, 0.558), (0.08, 0.04, 0.015), (0, 12, 0)), 0.006)   # a little hollow underneath
    for s in (-1, 1):
        bill = sub(bill, ell(p, (0.365, s * 0.018, 0.61), (0.01, 0.004, 0.005), (0, 10, 0)), 0.004)   # nostrils
        d = sub(d, ell(p, (0.295, s * 0.066, 0.648), (0.018, 0.012, 0.016)), 0.006)                    # eye socket
    d = smin(d, bill, 0.018)
    # legs and webbed feet
    p = p0
    for s in (-1, 1):
        y = s * 0.075
        d = smin(d, cap(p, (0.0, y, 0.19), (0.01, y * 1.05, 0.12), 0.04, 0.025), 0.03)        # thigh into the body
        leg = cap(p, (0.01, y * 1.05, 0.13), (0.03, y * 1.1, 0.02), 0.014, 0.012)
        foot = rbox(p, (0.085, y * 1.1, 0.008), (0.065, 0.05, 0.005), 0.004)
        foot = sub(foot, ell(p, (0.17, y * 1.1, 0.008), (0.05, 0.024, 0.03)), 0.01)          # scallop between toes
        foot = sub(foot, ell(p, (0.17, y * 1.1 + 0.05, 0.008), (0.03, 0.02, 0.03), (0, 0, -30)), 0.01)
        foot = sub(foot, ell(p, (0.17, y * 1.1 - 0.05, 0.008), (0.03, 0.02, 0.03), (0, 0, 30)), 0.01)
        foot = sub(foot, ell(p, (0.0, y * 1.1, 0.008), (0.04, 0.06, 0.03)), 0.01)
        for a in (-28, 0, 28):
            r = np.radians(a); tip = (0.03 + np.cos(r) * 0.12, y * 1.1 + np.sin(r) * 0.12, 0.009)
            foot = smin(foot, cap(p, (0.03, y * 1.1, 0.012), tip, 0.009, 0.006), 0.008)
        leg = smin(leg, foot, 0.014)
        d = smin(d, leg, 0.02)
    return d

def featherbump(p, d):
    """Shallow feather edges on the wings/back (and small ones elsewhere) so the normal map has something to catch."""
    out = np.zeros(len(p), np.float32)
    near = np.abs(d) < 0.02
    if not near.any(): return out
    q = p[near]; x, y, z = q.T
    e1, _ = feather(q, WING); e2, _ = feather(q, SMALL)
    onwing = np.zeros(len(q), bool)
    for s in (-1, 1): onwing |= wing(q + np.array([0, 0, DZ], np.float32), s) < 0.004
    head = (x > 0.17) & (z > 0.465)
    legs = z < 0.12
    bump = np.where(onwing, (1 - e1) * 0.004, ss(0.0, 0.8, 1 - e2) * 0.0009)
    bump[head | legs] = 0
    bump[(x > 0.31) & (z > 0.5)] = 0          # bill smooth
    out[near] = bump
    return out

def sdf(p):
    d = body(p)
    return d + featherbump(p, d)

def ss(e0, e1, x): t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)

def noise(P, seed=3, octaves=((9, .5), (23, .3), (57, .2))):
    r = np.random.RandomState(seed); n = np.zeros(len(P))
    for f, a in octaves:
        for _ in range(4):
            dv = r.normal(size=3); dv /= np.linalg.norm(dv)
            n += a * np.sin(P @ dv * f + r.uniform(0, 6.3)) / 4
    return n

def colours(P, N):
    """Mallard drake: green head, white collar, chestnut chest, pale grey sides, brown-grey back and wings with a
    blue speculum, black rump, white tail, yellow bill, orange feet."""
    x, y, z = P.T; zf = z; z = z + DZ; nz = N[:, 2]; n = len(P)
    C = lambda *c: np.array(c, float)
    grey, back, wingc = C(0.74, 0.73, 0.70), C(0.42, 0.37, 0.31), C(0.50, 0.45, 0.39)
    chest, green, white = C(0.42, 0.2, 0.12), C(0.06, 0.27, 0.13), C(0.95, 0.95, 0.93)
    black, tail, bill, nail, feet = C(0.05, 0.05, 0.06), C(0.86, 0.86, 0.83), C(0.86, 0.74, 0.22), C(0.2, 0.17, 0.12), C(0.96, 0.52, 0.14)
    speculum = C(0.2, 0.25, 0.6)
    col = np.tile(grey, (n, 1))
    def mix(c, t): nonlocal col; t = np.clip(t, 0, 1)[:, None]; col = col * (1 - t) + c * t
    # fine wavy grey lines on the flanks (vermiculation)
    v = np.sin(z * 260 + noise(P * 1.3, 5) * 9 + x * 20) * 0.5 + 0.5
    col = col * (1 - 0.13 * v[:, None])
    mix(back, ss(0.36, 0.44, z) * ss(0.0, 0.5, nz) * ss(0.2, 0.05, x))                       # darker back
    mix(chest, ss(0.06, 0.16, x) * ss(0.14, 0.2, z) * ss(0.55, 0.47, z))                       # chestnut chest
    mix(white, ss(0.016, 0.006, np.abs(z - (0.47 + (x - 0.2) * 0.25))) * ss(0.12, 0.17, x))   # white collar
    mix(green, ss(0.475, 0.5, z + (x - 0.2) * 0.25) * ss(0.12, 0.17, x))                       # glossy green head + neck
    mix(black, ss(-0.25, -0.31, x) * ss(0.28, 0.36, z))                                         # black rump
    mix(tail, ss(-0.4, -0.45, x) * ss(0.39, 0.43, z) * ss(0.49, 0.46, z))                     # pale tail fan
    mix(black, ss(-0.33, -0.35, x) * ss(0.45, 0.47, z))                                         # curl
    onwing = np.zeros(n, bool)
    for s in (-1, 1): onwing |= wing((P + [0, 0, DZ]).astype(np.float32), s) < 0.006
    e1, i1 = feather(P.astype(np.float32), WING); e2, i2 = feather(P.astype(np.float32), SMALL)
    w = onwing.astype(float)
    mix(wingc, w)
    spec = w * ss(-0.1, -0.12, x) * ss(-0.24, -0.22, x) * ss(0.355, 0.345, z) * ss(0.30, 0.31, z)
    edge = w * ss(-0.09, -0.1, x) * ss(-0.25, -0.24, x) * ss(0.365, 0.355, z) * ss(0.29, 0.30, z)
    mix(white, edge * 0.9); mix(speculum, spec)
    mix(C(0.33, 0.3, 0.27), w * ss(-0.24, -0.3, x))                                              # darker primaries
    # feather shading: each feather a touch different, pale edges, dark shaft side
    jit1 = (np.sin(i1 * 12.9898) * 43758.5453) % 1; jit2 = (np.sin(i2 * 78.233) * 43758.5453) % 1
    body_ = ~onwing & (z > 0.15) & ~((x > 0.33) & (z > 0.53))
    col[onwing] *= (0.9 + 0.12 * jit1[onwing])[:, None] * (0.86 + 0.2 * (1 - ss(0.0, 0.5, e1[onwing])))[:, None]
    col[body_] *= (0.95 + 0.07 * jit2[body_])[:, None] * (0.94 + 0.08 * (1 - ss(0.0, 0.6, e2[body_])))[:, None]
    # bill and feet
    isbill = (x > 0.335) & (z > 0.54) & (np.abs(y) < 0.065)
    mix(bill, isbill * ss(0.33, 0.35, x))
    mix(nail, isbill * ss(0.475, 0.488, x) * ss(0.585, 0.6, z))
    mix(C(0.6, 0.55, 0.2), isbill * ss(0.585, 0.57, z) * 0.5)                                  # bill underside darker
    mix(feet, ss(0.105, 0.088, zf) * (np.abs(y) < 0.16))
    col *= (1 + 0.06 * noise(P, 9)[:, None])
    return np.clip(col, 0, 1)

def build(h=0.004, out='duck_high.npz'):
    lo = np.array([-0.62, -0.3, -0.02], np.float32); hi = np.array([0.62, 0.3, 0.86], np.float32)
    n = np.ceil((hi - lo) / h).astype(int) + 1
    xs, ys, zs = [lo[i] + np.arange(n[i], dtype=np.float32) * h for i in range(3)]
    vol = np.empty(n, np.float32)
    for i, x in enumerate(xs):
        Y, Z = np.meshgrid(ys, zs, indexing='ij')
        P = np.stack([np.full(Y.size, x, np.float32), Y.ravel(), Z.ravel()], 1)
        vol[i] = sdf(P).reshape(Y.shape)
    verts, faces, normals, _ = marching_cubes(vol, 0.0, spacing=(h, h, h))
    verts += lo
    normals = -normals   # skimage normals point toward increasing values (outward is +d) -> fix sign below
    nrm = np.zeros_like(verts); tri = verts[faces]
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    for k in range(3): np.add.at(nrm, faces[:, k], fn)
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True) + 1e-9
    # make sure normals point outward (compare with sdf gradient)
    g = sdf((verts + nrm * 0.004).astype(np.float32)) - sdf((verts - nrm * 0.004).astype(np.float32))
    if np.mean(g < 0) > 0.5: nrm = -nrm
    col = colours(verts, nrm)
    # smooth cage for the game mesh (no feather bumps) so its UVs stay in big clean pieces
    h2 = 0.006; n2 = np.ceil((hi - lo) / h2).astype(int) + 1
    xs, ys, zs = [lo[i] + np.arange(n2[i], dtype=np.float32) * h2 for i in range(3)]
    vol = np.empty(n2, np.float32)
    for i, x in enumerate(xs):
        Y, Z = np.meshgrid(ys, zs, indexing='ij')
        P = np.stack([np.full(Y.size, x, np.float32), Y.ravel(), Z.ravel()], 1)
        vol[i] = body(P).reshape(Y.shape)
    lv, lf, _, _ = marching_cubes(vol, 0.0, spacing=(h2, h2, h2)); lv += lo
    np.savez(out, verts=verts.astype(np.float32), faces=faces.astype(np.int32), col=col.astype(np.float32),
             lverts=lv.astype(np.float32), lfaces=lf.astype(np.int32))
    print('verts', len(verts), 'faces', len(faces))

if __name__ == '__main__':
    build(float(sys.argv[1]) if len(sys.argv) > 1 else 0.004, sys.argv[2] if len(sys.argv) > 2 else 'duck_high.npz')
