# Apply the independently selected eye opening and nasal tip contours

Use the editable `ckpt_160` with SHA-256 `132873fff808c08d4e95c367296b5c397c92931b2133221ff30f44a75d0ac798`. The combined Blender test passed geometry and closed-mouth checks. The selected comparison keeps the reviewed source mouth shape. Native OpenCode with GPT-6.2 Sol loads character-artist, sculpting and retopology and returns the exact measured operation. Apply all 1,124 stored offsets in a single editable shape key. Preserve the seated eye objects, current packed eye material, the original skin materials, every prior shape key and the approved non-face meshes, camera and lighting.

```python
import json
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c160-integrated-face-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == 'cccfb59d388c2cc64052e5b8a1a3ccd5c77e92e4ab4b6d928bb6c5168d8973a6'
measured = json.loads(raw)
body = scene.objects['SM_BaseBody']
name = 'Tarin readable eyes and distinct nasal tip | C161'
values = measured['SM_BaseBody'][name]
assert len(values) == 1124 and not measured['eye_world_matrices']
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
