# Apply the verified coordinated eyelids and facial planes

Use editable checkpoint `ckpt_156` with SHA-256 `4e160ca8c6984204e59d91b64515f8ab352845a9ae3a720b63f14c3d81b48ec1`. The blinded GPT-6.2 Sol comparison preferred the coordinated shallow bridge and joined lids based on the oblique and profile Blender renders. The benchmark supplied broad stylized anatomy guidance. The selected result retained the closed mouth and broad nose, with a more continuous bridge and better lid-to-cheek transition. The comparison still observed a small lower eyelid shelf and a stepped lower lip to chin. Formal visual evaluation will use the inspected saved checkpoint.

Apply all 1,842 selected offsets verbatim to `SM_BaseBody`. Use native OpenCode character-artist, sculpting and retopology skills and Blender MCP. Keep all prior shape keys and strengths, geometry topology and UVs, body and facial materials, both seated eyes, their gaze and geometry, mouth closure, ears, cameras, and lighting. The operation below or a directly equivalent application is required. The independent Blender reopen verifies every stored offset, every fixed mesh, and the previously checked mouth ray lattice.

```python
import json
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c156-coordinated-face-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == '1977dd3656c155f997ce85089149433b7d5e70efa66f64716715bd45dc044923'
measured = json.loads(raw)
body = scene.objects['SM_BaseBody']
name = 'Tarin joined lids and continuous nasal and muzzle planes | C157'
values = measured['SM_BaseBody'][name]
assert len(values) == 1842 and not measured['eye_world_matrices']
basis = body.data.shape_keys.reference_key
assert body.data.shape_keys.use_relative and name not in body.data.shape_keys.key_blocks
inverse = body.matrix_world.to_3x3().inverted()
local = {int(i):inverse @ (Vector(v) * 1e-6) for i,v in values.items()}
key = body.shape_key_add(name=name,from_mix=False)
key.relative_key = basis
for i,vertex in enumerate(key.data):
    vertex.co = basis.data[i].co + local.get(i,Vector())
key.value = 1.0
for i,vertex in enumerate(key.data):
    assert (vertex.co - basis.data[i].co - local.get(i,Vector())).length < 7e-7
bpy.context.view_layer.update()
```

Render all nine fixed views from the actual saved Blend and submit them in three independent GPT-6.2 Sol visual sessions.
