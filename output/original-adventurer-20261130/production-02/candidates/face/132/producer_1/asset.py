from hashlib import sha256
from pathlib import Path

checkpoint_sha = "1c0ced69c1a172fd4d9ef221b9f92e2fee7929a75ec46258b2e375439275e762"
controls_sha = "ac514f4c6b4bcd077d57e158797b7615872159f64b4c2ebd94d6af88c1b52b37"
body_name = "SM_BaseBody"
key_name = "Tarin_ContinuousMalarAndSealedLipPlanes"
seal_ids = (8647, 8903, 9077)
tolerance_m = 5e-7

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def file_sha256(path):
    digest = sha256()
    with path.open(mode="rb") as stream:
        for chunk in iter(lambda: stream.read(1048576), b""):
            digest.update(chunk)
    return digest.hexdigest()

def mesh_counts(mesh):
    return {
        "vertices": len(mesh.vertices),
        "edges": len(mesh.edges),
        "polygons": len(mesh.polygons),
        "triangles": sum(p.loop_total - 2 for p in mesh.polygons),
        "uv_layers": tuple(layer.name for layer in mesh.uv_layers),
    }

def key_states(blocks):
    return {
        block.name: (block.value, block.relative_key.name, block.mute, block.vertex_group)
        for block in blocks
    }

require(bool(bpy.data.filepath), "The harness must preload ckpt_143.")
checkpoint = Path(bpy.data.filepath).resolve()
require(file_sha256(path=checkpoint) == checkpoint_sha, "Active checkpoint SHA-256 mismatch.")
control_path = checkpoint.parents[2] / "face-native-c143-reconnected-cheek-and-lip-controls.json"
payload = control_path.read_bytes()
require(sha256(payload).hexdigest() == controls_sha, "Face control SHA-256 mismatch.")
controls = json.loads(payload)[body_name][key_name]
require(isinstance(controls, dict) and len(controls) == 1533, "Expected 1533 native vertex controls.")

body = scene.objects.get(body_name)
require(body is not None and body.type == "MESH", f"Missing continuous mesh {body_name}.")
mesh = body.data
keys = mesh.shape_keys
require(keys is not None and keys.use_relative, "Expected the existing relative shape-key stack.")
require(keys.key_blocks.get(key_name) is None, f"{key_name} already exists in the checkpoint.")
require(body.vertex_groups.get("ANAT_Head") is not None, "Missing ANAT_Head measurement group.")
require(not body.show_only_shape_key, "Disable shape-key isolation before evaluating this checkpoint.")
basis = keys.reference_key
require(basis is not None and len(basis.data) == len(mesh.vertices), "Invalid Basis correspondence.")

counts_before = mesh_counts(mesh=mesh)
linear = body.matrix_world.to_3x3()
inverse = linear.inverted()
world_offsets = {}
local_offsets = {}
for native_id, xyz_um in controls.items():
    index = int(native_id)
    require(0 <= index < counts_before["vertices"] and index not in local_offsets,
            f"Invalid or repeated native vertex ID: {native_id}")
    if isinstance(xyz_um, dict):
        axes = "xyz" if all(axis in xyz_um for axis in "xyz") else "XYZ"
        xyz_um = [xyz_um[axis] for axis in axes]
    require(isinstance(xyz_um, (list, tuple)) and len(xyz_um) == 3
            and all(type(value) in (int, float) and math.isfinite(value) for value in xyz_um),
            f"Invalid world XYZ micrometre offset at vertex {index}.")
    world_offsets[index] = Vector([value * 1e-6 for value in xyz_um])
    local_offsets[index] = inverse @ world_offsets[index]

require(all(0 <= index < len(basis.data) for index in seal_ids), "Missing native lip-seal IDs.")
require(all(index not in world_offsets or world_offsets[index].length == 0.0 for index in seal_ids),
        "The signed controls would move a held lip-seal vertex.")

bpy.context.view_layer.update()
before = bt.evaluated_world_vertices(obj=body)
old_states = key_states(blocks=keys.key_blocks)
active_index = body.active_shape_key_index
basis_coords = [point.co.copy() for point in basis.data]
native_eval = not any(mod.show_viewport for mod in body.modifiers)
zero = Vector((0.0, 0.0, 0.0))
layer = body.shape_key_add(name=key_name, from_mix=False)

try:
    require(layer.name == key_name, "Unexpected shape-key name.")
    layer.relative_key = basis
    for index, point in enumerate(layer.data):
        point.co = layer.relative_key.data[index].co + local_offsets.get(index, zero)
    layer.value = 1.0
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()

    after = bt.evaluated_world_vertices(obj=body)
    require(len(after) == len(before), "Evaluated vertex count changed.")
    require(mesh_counts(mesh=mesh) == counts_before, "Source topology or UV inventory changed.")
    require(all(point.co == saved for point, saved in zip(basis.data, basis_coords)),
            "Basis was modified.")
    current_states = key_states(blocks=keys.key_blocks)
    require(all(current_states.get(name) == state for name, state in old_states.items()),
            "A pre-existing shape-key state changed.")
    require(layer.relative_key == basis and layer.value == 1.0, "The repair key is not active.")

    if native_eval:
        require(len(after) == counts_before["vertices"], "Lost evaluated native vertex correspondence.")
        error_m = max(
            (new - old - world_offsets.get(index, zero)).length
            for index, (old, new) in enumerate(zip(before, after))
        )
        require(error_m <= tolerance_m, f"Evaluated offset error: {error_m:.3g} m.")
        LANDMARKS = {f"lip_seal_{index}": tuple(after[index]) for index in seal_ids}
    else:
        error_m = max(((new - old).length for old, new in zip(before, after) if old.z < 1.49),
                      default=0.0)
        require(error_m <= tolerance_m, f"Evaluated change below the upper neck: {error_m:.3g} m.")

    require(any((new - old).length > tolerance_m for old, new in zip(before, after)),
            "The repair key produced no visible geometry change.")
except Exception:
    body.shape_key_remove(key=layer)
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()
    raise

print(json.dumps({
    "mesh": body_name,
    "shape_key": key_name,
    "verified_checkpoint_sha256": checkpoint_sha,
    "verified_controls_sha256": controls_sha,
    "native_controls": len(local_offsets),
    "held_lip_seal_ids": seal_ids,
    "source_triangles": counts_before["triangles"],
    "evaluated_vertices": len(after),
    "validation": "native_world_offset_error" if native_eval else "below_upper_neck_drift",
    "maximum_error_m": error_m,
}))