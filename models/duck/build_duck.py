"""Blender pipeline for Gino's duck: high sculpt (with colours) -> light game mesh with baked colour + normal maps,
eyes, lids, skeleton, animations (idle, walk, swim, sit, sleep, dabble, flap) -> duck.glb.
Run: python build_duck.py duck_high.npz out_dir"""
import bpy, bmesh, numpy as np, math, sys, os
from mathutils import Vector

HIGH, OUT = sys.argv[1], os.path.abspath(sys.argv[2])
TRIS = int(os.environ.get('TRIS', 11000)); TEX = int(os.environ.get('TEX', 1024))
os.makedirs(OUT, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene; vl = bpy.context.view_layer
DZ = 0.035                                   # the sculpt's upper body sits DZ lower than its design coordinates

def link(ob): sc.collection.objects.link(ob); return ob
def activate(*obs, active=None):
    for o in sc.objects:
        if o: o.select_set(False)
    for o in obs: o.select_set(True)
    vl.objects.active = active or obs[0]
def srgb(c): c = np.asarray(c, float); return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)

# ---------- high sculpt ----------
d = np.load(HIGH)
me = bpy.data.meshes.new('high'); me.from_pydata(d['verts'].tolist(), [], d['faces'].tolist()); me.update()
bm = bmesh.new(); bm.from_mesh(me); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(me); bm.free()
me.shade_smooth()
high = link(bpy.data.objects.new('high', me))
ca = me.color_attributes.new('col', 'FLOAT_COLOR', 'POINT')
ca.data.foreach_set('color', np.c_[srgb(d['col']), np.ones(len(d['col']))].ravel().astype(np.float32))
mh = bpy.data.materials.new('highmat'); mh.use_nodes = True; nt = mh.node_tree
an = nt.nodes.new('ShaderNodeAttribute'); an.attribute_name = 'col'
nt.links.new(an.outputs['Color'], nt.nodes['Principled BSDF'].inputs['Base Color'])
em = nt.nodes.new('ShaderNodeEmission'); nt.links.new(an.outputs['Color'], em.inputs['Color'])
nt.links.new(em.outputs['Emission'], nt.nodes['Material Output'].inputs['Surface']); me.materials.append(mh)

# ---------- light game mesh ----------
lme = bpy.data.meshes.new('DuckBody'); lme.from_pydata(d['lverts'].tolist(), [], d['lfaces'].tolist()); lme.update()
bm = bmesh.new(); bm.from_mesh(lme); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(lme); bm.free(); lme.shade_smooth()
low = link(bpy.data.objects.new('Duck', lme))
dec = low.modifiers.new('dec', 'DECIMATE'); dec.ratio = TRIS / len(lme.polygons)
activate(low); bpy.ops.object.modifier_apply(modifier='dec')
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.mesh.remove_doubles(threshold=0.0002); bpy.ops.mesh.delete_loose(); bpy.ops.mesh.select_all(action='SELECT')
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.006); bpy.ops.object.mode_set(mode='OBJECT')
print('low tris', sum(len(p.vertices) - 2 for p in low.data.polygons))

def img(name, data=False):
    im = bpy.data.images.new(name, TEX, TEX, alpha=False, float_buffer=False)
    if data: im.colorspace_settings.name = 'Non-Color'
    return im
ml = bpy.data.materials.new('DuckFeathers'); ml.use_nodes = True; nt = ml.node_tree; bs = nt.nodes['Principled BSDF']
bs.inputs['Roughness'].default_value = 0.7
colimg, nrmimg = img('duck_color'), img('duck_normal', True)
tc = nt.nodes.new('ShaderNodeTexImage'); tc.image = colimg
tn = nt.nodes.new('ShaderNodeTexImage'); tn.image = nrmimg
nm = nt.nodes.new('ShaderNodeNormalMap')
low.data.materials.append(ml)

sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 1
bk = sc.render.bake; bk.use_selected_to_active = True; bk.cage_extrusion = 0.02; bk.max_ray_distance = 0.045; bk.margin = 8
activate(high, low, active=low)
nt.nodes.active = tc; bk.use_pass_direct = bk.use_pass_indirect = False; bk.use_pass_color = True
bpy.ops.object.bake(type='EMIT')
nt.nodes.active = tn; bpy.ops.object.bake(type='NORMAL')
for im in (colimg, nrmimg):
    im.filepath_raw = f'{OUT}/{im.name}.png'; im.file_format = 'PNG'; im.save()
tc.image = bpy.data.images.load(f'{OUT}/duck_color.png'); tn.image = bpy.data.images.load(f'{OUT}/duck_normal.png')
tn.image.colorspace_settings.name = 'Non-Color'
nt.links.new(tc.outputs['Color'], bs.inputs['Base Color'])
nt.links.new(tn.outputs['Color'], nm.inputs['Color']); nt.links.new(nm.outputs['Normal'], bs.inputs['Normal'])
bpy.data.objects.remove(high)

# ---------- eyes and eyelids ----------
def sphere(name, r, at, segs=20, rings=12, mat=None):
    m = bpy.data.meshes.new(name); b = bmesh.new()
    bmesh.ops.create_uvsphere(b, u_segments=segs, v_segments=rings, radius=r); b.to_mesh(m); b.free(); m.shade_smooth()
    o = link(bpy.data.objects.new(name, m)); o.location = Vector(at)
    if mat: m.materials.append(mat)
    return o
eyem = bpy.data.materials.new('DuckEye'); eyem.use_nodes = True; b = eyem.node_tree.nodes['Principled BSDF']
b.inputs['Base Color'].default_value = (0.02, 0.01, 0.005, 1); b.inputs['Roughness'].default_value = 0.04
lidm = bpy.data.materials.new('DuckLid'); lidm.use_nodes = True; b = lidm.node_tree.nodes['Principled BSDF']
b.inputs['Base Color'].default_value = (*srgb([0.07, 0.25, 0.13]), 1); b.inputs['Roughness'].default_value = 0.6
EYE = {s: np.array([0.293, s * 0.064, 0.648 - DZ]) for s in (-1, 1)}
eyes, lids = {}, {}
for s, side in ((1, 'L'), (-1, 'R')):
    eyes[side] = sphere(f'Eye.{side}', 0.0165, EYE[s], mat=eyem); eyes[side].scale = (1.0, 0.75, 1.0)
    lid = sphere(f'Lid.{side}', 0.018, EYE[s], 16, 10, lidm)
    bm = bmesh.new(); bm.from_mesh(lid.data)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.z < -0.001], context='VERTS'); bm.to_mesh(lid.data); bm.free()
    lid.scale = (1.05, 0.8, 1.0); lids[side] = lid

# ---------- skeleton ----------
arm = bpy.data.armatures.new('DuckRig'); rig = link(bpy.data.objects.new('DuckRig', arm))
activate(rig); bpy.ops.object.mode_set(mode='EDIT')
def bone(name, h, t, parent=None, deform=True):
    b = arm.edit_bones.new(name); b.head, b.tail = Vector(h), Vector(t); b.use_deform = deform
    if parent: b.parent = arm.edit_bones[parent]; b.use_connect = False
    return b
z = lambda v: v - DZ
bone('root', (0, 0, 0), (0, 0, 0.12), deform=False)
bone('hips', (0.0, 0, z(0.31)), (-0.3, 0, z(0.37)), 'root')
bone('tail', (-0.3, 0, z(0.37)), (-0.48, 0, z(0.44)), 'hips')
bone('chest', (0.0, 0, z(0.31)), (0.16, 0, z(0.37)), 'hips')
bone('neck', (0.16, 0, z(0.39)), (0.235, 0, z(0.56)), 'chest')
bone('head', (0.235, 0, z(0.58)), (0.49, 0, z(0.585)), 'neck')
for s, side in ((1, 'L'), (-1, 'R')):
    bone(f'wing.{side}', (0.08, s * 0.14, z(0.40)), (-0.36, s * 0.1, z(0.43)), 'chest')
    bone(f'lid.{side}', EYE[s], EYE[s] + np.array([0.03, 0, 0]), 'head')
    y = s * 0.075
    bone(f'leg.{side}', (0.0, y, 0.16), (0.03, y * 1.1, 0.02), 'hips')
    bone(f'foot.{side}', (0.03, y * 1.1, 0.02), (0.15, y * 1.1, 0.01), f'leg.{side}')
bpy.ops.object.mode_set(mode='OBJECT')
# own skin weights (bone heat fails on the thin webbed feet): distance to bones, with legs and wings by region
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sdf_duck
P = np.array([v.co for v in low.data.vertices]); nV = len(P)
def segd(p, a, b):
    a = np.asarray(a); b = np.asarray(b); ba = b - a; h = np.clip(((p - a) @ ba) / (ba @ ba), 0, 1)
    return np.linalg.norm(p - a - h[:, None] * ba, axis=1)
core = ['hips', 'tail', 'chest', 'neck', 'head']
W = {}
for n in core:
    eb = arm.bones[n]; W[n] = 1 / (segd(P, eb.head_local, eb.tail_local) + 0.012) ** 4
tot = sum(W.values()); W = {k: v / tot for k, v in W.items()}
def ss(e0, e1, x): t = np.clip((x - e0) / (e1 - e0), 0, 1); return t * t * (3 - 2 * t)
x, y, zz = P.T
legm = ss(0.135, 0.105, zz)
wingm = np.zeros(nV)
for s, side in ((1, 'L'), (-1, 'R')):
    wd = sdf_duck.wing((P + [0, 0, DZ]).astype(np.float32), s)
    m = ss(0.012, -0.004, wd) * (s * y > 0.03) * (zz > 0.25); wingm += m
    W[f'wing.{side}'] = m
    sidem = (s * y > 0) * legm
    footm = ss(0.035, 0.018, zz)
    W[f'foot.{side}'] = sidem * footm; W[f'leg.{side}'] = sidem * (1 - footm)
keep = (1 - np.clip(legm, 0, 1)) * (1 - np.clip(wingm, 0, 1))
for n in core: W[n] = W[n] * keep
low.parent = rig; mod = low.modifiers.new('Armature', 'ARMATURE'); mod.object = rig
for n, w in W.items():
    vg = low.vertex_groups.new(name=n)
    for i in np.nonzero(w > 0.002)[0]: vg.add([int(i)], float(w[i]), 'REPLACE')
for side in 'LR':
    for o, bname in ((eyes[side], 'head'), (lids[side], f'lid.{side}')):
        mw = o.matrix_world.copy(); o.parent = rig; o.parent_type = 'BONE'; o.parent_bone = bname; o.matrix_world = mw

# ---------- animations (for previews; the website will drive bones itself) ----------
pb = rig.pose.bones
for p in pb: p.rotation_mode = 'XYZ'
def key(frame, poses, loc=None):
    for p in pb: p.rotation_euler = (0, 0, 0); p.location = (0, 0, 0)
    for n, r in poses.items(): pb[n].rotation_euler = [math.radians(a) for a in r]
    if loc: pb['root'].location = loc
    for p in pb:
        p.keyframe_insert('rotation_euler', frame=frame); p.keyframe_insert('location', frame=frame)
def lidpose(a):     # 1 open, 0 closed
    ang = -90 + 190 * a
    return {'lid.L': (0, ang, 0), 'lid.R': (0, -ang, 0)}
def merge(*ds):
    out = {}
    for dd in ds:
        for k, v in dd.items(): out[k] = tuple(np.add(out.get(k, (0, 0, 0)), v))
    return out
def up(h): return (0, h, 0)
FPS = 24; sc.render.fps = FPS
anims = {}
def action(name, frames):
    act = bpy.data.actions.new(name); rig.animation_data_create(); rig.animation_data.action = act
    for f, poses, loc in frames: key(f, poses, loc)
    anims[name] = act
open_ = lidpose(1)
A = lambda *k: [float(os.environ.get(n, v)) for n, v in k]
action('idle', [(1, open_, None), (20, merge(open_, {'head': (0, 0, 18), 'tail': (0, 0, 8)}), None),
                (36, merge(open_, {'head': (0, 0, 18)}), None), (40, merge(lidpose(0.05), {'head': (0, 0, 18)}), None),
                (44, merge(open_, {'head': (0, 0, -14), 'tail': (0, 0, -8)}), None), (70, merge(open_, {'neck': (6, 0, 0)}), None), (96, open_, None)])
def waddle(ph):
    a = math.sin(ph) * 28; la = max(0, math.cos(ph)) * 25; lb = max(0, -math.cos(ph)) * 25
    return merge(open_, {'leg.L': (0, 0, -a), 'leg.R': (0, 0, a), 'foot.L': (la, 0, 0), 'foot.R': (lb, 0, 0),
                         'hips': (0, math.sin(ph) * 7, 0), 'neck': (math.sin(2 * ph) * 6, 0, 0), 'head': (-math.sin(2 * ph) * 6, 0, 0),
                         'tail': (0, 0, math.sin(ph) * 10)})
action('walk', [(1 + i * 2, waddle(i / 8 * 2 * math.pi), up(abs(math.sin(i / 8 * 2 * math.pi)) * 0.01)) for i in range(9)])
SINK = -0.07
def paddle(ph):
    a = math.sin(ph) * 40
    return merge(open_, {'leg.L': (0, 0, 35 - a), 'leg.R': (0, 0, 35 + a), 'foot.L': (-20, 0, 0), 'foot.R': (-20, 0, 0),
                         'neck': (math.sin(ph) * 2, 0, 0), 'tail': (0, 0, math.sin(ph * 0.5) * 6)})
action('swim', [(1 + i * 4, paddle(i / 8 * 2 * math.pi), up(SINK + math.sin(i / 8 * 2 * math.pi) * 0.004)) for i in range(9)])
SIT = -0.105
tuck = {'leg.L': (0, 0, 95), 'leg.R': (0, 0, 95), 'foot.L': (0, 0, -60), 'foot.R': (0, 0, -60)}
action('sit', [(1, merge(open_, tuck), up(SIT)), (30, merge(open_, tuck, {'neck': (-6, 0, 0), 'head': (4, 0, 0)}), up(SIT - 0.004)), (60, merge(open_, tuck), up(SIT))])
sl = merge(lidpose(0), tuck, {'neck': (-38, 0, 0), 'head': (22, 0, 0)})
action('sleep', [(1, sl, up(SIT)), (48, merge(sl, {'chest': (-2, 0, 0)}), up(SIT - 0.006)), (96, sl, up(SIT))])
dab = {'neck': (-55, 0, 0), 'head': (-25, 0, 0), 'chest': (-12, 0, 0), 'tail': (14, 0, 0)}
action('dabble', [(1, merge(open_, dab), None), (6, merge(open_, dab, {'head': (-8, 0, 6)}), None), (12, merge(open_, dab), None)])
WOUT = float(os.environ.get('WOUT', 70))
action('flap', [(1, open_, None), (4, merge(open_, {'wing.L': (0, -WOUT, 0), 'wing.R': (0, WOUT, 0), 'neck': (8, 0, 0)}), up(0.01)),
                (7, merge(open_, {'wing.L': (0, -10, 0), 'wing.R': (0, 10, 0)}), None), (10, merge(open_, {'wing.L': (0, -WOUT, 0), 'wing.R': (0, WOUT, 0)}), up(0.01)), (14, open_, None)])
ad = rig.animation_data; ad.action = None
for name, act in anims.items():
    tr = ad.nla_tracks.new(); tr.name = name; tr.strips.new(name, 1, act)
bpy.ops.wm.save_as_mainfile(filepath=f'{OUT}/duck.blend')
activate(rig, low, *eyes.values(), *lids.values(), active=rig)
bpy.ops.export_scene.gltf(filepath=f'{OUT}/duck.glb', export_format='GLB', use_selection=True,
                          export_animation_mode='NLA_TRACKS', export_image_format='WEBP' if os.environ.get('WEBP') else 'AUTO')
print('exported', os.path.getsize(f'{OUT}/duck.glb'))
