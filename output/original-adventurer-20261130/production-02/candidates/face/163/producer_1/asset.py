import json
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c174-lower-face-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == '5010b39eff49d64d17d56f9d7fb528e1f7c10730efe5534f7f25b8ed07fa6bcb'
edit = json.loads(raw)
body = scene.objects['SM_BaseBody']
key_name = 'Tarin muzzle and mandibular plane sculpt'
offsets = edit['SM_BaseBody'][key_name]
assert len(offsets) == 122 and not edit['eye_world_matrices']
keys = body.data.shape_keys
basis = keys.reference_key
assert keys.use_relative and key_name not in keys.key_blocks
inverse = body.matrix_world.to_3x3().inverted()
local = {int(i): inverse @ (Vector(v) * 1e-6) for i, v in offsets.items()}
key = body.shape_key_add(name=key_name, from_mix=False)
assert key.name == key_name
key.relative_key = basis
for i, vertex in enumerate(key.data):
    vertex.co = basis.data[i].co + local.get(i, Vector())
key.value = 1.0
for i, vertex in enumerate(key.data):
    assert (vertex.co - basis.data[i].co - local.get(i, Vector())).length < 7e-7
bpy.context.view_layer.update()