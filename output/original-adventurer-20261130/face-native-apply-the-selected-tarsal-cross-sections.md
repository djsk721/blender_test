# Apply the independently selected shaped outer eyelids

Use the editable ckpt_171 with SHA-256 d79d210bcb4412538e8e27735c1bea6f95d93b103347336a463b07a5d99345be. Apply all 544 sampled offsets inside one named relative shape key while keeping the two existing eye matrices and contact rails fixed. Preserve Tarin’s verified mouth closure, original eye materials and local meshes, anatomical nose, tapered jaw, scar, topology, skin weights, UVs, old shape keys, cameras, lighting, and all other objects. The isolated Blender validation found no new intersections and retained every gap sample at the mouth in all three measured views.

The native OpenCode producer loads character-artist, sculpting and retopology. The stage saves a fresh checkpoint and its nine fixed review images for the three independent Sol review sessions.

```python
import json
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c171-tarsal-cross-section-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == '0b137f815a5f1954240d1e051e73fef2d22ff6855e9933e68fdcad8953cec118'
measured = json.loads(raw)
body = scene.objects['SM_BaseBody']
name = 'Tarin shaped outer eyelid arcs | C172'
values = measured['SM_BaseBody'][name]
assert len(values) == 544 and not measured['eye_world_matrices']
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
bpy.context.view_layer.update()
```
