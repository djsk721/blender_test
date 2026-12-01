# Apply the independently selected exterior orbital crease repair

Use the editable `ckpt_167` with SHA-256 `99b859c393483450aeb0330bb9bb757ad5b0a524128cc9dc92faa9f316c88777`. The combined Blender test passed geometry, eye aperture fringe, and six-direction closed-mouth checks. Apply the selected face correction without changing the neutral expression, broad nostril base, closed seam, seated eyes, scar, or original character silhouette. Native OpenCode with GPT-6.2 Sol loads character-artist, sculpting and retopology and returns the exact measured operation. Apply all 212 stored offsets in a single editable shape key. Preserve the seated eye objects, current packed eye material, the original skin materials, every prior shape key and the approved non-face meshes, camera and lighting.

```python
import json
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c167-orbit-fold-rebase-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == 'ba93cdb2eda99b7e076d75a9325581838a9b5f5e9433a7d5104e79997c1ed9b7'
measured = json.loads(raw)
body = scene.objects['SM_BaseBody']
name = 'Tarin exterior orbital fold repair | C168'
values = measured['SM_BaseBody'][name]
assert len(values) == 212 and not measured['eye_world_matrices']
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
