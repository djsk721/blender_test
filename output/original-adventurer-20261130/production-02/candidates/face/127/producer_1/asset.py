from hashlib import sha256
from pathlib import Path
from mathutils.kdtree import KDTree

def file_sha256(*, path):
    digest = sha256()
    with path.open(mode="rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def inventory(*, target_scene):
    return {obj.name: obj.as_pointer() for obj in target_scene.objects}

def key_state(*, obj):
    keys = obj.data.shape_keys
    return {
        key.name: {
            "value": key.value,
            "relative": key.relative_key.name if key.relative_key else None,
            "vertex_group": key.vertex_group,
            "mute": key.mute,
        }
        for key in keys.key_blocks
    } if keys else {}

def surface_delta(*, before, after):
    if not before or len(before) != len(after):
        raise RuntimeError("The evaluated vertex count below the upper neck changed.")
    tree = KDTree(len(before))
    for index, point in enumerate(before):
        tree.insert(point, index)
    tree.balance()
    return max(tree.find(point)[2] for point in after)

def triangle_counts(*, obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        return {
            "source": sum(len(poly.vertices) - 2 for poly in obj.data.polygons),
            "evaluated": sum(len(poly.vertices) - 2 for poly in mesh.polygons),
        }
    finally:
        evaluated.to_mesh_clear()

if not bpy.data.filepath:
    raise RuntimeError("Expected Blender to be running on the ckpt_134 working file.")

checkpoint = Path(bpy.data.filepath).resolve(strict=True)
if file_sha256(path=checkpoint) != "c2f1642176f7ba22bce5083ee6e56348b8a5f30d9ab2ccf9d18da1ed97779398":
    raise RuntimeError("The loaded file does not match the approved ckpt_134 digest.")

root = checkpoint.parents[2]
source_path = (
    root / "diagnostics/c134-integrated-ear-lobe/apply_editable_ear_seat_in_blender.py"
).resolve(strict=True)
source_path.relative_to(root)
source = source_path.read_bytes()
if sha256(source).hexdigest() != "c10d1350206817dd40a0a805f81ce40e78d04668e9789e8a70faad3067d1ec39":
    raise RuntimeError("The ear-seat replay does not match the approved source digest.")
program = compile(source=source, filename=str(source_path), mode="exec")

scope_names = ("SM_BaseBody", "SM_Ear_ConchaHelix_L", "SM_Ear_ConchaHelix_R")
scoped = {name: scene.objects.get(name) for name in scope_names}
if any(obj is None or obj.type != "MESH" for obj in scoped.values()):
    raise RuntimeError("The checkpoint is missing one or more scoped meshes.")

body = scoped["SM_BaseBody"]
original_inventory = inventory(target_scene=scene)
original_keys = key_state(obj=body)
original_groups = {group.name for group in body.vertex_groups}
original_uvs = set(body.data.uv_layers.keys())
if "ANAT_Head" not in original_groups:
    raise RuntimeError("The continuous body is missing ANAT_Head.")

bpy.context.view_layer.update()
untouched_before = [p for p in bt.evaluated_world_vertices(obj=body) if p.z < 1.49]
depsgraph = bpy.context.evaluated_depsgraph_get()
counts_before = {
    name: triangle_counts(obj=obj, depsgraph=depsgraph) for name, obj in scoped.items()
}

namespace = {
    "__name__": "_tarin_ear_seat_replay",
    "__file__": str(source_path),
    "bpy": bpy, "bmesh": bmesh, "math": math, "json": json,
    "Vector": Vector, "Euler": Euler, "Matrix": Matrix,
    "bt": bt, "scene": scene, "col_export": col_export, "col_rig": col_rig, "PHASE": PHASE,
}
exec(program, namespace)
apply = namespace.get("apply_verified_ear_seat")
if not callable(apply):
    raise RuntimeError("The verified source does not expose apply_verified_ear_seat().")
replay_report = apply()

bpy.context.view_layer.update()
if inventory(target_scene=scene) != original_inventory:
    raise RuntimeError("The replay changed the scene object inventory or replaced an object.")
if key_state(obj=body) != original_keys:
    raise RuntimeError("The replay changed existing body shape-key settings.")
if not original_groups.issubset(group.name for group in body.vertex_groups):
    raise RuntimeError("The replay dropped original body vertex groups.")
if not original_uvs.issubset(body.data.uv_layers.keys()):
    raise RuntimeError("The replay dropped original body UV layers.")

untouched_after = [p for p in bt.evaluated_world_vertices(obj=body) if p.z < 1.49]
delta = surface_delta(before=untouched_before, after=untouched_after)
if delta > 0.000002:
    raise RuntimeError(f"Evaluated body drift below the upper neck: {delta:.8f} m.")

depsgraph = bpy.context.evaluated_depsgraph_get()
print(json.dumps({
    "phase": PHASE,
    "checkpoint": "ckpt_134",
    "scope": scope_names,
    "verified_replay": replay_report,
    "body_shape_keys_preserved": len(original_keys),
    "max_evaluated_body_drift_below_upper_neck_m": delta,
    "triangles_before": counts_before,
    "triangles_after": {
        name: triangle_counts(obj=obj, depsgraph=depsgraph) for name, obj in scoped.items()
    },
    "pending_harness_review": {
        "fixed_body_clay_views": ["front", "right_side", "rear", "front_three_quarter"],
        "fixed_face_clay_views": ["front", "right_side", "front_three_quarter"],
        "fixed_face_material_views": ["front", "front_three_quarter"],
        "reviewer_model": "GPT-6.2 Sol",
        "independent_reviews_requested": 3,
        "verify": "Rounded helix and bowl, smooth lower lobe attachment, no pointed host tabs or new hair overlap.",
        "unchanged_defects": ["R1-D1", "R3-D2"],
    },
}, default=str))