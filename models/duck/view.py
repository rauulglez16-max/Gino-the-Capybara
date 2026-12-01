"""Quick look at a sculpt npz (with vertex colours): renders side / front / 3-4 / top views into one image."""
import bpy, numpy as np, sys, math
from mathutils import Vector
src, out = sys.argv[1], sys.argv[2]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
d = np.load(src)
me = bpy.data.meshes.new('m'); me.from_pydata(d['verts'].tolist(), [], d['faces'].tolist()); me.update(); me.shade_smooth()
c = d['col']; lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
ca = me.color_attributes.new('col', 'FLOAT_COLOR', 'POINT'); ca.data.foreach_set('color', np.c_[lin, np.ones(len(c))].ravel().astype(np.float32))
ob = bpy.data.objects.new('m', me); sc.collection.objects.link(ob)
m = bpy.data.materials.new('m'); m.use_nodes = True; nt = m.node_tree; a = nt.nodes.new('ShaderNodeAttribute'); a.attribute_name = 'col'
nt.links.new(a.outputs['Color'], nt.nodes['Principled BSDF'].inputs['Base Color']); nt.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.7
me.materials.append(m)
w = bpy.data.worlds.new('w'); sc.world = w; w.use_nodes = True; w.node_tree.nodes['Background'].inputs['Color'].default_value = (0.8, 0.85, 0.9, 1); w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.6
sun = bpy.data.objects.new('sun', bpy.data.lights.new('sun', 'SUN')); sun.data.energy = 3.5; sun.rotation_euler = (math.radians(40), math.radians(10), math.radians(30)); sc.collection.objects.link(sun)
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam')); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = 'ORTHO'; cam.data.ortho_scale = 1.3
sc.render.engine = 'CYCLES'; sc.cycles.samples = 12; sc.cycles.device = 'CPU'
sc.render.resolution_x = sc.render.resolution_y = 520; sc.render.film_transparent = False
views = [((0, -3, 0.42), 'side'), ((3, 0, 0.42), 'front'), ((2.2, -2.2, 1.6), '34'), ((-2, -1.6, 1.2), 'back')]
import os
paths = []
for pos, name in views:
    cam.location = Vector(pos); tgt = Vector((0, 0, 0.38))
    cam.rotation_euler = (tgt - cam.location).to_track_quat('-Z', 'Y').to_euler()
    p = f'/tmp/claude-0/v_{name}.png'; sc.render.filepath = p; bpy.ops.render.render(write_still=True); paths.append(p)
from PIL import Image
ims = [Image.open(p) for p in paths]
W = Image.new('RGB', (520 * 4, 520)); [W.paste(im, (i * 520, 0)) for i, im in enumerate(ims)]; W.save(out)
