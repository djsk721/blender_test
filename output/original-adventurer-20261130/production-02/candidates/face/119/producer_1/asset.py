from array import array
from hashlib import sha256
from pathlib import Path

BODY = "SM_BaseBody"
KEY = "Tarin_ContinuousCanthalCornerWarps"
SOURCE_SHA = "a140fcdba4bf89409631f1cfa08133a151e39ea1b469e4ef9e80b9c09d04ae95"
TABLE_SHA = "20ed87779c61edac0d9f5f73414bdbc18d30790ebbaff9d135bcaaf3deb716ed"
TOL = 0.000001

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def verified_bytes(path, expected):
    data = path.read_bytes()
    actual = sha256(data).hexdigest()
    require(actual == expected, f"SHA-256 mismatch for {path}: {actual}")
    return data

def unique_fields(pairs):
    result = {}
    for name, value in pairs:
        require(name not in result, f"Duplicate JSON field: {name}")
        result[name] = value
    return result

def field(record, names):
    found = [name for name in names if name in record]
    require(len(found) == 1, f"Expected exactly one of {names}")
    return record[found[0]]

def indexed_row(row):
    if isinstance(row, dict):
        index = field(record=row, names=("index", "vertex_index", "vertex", "i", "v"))
        return index, row
    require(isinstance(row, list) and len(row) in (2, 4), "Malformed indexed displacement")
    return row[0], row[1] if len(row) == 2 else row[1:4]

def components(value):
    if isinstance(value, dict):
        vector_fields = ("delta_world_um", "delta_xyz_um", "world_xyz_um", "world_um", "delta_um", "delta", "d")
        if any(name in value for name in vector_fields):
            return components(value=field(record=value, names=vector_fields))
        axes = (("x", "dx", "x_um", "dx_um"), ("y", "dy", "y_um", "dy_um"), ("z", "dz", "z_um", "dz_um"))
        value = [field(record=value, names=names) for names in axes]
    require(isinstance(value, list) and len(value) == 3, "Expected three world displacement components")
    require(all(type(component) is int for component in value), "Displacements must be integer micrometres")
    return value

def read_deltas(table, count, inverse_world):
    require(isinstance(table, (list, dict)) and len(table) == 740, "Expected 740 indexed controls")
    rows = table.items() if isinstance(table, dict) else (indexed_row(row=row) for row in table)
    result = {}
    for index, value in rows:
        if isinstance(index, str) and index.isascii() and index.isdecimal():
            index = int(index)
        require(type(index) is int and 0 <= index < count, f"Invalid vertex index: {index!r}")
        require(index not in result, f"Duplicate vertex index: {index}")
        result[index] = inverse_world @ Vector([component * 1e-6 for component in components(value=value)])
    require(len(result) == 740, "Expected 740 distinct control indices")
    return result

def key_signature(key):
    coordinates = array("f", [0.0]) * (3 * len(key.data))
    key.data.foreach_get("co", coordinates)
    return (
        key.name, key.relative_key.name, key.value, key.mute, key.vertex_group,
        key.slider_min, key.slider_max, key.interpolation, sha256(coordinates).hexdigest(),
    )

def evaluated_body(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        world = evaluated.matrix_world.copy()
        vertices = [world @ vert.co for vert in mesh.vertices]
        faces = tuple(tuple(poly.vertices) for poly in mesh.polygons)
        return vertices, faces
    finally:
        evaluated.to_mesh_clear()

def inventory():
    return {
        obj.name: (obj.as_pointer(), obj.data.as_pointer())
        for obj in scene.objects if obj.type == "MESH"
    }

def replay():
    require(bool(bpy.data.filepath), "The verified source checkpoint is not loaded")
    source = Path(bpy.data.filepath).resolve()
    verified_bytes(path=source, expected=SOURCE_SHA)
    table_path = source.parents[2] / "face-native-c130-coherent-canthal-warp-controls.json"
    document = json.loads(
        verified_bytes(path=table_path, expected=TABLE_SHA),
        object_pairs_hook=unique_fields,
    )

    body = scene.objects.get(BODY)
    require(body is not None and body.type == "MESH", f"Missing continuous mesh {BODY}")
    require(not any(obj != body and obj.type == "MESH" and obj.data == body.data for obj in bpy.data.objects),
            "The continuous body mesh is shared by another object")
    head_group = body.vertex_groups.get("ANAT_Head")
    require(head_group is not None, "Missing ANAT_Head")
    keys = body.data.shape_keys
    require(keys is not None and keys.use_relative, "Expected the original relative key stack")
    basis = keys.reference_key
    require(basis is not None and basis.name == "Basis", "Missing original Basis")
    require(keys.key_blocks.get(KEY) is None, f"{KEY} already exists")
    require(not body.show_only_shape_key, "The visible pose is not evaluating the full relative key stack")
    require(len(basis.data) == len(body.data.vertices), "Basis vertex count mismatch")

    bpy.context.view_layer.update()
    deltas = read_deltas(
        table=document[BODY][KEY],
        count=len(basis.data),
        inverse_world=body.matrix_world.to_3x3().inverted(),
    )
    previous_keys = tuple(key_signature(key=key) for key in keys.key_blocks)
    previous_index = body.active_shape_key_index
    previous_inventory = inventory()
    companions = {
        obj.name: bt.evaluated_world_vertices(obj=obj)
        for obj in scene.objects if obj.type == "MESH" and obj != body
    }
    before, faces_before = evaluated_body(obj=body)
    head_before = bt.evaluated_world_vertices(obj=body, group_index=head_group.index)
    require(bool(head_before), "ANAT_Head has no sampled geometry")

    layer = None
    try:
        layer = body.shape_key_add(name=KEY, from_mix=False)
        require(layer.name == KEY, "Unexpected key name suffix")
        layer.relative_key = basis
        zero = Vector((0.0, 0.0, 0.0))
        for index, point in enumerate(layer.data):
            point.co = layer.relative_key.data[index].co + deltas.get(index, zero)
        layer.value = 1.0
        body.active_shape_key_index = previous_index
        body.data.update()
        bpy.context.view_layer.update()

        require(layer.relative_key == basis and layer.value == 1.0 and not layer.mute,
                "The canthal replay layer is not active over Basis")
        require(tuple(key_signature(key=key) for key in keys.key_blocks if key.name != KEY) == previous_keys,
                "The previous shape keys changed")
        for index, point in enumerate(layer.data):
            require(point.co == basis.data[index].co + deltas.get(index, zero),
                    f"Unexpected key coordinate at vertex {index}")

        after, faces_after = evaluated_body(obj=body)
        require(len(after) == len(before) and faces_after == faces_before, "Evaluated body topology changed")
        movement = [(new - old).length for old, new in zip(before, after)]
        require(all(math.isfinite(distance) for distance in movement), "Non-finite evaluated body displacement")
        outside = max((distance for old, distance in zip(before, movement) if old.z < 1.50), default=0.0)
        require(outside <= TOL, f"Body moved below the face and upper neck: {outside:.8g} m")
        require(max(movement, default=0.0) > TOL, "The replay produced no evaluated displacement")
        require(inventory() == previous_inventory, "Mesh inventory changed")
        for name, previous in companions.items():
            current = bt.evaluated_world_vertices(obj=scene.objects[name])
            require(len(current) == len(previous) and
                    all((new - old).length <= TOL for old, new in zip(previous, current)),
                    f"Companion mesh moved: {name}")

        head_after = bt.evaluated_world_vertices(obj=body, group_index=head_group.index)
        require(len(head_after) == len(head_before), "Head sample count changed")
        print(json.dumps({
            "body": BODY,
            "relative_key": KEY,
            "indexed_controls": len(deltas),
            "source_triangles": sum(len(poly.vertices) - 2 for poly in body.data.polygons),
            "evaluated_triangles": sum(len(face) - 2 for face in faces_after),
            "examined_companion_meshes": len(companions),
            "head_sample_count": len(head_after),
            "head_z_min_max_m": [min(co.z for co in head_after), max(co.z for co in head_after)],
            "max_evaluated_displacement_m": max(movement),
            "max_displacement_below_face_and_upper_neck_m": outside,
        }))
    except Exception:
        if layer is not None:
            body.shape_key_remove(layer)
            body.active_shape_key_index = previous_index
            bpy.context.view_layer.update()
        raise

replay()