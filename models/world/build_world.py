# Blender model builder for Gino's world: trees, firs, bushes, rocks, mountains and his cottage -> world.glb
# Run:  /opt/bvenv/bin/python build_world.py <texdir> <out.glb>
# Everything is generated from code (seeded), so it can be rebuilt any time. Geometry is assembled in three.js
# coordinates (Y up, metres; Gino is ~1.3 m long) and converted to Blender's Z-up on the way in.
import bpy, bmesh, sys, os, math, random
from mathutils import Vector, Matrix, Quaternion, noise

TEX, OUT = sys.argv[-2], sys.argv[-1]
bpy.ops.wm.read_factory_settings(use_empty=True)

# ---------------------------------------------------------------- materials
MATS = {}
def material(name, tex=None, nrm=None, color=(1, 1, 1, 1), rough=0.9, metal=0.0, alpha=False, emissive=None):
    if name in MATS: return MATS[name]
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; bsdf = nt.nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = color; bsdf.inputs['Roughness'].default_value = rough; bsdf.inputs['Metallic'].default_value = metal
    if tex:
        im = nt.nodes.new('ShaderNodeTexImage'); im.image = bpy.data.images.load(os.path.join(TEX, tex))
        nt.links.new(im.outputs['Color'], bsdf.inputs['Base Color'])
        if alpha: nt.links.new(im.outputs['Alpha'], bsdf.inputs['Alpha'])
    if nrm:
        im = nt.nodes.new('ShaderNodeTexImage'); im.image = bpy.data.images.load(os.path.join(TEX, nrm)); im.image.colorspace_settings.name = 'Non-Color'
        nm = nt.nodes.new('ShaderNodeNormalMap'); nt.links.new(im.outputs['Color'], nm.inputs['Color']); nt.links.new(nm.outputs['Normal'], bsdf.inputs['Normal'])
    if emissive:
        bsdf.inputs['Emission Color'].default_value = emissive; bsdf.inputs['Emission Strength'].default_value = 0.0
    MATS[name] = m; return m


# ---------------------------------------------------------------- geometry accumulator (Y-up)
class Geo:
    """Polygons with per-corner uv / colour / normal, grouped by material name."""
    def __init__(self): self.polys = []    # (mat, [pos], [uv], [col], [nrm])
    def add(self, mat, P, UV, C, N): self.polys.append((mat, P, UV, C, N))

    def to_object(self, name):
        mats = sorted({p[0] for p in self.polys}); mi = {m: i for i, m in enumerate(mats)}
        verts, faces, uvs, cols, nrms, fm = [], [], [], [], [], []
        for mat, P, UV, C, N in self.polys:
            base = len(verts)
            verts += [(p[0], -p[2], p[1]) for p in P]              # Y-up -> Blender Z-up
            faces.append(list(range(base, base + len(P))))
            uvs += UV; cols += C; nrms += [(n[0], -n[2], n[1]) for n in N]; fm.append(mi[mat])
        me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces); me.update()
        uvl = me.uv_layers.new(name='UVMap'); ca = me.color_attributes.new('Color', 'FLOAT_COLOR', 'CORNER')
        for i, lp in enumerate(me.loops):
            uvl.data[i].uv = uvs[lp.index]; c = cols[lp.index]; ca.data[i].color = (c[0], c[1], c[2], 1)
        for i, p in enumerate(me.polygons): p.material_index = fm[i]; p.use_smooth = True
        for m in mats: me.materials.append(MATS[m])
        me.normals_split_custom_set([Vector(n).normalized() for n in nrms])
        ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob)
        return ob


def bm_polys(bm, smooth=False):
    bm.normal_update()
    out = []
    for f in bm.faces:
        P = [l.vert.co.copy() for l in f.loops]
        N = [(l.vert.normal.copy() if smooth else f.normal.copy()) for l in f.loops]
        out.append((P, N, f.normal.copy()))
    return out


def project_uv(P, fn, mode, s):
    """box: planar projection along the face's main axis; cyl: around Y; uv in metres * s."""
    if mode == 'box':
        a = max(range(3), key=lambda k: abs(fn[k]))
        if a == 0: return [(p.z * s[0], p.y * s[1]) for p in P]
        if a == 1: return [(p.x * s[0], p.z * s[1]) for p in P]
        return [(p.x * s[0], p.y * s[1]) for p in P]
    if mode == 'cyl':
        us = [math.atan2(p.z, p.x) / (2 * math.pi) for p in P]
        if max(us) - min(us) > 0.5: us = [u + 1 if u < 0 else u for u in us]
        return [(u * s[0], p.y * s[1]) for u, p in zip(us, P)]
    if mode == 'slope':   # roof: u along the ridge (z), v along the slope (x)
        return [(p.z * s[0], p.x * s[1]) for p in P]


def place(G, mat, polys, mtx, mode='box', s=(1, 1), col=(1, 1, 1), colfn=None):
    rot = mtx.to_3x3()
    for P, N, fn in polys:
        UV = project_uv(P, fn, mode, s)
        W = [mtx @ p for p in P]
        C = [colfn(w) if colfn else col for w in W]
        G.add(mat, [tuple(w) for w in W], UV, C, [tuple((rot @ n).normalized()) for n in N])


def M(pos=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
    from mathutils import Euler
    return Matrix.Translation(pos) @ Euler(rot, 'XYZ').to_matrix().to_4x4() @ Matrix.Diagonal((*scale, 1))


def box(G, mat, size, pos, rot=(0, 0, 0), s=(1, 1), bevel=0.0, col=(1, 1, 1), mode='box'):
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts: v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
    if bevel: bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=2, affect='EDGES', profile=0.5)
    place(G, mat, bm_polys(bm), M(pos, rot), mode, s, col); bm.free()


def cyl(G, mat, r1, r2, h, pos, rot=(0, 0, 0), seg=10, s=(1, 1), col=(1, 1, 1), caps=True, capmat=None):
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=caps, cap_tris=False, segments=seg, radius1=r1, radius2=r2, depth=h)
    for v in bm.verts: v.co = Vector((v.co.x, v.co.z, -v.co.y))     # make Y the axis
    bm.normal_update()
    side = [f for f in bm.faces if abs(f.normal.y) < 0.9]; cap = [f for f in bm.faces if abs(f.normal.y) >= 0.9]
    mt = M(pos, rot)
    def polys(fs, smooth):
        out = []
        for f in fs:
            P = [l.vert.co.copy() for l in f.loops]
            N = [(Vector((l.vert.co.x, 0, l.vert.co.z)).normalized() if smooth else f.normal.copy()) for l in f.loops]
            out.append((P, N, f.normal.copy()))
        return out
    place(G, mat, polys(side, True), mt, 'cyl', s, col)
    if caps: place(G, capmat or mat, polys(cap, False), mt, 'box', (s[0] * 0.5, s[0] * 0.5), col)
    bm.free()


# ---------------------------------------------------------------- trees
def frame(d):
    up = Vector((0, 1, 0)) if abs(d.y) < 0.95 else Vector((1, 0, 0))
    a = d.cross(up).normalized(); b = d.cross(a).normalized(); return a, b


def tube(G, mat, pts, radii, sides, vscale=0.7, ao=lambda p: 1.0):
    """A bark tube through pts with given radii; UV u around (repeats with girth), v along length."""
    rings = []; a, b = frame((pts[1] - pts[0]).normalized())
    for i, p in enumerate(pts):
        d = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        # parallel transport the frame
        a = (a - d * a.dot(d)).normalized(); b = d.cross(a).normalized()
        rings.append([(p + (a * math.cos(t) + b * math.sin(t)) * radii[i], (a * math.cos(t) + b * math.sin(t)))
                      for t in [k / sides * 2 * math.pi for k in range(sides + 1)]])
    L = [0.0]
    for i in range(1, len(pts)): L.append(L[-1] + (pts[i] - pts[i - 1]).length)
    rep = max(1, round(2 * math.pi * radii[0] / 0.5))
    for i in range(len(pts) - 1):
        for k in range(sides):
            q = [(i, k), (i, k + 1), (i + 1, k + 1), (i + 1, k)]
            P = [rings[r][c][0] for r, c in q]; N = [rings[r][c][1] for r, c in q]
            UV = [(c / sides * rep, L[r] * vscale) for r, c in q]
            C = [(ao(p),) * 3 for p in P]
            G.add(mat, [tuple(p) for p in P], UV, C, [tuple(n) for n in N])


def leaf_card(G, mat, at, out, up, w, h, centre, crown, normal_bend=0.75, tint=1.0):
    """A leaf card whose bottom edge sits at `at` and grows along `out`; normals bent toward 'away from crown centre'."""
    side = out.cross(up).normalized(); fwd = out.normalized()
    corners = [at - side * w / 2, at + side * w / 2, at + side * w / 2 + fwd * h, at - side * w / 2 + fwd * h]
    UV = [(0, 0), (1, 0), (1, 1), (0, 1)]
    fn = side.cross(fwd).normalized()
    N, C = [], []
    for p in corners:
        rad = Vector(((p.x - centre.x) / crown.x, (p.y - centre.y) / crown.y, (p.z - centre.z) / crown.z))
        n = (fn * (1 - normal_bend) + rad.normalized() * normal_bend).normalized(); N.append(tuple(n))
        k = min(1.0, 0.62 + 0.38 * min(1.0, rad.length) ** 1.5 + 0.12 * max(0, rad.y)) * tint
        C.append((k, k, k))
    G.add(mat, [tuple(p) for p in corners], UV, C, N)
    # back side, so both faces get the bent normal (three.js DoubleSide would flip it)
    G.add(mat, [tuple(p) for p in reversed(corners)], list(reversed(UV)), list(reversed(C)), list(reversed(N)))


def broadleaf(seed, height=5.2, spread=1.0, lean=0.0, depth=3, cards_per=5, card=0.95):
    rnd = random.Random(seed); G = Geo()
    tips = []
    def ao(p): return 0.55 + 0.45 * min(1.0, p.y / 2.0)
    def branch(p0, d, length, r0, lvl):
        nseg = 6 if lvl == 0 else 4
        pts = [p0.copy()]; radii = [r0]; p = p0.copy(); dd = d.copy()
        for i in range(1, nseg + 1):
            t = i / nseg
            dd = (dd + Vector((rnd.gauss(0, 0.18), rnd.gauss(0, 0.1) + (0.05 if lvl else 0.02), rnd.gauss(0, 0.18)))).normalized()
            if lvl >= 2: dd.y -= 0.04 * t     # slight droop on the thin twigs
            p = p + dd * (length / nseg); pts.append(p.copy())
            radii.append(r0 * (1 - t * 0.72) if lvl else r0 * (1 - t * 0.55))
        if lvl == 0:   # root flare
            radii[0] *= 1.6; radii[1] *= 1.15
        tube(G, 'bark', pts, radii, [10, 7, 5, 4][min(lvl, 3)], ao=ao)
        if lvl < depth:
            n = [5, 3, 3][lvl] if lvl < 3 else 2
            for j in range(n):
                t = rnd.uniform(0.45, 0.92) if lvl == 0 else rnd.uniform(0.35, 0.95)
                if lvl == 0 and j == n - 1: t = 1.0
                i = min(nseg, int(t * nseg)); q = pts[i]
                az = j * 2.39996 + rnd.random() * 0.6
                tilt = rnd.uniform(0.55, 0.95) * spread if lvl == 0 else rnd.uniform(0.5, 0.9)
                base_d = (pts[min(i + 1, nseg)] - pts[max(i - 1, 0)]).normalized() if i < nseg else (pts[nseg] - pts[nseg - 1]).normalized()
                a, b = frame(base_d)
                cd = (base_d * math.cos(tilt) + (a * math.cos(az) + b * math.sin(az)) * math.sin(tilt)).normalized()
                cd.y = max(cd.y, -0.15) + (0.25 if lvl == 0 else 0.1); cd.normalize()
                ln = length * (rnd.uniform(0.55, 0.75) if lvl == 0 else rnd.uniform(0.6, 0.8)) * (1 - 0.35 * t if lvl else 1)
                branch(q, cd, ln, radii[i] * (0.62 if lvl == 0 else 0.6), lvl + 1)
        if lvl >= depth - 1:
            for k in range(cards_per if lvl == depth else 3):
                t = 0.35 + 0.65 * k / max(1, cards_per - 1)
                i = min(nseg, int(t * nseg)); q = pts[i]
                tips.append((q.copy(), (pts[nseg] - pts[0]).normalized()))
    trunk_len = height * 0.42
    branch(Vector((0, 0, 0)), Vector((lean, 1, 0)).normalized(), trunk_len, 0.24 * height / 5, 0)
    # crown shape for the normals
    cs = [t[0] for t in tips]
    c = sum(cs, Vector()) / len(cs)
    ext = Vector((max(abs(p.x - c.x) for p in cs) + 0.4, max(abs(p.y - c.y) for p in cs) + 0.4, max(abs(p.z - c.z) for p in cs) + 0.4))
    for q, d in tips:
        out = (d * 0.5 + (q - c).normalized() * 0.5 + Vector((rnd.gauss(0, 0.35), rnd.gauss(0, 0.3) + 0.15, rnd.gauss(0, 0.35)))).normalized()
        up = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized()
        if abs(up.dot(out)) > 0.9: up = Vector((0, 1, 0))
        w = card * rnd.uniform(0.8, 1.2)
        leaf_card(G, 'leaves', q - out * 0.12, out, up, w, w, c, ext)
    return G


def fir(seed, height=7.0, width=2.6):
    rnd = random.Random(seed); G = Geo()
    pts = [Vector((rnd.gauss(0, 0.02), height * 0.93 * i / 8, rnd.gauss(0, 0.02))) for i in range(9)]
    radii = [0.26 * height / 7 * (1 - i / 8) ** 0.9 + 0.01 for i in range(9)]; radii[0] *= 1.5
    tube(G, 'bark', pts, radii, 8, ao=lambda p: 0.5 + 0.5 * min(1, p.y / 3))
    c = Vector((0, height * 0.45, 0)); ext = Vector((width * 0.7, height * 0.55, width * 0.7))
    whorls = 24
    for i in range(whorls):
        t = i / (whorls - 1); y = 0.9 + t * (height - 1.3)
        L = width * (1 - t) ** 0.95 * rnd.uniform(0.9, 1.1) + 0.35
        n = max(5, int(11 - t * 5))
        for j in range(n):
            az = j / n * 2 * math.pi + i * 0.9 + rnd.gauss(0, 0.15)
            droop = rnd.uniform(0.25, 0.45) + t * 0.1
            out = Vector((math.cos(az) * math.cos(droop), -math.sin(droop), math.sin(az) * math.cos(droop)))
            at = Vector((0, y, 0)) + out * 0.05
            side = Vector((-math.sin(az), 0, math.cos(az)))
            # flat branch spray + a tilted one crossing it, so it reads from the side as well
            for roll in (0.0, 1.0, -1.0):
                up = (Vector((0, 1, 0)) * math.cos(roll) + side * math.sin(roll)).normalized()
                up = (up - out * up.dot(out)).normalized()
                leaf_card(G, 'needles', at, out, up, L * 0.95, L, c, ext, normal_bend=0.6,
                          tint=0.75 + 0.35 * t)
    return G


def bush(seed, r=0.85, h=0.75):
    rnd = random.Random(seed); G = Geo(); c = Vector((0, h * 0.45, 0)); ext = Vector((r, h * 0.6, r))
    for i in range(7):   # a few stems
        a = rnd.random() * 6.28; d = Vector((math.cos(a) * 0.5, 1, math.sin(a) * 0.5)).normalized()
        tube(G, 'bark', [Vector(), d * h * 0.4, d * h * 0.75], [0.03, 0.02, 0.008], 4)
    for i in range(46):
        u = rnd.random() * 2 * math.pi; v = rnd.uniform(0.05, 1.0)
        n = Vector((math.cos(u) * math.sqrt(1 - v * v), v, math.sin(u) * math.sqrt(1 - v * v)))
        at = Vector((n.x * r * 0.55, h * 0.25 + n.y * h * 0.55, n.z * r * 0.55))
        out = (n + Vector((rnd.gauss(0, 0.3), 0.2, rnd.gauss(0, 0.3)))).normalized()
        up = Vector((rnd.gauss(0, 1), rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized()
        if abs(up.dot(out)) > 0.9: up = Vector((0, 1, 0))
        w = rnd.uniform(0.55, 0.75)
        leaf_card(G, 'leaves_small', at - out * 0.15, out, up, w, w, c, ext)
    return G


def rock(seed, size=(1.3, 0.85, 1.1)):
    rnd = random.Random(seed); G = Geo()
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=3, radius=0.5)
    off = Vector((rnd.random() * 50, rnd.random() * 50, rnd.random() * 50))
    for v in bm.verts:
        p = v.co.normalized()
        d = noise.fractal(p * 1.6 + off, 0.8, 2.1, 5) * 0.22 + noise.ridged_multi_fractal(p * 2.4 + off, 0.9, 2.0, 3, 0.5, 1.0) * 0.06
        q = p * (0.5 + d * 0.5)
        # flatten the cut faces a bit like a real boulder, sit it on the ground
        q = Vector((q.x * size[0], q.y * size[1], q.z * size[2]))
        if q.y < 0: q.y *= 0.25
        v.co = q
    bm.normal_update()
    zmax = max(v.co.y for v in bm.verts)
    def col(w):
        return (1, 1, 1)
    polys = bm_polys(bm, smooth=True)
    for P, N, fn in polys:
        UV = project_uv(P, fn, 'box', (0.8, 0.8))
        C = []
        for p, n in zip(P, N):
            moss = max(0.0, n.y - 0.45) * 1.8 * (0.5 + 0.5 * noise.noise(p * 3 + off))
            cav = 0.75 + 0.25 * min(1, (p.y + 0.15) / (zmax + 0.15))
            C.append((cav * (1 - moss * 0.55) + moss * 0.32, cav * (1 - moss * 0.55) + moss * 0.45, cav * (1 - moss * 0.55) + moss * 0.2))
        G.add('rock', [tuple(p) for p in P], UV, C, [tuple(n) for n in N])
    bm.free(); return G


def mountain(seed, w=60, h=40, res=30):
    """A ridged peak on a round footprint; vertex colour = rock shading (snow is added on the website by height)."""
    rnd = random.Random(seed); G = Geo(); off = Vector((rnd.random() * 99, rnd.random() * 99, 0))
    H = {}
    for i in range(res + 1):
        for j in range(res + 1):
            x = (i / res - 0.5); z = (j / res - 0.5); r = math.hypot(x, z) * 2
            fall = max(0.0, 1 - r) ** 1.4
            q = Vector((x * 3, z * 3, 0)) + off
            rid = noise.ridged_multi_fractal(q, 1.0, 2.0, 6, 1.0, 2.0) * 0.38
            y = h * fall * (0.55 + rid) + noise.fractal(q * 2, 0.6, 2.0, 4) * 1.5 * fall
            H[i, j] = Vector((x * w, max(y, 0.0) - 1.5 * (1 - fall), z * w))
    def nrm(i, j):
        a = H[min(i + 1, res), j] - H[max(i - 1, 0), j]; b = H[i, min(j + 1, res)] - H[i, max(j - 1, 0)]
        return b.cross(a).normalized()
    for i in range(res):
        for j in range(res):
            q = [(i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)]
            if all((H[k].y <= -1.4) for k in q): continue
            P = [H[k] for k in q]; N = [nrm(*k) for k in q]
            C = []
            for p, n in zip(P, N):
                g = max(0.0, min(1.0, (n.y - 0.75) * 4)) * max(0.0, 1 - p.y / (h * 0.55))   # gentle low slopes: grassy/forest
                k = 0.8 + 0.2 * noise.noise(p * 0.2)
                C.append(((0.47 * (1 - g) + 0.27 * g) * k, (0.47 * (1 - g) + 0.36 * g) * k, (0.45 * (1 - g) + 0.24 * g) * k))
            G.add('mountain', [tuple(p) for p in P], [(p.x / 12, p.z / 12) for p in P], C, [tuple(n) for n in N])
    return G


# ---------------------------------------------------------------- Gino's cottage (same footprint as the old one: door faces +z)
def cottage():
    G = Geo(); P = 1.6   # planks: 1 texture = 1/1.6 m... uv scale per metre
    WOOD = 'timber'
    # stone footing and front step
    box(G, 'stone', (2.36, 0.34, 2.06), (0, 0.17, 0), s=(0.9, 0.9), bevel=0.04)
    box(G, 'stone', (0.95, 0.16, 0.42), (0, 0.08, 1.2), s=(0.9, 0.9), bevel=0.03)
    # walls: horizontal boards
    box(G, 'walls', (2.1, 1.38, 1.8), (0, 1.0, 0), s=(0.55, 0.55))
    # gable triangles (planks), both ends (x = +-1.05 is the long side: ridge runs along z like before)
    for zs in (-1, 1):
        z = zs * 0.9
        tri = [Vector((-1.05, 1.69, z)), Vector((1.05, 1.69, z)), Vector((0, 2.5, z))]
        if zs < 0: tri = list(reversed(tri))
        G.add('walls', [tuple(p) for p in tri], [(p.x * 0.55, p.y * 0.55) for p in tri], [(0.92,) * 3] * 3, [(0, 0, zs)] * 3)
    # roof: two thick slabs with overhang + tile texture running down the slope
    pitch = math.atan2(0.81, 1.05)
    for sgn in (-1, 1):
        L = 1.05 / math.cos(pitch) + 0.42
        cx = sgn * (L / 2 - 0.12) * math.cos(pitch); cy = 2.5 - (L / 2 - 0.12) * math.sin(pitch) + 0.06
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
        for v in bm.verts: v.co = Vector((v.co.x * L, v.co.y * 0.1, v.co.z * 2.5))
        polys = bm_polys(bm)
        mt = M((cx, cy, 0), (0, 0, -sgn * pitch))
        top = [p for p in polys if p[2].y > 0.9]; rest = [p for p in polys if p[2].y <= 0.9]
        # flip so tile rows face down the slope on both sides
        place(G, 'roof', top, mt @ (Matrix.Rotation(math.pi, 4, 'Y') if sgn > 0 else Matrix()), 'slope', (0.62, 0.62))
        place(G, WOOD, rest, mt, 'box', (1, 1))
        bm.free()
    # ridge cap
    cyl(G, 'roof', 0.09, 0.09, 2.56, (0, 2.58, 0), (math.pi / 2, 0, 0), seg=8, s=(0.5, 0.6))
    # barge boards and corner posts, mid rail
    for z in (-1.26, 1.26):
        for sgn in (-1, 1):
            L = 1.05 / math.cos(pitch) + 0.42
            box(G, WOOD, (L, 0.12, 0.06), (sgn * (L / 2 - 0.12) * math.cos(pitch), 2.5 - (L / 2 - 0.12) * math.sin(pitch) - 0.02, z), (0, 0, -sgn * pitch), s=(1, 1), bevel=0.01)
    for x, z in ((-1.07, 0.92), (1.07, 0.92), (-1.07, -0.92), (1.07, -0.92)):
        box(G, WOOD, (0.13, 1.42, 0.13), (x, 0.99, z), s=(1, 1), bevel=0.015)
    for z in (0.915, -0.915):
        box(G, WOOD, (2.2, 0.1, 0.06), (0, 1.69, z), s=(1, 1), bevel=0.01)
    for x in (1.065, -1.065):
        box(G, WOOD, (0.06, 0.1, 1.9), (x, 1.69, 0), s=(1, 1), bevel=0.01)
    # chimney
    box(G, 'brick', (0.42, 1.3, 0.42), (0.62, 2.45, -0.35), s=(1.6, 1.6))
    box(G, 'stone', (0.5, 0.09, 0.5), (0.62, 3.12, -0.35), s=(1.4, 1.4), bevel=0.02)
    cyl(G, 'iron', 0.1, 0.1, 0.18, (0.62, 3.24, -0.35), seg=8)
    # door: recessed boards, frame, handle, little lantern
    box(G, 'door', (0.56, 1.0, 0.06), (0, 0.84, 0.9), s=(1.1, 1.1))
    for dx in (-0.31, 0.31): box(G, WOOD, (0.08, 1.06, 0.09), (dx, 0.86, 0.92), bevel=0.01)
    box(G, WOOD, (0.72, 0.1, 0.11), (0, 1.38, 0.93), bevel=0.012)
    for dy in (0.55, 1.12): box(G, 'iron', (0.32, 0.035, 0.02), (-0.1, dy, 0.94))
    cyl(G, 'iron', 0.035, 0.035, 0.04, (0.18, 0.84, 0.95), (math.pi / 2, 0, 0), seg=8)
    box(G, 'glass', (0.08, 0.12, 0.08), (0.43, 1.18, 0.98))
    box(G, 'iron', (0.12, 0.03, 0.12), (0.43, 1.26, 0.98)); box(G, 'iron', (0.1, 0.02, 0.1), (0.43, 1.11, 0.98))
    # porch: two posts + a little roof
    for sgn in (-1, 1):
        box(G, WOOD, (0.09, 1.3, 0.09), (sgn * 0.52, 0.8, 1.42), bevel=0.012)
        box(G, WOOD, (0.07, 0.07, 0.58), (sgn * 0.52, 1.44, 1.17), bevel=0.01)
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts: v.co = Vector((v.co.x * 1.34, v.co.y * 0.07, v.co.z * 0.78))
    polys = bm_polys(bm); mt = M((0, 1.53, 1.24), (0.32, 0, 0))
    place(G, 'roof', [p for p in polys if p[2].y > 0.9], mt @ Matrix.Rotation(math.pi / 2, 4, 'Y'), 'slope', (0.62, 0.62))
    place(G, WOOD, [p for p in polys if p[2].y <= 0.9], mt)
    bm.free()
    # windows: frame, cross bars, sills, shutters, flower boxes (front two + side), round attic window
    def window(pos, ry, flowers=True):
        mt = M(pos, (0, ry, 0))
        def b(mat, size, p, bev=0.0, s=(1, 1)):
            bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
            for v in bm.verts: v.co = Vector((v.co.x * size[0], v.co.y * size[1], v.co.z * size[2]))
            if bev: bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bev, segments=2, affect='EDGES', profile=0.5)
            place(G, mat, bm_polys(bm), mt @ Matrix.Translation(p), 'box', s); bm.free()
        b('glass', (0.42, 0.46, 0.03), (0, 0, -0.005))
        for sx in (-1, 1): b(WOOD, (0.055, 0.56, 0.08), (sx * 0.235, 0, 0.02), 0.008)
        b(WOOD, (0.52, 0.06, 0.08), (0, 0.255, 0.02), 0.008)
        b(WOOD, (0.6, 0.06, 0.14), (0, -0.27, 0.05), 0.01)
        b(WOOD, (0.03, 0.46, 0.05), (0, 0, 0.02)); b(WOOD, (0.42, 0.03, 0.05), (0, 0, 0.02))
        for sx in (-1, 1): b('shutter', (0.2, 0.54, 0.035), (sx * 0.37, 0, 0.03), 0.006, (1.6, 1.6))
        if flowers:
            b('planks', (0.56, 0.12, 0.15), (0, -0.37, 0.1), 0.01, (0.8, 0.8))
            r = random.Random(int(pos[0] * 100 + ry * 10))
            for i in range(9):
                fx = -0.23 + i * 0.058
                bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.055)
                place(G, 'foliage', bm_polys(bm, True), mt @ Matrix.Translation((fx, -0.29, 0.11)), 'box', (1, 1), col=(0.32, 0.55, 0.22)); bm.free()
                cc = [(0.9, 0.3, 0.3), (0.95, 0.78, 0.25), (0.97, 0.95, 0.9), (0.85, 0.42, 0.7)][i % 4]
                bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.035)
                place(G, 'foliage', bm_polys(bm, True), mt @ Matrix.Translation((fx + r.uniform(-0.01, 0.01), -0.24 + r.uniform(0, 0.03), 0.14)), 'box', (1, 1), col=cc); bm.free()
    window((0.66, 1.08, 0.915), 0); window((-0.66, 1.08, 0.915), 0); window((1.065, 1.08, 0), math.pi / 2, False); window((-1.065, 1.08, -0.2), -math.pi / 2, False)
    # round attic window
    ring=[Vector((math.cos(k/16*6.2832)*0.19, 2.03+math.sin(k/16*6.2832)*0.19, 0.905)) for k in range(16)]
    G.add('glass', [tuple(p) for p in ring], [(p.x, p.y) for p in ring], [(1,1,1)]*16, [(0,0,1)]*16)
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=False, segments=16, radius1=0.2, radius2=0.2, depth=0.06)
    bm.free()
    for k in range(12):
        a = k / 12 * 2 * math.pi
        box(G, WOOD, (0.12, 0.05, 0.07), (math.cos(a) * 0.2, 2.03 + math.sin(a) * 0.2, 0.92), (0, 0, a))
    # wood pile against the left wall
    rr = random.Random(5)
    for i in range(9):
        row = 0 if i < 4 else 1 if i < 7 else 2; k = i if i < 4 else i - 4 if i < 7 else i - 7
        cyl(G, 'bark', 0.075, 0.075, 0.6, (-1.32, 0.42 + row * 0.13 - 0.3, -0.3 + k * 0.16 + row * 0.08), (0, 0, math.pi / 2), seg=7, s=(1, 1), capmat='endgrain')
    # a couple of flower pots by the door
    for sx in (-0.42, 0.42):
        cyl(G, 'pot', 0.1, 0.13, 0.2, (sx, 0.26, 1.25), seg=10)
        bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.14)
        place(G, 'foliage', bm_polys(bm, True), M((sx, 0.45, 1.25), scale=(1, 0.8, 1)), 'box', (1, 1), col=(0.3, 0.52, 0.22)); bm.free()
    return G


# ---------------------------------------------------------------- build everything and export
material('bark', 'bark.jpg', 'bark_n.jpg', rough=0.95)
material('leaves', 'leaves.png', alpha=True, rough=0.8)
material('leaves_small', 'leaves_small.png', alpha=True, rough=0.8)
material('needles', 'needles.png', alpha=True, rough=0.9)
material('rock', 'rock.jpg', 'rock_n.jpg', rough=0.95)
material('mountain', 'rock.jpg', 'rock_n.jpg', rough=1.0)
material('stone', 'stone.jpg', 'stone_n.jpg', rough=0.95)
material('planks', 'planks.jpg', 'planks_n.jpg', color=(0.95, 0.88, 0.78, 1), rough=0.9)
material('walls', 'walls.jpg', 'planks_n.jpg', rough=0.9)
material('door', 'planks.jpg', 'planks_n.jpg', color=(0.62, 0.45, 0.32, 1), rough=0.85)
material('shutter', 'planks.jpg', 'planks_n.jpg', color=(0.42, 0.62, 0.5, 1), rough=0.8)
material('timber', 'timber.jpg', 'timber_n.jpg', rough=0.85)
material('roof', 'roof.jpg', 'roof_n.jpg', rough=0.8)
material('brick', 'brick.jpg', 'brick_n.jpg', rough=0.9)
material('endgrain', None, None, color=(0.78, 0.62, 0.42, 1), rough=0.9)
material('glass', None, None, color=(0.55, 0.72, 0.8, 1), rough=0.15, emissive=(1.0, 0.78, 0.42, 1))
material('iron', None, None, color=(0.15, 0.15, 0.16, 1), rough=0.5, metal=0.6)
material('foliage', None, None, color=(1, 1, 1, 1), rough=0.8)
material('pot', None, None, color=(0.72, 0.38, 0.25, 1), rough=0.9)

ONLY = os.environ.get('ONLY', '')
parts = {
    'tree_a': lambda: broadleaf(1, 5.2, 1.0),
    'tree_b': lambda: broadleaf(7, 5.8, 0.8, 0.05),
    'tree_c': lambda: broadleaf(12, 4.8, 1.15, -0.04),
    'fir_a': lambda: fir(3, 6.6, 1.4),
    'fir_b': lambda: fir(9, 7.6, 1.3),
    'bush_a': lambda: bush(2), 'bush_b': lambda: bush(6, 0.75, 0.65),
    'rock_a': lambda: rock(1), 'rock_b': lambda: rock(4, (0.9, 0.7, 0.8)), 'rock_c': lambda: rock(8, (1.6, 0.6, 1.0)),
    'mountain_a': lambda: mountain(1), 'mountain_b': lambda: mountain(5, 60, 46), 'mountain_c': lambda: mountain(11, 70, 34),
    'cottage': cottage,
}
for name, fn in parts.items():
    if ONLY and name not in ONLY.split(','): continue
    ob = fn().to_object(name)
    print(name, len(ob.data.polygons), 'faces', sum(len(p.vertices) - 2 for p in ob.data.polygons), 'tris')

bpy.ops.export_scene.gltf(filepath=OUT, export_format='GLB', export_yup=True, export_apply=False, export_normals=True,
                          export_vertex_color='ACTIVE', export_image_format='AUTO', export_materials='EXPORT')
print('wrote', OUT, os.path.getsize(OUT) // 1024, 'KB')
