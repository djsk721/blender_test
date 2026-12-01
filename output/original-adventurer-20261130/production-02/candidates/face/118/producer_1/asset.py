from hashlib import sha256
from pathlib import Path

KEY_NAME = "Tarin_SeatedCanthiDorsalBridgeAndChin"
SOURCE_SHA = "feab289e11e8107754d6f5dfea2f3d77dd6d4b490cffc4ea257eb8886428e539"
CONTROL_SHA = "fe1b7f5cd5a2b341bac7c9af301a762c5d41900a200f627a598bef095897cb29"
CONTROL_FILE = "face-native-c129-seated-canthi-bridge-and-chin-controls.json"
PROTECTED_Z = 1.48
EPSILON = 1e-6


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def unique_fields(pairs):
    fields = {}
    for name, value in pairs:
        require(name not in fields, f"Duplicate JSON field: {name}")
        fields[name] = value
    return fields


def topology(*, mesh):
    return (
        len(mesh.vertices),
        len(mesh.edges),
        tuple(tuple(poly.vertices) for poly in mesh.polygons),
    )


def evaluated_body(*, obj):
    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    matrix = evaluated.matrix_world.copy()
    mesh = evaluated.data
    return topology(mesh=mesh), [matrix @ vertex.co for vertex in mesh.vertices]


def key_state(*, blocks):
    return tuple(
        (block.name, block.value, block.mute, block.relative_key.name)
        for block in blocks
    )


def apply_face_controls():
    require(bool(bpy.data.filepath), "The ckpt_129 source path is unavailable.")
    source = Path(bpy.data.filepath).resolve(strict=True)
    digest = sha256()
    with source.open(mode="rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    require(digest.hexdigest() == SOURCE_SHA, f"Checkpoint SHA-256 mismatch: {source}")

    control_path = source.parents[2] / CONTROL_FILE
    payload = control_path.read_bytes()
    require(sha256(payload).hexdigest() == CONTROL_SHA, f"Control SHA-256 mismatch: {control_path}")
    document = json.loads(payload, object_pairs_hook=unique_fields)
    rows = document["SM_BaseBody"][KEY_NAME]
    require(type(rows) is dict and len(rows) == 306, "Expected exactly 306 native controls.")

    body = scene.objects.get("SM_BaseBody")
    require(body is not None and body.type == "MESH" and body.mode == "OBJECT",
            "The continuous body must be a mesh in Object Mode.")
    require(body.vertex_groups.get("ANAT_Head") is not None, "Missing ANAT_Head measurement group.")
    require(not any(
        other != body and other.type == "MESH" and other.data == body.data
        for other in bpy.data.objects
    ), "The body mesh is shared with another object.")

    keys = body.data.shape_keys
    require(keys is not None and keys.use_relative and not body.show_only_shape_key,
            "The checkpoint must have its existing relative shape mix active.")
    blocks = keys.key_blocks
    basis = blocks.get("Basis")
    count = len(body.data.vertices)
    require(basis is not None and basis == keys.reference_key and len(basis.data) == count,
            "The existing Basis does not match native topology.")
    require(blocks.get(KEY_NAME) is None, "The facial correction key already exists.")
    old_keys = key_state(blocks=blocks)
    active_index = body.active_shape_key_index

    before_topology, before = evaluated_body(obj=body)
    native_order = before_topology == topology(mesh=body.data)
    require(bool(before) and all(math.isfinite(axis) for point in before for axis in point),
            "The checkpoint did not evaluate to finite body coordinates.")
    inverse_world = body.matrix_world.to_3x3().inverted()
    local_deltas = {}
    for field, xyz in rows.items():
        require(field.isascii() and field.isdecimal(), f"Invalid native vertex index: {field}")
        index = int(field)
        require(str(index) == field and 0 <= index < count, f"Invalid native vertex index: {field}")
        require(type(xyz) is list and len(xyz) == 3 and all(type(axis) is int for axis in xyz),
                f"Expected signed XYZ integer micrometres at vertex {index}.")
        require(not native_order or before[index].z >= PROTECTED_Z,
                f"Control {index} falls outside the face and upper neck.")
        local_deltas[index] = inverse_world @ Vector(tuple(axis * 1e-6 for axis in xyz))

    zero = Vector((0.0, 0.0, 0.0))
    coords = [point.co + local_deltas.get(index, zero) for index, point in enumerate(basis.data)]
    require(all(math.isfinite(axis) for point in coords for axis in point),
            "The controls produce nonfinite key coordinates.")

    key = None
    try:
        key = body.shape_key_add(name=KEY_NAME, from_mix=False)
        require(key.name == KEY_NAME and len(key.data) == count, "Failed to allocate the facial key.")
        key.relative_key = basis
        for index, point in enumerate(coords):
            key.data[index].co = point
        key.value = 1.0
        if body.active_shape_key_index != active_index:
            body.active_shape_key_index = active_index

        after_topology, after = evaluated_body(obj=body)
        require(after_topology == before_topology, "The correction changed evaluated connectivity.")
        require(key.relative_key == basis and key.value == 1.0, "The new key did not retain its settings.")
        require(key_state(blocks=[block for block in blocks if block != key]) == old_keys,
                "An existing shape key changed.")

        protected_max = 0.0
        face_max = 0.0
        for original, corrected in zip(before, after):
            movement = (corrected - original).length
            require(math.isfinite(movement), "Nonfinite evaluated facial movement.")
            if original.z < PROTECTED_Z:
                protected_max = max(protected_max, movement)
            else:
                face_max = max(face_max, movement)
        require(protected_max <= EPSILON, f"Protected body geometry moved by {protected_max:.8f} m.")
        require(face_max > EPSILON, "The key did not change the evaluated facial surface.")
    except Exception:
        if key is not None:
            body.shape_key_remove(key)
        if body.active_shape_key_index != active_index:
            body.active_shape_key_index = active_index
        bpy.context.view_layer.update()
        raise

    print(json.dumps({
        "object": body.name,
        "shape_key": KEY_NAME,
        "control_count": len(local_deltas),
        "source_triangles": sum(len(poly.vertices) - 2 for poly in body.data.polygons),
        "evaluated_triangles": sum(len(face) - 2 for face in after_topology[2]),
        "max_face_movement_m": face_max,
        "max_protected_body_movement_m": protected_max,
    }))


apply_face_controls()