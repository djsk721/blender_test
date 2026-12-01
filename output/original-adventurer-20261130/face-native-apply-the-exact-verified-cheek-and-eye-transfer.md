# Apply the exact checked face transfer to Tarin Vey

Use the editable `ckpt_154` with SHA-256 `da8e1e060e03b227a2a726864513229630894ea81d7f1c11b60ffb8d349d633c`. The selected geometry and both eye transforms were measured, rendered, and reviewed in Blender. This is an exact application of those controls. The returned producer code must load the specified JSON and use all 2,228 stored vertex offsets and both stored world matrices as written. Keep the existing body, ear and eye mesh data, strength values, mouth seal, camera and lighting. Use the native OpenCode character-artist, sculpting and retopology skills and Blender MCP.

Read `face-native-c154-portrait-production-controls.json`, SHA-256 `3d903ea8504f1208ca8eb59002df72241c9c4f4cfb010512066163ae825d8fb1`. Use the operation below or a fully equivalent compact implementation. The exact coordinate transfer checks below are mandatory. Preserve the two optical matrices and Blender scene inventory.

```python
from hashlib import sha256
from pathlib import Path
from mathutils import Matrix, Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c154-portrait-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == '3d903ea8504f1208ca8eb59002df72241c9c4f4cfb010512066163ae825d8fb1'
measured = json.loads(raw)
body = scene.objects["SM_BaseBody"]
name = 'Tarin_RefinedCheekAndOrbitalFoundation'
values = measured["SM_BaseBody"][name]
assert len(values) == 2228
basis = body.data.shape_keys.reference_key
assert body.data.shape_keys.use_relative and name not in body.data.shape_keys.key_blocks
inverse = body.matrix_world.to_3x3().inverted()
local = {int(i): inverse @ (Vector(v) * 1e-6) for i, v in values.items()}
key = body.shape_key_add(name=name, from_mix=False)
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

Deliver all nine fixed render views for three independent GPT-6.2 Sol reviews of the actual Blend.
