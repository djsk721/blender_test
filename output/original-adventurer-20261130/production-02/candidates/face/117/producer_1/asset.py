from hashlib import sha256
from pathlib import Path

checkpoint_digest = "4597360162562b1f64480185655c431cede895d8871fee514cdcefad1af3935c"
controls_digest = "3056b15319cd99bff4aacab14228ec0ebd21df24b94283b9cfb5cd9383e9314c"
key_name = "Tarin_ConformalOrbitalTissueAndCheekPlanes"

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def verify_file(path, expected):
    digest = sha256()
    with path.open(mode="rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    require(digest.hexdigest() == expected, f"SHA-256 mismatch: {path}")

def finite_row(row, width):
    return isinstance(row, list) and len(row) == width and all(
        type(value) in (int, float) and math.isfinite(value) for value in row
    )

def indexed_rows(rows, vertex_count):
    result = {}
    if isinstance(rows, dict):
        entries = ((int(index), delta) for index, delta in rows.items())
    else:
        def decode(row):
            if isinstance(row, dict):
                index = row.get("vertex_index", row.get("index", row.get("vertex", row.get("i"))))
                delta = next((row[field] for field in (
                    "delta_world_um", "world_delta_um", "world_xyz_um", "delta_um", "delta"
                ) if field in row), None)
                if delta is None and all(field in row for field in ("dx", "dy", "dz")):
                    delta = [row[field] for field in ("dx", "dy", "dz")]
                return index, delta
            if len(row) == 2:
                return row[0], row[1]
            require(len(row) == 4, "Invalid indexed sculpt row")
            return row[0], row[1:]
        entries = (decode(row) for row in rows)
    for index, delta in entries:
        require(type(index) is int and 0 <= index < vertex_count and index not in result,
                f"Invalid or repeated sculpt vertex: {index}")
        require(isinstance(delta, list) and len(delta) == 3 and all(type(v) is int for v in delta),
                f"Expected signed integer XYZ micrometres at sculpt vertex {index}")
        result[index] = delta
    require(len(result) == 331, "Expected 331 unique sculpt controls")
    return result

require(bool(bpy.data.filepath), "A saved ckpt_128 checkpoint is required")
checkpoint = Path(bpy.data.filepath).resolve()
verify_file(path=checkpoint, expected=checkpoint_digest)
controls = checkpoint.parents[2] / "face-native-c128-conformal-lids-and-hairline-controls.json"
payload = controls.read_bytes()
require(sha256(payload).hexdigest() == controls_digest, f"SHA-256 mismatch: {controls}")
data = json.loads(payload.decode("utf-8"))

body = scene.objects.get("SM_BaseBody")
scalp = scene.objects.get("SM_Hair_CroppedScalp")
for obj in (body, scalp):
    require(obj is not None and obj.type == "MESH" and obj.mode == "OBJECT",
            "Both scoped meshes must exist in Object Mode")
source = scalp.data
keys = body.data.shape_keys
head = body.vertex_groups.get("ANAT_Head")
require(head is not None and keys is not None and keys.use_relative,
        "The original head group and relative body keys are required")
basis = keys.reference_key
require(basis is not None and keys.key_blocks.get(key_name) is None,
        "Missing Basis or correction already present")
require(not body.show_only_shape_key, "Body must show its evaluated shape-key mix")
active_key = body.active_shape_key_index
source_uv = source.uv_layers.active
require(source_uv is not None, "Cropped scalp must have an active source UV map")
uv_name = source_uv.name

table = data[scalp.name]
vertices = table["vertices_local_m"]
faces = table["polygons"]
uvs = table["loop_uv"]
mapping = table["nearest_previous_vertices"]
require(len(vertices) == 5954 and all(finite_row(row, 3) for row in vertices),
        "Invalid scalp vertex table")
require(len(faces) == 6048 and all(
    isinstance(face, list) and len(face) >= 3 and len(set(face)) == len(face)
    and all(type(i) is int and 0 <= i < len(vertices) for i in face) for face in faces
), "Invalid scalp polygon table")
require(len(uvs) == sum(map(len, faces)) == 24000 and all(finite_row(row, 2) for row in uvs),
        "Invalid scalp loop UV table")
require(len(mapping) == len(vertices) and all(
    type(i) is int and 0 <= i < len(source.vertices) for i in mapping
), "Invalid scalp weight-transfer table")
rows = indexed_rows(rows=data[body.name][key_name], vertex_count=len(body.data.vertices))
inverse = body.matrix_world.to_3x3().inverted()
deltas = {i: inverse @ (Vector(delta) * 1e-6) for i, delta in rows.items()}

materials = list(source.materials)
slots = [(slot.link, slot.material) for slot in scalp.material_slots]
material_indices = {poly.material_index for poly in source.polygons}
require(len(material_indices) == 1, "No face-material remap is supplied for a multi-material scalp")
material_index = next(iter(material_indices))
group_defs = [{"name": group.name, "lock": group.lock_weight} for group in scalp.vertex_groups]
active_group = scalp.vertex_groups.active_index
weights = [
    tuple((entry.group, entry.weight) for entry in vertex.groups)
    for vertex in source.vertices
]
batches = {}
for index, previous in enumerate(mapping):
    for group_index, weight in weights[previous]:
        batches.setdefault((group_index, weight), []).append(index)

def restore_slots(obj, definitions):
    require(len(obj.material_slots) == len(definitions), "Material slot count changed")
    for slot, (link, material) in zip(obj.material_slots, definitions):
        if slot.link != link:
            slot.link = link
        if slot.material != material:
            slot.material = material

def mesh_counts(mesh):
    return {"vertices": len(mesh.vertices), "polygons": len(mesh.polygons),
            "triangles": sum(poly.loop_total - 2 for poly in mesh.polygons)}

bpy.context.view_layer.update()
before = bt.evaluated_world_vertices(obj=body)
inventory = {obj.name: obj.as_pointer() for obj in scene.objects if obj.type == "MESH"}
source_counts = mesh_counts(mesh=source)
source_fake_user = source.use_fake_user
new_mesh = None
new_key = None
try:
    new_mesh = bpy.data.meshes.new(name=f"{source.name}_ConformalHairline")
    new_mesh.from_pydata(vertices=vertices, edges=[], faces=faces)
    require(not new_mesh.validate(verbose=False, clean_customdata=False),
            "Scalp table did not create valid topology")
    require(len(new_mesh.loops) == len(uvs) and all(
        tuple(poly.vertices) == tuple(face) for poly, face in zip(new_mesh.polygons, faces)
    ) and len(new_mesh.polygons) == len(faces), "Scalp loop order changed during construction")
    for material in materials:
        new_mesh.materials.append(material)
    new_mesh.polygons.foreach_set("material_index", [material_index] * len(faces))
    new_mesh.polygons.foreach_set("use_smooth", [True] * len(faces))
    uv = new_mesh.uv_layers.new(name=uv_name, do_init=False)
    uv.uv.foreach_set("vector", [value for pair in uvs for value in pair])
    new_mesh.uv_layers.active = uv
    uv.active_render = True
    new_mesh.update(calc_edges=True)

    source.use_fake_user = True
    scalp.data = new_mesh
    restore_slots(obj=scalp, definitions=slots)
    if not len(scalp.vertex_groups):
        for definition in group_defs:
            scalp.vertex_groups.new(name=definition["name"])
    require([g.name for g in scalp.vertex_groups] == [g["name"] for g in group_defs],
            "Scalp vertex-group indices changed")
    for group in scalp.vertex_groups:
        group.lock_weight = False
    try:
        for (group_index, weight), indices in batches.items():
            scalp.vertex_groups[group_index].add(index=indices, weight=weight, type="REPLACE")
    finally:
        for group, definition in zip(scalp.vertex_groups, group_defs):
            group.lock_weight = definition["lock"]
    if group_defs:
        scalp.vertex_groups.active_index = active_group
    for vertex, previous in zip(new_mesh.vertices, mapping):
        actual = {entry.group: entry.weight for entry in vertex.groups}
        require(actual == dict(weights[previous]), f"Weight transfer mismatch at {vertex.index}")

    new_key = body.shape_key_add(name=key_name, from_mix=False)
    require(new_key.name == key_name, "Could not create the exact correction key")
    new_key.relative_key = basis
    zero = Vector((0.0, 0.0, 0.0))
    for i, point in enumerate(new_key.data):
        point.co = new_key.relative_key.data[i].co + deltas.get(i, zero)
    new_key.value = 1.0
    body.active_shape_key_index = active_key

    bpy.context.view_layer.update()
    after = bt.evaluated_world_vertices(obj=body)
    require(len(after) == len(before) and len(after) > 0, "Body topology changed")
    shifts = [(b - a).length for a, b in zip(before, after)]
    require(all(math.isfinite(shift) for shift in shifts), "Invalid evaluated body coordinates")
    outside_max = max((s for a, s in zip(before, shifts) if a.z < 1.49), default=0.0)
    require(outside_max <= 1e-6, "Body moved outside the face and upper neck")
    require(max(shifts) > 1e-6, "Correction is not visible in evaluated geometry")
    require(inventory == {obj.name: obj.as_pointer() for obj in scene.objects if obj.type == "MESH"},
            "Mesh-object inventory changed")
    scalp_eval = scalp.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    evaluated_counts = mesh_counts(mesh=scalp_eval)
    require(evaluated_counts["polygons"] > 0 and len(scalp_eval.uv_layers) > 0,
            "Evaluated scalp is missing geometry or UVs")
except Exception:
    if new_key is not None:
        body.shape_key_remove(new_key)
        body.active_shape_key_index = active_key
    if new_mesh is not None and scalp.data == new_mesh:
        scalp.data = source
        restore_slots(obj=scalp, definitions=slots)
        if group_defs:
            scalp.vertex_groups.active_index = active_group
    source.use_fake_user = source_fake_user
    if new_mesh is not None and new_mesh.users == 0:
        bpy.data.meshes.remove(new_mesh)
    bpy.context.view_layer.update()
    raise

print(json.dumps({
    "stage": "Phase 2 - Facial structure",
    "checkpoint_sha256": checkpoint_digest,
    "controls_sha256": controls_digest,
    "scalp_source_before": source_counts,
    "scalp_source_after": mesh_counts(mesh=new_mesh),
    "scalp_evaluated_after": evaluated_counts,
    "relative_sculpt_controls": len(deltas),
    "sculpt_strength": new_key.value,
    "max_evaluated_displacement_m": round(max(shifts), 7),
    "max_nonfacial_displacement_m": round(outside_max, 7),
    "protected_mesh_inventory": len(inventory),
}))