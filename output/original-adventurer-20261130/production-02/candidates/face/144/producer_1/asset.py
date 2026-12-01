from hashlib import sha256
from pathlib import Path

def mesh_inventory(*, target_scene):
    return {
        obj.name: (obj.as_pointer(), obj.data.as_pointer(), len(obj.data.vertices),
                   len(obj.data.edges), len(obj.data.polygons))
        for obj in target_scene.objects if obj.type == "MESH"
    }

def matrix_error(*, actual, expected):
    return max(abs(actual[r][c] - expected[r][c]) for r in range(4) for c in range(4))

def apply_checked_transfer(*, target_scene):
    assert bpy.data.filepath, "The harness must supply the editable checkpoint."
    checkpoint = Path(bpy.data.filepath).resolve()
    control = checkpoint.parents[2] / "face-native-c154-portrait-production-controls.json"
    raw = control.read_bytes()
    assert sha256(raw).hexdigest() == "3d903ea8504f1208ca8eb59002df72241c9c4f4cfb010512066163ae825d8fb1"
    measured = json.loads(raw)
    body = target_scene.objects["SM_BaseBody"]
    name = "Tarin_RefinedCheekAndOrbitalFoundation"
    values = measured["SM_BaseBody"][name]
    keys = body.data.shape_keys
    assert len(values) == 2228 and keys.use_relative and name not in keys.key_blocks
    assert body.vertex_groups.get("ANAT_Head") is not None
    basis = keys.reference_key
    inverse = body.matrix_world.to_3x3().inverted()
    local = {}
    for index, offset in values.items():
        i = int(index)
        assert 0 <= i < len(basis.data) and i not in local
        assert len(offset) == 3 and all(math.isfinite(v) for v in offset)
        world_delta = Vector(offset) * 1e-6
        assert world_delta.length <= 0.008, "Offset exceeds the facial repair envelope."
        local[i] = inverse @ world_delta

    target_eyes = measured["eye_world_matrices"]
    assert set(target_eyes) == {"SM_Eye_Seated_L", "SM_Eye_Seated_R"}
    eyes = {}
    for obj_name, exact in target_eyes.items():
        obj = target_scene.objects[obj_name]
        assert obj.type == "MESH" and len(exact) == 4
        assert all(len(row) == 4 and all(math.isfinite(v) for v in row) for row in exact)
        assert exact[3] == [0, 0, 0, 1]
        previous = obj.matrix_world.copy()
        target = Matrix(exact)
        assert target.to_3x3().determinant() * previous.to_3x3().determinant() > 0
        assert max(((target @ v.co) - (previous @ v.co)).length
                   for v in obj.data.vertices) <= 0.008, "Eye moved outside the seating envelope."
        eyes[obj_name] = {"object": obj, "previous": previous, "target": target}

    bpy.context.view_layer.update()
    inventory = mesh_inventory(target_scene=target_scene)
    strengths = {block.name: block.value for block in keys.key_blocks}
    before = bt.evaluated_world_vertices(obj=body)
    key = None
    zero = Vector((0.0, 0.0, 0.0))
    try:
        key = body.shape_key_add(name=name, from_mix=False)
        key.relative_key = basis
        for i, vertex in enumerate(key.data):
            vertex.co = basis.data[i].co + local.get(i, zero)
        key.value = 1.0
        for i, vertex in enumerate(key.data):
            assert (vertex.co - basis.data[i].co - local.get(i, zero)).length < 7e-7
        for entry in eyes.values():
            entry["object"].matrix_world = entry["target"]

        bpy.context.view_layer.update()
        errors = {
            obj_name: matrix_error(actual=entry["object"].matrix_world, expected=target_eyes[obj_name])
            for obj_name, entry in eyes.items()
        }
        assert all(error < 1e-7 for error in errors.values())
        assert key.value == 1.0 and all(keys.key_blocks[n].value == v for n, v in strengths.items())
        assert mesh_inventory(target_scene=target_scene) == inventory
        after = bt.evaluated_world_vertices(obj=body)
        assert len(after) == len(before)
        outside = max(((a - b).length for a, b in zip(after, before) if b.z < 1.48), default=0.0)
        peak = max(((a - b).length for a, b in zip(after, before)), default=0.0)
        assert outside < 1e-6, "Evaluated geometry changed below the face and upper neck."
        assert 1e-6 < peak <= 0.0081, "Evaluated displacement is outside the repair envelope."
    except Exception:
        for entry in eyes.values():
            entry["object"].matrix_world = entry["previous"]
        if key is not None:
            body.shape_key_remove(key=key)
        bpy.context.view_layer.update()
        raise

    print(json.dumps({
        "stage": "Phase 2 - Facial structure",
        "transferred_offsets": len(local),
        "eye_matrix_max_errors": errors,
        "evaluated_peak_displacement_m": peak,
        "evaluated_max_displacement_below_upper_neck_m": outside,
        "mesh_inventory_unchanged": True
    }))

apply_checked_transfer(target_scene=scene)