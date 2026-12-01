from hashlib import sha256
from pathlib import Path
from mathutils.bvhtree import BVHTree

key_name = "Tarin_DeeperOpticalSeatAndGuardedLipPlane"
body_name = "SM_BaseBody"
eye_names = ("SM_Eye_Seated_L", "SM_Eye_Seated_R")
names = (body_name, *eye_names)
seat = Vector((0.0, 0.002, 0.0))
eps = 0.000003

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

require(bool(bpy.data.filepath), "Load the original ckpt_134 before replay.")
checkpoint = Path(bpy.data.filepath).resolve(strict=True)
require(
    sha256(checkpoint.read_bytes()).hexdigest() ==
    "c2f1642176f7ba22bce5083ee6e56348b8a5f30d9ab2ccf9d18da1ed97779398",
    f"Original ckpt_134 SHA-256 mismatch: {checkpoint}",
)
control_path = checkpoint.parents[2] / "face-native-c134-deeper-optics-and-guarded-mouth-controls.json"
raw = control_path.read_bytes()
require(
    sha256(raw).hexdigest() ==
    "bed8b3d429f30b2a5afa667044a0ec382274c09f2e5bd8acbc1e1628aab1d36a",
    f"Facial control SHA-256 mismatch: {control_path}",
)
doc = json.loads(raw)

objects = {name: scene.objects.get(name) for name in names}
require(all(obj is not None and obj.type == "MESH" for obj in objects.values()), "Scoped meshes missing.")
body = objects[body_name]
keys = body.data.shape_keys
require(keys is not None and keys.use_relative, "Expected the checkpoint's relative shape keys.")
basis = keys.reference_key
require(basis is not None and basis.name == "Basis", "Expected the original Basis.")
require(keys.key_blocks.get(key_name) is None, "The facial replay key already exists.")
table = doc[body_name][key_name]
require(isinstance(table, dict) and len(table) == 2439, "Expected 2439 indexed body controls.")

bpy.context.view_layer.update()
inverse_linear = body.matrix_world.to_3x3().inverted()
deltas = {}
for index_text, xyz_um in table.items():
    index = int(index_text)
    require(0 <= index < len(basis.data) and index not in deltas, f"Invalid source index: {index_text}")
    require(
        len(xyz_um) == 3 and all(type(v) in (int, float) and math.isfinite(v) for v in xyz_um),
        f"Invalid world-space control at {index}",
    )
    deltas[index] = inverse_linear @ Vector(tuple(v * 1e-6 for v in xyz_um))

def matrix_error(a, b):
    return max(abs(a[r][c] - b[r][c]) for r in range(4) for c in range(4))

old_eye = {name: objects[name].matrix_world.copy() for name in eye_names}
targets = {}
for name in eye_names:
    rows = doc["eye_world_matrices"][name]
    require(len(rows) == 4 and all(len(row) == 4 for row in rows), f"Invalid world matrix for {name}")
    require(all(math.isfinite(v) for row in rows for v in row), f"Nonfinite world matrix for {name}")
    target = Matrix(rows)
    expected = old_eye[name].copy()
    expected.translation = expected.translation + seat
    require(matrix_error(target, expected) <= eps, f"Unexpected transform in the replay for {name}")
    targets[name] = target

def snapshot(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        world = evaluated.matrix_world.copy()
        return {
            "points": [world @ v.co for v in mesh.vertices],
            "faces": [tuple(p.vertices) for p in mesh.polygons],
            "source_tris": sum(len(p.vertices) - 2 for p in obj.data.polygons),
        }
    finally:
        evaluated.to_mesh_clear()

def inventory():
    return {obj.name: obj.data.as_pointer() for obj in scene.objects if obj.type == "MESH"}

def aperture_areas(samples):
    trees = {
        name: BVHTree.FromPolygons(data["points"], data["faces"])
        for name, data in samples.items()
    }
    up = Vector((0.0, 0.0, 1.0))
    views = {
        "front": (0.0, -1.0, 0.0),
        "right_quarter": (-1.0, -1.0, 0.0),
        "left_quarter": (1.0, -1.0, 0.0),
        "right_profile": (-1.0, 0.0, 0.0),
        "left_profile": (1.0, 0.0, 0.0),
    }
    areas = {}
    n = 44
    for view, axis in views.items():
        outward = Vector(axis).normalized()
        across = up.cross(outward).normalized()
        direction = -outward
        areas[view] = {}
        for name in eye_names:
            points = samples[name]["points"]
            xs = [p.dot(across) for p in points]
            zs = [p.z for p in points]
            dx = (max(xs) - min(xs)) / n
            dz = (max(zs) - min(zs)) / n
            plane = outward * (max(p.dot(outward) for p in points) + 0.30)
            x0, z0 = min(xs), min(zs)
            hits = 0
            for i in range(n):
                start = plane + across * (x0 + (i + 0.5) * dx)
                for j in range(n):
                    origin = start + up * (z0 + (j + 0.5) * dz)
                    _, _, _, eye_depth = trees[name].ray_cast(origin, direction, 0.8)
                    if eye_depth is not None:
                        _, _, _, skin_depth = trees[body_name].ray_cast(origin, direction, 0.8)
                        hits += skin_depth is None or eye_depth < skin_depth
            areas[view][name] = round(hits * dx * dz * 1e6, 2)
    return areas

original_inventory = inventory()
before = {name: snapshot(obj=obj) for name, obj in objects.items()}
active_index = body.active_shape_key_index
key = None
try:
    key = body.shape_key_add(name=key_name, from_mix=False)
    key.relative_key = basis
    zero = Vector((0.0, 0.0, 0.0))
    for i, point in enumerate(key.data):
        point.co = key.relative_key.data[i].co + deltas.get(i, zero)
    key.value = 1.0
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()

    for name in eye_names:
        objects[name].matrix_world = targets[name]
    bpy.context.view_layer.update()

    after = {name: snapshot(obj=obj) for name, obj in objects.items()}
    require(inventory() == original_inventory, "Mesh inventory changed.")
    for name in names:
        a, b = before[name], after[name]
        require(
            a["source_tris"] == b["source_tris"] and a["faces"] == b["faces"]
            and len(a["points"]) == len(b["points"]),
            f"Topology changed on {name}",
        )
    body_pairs = list(zip(before[body_name]["points"], after[body_name]["points"]))
    outside_max = max(
        ((q - p).length for p, q in body_pairs if p.z < 1.445 or abs(p.x) > 0.125),
        default=0.0,
    )
    largest_move = max((q - p).length for p, q in body_pairs)
    require(outside_max <= eps, f"Approved body moved outside the facial envelope: {outside_max:.8f} m")
    require(largest_move > 0.00001, "Facial key did not affect the evaluated skin.")
    for name in eye_names:
        require(matrix_error(objects[name].matrix_world, targets[name]) <= eps, f"World matrix did not settle on {name}")
        globe_error = max(
            (q - p - seat).length for p, q in zip(before[name]["points"], after[name]["points"])
        )
        require(globe_error <= eps, f"{name} changed by more than the intended globe translation.")
except Exception:
    if key is not None:
        body.shape_key_remove(key)
        body.active_shape_key_index = active_index
    for name in eye_names:
        objects[name].matrix_world = old_eye[name]
    bpy.context.view_layer.update()
    raise

LANDMARKS = {}
for name in eye_names:
    points = after[name]["points"]
    LANDMARKS[f"{name}_bounds_center"] = tuple(
        (min(p[i] for p in points) + max(p[i] for p in points)) * 0.5 for i in range(3)
    )

print(json.dumps({
    "facial_key": key_name,
    "source_controls": len(deltas),
    "outside_face_max_m": outside_max,
    "max_evaluated_skin_delta_m": largest_move,
    "triangle_counts": {
        name: {
            "source": data["source_tris"],
            "evaluated": sum(len(face) - 2 for face in data["faces"]),
        }
        for name, data in after.items()
    },
    "projected_globe_exposure_mm2": {
        "before": aperture_areas(samples=before),
        "after": aperture_areas(samples=after),
    },
}, sort_keys=True))