"""Builder beavers (hard hat + hi-vis vest) as SDF -> marching cubes -> mesh with vertex colours, one per pose.
Blender coords: x forward, y left, z up, feet on z=0. Gino is ~2.6 long; a beaver stands ~1.15 tall with hat."""
import numpy as np, sys
from skimage.measure import marching_cubes
sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parent.parent / 'gino'))
from sdf_gino import ell, cap, rbox, smin, sub

def ss(e0, e1, x): t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)

POSES = {
  # name: (right shoulder->elbow->paw, left shoulder->elbow->paw, extra tools)
  'hammer': (((0.05, -0.2, 0.62), (0.1, -0.3, 0.8), (0.2, -0.25, 0.96)), ((0.05, 0.2, 0.6), (0.18, 0.25, 0.5), (0.3, 0.15, 0.52)), 'hammer'),
  'carry':  (((0.05, -0.2, 0.62), (0.08, -0.31, 0.78), (0.04, -0.24, 0.93)), ((0.05, 0.2, 0.6), (0.06, 0.26, 0.45), (0.1, 0.22, 0.34)), 'plank'),
  'push':   (((0.05, -0.2, 0.6), (0.2, -0.24, 0.5), (0.36, -0.17, 0.46)), ((0.05, 0.2, 0.6), (0.2, 0.24, 0.5), (0.36, 0.17, 0.46)), None),
  'plans':  (((0.05, -0.2, 0.62), (0.16, -0.33, 0.62), (0.34, -0.4, 0.72)), ((0.05, 0.2, 0.6), (0.16, 0.22, 0.48), (0.2, 0.08, 0.5)), 'plans'),
  'wave':   (((0.05, -0.2, 0.62), (0.05, -0.34, 0.82), (0.06, -0.33, 1.02)), ((0.05, 0.2, 0.6), (0.06, 0.26, 0.45), (0.1, 0.22, 0.34)), None),
}

def parts(p, pose):
    R, L, tool = POSES[pose]
    P = {}
    body = ell(p, (-0.03, 0, 0.42), (0.25, 0.25, 0.33), (0, -6, 0))
    body = smin(body, ell(p, (0.05, 0, 0.34), (0.21, 0.23, 0.25)), 0.08)                  # round belly
    for s in (-1, 1):
        body = smin(body, ell(p, (-0.05, s * 0.13, 0.17), (0.16, 0.12, 0.14)), 0.06)      # haunches
        body = smin(body, rbox(p, (0.09, s * 0.14, 0.025), (0.11, 0.065, 0.025), 0.02), 0.04)   # big flat feet
    body = smin(body, ell(p, (0.02, 0, 0.7), (0.15, 0.17, 0.12)), 0.08)                   # neck
    head = ell(p, (0.04, 0, 0.84), (0.165, 0.155, 0.145))
    head = smin(head, ell(p, (0.15, 0, 0.8), (0.11, 0.105, 0.085)), 0.06)                  # muzzle
    for s in (-1, 1):
        head = smin(head, ell(p, (0.1, s * 0.09, 0.77), (0.07, 0.06, 0.06)), 0.04)         # cheeks
        head = smin(head, ell(p, (-0.02, s * 0.135, 0.93), (0.035, 0.022, 0.035)), 0.02)   # little ears
        head = sub(head, ell(p, (0.145, s * 0.092, 0.875), (0.022, 0.02, 0.02)), 0.006)    # eye sockets
    head = smin(head, ell(p, (0.245, 0, 0.815), (0.032, 0.045, 0.026)), 0.02)               # nose
    body = smin(body, head, 0.05)
    tail = smin(cap(p, (-0.2, 0, 0.16), (-0.36, 0, 0.05), 0.07, 0.05), ell(p, (-0.47, 0, 0.035), (0.2, 0.12, 0.028)), 0.05)
    body = smin(body, tail, 0.04)
    for (sh, el, pw) in (R, L):
        arm = smin(cap(p, sh, el, 0.06, 0.05), cap(p, el, pw, 0.05, 0.038), 0.03)
        arm = smin(arm, ell(p, pw, (0.042, 0.038, 0.035)), 0.02)
        body = smin(body, arm, 0.04)
    P['body'] = body
    P['eye'] = np.minimum(ell(p, (0.152, 0.09, 0.876), (0.025, 0.023, 0.024)), ell(p, (0.152, -0.09, 0.876), (0.025, 0.023, 0.024)))
    P['teeth'] = rbox(p, (0.226, 0, 0.738), (0.013, 0.03, 0.036), 0.006)
    hat = ell(p, (0.02, 0, 0.955), (0.185, 0.175, 0.12)); hat = np.maximum(hat, 0.935 - p[:, 2])
    hat = smin(hat, rbox(p, (0.025, 0, 0.0), (0.02, 0.025, 0.02), 0.01) + 10, 0.01)   # (placeholder keeps shapes)
    hat = np.minimum(hat, smin(ell(p, (0.04, 0, 0.94), (0.235, 0.215, 0.014)), 1, 0.01))  # brim, longer in front
    hat = np.minimum(hat, rbox(p, (0.02, 0, 1.06), (0.12, 0.015, 0.03), 0.012))              # ridge on top
    P['hat'] = hat
    if tool == 'hammer':
        pw = np.array(R[2]); top = pw + (0.1, 0.0, 0.16)
        P['wood'] = cap(p, pw - (0.03, 0, 0.05), top, 0.016, 0.016)
        P['metal'] = rbox(p, top + (0.0, 0, 0.0), (0.03, 0.03, 0.075), 0.01, (0, 30, 0))
    elif tool == 'plank':
        P['wood'] = rbox(p, (0.0, -0.25, 0.985), (0.7, 0.085, 0.022), 0.006)
    elif tool == 'plans':
        pw = np.array(L[2])
        P['blue'] = cap(p, pw + (0, 0.1, 0.0), pw - (0, 0.14, -0.01), 0.032, 0.032)
    return P

def colours(V, N, pose):
    P = parts(V.astype(np.float32), pose)
    names = list(P); D = np.stack([P[k] for k in names], 1); which = np.array(names)[D.argmin(1)]
    x, y, z = V.T; nz = N[:, 2]
    C = lambda *c: np.array(c, float)
    fur, dark, light = C(0.5, 0.32, 0.17), C(0.34, 0.21, 0.11), C(0.72, 0.56, 0.4)
    col = np.tile(fur, (len(V), 1))
    def mix(c, t): nonlocal col; t = np.clip(t, 0, 1)[:, None]; col = col * (1 - t) + c * t
    r = np.random.RandomState(1); n = np.sin(V @ r.normal(size=3) * 40) * 0.5 + np.sin(V @ r.normal(size=3) * 90) * 0.5
    col *= (1 + 0.08 * n)[:, None]
    mix(dark, ss(0.0, -0.2, x) * ss(0.2, 0.6, z) * 0.5)                          # darker back
    mix(light, ss(0.1, 0.18, x) * ss(0.68, 0.74, z) * ss(0.86, 0.8, z) * ss(0.14, 0.1, np.abs(y)))             # pale muzzle
    nose = ell(V.astype(np.float32), (0.245, 0, 0.815), (0.032, 0.045, 0.026))
    mix(C(0.08, 0.06, 0.06), ss(0.012, 0.0, nose))                                # black nose
    mix(dark, ss(0.08, 0.03, z))                                                   # feet
    tail = (x < -0.27) & (z < 0.09)
    sc = (np.sin(x * 120) * np.sin(y * 120) > 0)
    col[tail] = np.where(sc[tail, None], C(0.17, 0.14, 0.13), C(0.12, 0.1, 0.09))  # scaly paddle tail
    vest = ss(0.27, 0.31, z) * ss(0.67, 0.63, z) * (which == 'body') * ss(-0.36, -0.3, x) * (np.abs(y) > -1)
    head_hole = (x > 0.12) & (np.abs(y) < 0.09) & (z > 0.58)                       # vest opens at the front
    vest = vest * ~head_hole * ss(0.0, 0.3, 1 - (z > 0.6) * (np.abs(y) < 0.12) * (x > 0))
    arms = np.zeros(len(V), bool)
    R, L, _ = POSES[pose]
    for (sh, el, pw) in (R, L):
        arms |= (cap(V.astype(np.float32), el, pw, 0.075, 0.06) < 0.02)
    vest[arms] = 0
    mix(C(0.98, 0.42, 0.06), vest)
    mix(C(0.86, 0.88, 0.86), vest * ss(0.018, 0.008, np.abs(z - 0.43)))           # reflective stripe
    mix(C(0.86, 0.88, 0.86), vest * ss(0.018, 0.008, np.abs(z - 0.55)))
    col[which == 'eye'] = C(0.02, 0.02, 0.02)
    col[which == 'teeth'] = C(0.96, 0.7, 0.32)
    col[which == 'hat'] = C(0.98, 0.76, 0.06)
    col[which == 'wood'] = C(0.62, 0.44, 0.25)
    col[which == 'metal'] = C(0.45, 0.47, 0.5)
    col[which == 'blue'] = C(0.3, 0.5, 0.85)
    return np.clip(col, 0, 1)

def sdf(p, pose):
    P = parts(p, pose); return np.min(np.stack(list(P.values()), 1), 1)

def mesh(pose, step=0.008):
    lo, hi = np.array([-0.75, -0.5, -0.02]), np.array([0.8, 0.5, 1.22])
    xs, ys, zs = [np.arange(lo[i], hi[i], step) for i in range(3)]
    G = np.stack(np.meshgrid(xs, ys, zs, indexing='ij'), -1).reshape(-1, 3).astype(np.float32)
    d = np.concatenate([sdf(G[i:i + 400000], pose) for i in range(0, len(G), 400000)]).reshape(len(xs), len(ys), len(zs))
    v, f, nrm, _ = marching_cubes(d, 0, spacing=(step,) * 3)
    v = v + lo
    return v.astype(np.float32), f.astype(np.int32), nrm

if __name__ == '__main__':
    for pose in (sys.argv[1:] or POSES):
        v, f, n = mesh(pose)
        c = colours(v, -n, pose)
        np.savez(f'/tmp/claude-0/work/site/beaver_{pose}.npz', v=v, f=f, c=c)
        print(pose, len(v), len(f))
