from hashlib import sha256
from pathlib import Path
from mathutils import Matrix, Vector

control = Path(bpy.data.filepath).resolve().parents[2] / 'face-native-c170-registered-orbits-production-controls.json'
raw = control.read_bytes()
assert sha256(raw).hexdigest() == 'a8ac86b02fa0a01bdd298d99f9731d533d8831f03cbcbed9725248c96da593ed'
measured = json.loads(raw)
body = scene.objects["SM_BaseBody"]
name = 'Tarin restored connected orbital anatomy | C171'
values = measured["SM_BaseBody"][name]
assert len(values) == 1670
basis = body.data.shape_keys.reference_key
assert body.data.shape_keys.use_relative and name not in body.data.shape_keys.key_blocks
inverse = body.matrix_world.to_3x3().inverted()
local = {int(i): inverse @ (Vector(v) * 1e-6) for i, v in values.items()}
key = body.shape_key_add(name=name, from_mix=False)
assert key.name == name
key.relative_key = basis
for i, vertex in enumerate(key.data):
    vertex.co = basis.data[i].co + local.get(i, Vector())
key.value = 1.0
for i, vertex in enumerate(key.data):
    assert (vertex.co - basis.data[i].co - local.get(i, Vector())).length < 7e-7
target_eyes = measured["eye_world_matrices"]
assert set(target_eyes) == {"SM_Eye_Seated_L", "SM_Eye_Seated_R"}
for obj_name, exact in target_eyes.items():
    scene.objects[obj_name].matrix_world = Matrix(exact)
bpy.context.view_layer.update()
for obj_name, exact in target_eyes.items():
    actual = scene.objects[obj_name].matrix_world
    assert max(abs(x-y) for a,b in zip(actual,exact) for x,y in zip(a,b)) < 1e-7