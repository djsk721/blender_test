from hashlib import sha256
from pathlib import Path

KEY = "Tarin_DefinedTarsalRollsAndMeasuredMuzzle"
BODY = "SM_BaseBody"
EYES = ("SM_Eye_Seated_L", "SM_Eye_Seated_R")
SOURCE_SHA = "1ac0b0fdd923ee6db45d38687d1e3e13557a1ddd8babce54ef646bd8bf2989bf"
TABLE_SHA = "4b5f662fb1276e0d24c0b4e55807d1c3302cfaa87e2977b732ee00b91edfd91c"
TABLE_NAME = "face-native-c133-defined-tarsal-rolls-and-muzzle-controls.json"
TOL = 0.000002

def require(*, condition, message):
    if not condition:
        raise RuntimeError(message)

def verified_bytes(*, path, digest):
    data = path.read_bytes()
    require(condition=sha256(data).hexdigest() == digest,
            message=f"SHA-256 mismatch: {path}")
    return data

def sample(*, obj, graph, positions=False):
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh()
    try:
        matrix = evaluated.matrix_world.copy()
        result = {
            "world_matrix": matrix,
            "vertices": len(mesh.vertices),
            "edges": len(mesh.edges),
            "polygons": len(mesh.polygons),
            "quads": sum(len(p.vertices) == 4 for p in mesh.polygons),
            "evaluated_tris": sum(len(p.vertices) - 2 for p in mesh.polygons),
            "source_tris": sum(len(p.vertices) - 2 for p in obj.data.polygons),
        }
        if positions:
            result["world_positions"] = [matrix @ v.co for v in mesh.vertices]
        return result
    finally:
        evaluated.to_mesh_clear()

def topology(*, snapshot):
    fields = ("vertices", "edges", "polygons", "quads", "source_tris", "evaluated_tris")
    return {field: snapshot[field] for field in fields}

def matrix_error(*, actual, target):
    return max(abs(actual[r][c] - target[r][c]) for r in range(4) for c in range(4))

def apply_verified_correction():
    require(condition=bool(bpy.data.filepath), message="Load verified ckpt_133 before running.")
    source = Path(bpy.data.filepath).resolve()
    verified_bytes(path=source, digest=SOURCE_SHA)
    doc = json.loads(verified_bytes(path=source.parents[2] / TABLE_NAME, digest=TABLE_SHA))

    objects = {name: scene.objects.get(name) for name in (BODY, *EYES)}
    for name, obj in objects.items():
        require(condition=obj is not None and obj.type == 'MESH' and obj.mode == 'OBJECT',
                message=f"Expected checkpoint mesh in Object mode: {name}")

    body = objects[BODY]
    keys = body.data.shape_keys
    require(condition=keys is not None and keys.use_relative and keys.reference_key is not None,
            message="The checkpoint must have its original relative Basis.")
    basis = keys.reference_key
    require(condition=keys.key_blocks.get(KEY) is None, message=f"Correction already exists: {KEY}")
    require(condition=body.vertex_groups.get("ANAT_Head") is not None,
            message="Missing checkpoint ANAT_Head group.")
    require(condition=not any(o != body and o.type == 'MESH' and o.data == body.data
                              for o in bpy.data.objects),
            message="Body mesh data is unexpectedly shared.")
    active_index = body.active_shape_key_index
    prior_values = {k.name: k.value for k in keys.key_blocks}
    inventory = {o.name: o.as_pointer() for o in scene.objects if o.type == 'MESH'}

    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    before = {name: sample(obj=obj, graph=graph, positions=name == BODY)
              for name, obj in objects.items()}
    world_to_local = body.matrix_world.to_3x3().inverted()
    raw = doc[BODY][KEY]
    require(condition=isinstance(raw, dict) and len(raw) == 1806,
            message="The native correction must contain exactly 1806 index records.")
    local = {}
    for native_index, xyz in raw.items():
        index = int(native_index)
        require(condition=0 <= index < len(basis.data) and index not in local,
                message=f"Invalid or repeated native vertex index: {native_index}")
        require(condition=isinstance(xyz, list) and len(xyz) == 3
                and all(type(v) is int for v in xyz),
                message=f"Expected integer WORLD XYZ micrometres at index {index}.")
        local[index] = world_to_local @ (Vector(xyz) * 1e-6)

    targets = {}
    original = {}
    require(condition=set(doc["eye_world_matrices"]) == set(EYES),
            message="Eye matrix names do not match the scoped meshes.")
    for name in EYES:
        rows = doc["eye_world_matrices"][name]
        require(condition=len(rows) == 4 and all(len(row) == 4 for row in rows)
                and all(math.isfinite(v) for row in rows for v in row),
                message=f"Expected a finite WORLD 4x4 matrix for {name}.")
        target = Matrix(rows)
        expected = before[name]["world_matrix"].copy()
        expected[1][3] += 0.00144
        require(condition=matrix_error(actual=target, target=expected) <= TOL,
                message=f"{name} matrix does not match the measured +Y-only seating.")
        targets[name] = target
        original[name] = objects[name].matrix_world.copy()

    key = None
    assigned = []
    try:
        key = body.shape_key_add(name=KEY, from_mix=False)
        key.relative_key = basis
        zero = Vector((0.0, 0.0, 0.0))
        for i, point in enumerate(key.data):
            point.co = key.relative_key.data[i].co + local.get(i, zero)
        key.value = 1.0
        body.active_shape_key_index = active_index
        body.update_tag()

        for name in EYES:
            assigned.append(name)
            objects[name].matrix_world = targets[name]

        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        after = {name: sample(obj=obj, graph=graph, positions=name == BODY)
                 for name, obj in objects.items()}
        for name in objects:
            require(condition=topology(snapshot=after[name]) == topology(snapshot=before[name]),
                    message=f"Unexpected topology or triangle-count change: {name}")
        require(condition=all(keys.key_blocks[name].value == value
                              for name, value in prior_values.items()) and key.value == 1.0,
                message="Shape key values do not match the measured work order.")
        require(condition=inventory == {o.name: o.as_pointer() for o in scene.objects
                                       if o.type == 'MESH'},
                message="Mesh-object inventory changed.")

        peak = outside = 0.0
        for p, q in zip(before[BODY]["world_positions"], after[BODY]["world_positions"]):
            shift = (q - p).length
            peak = max(peak, shift)
            if p.z < 1.49 or abs(p.x) > 0.125:
                outside = max(outside, shift)
        require(condition=outside <= TOL and peak > TOL,
                message=f"Unexpected evaluated body displacement: peak={peak}, outside={outside} m")

        eye_y_mm = {}
        for name in EYES:
            actual = after[name]["world_matrix"]
            require(condition=matrix_error(actual=actual, target=targets[name]) <= TOL,
                    message=f"Evaluated WORLD matrix did not reach the verified target: {name}")
            eye_y_mm[name] = round(1000 * (actual[1][3] - before[name]["world_matrix"][1][3]), 4)
    except Exception:
        for name in assigned:
            objects[name].matrix_world = original[name]
        if key is not None:
            body.shape_key_remove(key)
        body.active_shape_key_index = active_index
        bpy.context.view_layer.update()
        raise

    print(json.dumps({
        "phase": PHASE,
        "shape_key": KEY,
        "native_indices": len(local),
        "peak_evaluated_shift_mm": round(peak * 1000, 4),
        "outside_face_upper_neck_max_shift_mm": round(outside * 1000, 6),
        "eye_world_y_shift_mm": eye_y_mm,
        "unchanged_topology": {name: topology(snapshot=after[name]) for name in objects},
        "visual_review": "pending fixed harness renders",
    }))

apply_verified_correction()