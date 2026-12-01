# Apply the independently selected upper eyelid profile taper and lower rim support

Use the editable `ckpt_168` with SHA-256 `d509abf310b8298eecc05b2a4ae71e21a7678f4c3e75496bdb7fdc07880248cd`. The combined Blender test passed geometry, eye aperture fringe, and six-direction closed-mouth checks. Apply the selected face correction without changing the neutral expression, broad nostril base, closed seam, seated eyes, scar, or original character silhouette. Native OpenCode with GPT-6.2 Sol loads character-artist, sculpting and retopology and returns the exact measured operation. Apply all 550 stored offsets in a single editable shape key. Preserve the seated eye objects, current packed eye material, the original skin materials, every prior shape key and the approved non-face meshes, camera and lighting.

```python
import json
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c168-shelf-constrained-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == '07eb0c34713708e294222617b228d8d86a9c6008aa5e0939d24281304804967f'
measured = json.loads(raw)
body = scene.objects['SM_BaseBody']
name = 'Tarin upper eyelid profile taper and lower rim support | C169'
values = measured['SM_BaseBody'][name]
assert len(values) == 550 and not measured['eye_world_matrices']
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
