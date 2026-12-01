from hashlib import sha256
from pathlib import Path

checkpoint_digest = "c2f1642176f7ba22bce5083ee6e56348b8a5f30d9ab2ccf9d18da1ed97779398"
controls_digest = "06c6e29e5aa535ff31043615344bdcdccbcff86094b03ae263b8662dbe4862b7"
controls_name = "face-native-c134-defined-lid-ends-and-facial-plane-controls.json"
key_name = "Tarin_CanthalTurnoverAndOriginalFacialPlanes"
body_name = "SM_BaseBody"
eye_names = ("SM_Eye_Seated_L", "SM_Eye_Seated_R")
eye_shift = Vector((0.0, 0.00063, 0.0))
tolerance = 0.000002

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def verify_checkpoint(path, expected):
    digest = sha256()
    with path.open(mode="rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            digest.update(block)
    require(digest.hexdigest() == expected, f"Checkpoint SHA-256 mismatch: {path.name}")

def unique_fields(pairs):
    result = {}
    for name, value in pairs:
        require(name not in result, f"Duplicate control field: {name}")
        result[name] = value
    return result

def topology(obj):
    mesh = obj.data
    return {
        "vertex_count": len(mesh.vertices),
        "edges": tuple(tuple(edge.vertices) for edge in mesh.edges),
        "faces": tuple(tuple(face.vertices) for face in mesh.polygons),
        "uv_layers": tuple(layer.name for layer in mesh.uv_layers),
        "materials": tuple(slot.material for slot in obj.material_slots),
    }

def existing_key_state(blocks):
    return {
        key.name: {
            "value": key.value,
            "relative": key.relative_key.name,
            "mute": key.mute,
            "group": key.vertex_group,
        }
        for key in blocks if key.name != key_name
    }

def matrix_error(actual, expected):
    return max(abs(actual[r][c] - expected[r][c]) for r in range(4) for c in range(4))

require(bool(bpy.data.filepath), "The verified ckpt_134 must already be loaded.")
checkpoint = Path(bpy.data.filepath).resolve()
verify_checkpoint(path=checkpoint, expected=checkpoint_digest)
controls_path = checkpoint.parents[2] / controls_name
payload = controls_path.read_bytes()
require(sha256(payload).hexdigest() == controls_digest, f"Controls SHA-256 mismatch: {controls_name}")
doc = json.loads(payload, object_pairs_hook=unique_fields)

bpy.context.view_layer.update()
objects = {name: scene.objects[name] for name in (body_name, *eye_names)}
require(all(obj.type == "MESH" for obj in objects.values()), "A scoped object is not a mesh.")
body = objects[body_name]
keys = body.data.shape_keys
require(keys is not None and keys.use_relative, "Expected the existing relative body keys.")
require(keys.reference_key.name == "Basis", "The validated Basis is missing.")
require(key_name not in keys.key_blocks, "The exact correction key already exists.")
require("ANAT_Head" in body.vertex_groups, "The continuous body's head group is missing.")

table = doc[body_name][key_name]
require(isinstance(table, dict) and len(table) == 1697, "Expected 1697 native displacement entries.")
world_to_local = body.matrix_world.to_3x3().inverted()
local_deltas = {}
for source_index, xyz in table.items():
    index = int(source_index)
    require(0 <= index < len(body.data.vertices) and index not in local_deltas,
            f"Invalid or repeated native vertex index: {source_index}")
    require(isinstance(xyz, list) and len(xyz) == 3 and all(type(v) is int for v in xyz),
            f"Expected signed XYZ micrometres at vertex {index}.")
    local_deltas[index] = world_to_local @ (Vector(xyz) * 1e-6)

eye_targets = {}
eye_rollback = {}
for name in eye_names:
    obj = objects[name]
    rows = doc["eye_world_matrices"][name]
    require(isinstance(rows, list) and len(rows) == 4 and all(
        isinstance(row, list) and len(row) == 4 and
        all(type(v) in (int, float) and math.isfinite(v) for v in row) for row in rows
    ), f"Invalid world matrix: {name}")
    target = Matrix(rows)
    expected = obj.matrix_world.copy()
    expected.translation = expected.translation + eye_shift
    require(matrix_error(actual=target, expected=expected) <= tolerance,
            f"Eye matrix does not preserve the original fit apart from +0.63 mm Y: {name}")
    eye_targets[name] = target
    eye_rollback[name] = obj.matrix_basis.copy()

before = {name: bt.evaluated_world_vertices(obj=obj) for name, obj in objects.items()}
source_topology = {name: topology(obj=obj) for name, obj in objects.items()}
prior_keys = existing_key_state(blocks=keys.key_blocks)
active_index = body.active_shape_key_index
key = None
try:
    key = body.shape_key_add(name=key_name, from_mix=False)
    basis = body.data.shape_keys.reference_key
    key.relative_key = basis
    zero = Vector((0.0, 0.0, 0.0))
    for index, point in enumerate(key.data):
        point.co = basis.data[index].co + local_deltas.get(index, zero)
    key.value = 1.0
    for name, target in eye_targets.items():
        objects[name].matrix_world = target
    bpy.context.view_layer.update()

    after = {name: bt.evaluated_world_vertices(obj=obj) for name, obj in objects.items()}
    for name, obj in objects.items():
        require(topology(obj=obj) == source_topology[name], f"Source topology or slots changed: {name}")
        require(len(after[name]) == len(before[name]), f"Evaluated vertex count changed: {name}")
    require(existing_key_state(blocks=keys.key_blocks) == prior_keys, "A prior body key changed.")
    body_pairs = list(zip(before[body_name], after[body_name]))
    outside_max = max(((new - old).length for old, new in body_pairs if old.z < 1.480), default=0.0)
    face_max = max(((new - old).length for old, new in body_pairs), default=0.0)
    require(outside_max <= tolerance, "Evaluated body changed below the upper neck.")
    require(face_max > tolerance, "The correction has no effect on the evaluated head.")

    measured_eye_depth = {}
    for name, target in eye_targets.items():
        require(matrix_error(actual=objects[name].matrix_world, expected=target) <= tolerance,
                f"Blender did not retain the verified world matrix: {name}")
        shifts = [new - old for old, new in zip(before[name], after[name])]
        require(bool(shifts) and max((delta - eye_shift).length for delta in shifts) <= tolerance,
                f"Evaluated globe geometry or gaze changed unexpectedly: {name}")
        measured_eye_depth[name] = round(1000.0 * sum(delta.y for delta in shifts) / len(shifts), 4)
except Exception:
    for name, original in eye_rollback.items():
        objects[name].matrix_basis = original
    if key is not None:
        body.shape_key_remove(key)
    raise
finally:
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()

LANDMARKS = {name: tuple(objects[name].matrix_world.translation) for name in eye_names}
print(json.dumps({
    "phase": PHASE,
    "relative_key": key_name,
    "native_controls": len(local_deltas),
    "max_evaluated_head_delta_mm": round(1000.0 * face_max, 4),
    "max_delta_below_upper_neck_mm": round(1000.0 * outside_max, 4),
    "evaluated_eye_depth_delta_mm": measured_eye_depth,
    "source_triangles": {
        name: sum(len(face) - 2 for face in data["faces"]) for name, data in source_topology.items()
    },
    "source_topology_and_uv_layers_preserved": True,
}))