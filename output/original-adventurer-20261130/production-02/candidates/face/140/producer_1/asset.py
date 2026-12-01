from hashlib import sha256
from pathlib import Path

def load_controls(*, mesh_name):
    if not bpy.data.filepath:
        raise RuntimeError("The harness must load the editable checkpoint first.")
    checkpoint = Path(bpy.data.filepath).resolve()
    path = checkpoint.parents[2] / "face-native-c151-scar-and-dorsum-controls.json"
    raw = path.read_bytes()
    digest = sha256(raw).hexdigest()
    if digest != "0ae83a01597f99da88790378473c9f1302f4d37d47ebe41004bd884016692a4f":
        raise RuntimeError(f"Facial control SHA-256 mismatch: {path}")
    entries = json.loads(raw)["edits_by_mesh"][mesh_name]
    if not isinstance(entries, dict) or len(entries) != 1:
        raise ValueError(f"Expected one measured relative shape key for {mesh_name}.")
    name, offsets = next(iter(entries.items()))
    if not name or not isinstance(offsets, dict) or not offsets:
        raise ValueError("The measured edit must have a key name and vertex offsets.")
    return {"name": name, "offsets": offsets, "sha256": digest}

def apply_dorsum(*, obj, controls):
    if obj.type != "MESH" or any(
        other != obj and other.type == "MESH" and other.data == obj.data
        for other in bpy.data.objects
    ):
        raise RuntimeError("The scoped body must have its own mesh datablock.")
    mesh = obj.data
    group = obj.vertex_groups.get("ANAT_Head")
    keys = mesh.shape_keys
    if group is None or keys is None or not keys.use_relative or keys.reference_key is None:
        raise RuntimeError("The checkpoint must retain ANAT_Head and its relative Basis.")
    basis = keys.reference_key
    head_ids = {v.index for v in mesh.vertices if any(g.group == group.index for g in v.groups)}
    bpy.context.view_layer.update()
    to_local = obj.matrix_world.to_3x3().inverted()
    local_offsets = {}
    for vertex_id, xyz in controls["offsets"].items():
        index = int(vertex_id)
        if index not in head_ids or index in local_offsets:
            raise ValueError(f"Unexpected head control vertex: {vertex_id}")
        if not isinstance(xyz, list) or len(xyz) != 3 or not all(
            isinstance(n, (int, float)) and not isinstance(n, bool) and math.isfinite(n) for n in xyz
        ):
            raise ValueError(f"Invalid signed XYZ offset at vertex {vertex_id}.")
        local_offsets[index] = to_local @ Vector([n * 1e-6 for n in xyz])
    if not any(delta.length_squared > 0.0 for delta in local_offsets.values()):
        raise ValueError("The measured edit contains no displacement.")

    name = controls["name"]
    zero = Vector((0.0, 0.0, 0.0))
    existing = keys.key_blocks.get(name)
    if existing is not None:
        if (
            existing == basis or existing.relative_key != basis or existing.value != 1.0
            or existing.mute or existing.vertex_group
            or any(
                (point.co - (basis.data[i].co + local_offsets.get(i, zero))).length > 2e-7
                for i, point in enumerate(existing.data)
            )
        ):
            raise RuntimeError(f"Refusing to overwrite existing shape key: {name}")
        return {"mesh": obj.name, "key": name, "status": "already applied", "sha256": controls["sha256"]}

    previous = {block.name: block.value for block in keys.key_blocks}
    before = bt.evaluated_world_vertices(obj=obj)
    key = obj.shape_key_add(name=name, from_mix=False)
    try:
        if key.name != name:
            raise RuntimeError(f"Blender could not preserve the measured key name: {name}")
        key.relative_key = basis
        for i, point in enumerate(key.data):
            point.co = key.relative_key.data[i].co + local_offsets.get(i, zero)
        key.value = 1.0
        bpy.context.view_layer.update()
        after = bt.evaluated_world_vertices(obj=obj)
        if not before or len(before) != len(after):
            raise RuntimeError("Evaluated vertex count changed during the facial edit.")
        if any(keys.key_blocks[n].value != value for n, value in previous.items()):
            raise RuntimeError("A pre-existing shape-key value changed.")
        outside = max(
            ((b - a).length for a, b in zip(before, after) if a.z < 1.50),
            default=0.0,
        )
        if outside > 1e-6:
            raise RuntimeError(f"Unexpected evaluated displacement below the upper neck: {outside:.8f} m")
        peak = max(range(len(before)), key=lambda i: before[i].y - after[i].y)
        forward = before[peak].y - after[peak].y
        if forward <= 1e-6:
            raise RuntimeError("The lower dorsum edit did not evaluate toward the front.")
    except Exception:
        obj.shape_key_remove(key)
        bpy.context.view_layer.update()
        raise

    return {
        "mesh": obj.name,
        "key": name,
        "sha256": controls["sha256"],
        "controlled_vertices": len(local_offsets),
        "evaluated_vertices": len(after),
        "peak_evaluated_forward_shift_m": round(forward, 7),
        "max_evaluated_shift_below_upper_neck_m": round(outside, 7),
        "landmarks": {
            "dorsum_peak_before": tuple(before[peak]),
            "dorsum_peak_after": tuple(after[peak]),
        },
    }

body = scene.objects.get("SM_BaseBody")
if body is None:
    raise RuntimeError("The loaded checkpoint does not contain SM_BaseBody.")
report = apply_dorsum(obj=body, controls=load_controls(mesh_name=body.name))
LANDMARKS = report.get("landmarks", {})
print(json.dumps(report, sort_keys=True))