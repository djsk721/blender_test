import json
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c156-exact-coordinated-face-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == 'f483dbab291caf096c778cbe2c09e9a9e477fc2bdd8961bf6bd6554a8d5e0858'
measured = json.loads(raw)
body = scene.objects['SM_BaseBody']
name = 'Tarin joined lids and continuous nasal and muzzle planes | C158'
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