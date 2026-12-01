# Apply the independently selected connected face sculpt

Use the editable `ckpt_134` with SHA-256 `c2f1642176f7ba22bce5083ee6e56348b8a5f30d9ab2ccf9d18da1ed97779398`. The combined Blender test passed geometry and closed-mouth checks. The selected comparison retains the original closed-mouth contact line and the character’s established jaw outline. Native OpenCode with GPT-6.2 Sol loads character-artist, sculpting and retopology and returns the exact measured operation. Apply all 1,529 stored offsets in a single editable shape key. Preserve the seated eye objects, current packed eye material, the original skin materials, every prior shape key and the approved non-face meshes, camera and lighting.

```python
import json
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c134-connected-orbit-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == '4c988add5aa1f322162cf5c42f409a9962799be17bf9cf041842e66d86b4a58a'
measured = json.loads(raw)
body = scene.objects['SM_BaseBody']
name = 'Tarin continuous orbital surround | C162'
values = measured['SM_BaseBody'][name]
assert len(values) == 1529 and not measured['eye_world_matrices']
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
