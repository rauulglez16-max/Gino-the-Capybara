# Builder beavers

The crew that builds new places in Gino's world (`gino/static/construction.js`): beavers in yellow hard hats and
orange hi-vis vests, in five poses (`hammer`, `carry`, `push`, `plans`, `wave`). Made the same way as Gino and the duck:
a signed distance field turned into a mesh with marching cubes, coloured per vertex, then simplified and exported from
Blender.

```
python sdf_beaver.py                                   # writes beaver_<pose>.npz (needs numpy + scikit-image)
blender -b -P build_beavers.py -- hammer carry push plans wave   # writes beavers.glb
cp beavers.glb ../../gino/static/models/
```
