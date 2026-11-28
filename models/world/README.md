# Gino's world models

`gino/static/models/world.glb` holds the realistic trees, firs, bushes, rocks, mountains and Gino's cottage. It is
made by these two scripts with Blender (as a Python module, no window needed). Everything is generated from code with
fixed seeds, so the same file comes out every time.

```
python3.13 -m venv /opt/bvenv && /opt/bvenv/bin/pip install bpy==5.1.2 pillow numpy
/opt/bvenv/bin/python textures.py tex                       # bark, leaves, needles, planks, stone, roof, ground... (+ normal maps)
/opt/bvenv/bin/python build_world.py tex world-raw.glb      # the models -> one glTF file (~4.5 MB)
npx @gltf-transform/cli webp world-raw.glb a.glb --quality 82
npx @gltf-transform/cli weld a.glb b.glb
npx @gltf-transform/cli meshopt b.glb ../../gino/static/models/world.glb   # ~0.9 MB
cp tex/grass_d.jpg tex/dirt.jpg tex/rock.jpg ../../gino/static/textures/     # ground detail used by realworld.js
```

- Nodes: `tree_a/b/c`, `fir_a/b`, `bush_a/b`, `rock_a/b/c`, `mountain_a/b/c`, `cottage`. The site picks them by name
  (`gino/static/realworld.js`).
- Leaves and needles are see-through cards with a neutral colour; the website tints them for each season (autumn mixes
  two colours per tree, winter hides them and adds snow on top of branches, roofs and rocks).
- The cottage has the same size and door side as the old shapes one; its window glass glows at night.
- `?oldworld` on any page shows the old simple shapes; they are also the automatic backup if the file can't load.
