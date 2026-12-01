# Apply the independently selected orbital scale and eyelid wrap

Use the editable `ckpt_162` with SHA-256 `8299749fe33af739494873633835e990b6b25d5638767f6e29f12bfcec98b61e`. The unchanged eye meshes are uniformly scaled in world space around their measured centers with the same gaze. The connected eyelid surface uses the 1,152 checked controls. The native OpenCode operator loads character-artist, sculpting and retopology first, then returns the pinned Blender operation. Preserve original eye geometry, UVs and materials, scar, face topology, mouth contact, history, all other objects, cameras and lighting.

```python
import json
from hashlib import sha256
from pathlib import Path
from mathutils import Matrix, Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c162-orbital-scale-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == '1d62151692f8ac361aa81bab9b8b914ac47c009d602b62b0212de8e7c1177a7b'
d = json.loads(raw)
body = scene.objects['SM_BaseBody']
name = 'Tarin stylized orbital volume and lid wrap | C163'
values = d['SM_BaseBody'][name]
assert len(values) == 1152
basis = body.data.shape_keys.reference_key
assert body.data.shape_keys.use_relative and name not in body.data.shape_keys.key_blocks
inverse = body.matrix_world.to_3x3().inverted()
local = {int(i):inverse @ (Vector(v) * 1e-6) for i,v in values.items()}
key = body.shape_key_add(name=name,from_mix=False)
assert key.name == name
key.relative_key = basis
for i,vertex in enumerate(key.data):
    vertex.co = basis.data[i].co + local.get(i,Vector())
key.value = 1.0
for i,vertex in enumerate(key.data):
    assert (vertex.co - basis.data[i].co - local.get(i,Vector())).length < 7e-7
seated = d['eye_world_matrices']
assert set(seated) == {'SM_Eye_Seated_L','SM_Eye_Seated_R'}
for obj_name, matrix in seated.items():
    scene.objects[obj_name].matrix_world = Matrix(matrix)
bpy.context.view_layer.update()
for obj_name,matrix in seated.items():
    actual = scene.objects[obj_name].matrix_world
    assert max(abs(a-b) for row1,row2 in zip(actual,matrix) for a,b in zip(row1,row2)) < 1e-7
```

The current native Blender workflow saves the checkpoint and sends its nine fixed views to three fresh independent GPT-6.2 Sol sessions.
