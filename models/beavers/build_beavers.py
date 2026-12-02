import bpy, numpy as np, sys
bpy.ops.wm.read_factory_settings(use_empty=True)
mat = bpy.data.materials.new('beaver'); mat.use_nodes = True
nt = mat.node_tree; bsdf = nt.nodes.get('Principled BSDF')
ca = nt.nodes.new('ShaderNodeVertexColor'); ca.layer_name = 'Col'
nt.links.new(ca.outputs['Color'], bsdf.inputs['Base Color']); bsdf.inputs['Roughness'].default_value = 0.85
for pose in sys.argv[sys.argv.index('--') + 1:]:
    d = np.load(f'beaver_{pose}.npz'); v, f, c = d['v'], d['f'], d['c']
    me = bpy.data.meshes.new(pose); me.from_pydata(v.tolist(), [], f[:, ::-1].tolist()); me.update()
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    at = me.color_attributes.new('Col', 'FLOAT_COLOR', 'POINT')
    at.data.foreach_set('color', np.concatenate([lin, np.ones((len(lin), 1))], 1).astype(np.float32).ravel())
    ob = bpy.data.objects.new('beaver_' + pose, me); bpy.context.collection.objects.link(ob)
    me.materials.append(mat)
    bpy.context.view_layer.objects.active = ob; ob.select_set(True)
    m = ob.modifiers.new('dec', 'DECIMATE'); m.ratio = 0.14
    bpy.ops.object.modifier_apply(modifier='dec')
    bpy.ops.object.shade_smooth(); ob.select_set(False)
    print(pose, len(ob.data.polygons))
bpy.ops.export_scene.gltf(filepath='beavers.glb', export_format='GLB', export_vertex_color='ACTIVE', export_apply=True)
