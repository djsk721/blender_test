# Apply the independently selected nasal, cheek and eyelid sculpt

The producer is executing an exact measured transfer of the Blender profile and cheek study from `ckpt_158`, SHA-256 `9a57b24b271b772e551ec97ea9eceffcba87042b4fd140e51b981d19743c5612`. The fresh OpenCode comparison chose `defined_nasal_contour_with_suborbital_support` from the actual Blender renders. Use the original design and the approved native character-artist, sculpting and retopology skills. Preserve the source eye geometry and transforms, mouth closure, topology, weights, UVs, materials and every other mesh. Apply the 1,008 checked Blender control offsets with the enclosed Python verbatim. The stage invokes Blender MCP once the script matches the measured operation.

```python
import json
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c158-nasal-cheek-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == '20e48110d3282d8806b94ab9786ee95c966e2b16531d436a4fd9883607e445fd'
measured = json.loads(raw)
body = scene.objects['SM_BaseBody']
name = 'Tarin supported lower lid and continuous nasal and cheek contours | C159'
values = measured['SM_BaseBody'][name]
assert len(values) == 1008 and not measured['eye_world_matrices']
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

The native workflow saves the checkpoint and renders nine fixed views for the three independent GPT-6.2 Sol reviews.

For this fresh producer session, first invoke all three native workflow skill tools. Read their procedure references as relevant. Return the enclosed Python block verbatim after those three calls complete.
