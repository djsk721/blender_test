# Apply the independently selected upper and lower lid volumes

Use the editable `ckpt_164` with SHA-256 `4db2e54088a10322d58b71ffd0ca0580bb8d90f8ecfbdbdd723ed2e26661777e`. The combined Blender test passed geometry and closed-mouth checks. Form the measured upper and lower dry eyelid volumes with the preserved wet margins and eye placement. Keep the original gaze, scar, jaw and mouth. Native OpenCode with GPT-6.2 Sol loads character-artist, sculpting and retopology and returns the exact measured operation. Apply all 640 stored offsets in a single editable shape key. Preserve the seated eye objects, current packed eye material, the original skin materials, every prior shape key and the approved non-face meshes, camera and lighting.

```python
import json
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c164-tarsal-lid-roll-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == 'c3456b13be89672c27110a4a614d0b744ba6193100bb41ba1318d043b6db5bb2'
measured = json.loads(raw)
body = scene.objects['SM_BaseBody']
name = 'Tarin rounded anatomical eyelid rolls | C165'
values = measured['SM_BaseBody'][name]
assert len(values) == 640 and not measured['eye_world_matrices']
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

The native harness saves the editable source and supplies the nine fixed views to three fresh independent GPT-6.2 Sol reviews.
