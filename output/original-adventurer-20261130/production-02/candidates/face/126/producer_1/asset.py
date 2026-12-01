from hashlib import sha256
from pathlib import Path
from mathutils.bvhtree import BVHTree

KEY = "Tarin_AlmondCanthiAndSculptedTarsalRoll"
BODY = "SM_BaseBody"
EYES = ("SM_Eye_Seated_L", "SM_Eye_Seated_R")
BLEND_HASH = "c2f1642176f7ba22bce5083ee6e56348b8a5f30d9ab2ccf9d18da1ed97779398"
PATCH_HASH = "eaad0655c76615c232cf81d88de5c2ef33eb4a0163f5de425a38ca5f9acb4595"

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def file_digest(path):
    digest = sha256()
    with path.open(mode="rb") as handle:
        for chunk in iter(lambda: handle.read(1048576), b""):
            digest.update(chunk)
    return digest.hexdigest()

def snapshot(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        world = evaluated.matrix_world.copy()
        mesh.calc_loop_triangles()
        vertices = [world @ v.co for v in mesh.vertices]
        faces = tuple(tuple(p.vertices) for p in mesh.polygons)
        triangles = [tuple(t.vertices) for t in mesh.loop_triangles]
        return {
            "vertices": vertices,
            "faces": faces,
            "triangles": len(triangles),
            "quads": sum(len(face) == 4 for face in faces),
            "bvh": BVHTree.FromPolygons(vertices, triangles, all_triangles=True),
        }
    finally:
        evaluated.to_mesh_clear()

def bounds_center(vertices):
    return Vector(tuple(
        0.5 * (min(p[i] for p in vertices) + max(p[i] for p in vertices))
        for i in range(3)
    ))

def visible_samples(skin, globe, facing):
    vertices = globe["vertices"]
    center = bounds_center(vertices=vertices)
    span = max((p - center).length for p in vertices)
    up = Vector((0.0, 0.0, 1.0))
    lateral = up.cross(facing).normalized()
    eye = globe["bvh"]
    body_surface = skin["bvh"]
    origin = center + facing * 0.30
    direction = -facing
    visible = 0
    for row in range(41):
        line = origin + up * ((row - 20) * span / 20.0)
        for col in range(41):
            point = line + lateral * ((col - 20) * span / 20.0)
            _, _, _, eye_depth = eye.ray_cast(point, direction, 0.60)
            if eye_depth is not None:
                _, _, _, body_depth = body_surface.ray_cast(point, direction, 0.60)
                visible += body_depth is None or eye_depth < body_depth
    return visible

require(bool(bpy.data.filepath), "Phase 2 requires the loaded ckpt_134 checkpoint.")
blend_path = Path(bpy.data.filepath).resolve()
require(file_digest(path=blend_path) == BLEND_HASH, f"Checkpoint SHA-256 mismatch: {blend_path}")
patch_path = blend_path.parents[2] / "face-native-c134-almond-eye-contour-and-sealed-mouth-controls.json"
payload = patch_path.read_bytes()
require(sha256(payload).hexdigest() == PATCH_HASH, f"Facial control SHA-256 mismatch: {patch_path}")
doc = json.loads(payload)

body = scene.objects[BODY]
eyes = {name: scene.objects[name] for name in EYES}
keys = body.data.shape_keys
basis = keys.reference_key if keys else None
require(basis is not None and basis.name == "Basis" and keys.use_relative,
        "The continuous body must have its original relative Basis.")
require(keys.key_blocks.get(KEY) is None, f"Facial control already exists: {KEY}")
require(body.vertex_groups.get("ANAT_Head") is not None, "Missing ANAT_Head.")
require(not body.show_only_shape_key, "Disable shape-key isolation before applying the facial control.")

table = doc[BODY][KEY]
count = len(basis.data)
require(count == len(body.data.vertices) and len(table) == 2441, "Unexpected facial control dimensions.")
bpy.context.view_layer.update()
world_to_local = body.matrix_world.to_3x3().inverted()
deltas = {}
for raw_index, xyz in table.items():
    index = int(raw_index)
    require(0 <= index < count and index not in deltas, f"Invalid facial source index: {raw_index}")
    require(len(xyz) == 3 and all(math.isfinite(v) for v in xyz), f"Invalid delta at index {index}")
    deltas[index] = world_to_local @ (Vector(xyz) * 1e-6)

old_eye_matrices = {name: obj.matrix_world.copy() for name, obj in eyes.items()}
target_eye_matrices = {}
for name in EYES:
    rows = doc["eye_world_matrices"][name]
    require(len(rows) == 4 and all(len(row) == 4 for row in rows), f"Invalid globe matrix: {name}")
    require(all(math.isfinite(v) for row in rows for v in row), f"Nonfinite globe matrix: {name}")
    target_eye_matrices[name] = Matrix(rows)

inventory = set(scene.objects.keys())
prior_keys = {block.name: (block.value, block.mute) for block in keys.key_blocks}
active_index = body.active_shape_key_index
source_polys = tuple(tuple(p.vertices) for p in body.data.polygons)
source_triangles = sum(len(p) - 2 for p in source_polys)
before = {BODY: snapshot(obj=body)}
before.update({name: snapshot(obj=obj) for name, obj in eyes.items()})
key = None
LANDMARKS = {}
try:
    key = body.shape_key_add(name=KEY, from_mix=False)
    key.relative_key = basis
    zero = Vector((0.0, 0.0, 0.0))
    for i, point in enumerate(key.data):
        point.co = key.relative_key.data[i].co + deltas.get(i, zero)
    key.value = 1.0
    body.active_shape_key_index = active_index
    for name, obj in eyes.items():
        obj.matrix_world = target_eye_matrices[name]
    bpy.context.view_layer.update()

    after = {BODY: snapshot(obj=body)}
    after.update({name: snapshot(obj=obj) for name, obj in eyes.items()})
    require(set(scene.objects.keys()) == inventory, "Scene object inventory changed.")
    require(tuple(tuple(p.vertices) for p in body.data.polygons) == source_polys,
            "Continuous body source connectivity changed.")
    for name, state in prior_keys.items():
        block = keys.key_blocks[name]
        require((block.value, block.mute) == state, f"Prior shape key changed: {name}")
    for name, old in before.items():
        new = after[name]
        require(old["faces"] == new["faces"] and len(old["vertices"]) == len(new["vertices"]),
                f"Evaluated connectivity changed: {name}")

    old_body = before[BODY]["vertices"]
    new_body = after[BODY]["vertices"]
    outside = [(b - a).length for a, b in zip(old_body, new_body) if a.z < 1.47 or abs(a.x) > 0.125]
    require(bool(outside) and max(outside) <= 2e-6, "Evaluated body moved outside the face and upper neck.")

    shifts_mm = {}
    exposure = {}
    views = {
        "front": (0.0, -1.0, 0.0),
        "right_quarter": (-0.60, -0.80, 0.0),
        "left_quarter": (0.60, -0.80, 0.0),
        "right_profile": (-1.0, 0.0, 0.0),
        "left_profile": (1.0, 0.0, 0.0),
    }
    for name, obj in eyes.items():
        actual = obj.matrix_world
        target = target_eye_matrices[name]
        require(max(abs(actual[r][c] - target[r][c]) for r in range(4) for c in range(4)) < 2e-6,
                f"Evaluated globe matrix differs from the tested matrix: {name}")
        center0 = bounds_center(vertices=before[name]["vertices"])
        center1 = bounds_center(vertices=after[name]["vertices"])
        shifts_mm[name] = list((center1 - center0) * 1000.0)
        LANDMARKS["globe_center_" + name[-1]] = tuple(center1)
        exposure[name] = {}
        for view, axis in views.items():
            facing = Vector(axis).normalized()
            exposure[name][view] = {
                "before": visible_samples(skin=before[BODY], globe=before[name], facing=facing),
                "after": visible_samples(skin=after[BODY], globe=after[name], facing=facing),
            }
except Exception:
    if key is not None:
        body.shape_key_remove(key)
    body.active_shape_key_index = active_index
    for name, obj in eyes.items():
        obj.matrix_world = old_eye_matrices[name]
    bpy.context.view_layer.update()
    raise

print(json.dumps({
    "stage": "Phase 2 - Facial structure",
    "control": KEY,
    "source_control_indices": len(deltas),
    "body_source_triangles": source_triangles,
    "body_evaluated_triangles": after[BODY]["triangles"],
    "body_evaluated_quads": after[BODY]["quads"],
    "outside_region_max_delta_m": max(outside),
    "globe_center_shifts_world_mm": shifts_mm,
    "skin_occlusion_ray_samples": exposure,
    "visual_review": "Pending fixed harness renders and independent review."
}, sort_keys=True))