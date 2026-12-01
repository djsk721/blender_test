# Restore the independently selected orbital anatomy

Use the editable ckpt_170 with SHA-256 242ea836e7d391b83aa230d63b4bc84102dfc20106a25aad501fc64c6b140037. Apply all 1,670 sampled offsets inside one named relative shape key and move the existing two optics to their registered world matrices. Preserve Tarin’s verified mouth closure, original eye materials and local meshes, anatomical nose, tapered jaw, scar, topology, skin weights, UVs, old shape keys, cameras, lighting, and all other objects. The isolated Blender validation found no new intersections and retained every gap sample at the mouth in all three measured views.

The native OpenCode producer loads character-artist, sculpting and retopology. The stage saves a fresh checkpoint and its nine fixed review images for the three independent Sol review sessions.

```python
from hashlib import sha256
from pathlib import Path
from mathutils import Matrix, Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c170-registered-orbits-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == 'a8ac86b02fa0a01bdd298d99f9731d533d8831f03cbcbed9725248c96da593ed'
measured = json.loads(raw)
body = scene.objects["SM_BaseBody"]
name = 'Tarin restored connected orbital anatomy | C171'
values = measured["SM_BaseBody"][name]
assert len(values) == 1670
basis = body.data.shape_keys.reference_key
assert body.data.shape_keys.use_relative and name not in body.data.shape_keys.key_blocks
inverse = body.matrix_world.to_3x3().inverted()
local = {int(i): inverse @ (Vector(v) * 1e-6) for i, v in values.items()}
key = body.shape_key_add(name=name, from_mix=False)
assert key.name == name
key.relative_key = basis
for i, vertex in enumerate(key.data):
    vertex.co = basis.data[i].co + local.get(i, Vector())
key.value = 1.0
for i, vertex in enumerate(key.data):
    assert (vertex.co - basis.data[i].co - local.get(i, Vector())).length < 7e-7
target_eyes = measured["eye_world_matrices"]
assert set(target_eyes) == {"SM_Eye_Seated_L", "SM_Eye_Seated_R"}
for obj_name, exact in target_eyes.items():
    scene.objects[obj_name].matrix_world = Matrix(exact)
bpy.context.view_layer.update()
for obj_name, exact in target_eyes.items():
    actual = scene.objects[obj_name].matrix_world
    assert max(abs(x-y) for a,b in zip(actual,exact) for x,y in zip(a,b)) < 1e-7
```
