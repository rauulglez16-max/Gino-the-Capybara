# Gino's duck friend's 3D model

`gino/static/models/duck.glb` (a mallard drake) is made with Blender as a Python module, the same way as Gino
(see `models/gino/README.md` for installing it):

```
/opt/bvenv/bin/pip install scipy pillow                      # on top of bpy + scikit-image
/opt/bvenv/bin/python sdf_duck.py 0.0035 duck_high.npz        # sculpt: body shapes + feathers -> detailed mesh with colours
WEBP=1 /opt/bvenv/bin/python build_duck.py duck_high.npz out  # light mesh (11k triangles), baked colour + normal maps,
                                                              # eyes, eyelids, skeleton, animations -> out/duck.glb
npx @gltf-transform/cli quantize out/duck.glb ../../gino/static/models/duck.glb   # ~0.4 MB
/opt/bvenv/bin/python view.py duck_high.npz look.png          # optional: quick look at the sculpt from 4 sides
```

- `sdf_duck.py` reuses the shape helpers from `models/gino/sdf_gino.py`.
- The game mesh is made from the smooth shape (no feather bumps) so its UVs stay in big clean pieces; the feathers
  only live in the baked colour and normal maps.
- Bones: root, hips, tail, chest, neck, head, wing.L/R, lid.L/R, leg.L/R, foot.L/R. Skin weights are worked out by
  the script itself (Blender's automatic weights fail on the thin webbed feet).
- Animations (used directly by `gino/static/duck.js`): idle, walk, swim, sit, sleep, dabble, flap.
- `?noduck` on any page hides him.
