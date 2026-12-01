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