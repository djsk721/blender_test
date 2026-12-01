from hashlib import sha256
from pathlib import Path

def read_controls(filepath, digest, object_name, key_name, vertex_count):
    payload = filepath.read_bytes()
    if sha256(payload).hexdigest() != digest:
        raise RuntimeError("Orbital controls checksum mismatch")
    rows = json.loads(payload)[object_name][key_name]
    if len(rows) != 138:
        raise ValueError("Expected 138 orbital control rows")
    if isinstance(rows, dict):
        rows = [(int(index), delta) for index, delta in rows.items()]
    result = {}
    for row in rows:
        if isinstance(row, dict):
            index = next(row[field] for field in ("vertex_id", "vertex_index", "index", "id") if field in row)
            delta = next((row[field] for field in ("world_delta_um", "delta_world_um", "delta_um") if field in row), None)
            if delta is None:
                delta = [row[field] for field in ("dx", "dy", "dz")]
        elif len(row) == 4:
            index, *delta = row
        else:
            index, delta = row
        if type(index) is not int or not 0 <= index < vertex_count or index in result:
            raise ValueError("Invalid or duplicate native vertex ID")
        if len(delta) != 3 or any(type(value) is not int for value in delta):
            raise ValueError("Expected signed integer XYZ micrometres")
        result[index] = Vector(delta) * 1e-6
    return result

def mesh_stats(mesh):
    return {
        "vertices": len(mesh.vertices),
        "edges": len(mesh.edges),
        "polygons": len(mesh.polygons),
        "triangles": sum(len(poly.vertices) - 2 for poly in mesh.polygons),
    }

def apply_orbital_fold(body, filepath, digest, key_name):
    keys = body.data.shape_keys
    if keys is None or not keys.use_relative or keys.reference_key.name != "Basis":
        raise RuntimeError("Expected the checkpoint's existing relative Basis")
    if keys.key_blocks.get(key_name) is not None:
        raise RuntimeError("Orbital fold key already exists")
    head = body.vertex_groups.get("ANAT_Head")
    if head is None:
        raise RuntimeError("Missing ANAT_Head on the continuous body")
    basis = keys.reference_key
    controls = read_controls(
        filepath=filepath, digest=digest, object_name=body.name,
        key_name=key_name, vertex_count=len(basis.data),
    )
    if any(
        not any(group.group == head.index and group.weight > 0.0 for group in body.data.vertices[i].groups)
        for i in controls
    ):
        raise RuntimeError("An orbital control falls outside ANAT_Head")

    bpy.context.view_layer.update()
    source_stats = mesh_stats(mesh=body.data)
    evaluated_stats = mesh_stats(mesh=body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data)
    before = bt.evaluated_world_vertices(obj=body)
    world_linear = body.matrix_world.to_3x3().copy()
    world_inverse = world_linear.inverted()
    local = {i: world_inverse @ delta for i, delta in controls.items()}
    zero = Vector((0.0, 0.0, 0.0))
    old_values = {block.name: block.value for block in keys.key_blocks}
    active_index = body.active_shape_key_index
    fold = None
    try:
        fold = body.shape_key_add(name=key_name, from_mix=False)
        fold.relative_key = basis
        for i, point in enumerate(fold.data):
            point.co = fold.relative_key.data[i].co + local.get(i, zero)
        fold.value = 1.0
        bpy.context.view_layer.update()
        after = bt.evaluated_world_vertices(obj=body)

        if len(before) != len(after) or mesh_stats(mesh=body.data) != source_stats:
            raise RuntimeError("Body topology changed during orbital correction")
        if mesh_stats(mesh=body.evaluated_get(bpy.context.evaluated_depsgraph_get()).data) != evaluated_stats:
            raise RuntimeError("Evaluated topology changed during orbital correction")
        if any(keys.key_blocks[name].value != value for name, value in old_values.items()):
            raise RuntimeError("An existing shape key strength changed")

        max_error = max(
            ((world_linear @ (point.co - basis.data[i].co)) - controls.get(i, zero)).length
            for i, point in enumerate(fold.data)
        )
        movement = [(end - start).length for start, end in zip(before, after)]
        protected_drift = max(
            (delta for point, delta in zip(before, movement) if point.z <= 1.610 or abs(point.x) > 0.10),
            default=0.0,
        )
        peak = {
            "right": max((d for p, d in zip(before, movement) if p.x < 0 and p.z > 1.610), default=0.0),
            "left": max((d for p, d in zip(before, movement) if p.x > 0 and p.z > 1.610), default=0.0),
        }
        if max_error > 2e-6 or protected_drift > 2e-6 or min(peak.values()) <= 2e-6:
            raise RuntimeError("Orbital fold failed displacement or preservation checks")
    except Exception:
        if fold is not None:
            body.shape_key_remove(fold)
        raise
    finally:
        body.active_shape_key_index = active_index
        bpy.context.view_layer.update()

    print(json.dumps({
        "shape_key": key_name,
        "controlled_vertices": len(controls),
        "peak_evaluated_displacement_mm": {side: round(distance * 1000, 3) for side, distance in peak.items()},
        "protected_surface_drift_mm": round(protected_drift * 1000, 4),
        "source_topology": source_stats,
        "evaluated_topology": evaluated_stats,
    }))

body = scene.objects.get("SM_BaseBody")
if body is None or body.type != "MESH" or not bpy.data.filepath:
    raise RuntimeError("Run on the saved native Tarin checkpoint with SM_BaseBody present")
apply_orbital_fold(
    body=body,
    filepath=Path(bpy.data.filepath).resolve().parents[2] / "face-native-c121-supratarsal-plane-controls.json",
    digest="89f921b82687330bed220e7af176f34d62226b01e73a18c93968bbfe50135fea",
    key_name="Tarin_UpperOrbitalFoldAndBrowPlane",
)