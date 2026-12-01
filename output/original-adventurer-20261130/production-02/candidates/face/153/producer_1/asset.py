import json
from hashlib import sha256
from pathlib import Path
from mathutils import Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c164-tarsal-lid-roll-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == 'c3456b13be89672c27110a4a614d0b744ba6193100bb41ba1318d043b6db5bb2'
measured = json.loads(raw)
body = scene.objects['SM_BaseBody']
name = 'Tarin rounded anatomical eyelid rolls | C165'
values = measured['SM_BaseBody'][name]
assert len(values) == 640 and not measured['eye_world_matrices']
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