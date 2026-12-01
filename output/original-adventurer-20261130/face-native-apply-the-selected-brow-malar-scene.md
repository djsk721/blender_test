# Apply the selected Tarin Vey brow and cheekbone sculpt

Use editable ckpt_173 with SHA-256 7de76095c37f621d18ef58be38f0f956489349764c64a80567154ecf268507bf. Replay the verified orbital stitches, dry eyelid contour, and connected brow and cheekbone in that order as three separately editable shape keys. Preserve both globes, the scar, neutral mouth closure, stored weights, the existing shape keys, and all other scene objects. The independently viewed portrait improved at full-head scale and the chosen scene passed an independent Blender reopen.

Render the standard face gate camera set and submit it to three fresh native GPT-6.2 Sol reviewers.

```python
import json
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c173-brow-malar-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == 'ecc465cd6d7465807c01b424ce396633f595ea558fed493def623d20da69be0f'
measured = json.loads(raw)
body = scene.objects['SM_BaseBody']
keys = body.data.shape_keys
basis = keys.reference_key
inverse = body.matrix_world.to_3x3().inverted()
assert keys.use_relative and not measured['eye_world_matrices']
assert len(measured['SM_BaseBody']) == 3
for name, values in measured['SM_BaseBody'].items():
    assert values and name not in keys.key_blocks
    local = {int(i): inverse @ (Vector(v) * 1e-6) for i, v in values.items()}
    key = body.shape_key_add(name=name, from_mix=False)
    assert key.name == name
    key.relative_key = basis
    for i, vertex in enumerate(key.data):
        vertex.co = basis.data[i].co + local.get(i, Vector())
    key.value = 1.0
    for i, vertex in enumerate(key.data):
        assert (vertex.co - basis.data[i].co - local.get(i, Vector())).length < 7e-7
bpy.context.view_layer.update()
```
