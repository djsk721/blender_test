from hashlib import sha256
from pathlib import Path

body_name = "SM_BaseBody"
key_name = "Tarin_TaperedLowerLidsAndClearerFacialPlanes"
control_name = "face-native-c141-tapered-lids-and-original-contour-controls.json"
control_sha = "7e5812bb795cc2c76c231373090da2f95bad50401da9675d9d8b29f35b6818bb"
row_count = 1282

def read_xyz(value):
    if isinstance(value, dict):
        for fields in (
            ("x", "y", "z"), ("dx", "dy", "dz"),
            ("x_um", "y_um", "z_um"), ("dx_um", "dy_um", "dz_um"),
        ):
            if all(field in value for field in fields):
                return read_xyz(value=[value[field] for field in fields])
        vectors = [
            item for item in value.values()
            if isinstance(item, list) and len(item) == 3
        ]
        if len(vectors) == 1:
            return read_xyz(value=vectors[0])
    if isinstance(value, list) and len(value) == 3 and all(
        type(component) in (float, int) and math.isfinite(component)
        for component in value
    ):
        return value
    raise ValueError("Expected a signed XYZ micrometre vector")

def read_id(value):
    if type(value) is int or (isinstance(value, str) and value.isdecimal()):
        return int(value)
    raise ValueError("Expected an integer vertex ID")

def read_row(row):
    if isinstance(row, list) and len(row) in (2, 4):
        xyz = row[1] if len(row) == 2 else row[1:]
        return {"id": read_id(value=row[0]), "world_um": read_xyz(value=xyz)}
    if isinstance(row, dict):
        id_fields = ("vertex_id", "vertex_index", "index", "id", "vid", "vi", "vertex", "v", "i")
        field = next((field for field in id_fields if field in row), None)
        if field is not None:
            return {"id": read_id(value=row[field]), "world_um": read_xyz(value=row)}
    raise ValueError("Expected a vertex ID and its world-space displacement")

def find_tables(node):
    if isinstance(node, dict):
        if len(node) == row_count and all(field.isdecimal() for field in node):
            yield [
                {"id": read_id(value=field), "world_um": read_xyz(value=value)}
                for field, value in node.items()
            ]
        else:
            for child in node.values():
                yield from find_tables(node=child)
    elif isinstance(node, list):
        if len(node) == row_count:
            try:
                rows = [read_row(row=row) for row in node]
            except ValueError:
                pass
            else:
                yield rows
                return
        for child in node:
            yield from find_tables(node=child)

def mesh_signature(mesh):
    return {
        "vertices": len(mesh.vertices),
        "edges": len(mesh.edges),
        "faces": len(mesh.polygons),
        "quads": sum(poly.loop_total == 4 for poly in mesh.polygons),
        "triangles": sum(poly.loop_total - 2 for poly in mesh.polygons),
        "uv_layers": tuple(layer.name for layer in mesh.uv_layers),
    }

def evaluated_snapshot(obj):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        world = evaluated.matrix_world.copy()
        points = [world @ v.co for v in mesh.vertices]
        return points, mesh_signature(mesh)
    finally:
        evaluated.to_mesh_clear()

def inventory():
    return {
        obj.name: (obj.as_pointer(), obj.data.as_pointer())
        for obj in scene.objects if obj.type == "MESH"
    }

if not bpy.data.filepath:
    raise RuntimeError("The active Blender file must be the staged ckpt_141 working candidate")
control_path = Path(bpy.data.filepath).resolve().parents[2] / control_name
payload = control_path.read_bytes()
if sha256(payload).hexdigest() != control_sha:
    raise RuntimeError(f"SHA-256 mismatch for {control_path}")
control = json.loads(payload)[body_name]
tables = list(find_tables(node=control.get(key_name, control) if isinstance(control, dict) else control))
if len(tables) != 1:
    raise RuntimeError(f"Expected exactly one {row_count}-row vertex control table")

body = scene.objects.get(body_name)
if body is None or body.type != "MESH" or body.mode != "OBJECT":
    raise RuntimeError(f"Expected {body_name} in Object Mode")
keys = body.data.shape_keys
if keys is None or not keys.use_relative or keys.reference_key is None or key_name in keys.key_blocks:
    raise RuntimeError("Expected the original relative Basis without the correction key")
if body.vertex_groups.get("ANAT_Head") is None:
    raise RuntimeError("Missing the accepted anatomical head group")
if any(obj != body and obj.type == "MESH" and obj.data == body.data for obj in bpy.data.objects):
    raise RuntimeError("The body datablock is shared; correction would not be isolated")

basis = keys.reference_key
source_before = mesh_signature(mesh=body.data)
mesh_inventory = inventory()
bpy.context.view_layer.update()
before, evaluated_before = evaluated_snapshot(obj=body)
world_linear = body.matrix_world.to_3x3()
local_linear = world_linear.inverted()
world_offsets = {
    row["id"]: Vector([component * 1.0e-6 for component in row["world_um"]])
    for row in tables[0]
}
if len(world_offsets) != row_count or any(i < 0 or i >= len(basis.data) for i in world_offsets):
    raise RuntimeError("The vertex IDs do not match the staged Basis")
local_offsets = {i: local_linear @ offset for i, offset in world_offsets.items()}
zero = Vector((0.0, 0.0, 0.0))
key = body.shape_key_add(name=key_name, from_mix=False)
try:
    key.relative_key = basis
    for i, point in enumerate(key.data):
        point.co = key.relative_key.data[i].co + local_offsets.get(i, zero)
    offset_error = max(
        (world_linear @ (key.data[i].co - basis.data[i].co) - offset).length
        for i, offset in world_offsets.items()
    )
    if offset_error > 0.5e-6:
        raise RuntimeError("Stored displacements do not reproduce the verified controls")

    key.value = 1.0
    body.update_tag()
    bpy.context.view_layer.update()
    after, evaluated_after = evaluated_snapshot(obj=body)
    if inventory() != mesh_inventory or mesh_signature(mesh=body.data) != source_before:
        raise RuntimeError("The mesh inventory or body source topology changed")
    if evaluated_before != evaluated_after:
        raise RuntimeError("The evaluated body topology changed")

    displacement = [(b - a).length for a, b in zip(before, after)]
    off_region = max((d for p, d in zip(before, displacement) if p.z < 1.47), default=0.0)
    changed_heights = [p.z for p, d in zip(before, displacement) if d > 1e-6]
    if off_region > 1e-6 or not changed_heights:
        raise RuntimeError("The evaluated correction was absent or extended into the accepted body")
except Exception:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
    raise

print(json.dumps({
    "object": body_name,
    "shape_key": key_name,
    "relative_to": basis.name,
    "value": key.value,
    "control_sha256": control_sha,
    "controlled_vertices": len(world_offsets),
    "max_control_error_um": round(offset_error * 1e6, 4),
    "evaluated_changed_vertices": len(changed_heights),
    "evaluated_changed_z_m": [round(min(changed_heights), 6), round(max(changed_heights), 6)],
    "max_evaluated_delta_below_1_47m_um": round(off_region * 1e6, 4),
    "body_source_triangles": source_before["triangles"],
    "body_evaluated_triangles": evaluated_after["triangles"],
    "mesh_objects_preserved": len(mesh_inventory),
}, sort_keys=True))