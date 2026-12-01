from hashlib import sha256
from pathlib import Path

body_name = "SM_BaseBody"
key_name = "Tarin_DorsalMalarAndVermilionPlanes"
package_name = "face-native-c119-anatomical-profile-plane-controls.json"
expected_digest = "e8adc1b14ba8194912c28e35372b90d9543862bc957601dc45fdbea3d626a553"

body = scene.objects.get(body_name)
if body is None or body.type != "MESH":
    raise RuntimeError(f"Missing checkpoint mesh: {body_name}")

keys = body.data.shape_keys
basis = keys.reference_key if keys else None
head_group = body.vertex_groups.get("ANAT_Head")
if basis is None or basis.name != "Basis" or not keys.use_relative or head_group is None:
    raise RuntimeError("Checkpoint must retain the relative Basis and ANAT_Head.")
if keys.key_blocks.get(key_name) is not None:
    raise RuntimeError(f"Checkpoint already contains {key_name}.")

path = Path(bpy.data.filepath).resolve().parents[2] / package_name
payload = path.read_bytes()
if sha256(payload).hexdigest() != expected_digest:
    raise RuntimeError(f"Control package digest mismatch: {path.name}")
table = json.loads(payload)[body_name][key_name]
if not isinstance(table, (dict, list)) or len(table) != 445:
    raise ValueError("Expected 445 vertex displacement rows.")

head_ids = {
    v.index for v in body.data.vertices
    if any(g.group == head_group.index for g in v.groups)
}
world_to_local = body.matrix_world.to_3x3().inverted()
offsets = {}
rows = table.items() if isinstance(table, dict) else table
for row in rows:
    if len(row) == 4:
        vertex_id, dx, dy, dz = row
        xyz = (dx, dy, dz)
    elif len(row) == 2:
        vertex_id, xyz = row
    else:
        raise ValueError("Invalid displacement row.")
    if isinstance(xyz, dict):
        xyz = (xyz["x"], xyz["y"], xyz["z"])
    if isinstance(vertex_id, str) and vertex_id.isdecimal():
        vertex_id = int(vertex_id)
    if type(vertex_id) is not int or vertex_id not in head_ids or vertex_id in offsets:
        raise ValueError("Duplicate vertex ID or vertex outside ANAT_Head.")
    if len(xyz) != 3 or any(type(axis) is not int for axis in xyz):
        raise ValueError("Expected three signed integer micrometre components.")
    offsets[vertex_id] = world_to_local @ Vector(tuple(axis * 1e-6 for axis in xyz))

bpy.context.view_layer.update()
before = bt.evaluated_world_vertices(obj=body)
active_index = body.active_shape_key_index
key = body.shape_key_add(name=key_name, from_mix=False)
try:
    key.relative_key = basis
    zero = Vector((0.0, 0.0, 0.0))
    for vertex_id, point in enumerate(key.data):
        point.co = key.relative_key.data[vertex_id].co + offsets.get(vertex_id, zero)
    key.value = 1.0
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()
    after = bt.evaluated_world_vertices(obj=body)
    if len(after) != len(before):
        raise RuntimeError("Evaluated vertex count changed.")
    max_shift = 0.0
    max_body_shift = 0.0
    for start, end in zip(before, after):
        shift = (end - start).length
        max_shift = max(max_shift, shift)
        if start.z < 1.48:
            max_body_shift = max(max_body_shift, shift)
    if max_shift < 1e-7 or max_body_shift > 1e-6:
        raise RuntimeError("Face key is not visible in evaluation or changed the body below the neck.")
except Exception:
    body.shape_key_remove(key)
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()
    raise

print(json.dumps({
    "mesh": body_name,
    "shape_key": key_name,
    "verified_control_rows": len(offsets),
    "evaluated_max_shift_mm": round(max_shift * 1000.0, 4),
    "evaluated_max_shift_below_neck_mm": round(max_body_shift * 1000.0, 4),
}))