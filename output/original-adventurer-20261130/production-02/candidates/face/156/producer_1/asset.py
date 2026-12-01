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