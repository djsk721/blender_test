from hashlib import sha256
from pathlib import Path

body_name = "SM_BaseBody"
key_name = "Tarin_JoinedOuterCanthalTissue"
digest = "10423ce0c39ad0e822a275fd2bba185050651314f72221b0a45d6cb1524b9fcb"
if not bpy.data.filepath:
    raise RuntimeError("The native checkpoint must already be loaded.")

control_path = Path(bpy.data.filepath).resolve().parents[2] / "face-native-c119-outer-canthal-bridge-controls.json"
payload = control_path.read_bytes()
if sha256(payload).hexdigest() != digest:
    raise RuntimeError("Outer-canthal control file SHA-256 mismatch.")
table = json.loads(payload)[body_name][key_name]

body = scene.objects.get(body_name)
if body is None or body.type != "MESH" or body.vertex_groups.get("ANAT_Head") is None:
    raise RuntimeError("Expected the continuous Tarin body with ANAT_Head.")
keys = body.data.shape_keys
if keys is None or not keys.use_relative or keys.reference_key is None:
    raise RuntimeError("Expected an existing relative Basis.")
if keys.key_blocks.get(key_name) is not None:
    raise RuntimeError(f"{key_name} is already present; no duplicate was added.")

def control_rows(data):
    if isinstance(data, dict):
        yield from data.items()
    elif isinstance(data, list):
        for row in data:
            if isinstance(row, list) and len(row) == 2:
                yield row[0], row[1]
            elif isinstance(row, list) and len(row) == 4:
                yield row[0], row[1:]
            else:
                raise ValueError("Invalid native vertex row.")
    else:
        raise ValueError("Invalid native control table.")

basis = keys.reference_key
count = len(body.data.vertices)
if len(basis.data) != count:
    raise RuntimeError("Basis and body vertex counts differ.")
bpy.context.view_layer.update()
world_to_local = body.matrix_world.to_3x3().inverted()
deltas = {}
for raw_id, xyz_um in control_rows(data=table):
    if type(raw_id) is not int and not (isinstance(raw_id, str) and raw_id.isdecimal()):
        raise ValueError(f"Invalid native vertex ID: {raw_id!r}")
    index = int(raw_id)
    if not 0 <= index < count or index in deltas:
        raise ValueError(f"Duplicate or out-of-range native vertex ID: {index}")
    if not isinstance(xyz_um, list) or len(xyz_um) != 3 or any(type(v) is not int for v in xyz_um):
        raise ValueError(f"Invalid WORLD XYZ micrometre vector at vertex {index}.")
    deltas[index] = world_to_local @ (Vector(xyz_um) * 1e-6)
if len(deltas) != 226:
    raise ValueError(f"Expected 226 native controls, found {len(deltas)}.")

active_index = body.active_shape_key_index
prior_values = {block.name: block.value for block in keys.key_blocks}
before = bt.evaluated_world_vertices(obj=body)
zero = Vector((0.0, 0.0, 0.0))
key = body.shape_key_add(name=key_name, from_mix=False)
try:
    key.relative_key = basis
    for index, point in enumerate(key.data):
        point.co = key.relative_key.data[index].co + deltas.get(index, zero)
    key.value = 1.0
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()

    after = bt.evaluated_world_vertices(obj=body)
    if not before or len(before) != len(after):
        raise RuntimeError("Unexpected change in evaluated vertex count.")
    if any(keys.key_blocks[name].value != value for name, value in prior_values.items()):
        raise RuntimeError("A prior pose or proportion key value changed.")

    movement = [(end - start).length for start, end in zip(before, after)]
    tolerance = 2e-6
    protected_max = max(
        (distance for point, distance in zip(before, movement) if point.z < 1.54),
        default=0.0,
    )
    if max(movement) <= tolerance or protected_max > tolerance:
        raise RuntimeError("Evaluated correction is absent or moved geometry below the chin.")
except Exception:
    body.shape_key_remove(key)
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()
    raise

print(json.dumps({
    "object": body_name,
    "relative_key": basis.name,
    "correction": key_name,
    "native_controls": len(deltas),
    "evaluated_vertices_changed": sum(distance > tolerance for distance in movement),
    "max_evaluated_delta_m": max(movement),
    "max_below_chin_delta_m": protected_max,
    "visual_review": "pending",
}))