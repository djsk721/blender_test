from hashlib import sha256
from pathlib import Path

def require(*, condition, message):
    if not condition:
        raise RuntimeError(message)

def field(*, row, names):
    return next((row[name] for name in names if name in row), None)

def xyz_um(*, row):
    if isinstance(row, dict):
        vector = field(row=row, names=("world_delta_um", "delta_world_um", "delta_xyz_um", "delta_um", "xyz_um", "d_um"))
        if vector is not None:
            return xyz_um(row=vector)
        return [field(row=row, names=(f"d{axis}_um", f"{axis}_um", f"d{axis}", axis)) for axis in "xyz"]
    return row

def decode(*, table, vertex_count):
    require(condition=isinstance(table, (dict, list)) and len(table) == 382,
            message="Expected exactly 382 native lid control rows.")
    deltas = {}
    for row in table.items() if isinstance(table, dict) else table:
        if isinstance(row, dict):
            index = field(row=row, names=("vertex_id", "vertex_index", "vertex", "index", "vid", "id", "i"))
            coordinates = xyz_um(row=row)
        elif len(row) == 2:
            index, payload = row
            coordinates = xyz_um(row=payload)
        elif len(row) == 4:
            index, *coordinates = row
        else:
            raise ValueError("Unrecognized native lid control row.")
        if isinstance(index, str) and index.isdecimal():
            index = int(index)
        require(condition=type(index) is int and 0 <= index < vertex_count and index not in deltas,
                message=f"Invalid or duplicate native body vertex ID: {index!r}")
        require(condition=isinstance(coordinates, (list, tuple)) and len(coordinates) == 3
                and all(type(value) is int for value in coordinates),
                message=f"Invalid integer micrometre vector at vertex {index}.")
        deltas[index] = Vector(coordinates) * 1e-6
    return deltas

def topology(*, mesh):
    return (
        len(mesh.vertices),
        tuple(tuple(edge.vertices) for edge in mesh.edges),
        tuple(tuple(poly.vertices) for poly in mesh.polygons),
    )

def inventory(*, target):
    return {obj.name: (obj.as_pointer(), obj.data.as_pointer())
            for obj in target.objects if obj.type == 'MESH'}

def displacement(*, before, after, region):
    require(condition=len(before) == len(after), message=f"Evaluated vertex count changed: {region}")
    return max(((b - a).length for a, b in zip(before, after)), default=0.0)

def correct_lower_lids(*, target):
    name = "Tarin_LowerLidRollAndCanthus"
    expected_sha = "964e5d0c855c0e2277437302cdf5d871b103bded48b493261e7a5b4db5dbb485"
    require(condition=bool(bpy.data.filepath), message="The native checkpoint must already be loaded.")
    path = Path(bpy.data.filepath).resolve().parents[2] / "face-native-c118-anatomical-lid-turn-controls.json"
    raw = path.read_bytes()
    require(condition=sha256(raw).hexdigest() == expected_sha, message="Native lid controls failed SHA-256 verification.")
    data = json.loads(raw)
    body = target.objects.get("SM_BaseBody")
    require(condition=body is not None and body.type == 'MESH' and body.mode == 'OBJECT',
            message="Expected the continuous SM_BaseBody mesh in Object Mode.")
    mesh = body.data
    keys = mesh.shape_keys
    require(condition=keys is not None and keys.use_relative and keys.reference_key.name == "Basis",
            message="Expected the existing relative Basis on SM_BaseBody.")
    require(condition=keys.key_blocks.get(name) is None, message=f"{name} already exists; no changes made.")
    basis = keys.reference_key
    deltas = decode(table=data["SM_BaseBody"][name], vertex_count=len(mesh.vertices))

    bpy.context.view_layer.update()
    world = body.matrix_world.copy()
    linear = world.to_3x3()
    inverse = linear.inverted()
    source_topology = topology(mesh=mesh)
    source_inventory = inventory(target=target)
    upstream = {key.name: (key.value, key.mute, key.relative_key.name) for key in keys.key_blocks}
    active = body.active_shape_key_index
    sampled = bt.evaluated_world_vertices(obj=body)
    companions = {obj.name: bt.evaluated_world_vertices(obj=obj)
                  for obj in target.objects if obj.type == 'MESH' and obj != body}
    mouth = [i for i, point in enumerate(sampled) if abs(point.x) <= 0.034 and 1.565 <= point.z <= 1.600]
    below_neck = [i for i, point in enumerate(sampled) if point.z <= 1.51]
    require(condition=bool(mouth and below_neck), message="Protected mouth or body sample is missing.")

    local = {index: inverse @ delta for index, delta in deltas.items()}
    zero = Vector((0.0, 0.0, 0.0))
    key = body.shape_key_add(name=name, from_mix=False)
    try:
        key.relative_key = basis
        for index, reference in enumerate(key.relative_key.data):
            key.data[index].co = reference.co + local.get(index, zero)
        key.value = 1.0
        body.active_shape_key_index = active
        bpy.context.view_layer.update()

        source_error = max(
            (linear @ (point.co - basis.data[index].co) - deltas.get(index, zero)).length
            for index, point in enumerate(key.data)
        )
        require(condition=source_error <= 5e-7, message="Shape-key world offsets do not match the verified table.")
        require(condition=topology(mesh=mesh) == source_topology and inventory(target=target) == source_inventory,
                message="Body topology or mesh inventory changed.")
        require(condition=body.matrix_world == world and key.value == 1.0
                and all((keys.key_blocks[n].value, keys.key_blocks[n].mute, keys.key_blocks[n].relative_key.name) == state
                        for n, state in upstream.items()), message="Body placement or upstream shape-key state changed.")

        updated = bt.evaluated_world_vertices(obj=body)
        evaluated_peak = displacement(before=sampled, after=updated, region=body.name)
        mouth_peak = max((updated[i] - sampled[i]).length for i in mouth)
        body_peak = max((updated[i] - sampled[i]).length for i in below_neck)
        companion_peaks = {n: displacement(before=vertices, after=bt.evaluated_world_vertices(obj=target.objects[n]),
                                            region=n) for n, vertices in companions.items()}
        companion_peak = max(companion_peaks.values(), default=0.0)
        require(condition=evaluated_peak > 5e-7, message="The lower-lid key did not affect the evaluated surface.")
        require(condition=max(mouth_peak, body_peak) <= 5e-7 and companion_peak == 0.0,
                message="Evaluated movement reached protected body geometry or companion meshes.")
    except Exception:
        body.shape_key_remove(key)
        body.active_shape_key_index = active
        bpy.context.view_layer.update()
        raise

    print(json.dumps({
        "phase": PHASE,
        "body": body.name,
        "shape_key": name,
        "strength": key.value,
        "controls_sha256": expected_sha,
        "native_control_rows": len(deltas),
        "max_world_offset_error_um": round(source_error * 1e6, 3),
        "max_evaluated_movement_mm": round(evaluated_peak * 1e3, 4),
        "mouth_sample_max_movement_um": round(mouth_peak * 1e6, 3),
        "below_neck_max_movement_um": round(body_peak * 1e6, 3),
        "unchanged_companion_meshes": len(companion_peaks),
        "body_topology_unchanged": True,
        "mesh_inventory_unchanged": True,
        "visual_verdict": "pending locked-view harness renders"
    }, sort_keys=True))

correct_lower_lids(target=scene)