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