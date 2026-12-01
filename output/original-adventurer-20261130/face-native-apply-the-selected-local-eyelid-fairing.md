# Apply the independently selected local eyelid fairing

Use the editable `ckpt_161` with SHA-256 `4d2945abb7eba3a18ecb5171fc2130b586ab1a557c94f7c2f2fb61a362c5107d`. The combined Blender test passed geometry and closed-mouth checks. The selected comparison keeps the existing eye opening, coordinated gaze and closed mouth. Native OpenCode with GPT-6.2 Sol loads character-artist, sculpting and retopology and returns the exact measured operation. Apply all 674 stored offsets in a single editable shape key. Preserve the seated eye objects, current packed eye material, the original skin materials, every prior shape key and the approved non-face meshes, camera and lighting.

```python
import json
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c161-local-lid-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == '345bdf61e0f6c4d7b5afac7c2133d7d24c51a9f4496910a58a8c0f38584c0250'
measured = json.loads(raw)
body = scene.objects['SM_BaseBody']
name = 'Tarin faired lower eyelids and medial canthi | C164'
values = measured['SM_BaseBody'][name]
assert len(values) == 674 and not measured['eye_world_matrices']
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
