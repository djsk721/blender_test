from hashlib import sha256
from pathlib import Path

KEY_NAME = "Tarin_RebuiltEyeContourAndSquaredChin"
CHECKPOINT_SHA = "1c0ced69c1a172fd4d9ef221b9f92e2fee7929a75ec46258b2e375439275e762"
CONTROLS_SHA = "f32124be9ed8be608411752031ff8e9da043160c96d9c8c56ff7311025f8e77e"
CONTROLS_NAME = "face-native-c143-rebuilt-eye-shape-and-square-chin-controls.json"
EPSILON_M = 5e-7

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def digest(path):
    checksum = sha256()
    with path.open(mode="rb") as stream:
        for chunk in iter(lambda: stream.read(1048576), b""):
            checksum.update(chunk)
    return checksum.hexdigest()

def sample_body(obj, include_triangles=False):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        world = evaluated.matrix_world.copy()
        mesh.calc_loop_triangles()
        return {
            "vertices": [world @ v.co for v in mesh.vertices],
            "edges": len(mesh.edges),
            "polygons": len(mesh.polygons),
            "triangles": len(mesh.loop_triangles),
            "tri_indices": [tuple(t.vertices) for t in mesh.loop_triangles] if include_triangles else [],
        }
    finally:
        evaluated.to_mesh_clear()

def sample_eyes(eye_objects):
    return {obj.name: bt.evaluated_world_vertices(obj=obj) for obj in eye_objects}

def triangle_normal(vertices, indices):
    a, b, c = (vertices[index] for index in indices)
    return (b - a).cross(c - a)

require(bool(bpy.data.filepath), "No loaded checkpoint.")
checkpoint = Path(bpy.data.filepath).resolve()
require(digest(path=checkpoint) == CHECKPOINT_SHA, "Loaded file does not match ckpt_143.")
controls = (checkpoint.parents[2] / CONTROLS_NAME).read_bytes()
require(sha256(controls).hexdigest() == CONTROLS_SHA, "Facial control checksum mismatch.")
table = json.loads(controls)["SM_BaseBody"][KEY_NAME]
require(isinstance(table, dict) and len(table) == 1841, "Unexpected facial control count.")

body = scene.objects.get("SM_BaseBody")
require(body is not None and body.type == "MESH", "Continuous body is missing.")
require(body.vertex_groups.get("ANAT_Head") is not None, "ANAT_Head is missing.")
mesh = body.data
keys = mesh.shape_keys
require(keys is not None and keys.use_relative, "Expected the checkpoint's relative shape keys.")
require(keys.key_blocks.get(KEY_NAME) is None, "Facial correction already exists.")
require(not body.show_only_shape_key, "The checkpoint is isolating a single shape key.")
basis = keys.reference_key
require(basis is not None and len(basis.data) == len(mesh.vertices), "Invalid reference key.")
bpy.context.view_layer.update()
world_linear = body.matrix_world.to_3x3()
world_to_local = world_linear.inverted()

world_offsets = {}
local_offsets = {}
for vertex_id, xyz in table.items():
    index = int(vertex_id)
    require(0 <= index < len(basis.data) and index not in local_offsets, "Invalid native vertex ID.")
    if isinstance(xyz, dict):
        xyz = [xyz[axis] for axis in ("x", "y", "z")]
    require(isinstance(xyz, list) and len(xyz) == 3, "Expected a WORLD XYZ offset.")
    require(all(type(component) is int for component in xyz), "Expected signed integer micrometres.")
    world_offsets[index] = Vector(xyz) * 1e-6
    local_offsets[index] = world_to_local @ world_offsets[index]

inventory = frozenset(obj.name for obj in scene.objects)
prior_keys = [(block.name, block.value, block.mute, block.relative_key.name) for block in keys.key_blocks]
active_index = body.active_shape_key_index
eye_objects = [obj for obj in scene.objects if obj.type == "MESH" and obj.name.startswith(("SM_Eye", "SM_Iris", "SM_Pupil"))]
before = sample_body(obj=body, include_triangles=True)
eyes_before = sample_eyes(eye_objects=eye_objects)
mesh.calc_loop_triangles()
source_triangles = len(mesh.loop_triangles)
new_key = body.shape_key_add(name=KEY_NAME, from_mix=False)

try:
    new_key.relative_key = basis
    reference = new_key.relative_key.data
    zero = Vector((0.0, 0.0, 0.0))
    for index, point in enumerate(new_key.data):
        point.co = reference[index].co + local_offsets.get(index, zero)
    offset_error = max(
        (world_linear @ (new_key.data[i].co - reference[i].co) - delta).length
        for i, delta in world_offsets.items()
    )
    require(offset_error <= EPSILON_M, "Stored world offsets exceed the precision tolerance.")
    new_key.value = 1.0
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()

    after = sample_body(obj=body)
    old_vertices = before["vertices"]
    new_vertices = after["vertices"]
    require(len(old_vertices) == len(new_vertices), "Evaluated vertex count changed.")
    for field in ("edges", "polygons", "triangles"):
        require(before[field] == after[field], f"Evaluated {field} count changed.")
    require(new_key.value == 1.0, "The new facial key did not stay active.")
    require(frozenset(obj.name for obj in scene.objects) == inventory, "Scene inventory changed.")
    require(
        [(b.name, b.value, b.mute, b.relative_key.name) for b in keys.key_blocks if b.name != KEY_NAME]
        == prior_keys,
        "An existing shape key changed."
    )

    movement = [(new - old).length for old, new in zip(old_vertices, new_vertices)]
    outside_drift = max((d for p, d in zip(old_vertices, movement) if p.z < 1.48), default=0.0)
    require(outside_drift <= EPSILON_M, "Evaluated geometry moved below the upper neck.")
    require(max(movement, default=0.0) > EPSILON_M, "The facial key did not deform the evaluated mesh.")

    eyes_after = sample_eyes(eye_objects=eye_objects)
    eye_drift = {}
    for name, old in eyes_before.items():
        new = eyes_after[name]
        require(len(old) == len(new), f"Companion eye vertex count changed: {name}.")
        eye_drift[name] = max(((b - a).length for a, b in zip(old, new)), default=0.0)
        require(eye_drift[name] <= EPSILON_M, f"Companion eye moved: {name}.")

    collapsed = 0
    reversed_normals = 0
    for triangle in before["tri_indices"]:
        if not any(movement[i] > EPSILON_M for i in triangle):
            continue
        old_normal = triangle_normal(vertices=old_vertices, indices=triangle)
        if old_normal.length <= 1e-12:
            continue
        new_normal = triangle_normal(vertices=new_vertices, indices=triangle)
        if new_normal.length <= 1e-12:
            collapsed += 1
        elif old_normal.dot(new_normal) <= 0.0:
            reversed_normals += 1
    require(collapsed == 0, "New collapse detected on the evaluated facial surface.")
except Exception:
    body.shape_key_remove(new_key)
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()
    raise

print(json.dumps({
    "object": body.name,
    "active_correction": KEY_NAME,
    "corrected_native_vertices": len(local_offsets),
    "source_triangles": source_triangles,
    "evaluated_triangles": after["triangles"],
    "largest_stored_offset_error_um": offset_error * 1e6,
    "largest_evaluated_displacement_mm": max(movement) * 1e3,
    "body_drift_below_upper_neck_um": outside_drift * 1e6,
    "companion_eye_drift_um": {name: drift * 1e6 for name, drift in eye_drift.items()},
    "new_collapsed_triangles": collapsed,
    "triangles_with_normal_turn_at_least_90_degrees": reversed_normals,
    "pending_harness_review": {"fixed_views": 9, "independent_reviews_requested": 3},
}, sort_keys=True))