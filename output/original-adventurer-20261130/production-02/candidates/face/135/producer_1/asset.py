from pathlib import Path
from hashlib import sha256

key_name = "Tarin_SeatedOrbitsAndShallowNasalRoot"
body_name = "SM_BaseBody"
eye_names = ("SM_Eye_Seated_L", "SM_Eye_Seated_R")
source = Path(bpy.data.filepath).resolve()
controls = source.parents[2] / "face-native-c146-seated-orbits-and-bridge-controls.json"
payload = controls.read_bytes()
digest = sha256(payload).hexdigest()
if digest != "bf8b920ff05ed6c08f27a0cd8794fef0c3460f529362020de21742671b9ed1a0":
    raise ValueError(f"Facial control checksum mismatch: {controls}")
doc = json.loads(payload)

body = scene.objects[body_name]
eyes = {name: scene.objects[name] for name in eye_names}
keys = body.data.shape_keys
if keys is None or not keys.use_relative or body.vertex_groups.get("ANAT_Head") is None:
    raise RuntimeError("Expected the continuous keyed Tarin body from ckpt_146")
if keys.key_blocks.get(key_name) is not None:
    raise RuntimeError(f"Expected the uncorrected checkpoint; {key_name} already exists")
basis = keys.reference_key
records = doc[body_name][key_name]
if len(records) != 1432:
    raise ValueError("Expected 1432 native facial offsets")

bpy.context.view_layer.update()
world_to_local = body.matrix_world.to_3x3().inverted()
offsets = {}
for vertex_id, xyz_um in records.items():
    index = int(vertex_id)
    if not 0 <= index < len(basis.data) or index in offsets:
        raise ValueError(f"Invalid native vertex ID: {vertex_id}")
    if len(xyz_um) != 3 or not all(math.isfinite(value) for value in xyz_um):
        raise ValueError(f"Invalid world offset at vertex {vertex_id}")
    offsets[index] = world_to_local @ (Vector(xyz_um) * 1e-6)

targets = {name: Matrix(doc["eye_world_matrices"][name]) for name in eye_names}
for name, matrix in targets.items():
    if len(matrix) != 4 or any(len(row) != 4 for row in matrix):
        raise ValueError(f"Expected a full 4×4 world matrix for {name}")
    if not all(math.isfinite(value) for row in matrix for value in row):
        raise ValueError(f"Nonfinite world matrix for {name}")

def snapshot(*, obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    world = evaluated.matrix_world.copy()
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        return {
            "points": [world @ vertex.co for vertex in mesh.vertices],
            "faces": tuple(tuple(poly.vertices) for poly in mesh.polygons),
            "triangles": tuple(tuple(tri.vertices) for tri in mesh.loop_triangles),
            "matrix": world,
        }
    finally:
        evaluated.to_mesh_clear()

objects = {body_name: body, **eyes}
inventory = set(scene.objects.keys())
before = {name: snapshot(obj=obj) for name, obj in objects.items()}
active_index = body.active_shape_key_index
old_eye_matrices = {name: obj.matrix_world.copy() for name, obj in eyes.items()}
key = body.shape_key_add(name=key_name, from_mix=False)
try:
    key.relative_key = basis
    for index, point in enumerate(key.data):
        base = basis.data[index].co
        point.co = base + offsets[index] if index in offsets else base
    key.value = 1.0
    body.active_shape_key_index = active_index
    for name, eye in eyes.items():
        eye.matrix_world = targets[name]
    bpy.context.view_layer.update()

    after = {name: snapshot(obj=obj) for name, obj in objects.items()}
    if inventory != set(scene.objects.keys()):
        raise RuntimeError("Scene object inventory changed")
    for name in objects:
        if before[name]["faces"] != after[name]["faces"] or len(before[name]["points"]) != len(after[name]["points"]):
            raise RuntimeError(f"Evaluated topology changed on {name}")

    p0, p1 = before[body_name]["points"], after[body_name]["points"]
    outside = max(((b - a).length for a, b in zip(p0, p1) if a.z < 1.50), default=0.0)
    if outside > 1e-6:
        raise RuntimeError(f"Body moved below the upper-neck check plane: {outside:.8f} m")

    eye_shifts = {}
    for name in eye_names:
        actual = after[name]["matrix"]
        target = targets[name]
        error = max(abs(actual[r][c] - target[r][c]) for r in range(4) for c in range(4))
        shift = actual.translation - before[name]["matrix"].translation
        residual = max(((b - a - shift).length for a, b in zip(before[name]["points"], after[name]["points"])), default=0.0)
        if error > 2e-6 or residual > 2e-6:
            raise RuntimeError(f"Verified rigid eye placement failed on {name}")
        eye_shifts[name] = [round(value * 1000.0, 6) for value in shift]
except Exception:
    for name, eye in eyes.items():
        eye.matrix_world = old_eye_matrices[name]
    body.shape_key_remove(key)
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()
    raise

collapsed = 0
normal_reversals = 0
for i, j, k in before[body_name]["triangles"]:
    n0 = (p0[j] - p0[i]).cross(p0[k] - p0[i])
    n1 = (p1[j] - p1[i]).cross(p1[k] - p1[i])
    if n0.length > 1e-11:
        collapsed += int(n1.length <= 1e-11)
        normal_reversals += int(n0.dot(n1) < 0.0)

print(json.dumps({
    "phase": PHASE,
    "source": source.name,
    "control_sha256": digest,
    "shape_key": key_name,
    "native_offset_count": len(offsets),
    "eye_world_shift_mm": eye_shifts,
    "max_body_shift_below_1_50m_mm": outside * 1000.0,
    "body_evaluated_triangles": len(after[body_name]["triangles"]),
    "new_near_zero_area_triangles": collapsed,
    "triangle_normal_reversals": normal_reversals,
    "evaluated_topology_preserved": True,
    "scene_object_inventory_preserved": True,
}, sort_keys=True))