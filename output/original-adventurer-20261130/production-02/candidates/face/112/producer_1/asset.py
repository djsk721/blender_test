from hashlib import sha256
from pathlib import Path

def read_controls(*, path, digest, object_name, key_name, vertex_count):
    payload = path.read_bytes()
    if sha256(payload).hexdigest() != digest:
        raise ValueError("Eyelid control file failed SHA-256 verification")
    rows = json.loads(payload)[object_name][key_name]
    if len(rows) != 293:
        raise ValueError("Expected 293 native eyelid control rows")
    if isinstance(rows, dict):
        rows = rows.items()
    controls = {}
    for row in rows:
        if isinstance(row, dict):
            native_id, xyz = row["vertex_id"], row["world_xyz_um"]
        elif len(row) == 2:
            native_id, xyz = row
        elif len(row) == 4:
            native_id, *xyz = row
        else:
            raise ValueError("Invalid eyelid control row")
        if type(native_id) is str and native_id.isascii() and native_id.isdecimal():
            native_id = int(native_id)
        if type(native_id) is not int or not 0 <= native_id < vertex_count or native_id in controls:
            raise ValueError("Invalid or duplicate native vertex ID")
        if len(xyz) != 3 or any(type(component) is not int for component in xyz):
            raise ValueError("Expected three signed integer micrometre components")
        controls[native_id] = Vector(xyz) * 1e-6
    return controls

def sample_surface(*, obj):
    graph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.data
    world = evaluated.matrix_world.copy()
    return ([world @ vertex.co for vertex in mesh.vertices],
            sum(poly.loop_total - 2 for poly in mesh.polygons))

def apply_eyelid_arch(*, obj, key_name, controls):
    keys = obj.data.shape_keys
    if keys is None or not keys.use_relative or keys.reference_key is None:
        raise RuntimeError("The loaded Tarin body has no relative Basis")
    if key_name in keys.key_blocks:
        raise RuntimeError("The eyelid arch key already exists")
    basis = keys.reference_key
    inverse_world = obj.matrix_world.to_3x3().inverted()
    offsets = {index: inverse_world @ delta for index, delta in controls.items()}
    active_index = obj.active_shape_key_index
    source_triangles = sum(poly.loop_total - 2 for poly in obj.data.polygons)
    bpy.context.view_layer.update()
    before, triangles_before = sample_surface(obj=obj)
    key = obj.shape_key_add(name=key_name, from_mix=False)
    try:
        key.relative_key = basis
        for index, point in enumerate(key.data):
            base = key.relative_key.data[index].co
            delta = offsets.get(index)
            point.co = base if delta is None else base + delta
        key.value = 1.0
        obj.active_shape_key_index = active_index
        bpy.context.view_layer.update()
        after, triangles_after = sample_surface(obj=obj)
        if len(after) != len(before) or triangles_after != triangles_before:
            raise RuntimeError("Eyelid correction changed evaluated topology")
        moved = []
        body_drift = 0.0
        for old, new in zip(before, after):
            distance = (new - old).length
            if old.z < 1.515:
                body_drift = max(body_drift, distance)
            if distance > 1e-6:
                moved.append(new)
        if not moved or body_drift > 1e-6:
            raise RuntimeError("Eyelid key did not evaluate locally")
        print(json.dumps({
            "object": obj.name, "shape_key": key.name, "native_control_rows": len(controls),
            "source_triangles": source_triangles, "evaluated_triangles": triangles_after,
            "evaluated_moved_vertices": len(moved), "body_drift_m": body_drift,
            "evaluated_edit_bounds_m": {
                axis: [round(min(p[i] for p in moved), 6), round(max(p[i] for p in moved), 6)]
                for i, axis in enumerate("xyz")
            }
        }))
    except Exception:
        obj.shape_key_remove(key)
        obj.active_shape_key_index = active_index
        bpy.context.view_layer.update()
        raise

body = scene.objects.get("SM_BaseBody")
if body is None or body.type != "MESH" or not bpy.data.filepath:
    raise RuntimeError("Load the native Tarin checkpoint before applying the eyelid controls")
key_name = "Tarin_OpenNeutralEyelidArch"
controls = read_controls(
    path=Path(bpy.data.filepath).resolve().parents[2] / "face-native-c121-eye-arch-proportion-controls.json",
    digest="44b21a6c7328a5d98cc8f2218aa2d1f7e944eff2cfd652473a9a4f26e685c5c4",
    object_name=body.name,
    key_name=key_name,
    vertex_count=len(body.data.vertices),
)
apply_eyelid_arch(obj=body, key_name=key_name, controls=controls)