from hashlib import sha256
from pathlib import Path

CHECKPOINT_SHA = "4ab77d80120b857b5109e662661a0b1f4cf196fb11fa9c2d94686bb41c36fe73"
PACKAGE_SHA = "792b55d8fd0d0e63ab9f6eef8481a5730cb0477769c54183aae5289d80ad1b81"
PACKAGE_NAME = "face-native-c125-clean-scalp-and-lip-controls.json"
SCALP = "SM_Hair_CroppedScalp"
BODY = "SM_BaseBody"
KEY = "Tarin_CupidBowAndCommissurePlanes"

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def source_data():
    require(bool(bpy.data.filepath), "Expected a loaded ckpt_125 checkpoint.")
    checkpoint = Path(bpy.data.filepath).resolve()
    require(checkpoint.is_file() and len(checkpoint.parents) >= 3, "Checkpoint path is unavailable.")
    digest = sha256()
    with checkpoint.open(mode="rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            digest.update(block)
    require(digest.hexdigest() == CHECKPOINT_SHA, "Loaded checkpoint does not match ckpt_125.")
    package = checkpoint.parents[2] / PACKAGE_NAME
    require(package.is_file(), f"Missing measured controls: {package}")
    with package.open(mode="rb") as stream:
        raw = stream.read(8_388_609)
    require(len(raw) <= 8_388_608 and sha256(raw).hexdigest() == PACKAGE_SHA,
            f"Measured controls failed integrity verification: {package}")
    return json.loads(raw)

def index_ok(value, count):
    return type(value) is int and 0 <= value < count

def finite_row(row, width):
    return (isinstance(row, list) and len(row) == width and
            all(type(v) in (float, int) and math.isfinite(v) and abs(v) <= 1000 for v in row))

def scalp_tables(data, old):
    points = data["vertices_local_m"]
    faces = data["polygons"]
    uv = data["loop_uv"]
    nearest = data["nearest_previous_vertices"]
    require(all(isinstance(table, list) for table in (points, faces, uv, nearest)), "Invalid scalp tables.")
    require(len(points) == len(nearest) == 5954 and len(faces) == 6048 and len(uv) == 24000,
            "Unexpected native scalp table sizes.")
    require(all(finite_row(p, 3) for p in points), "Invalid scalp coordinate.")
    require(all(finite_row(p, 2) for p in uv), "Invalid scalp UV.")
    require(all(index_ok(i, len(old.vertices)) for i in nearest), "Invalid source weight index.")
    edges = {}
    adjacent = [set() for _ in points]
    total = 0
    for face in faces:
        require(isinstance(face, list) and len(face) in (3, 4) and
                all(index_ok(i, len(points)) for i in face) and len(set(face)) == len(face),
                "Invalid native scalp polygon.")
        total += len(face)
        for a, b in zip(face, face[1:] + face[:1]):
            edge = (min(a, b), max(a, b))
            signed = 1 if a < b else -1
            if edge in edges:
                require(edges[edge] == -signed, "Scalp edge has inconsistent winding or too many faces.")
                edges[edge] = 0
            else:
                edges[edge] = signed
            adjacent[a].add(b)
            adjacent[b].add(a)
    require(total == len(uv) and not any(edges.values()) and len(points) - len(edges) + len(faces) == 2,
            "Scalp is not a closed shell with the supplied UV loops.")
    visited = {0}
    stack = [0]
    while stack:
        remaining = adjacent[stack.pop()] - visited
        visited.update(remaining)
        stack.extend(remaining)
    require(len(visited) == len(points), "Scalp contains disconnected or unused vertices.")
    return {"points": points, "faces": faces, "uv": uv, "nearest": nearest}

def lip_deltas(table, body):
    inverse = body.matrix_world.to_3x3().inverted()
    head = body.vertex_groups.get("ANAT_Head")
    require(head is not None, "Missing ANAT_Head on the continuous body.")
    require(isinstance(table, (list, dict)) and len(table) == 291, "Unexpected lip control table size.")
    result = {}
    if isinstance(table, dict):
        rows = ((int(i), xyz) for i, xyz in table.items())
    else:
        def unpack(row):
            if isinstance(row, dict):
                return row["vertex_id"], row["delta_world_um"]
            if len(row) == 2:
                return row[0], row[1]
            require(len(row) == 4, "Invalid lip control row.")
            return row[0], row[1:]
        rows = (unpack(row) for row in table)
    for index, xyz in rows:
        require(index_ok(index, len(body.data.vertices)) and index not in result, "Invalid lip vertex ID.")
        require(isinstance(xyz, (list, tuple)) and len(xyz) == 3 and
                all(type(v) is int and abs(v) <= 25000 for v in xyz), "Invalid lip offset in micrometres.")
        require(any(g.group == head.index for g in body.data.vertices[index].groups),
                f"Lip vertex {index} lies outside ANAT_Head.")
        result[index] = inverse @ (Vector(xyz) * 1e-6)
    return result

def restore_slots(obj, slots):
    for index, slot in enumerate(slots):
        obj.material_slots[index].link = slot["link"]
        if slot["link"] == "OBJECT":
            obj.material_slots[index].material = slot["material"]

def transfer():
    data = source_data()
    body = scene.objects.get(BODY)
    hair = scene.objects.get(SCALP)
    require(all(obj is not None and obj.type == "MESH" and obj.mode == "OBJECT" for obj in (body, hair)),
            "Expected the scoped body and scalp meshes in Object Mode.")
    old = hair.data
    old_uv = old.uv_layers.active
    require(old_uv is not None, "The original cropped scalp has no active UV layer.")
    keys = body.data.shape_keys
    require(keys is not None and keys.use_relative and keys.reference_key.name == "Basis",
            "The body has no existing relative Basis.")
    require(keys.key_blocks.get(KEY) is None, f"Body already has {KEY}.")
    tables = scalp_tables(data=data[SCALP], old=old)
    deltas = lip_deltas(table=data[BODY][KEY], body=body)
    uv_name = old_uv.name
    materials = list(old.materials)
    slots = [{"link": slot.link, "material": slot.material} for slot in hair.material_slots]
    groups = list(hair.vertex_groups)
    weights = [[(membership.group, membership.weight) for membership in vertex.groups]
               for vertex in old.vertices]
    require(all(index_ok(i, len(groups)) for row in weights for i, _ in row), "Invalid original scalp group.")
    fake_user = old.use_fake_user
    active_key = body.active_shape_key_index
    before = bt.evaluated_world_vertices(obj=body)
    require(bool(before), "Could not sample the evaluated body.")
    new = bpy.data.meshes.new(name="Mesh_Tarin_CroppedScalp_C125")
    control = None
    try:
        new.from_pydata(vertices=tables["points"], edges=[], faces=tables["faces"])
        require(not new.validate(verbose=False, clean_customdata=False), "Blender rejected the native scalp mesh.")
        require(len(new.loops) == len(tables["uv"]) and len(new.polygons) == len(tables["faces"]),
                "Native scalp loop order could not be transferred.")
        for material in materials:
            new.materials.append(material)
        uv_layer = new.uv_layers.new(name=uv_name, do_init=False)
        uv_layer.uv.foreach_set("vector", [value for pair in tables["uv"] for value in pair])
        for polygon in new.polygons:
            polygon.use_smooth = True
        new.update()
        old.use_fake_user = True
        hair.data = new
        restore_slots(obj=hair, slots=slots)
        for index, previous in enumerate(tables["nearest"]):
            for group_index, weight in weights[previous]:
                groups[group_index].add(index=[index], weight=weight, type="REPLACE")
        control = body.shape_key_add(name=KEY, from_mix=False)
        control.relative_key = body.data.shape_keys.reference_key
        zero = Vector((0.0, 0.0, 0.0))
        for index, basis_point in enumerate(control.relative_key.data):
            control.data[index].co = basis_point.co + deltas.get(index, zero)
        control.value = 1.0
        body.active_shape_key_index = active_key
        bpy.context.view_layer.update()
        after = bt.evaluated_world_vertices(obj=body)
        evaluated_scalp = bt.evaluated_world_vertices(obj=hair)
        require(len(before) == len(after), "Body evaluated topology changed.")
        require(bool(evaluated_scalp) and all(math.isfinite(v) for p in evaluated_scalp for v in p),
                "Scalp evaluated geometry is empty or nonfinite.")
        require(all(math.isfinite(v) for p in after for v in p), "Body evaluated geometry is nonfinite.")
        outside = max(((a - b).length for a, b in zip(before, after) if a.z <= 1.50), default=0.0)
        require(outside <= 1e-7, f"The accepted body pose moved below the upper neck by {outside:.9f} m.")
        require(any((a - b).length_squared > 1e-14 for a, b in zip(before, after)),
                "Lip controls had no evaluated effect.")
    except Exception:
        if control is not None:
            body.shape_key_remove(control)
            body.active_shape_key_index = active_key
        if hair.data == new:
            hair.data = old
            restore_slots(obj=hair, slots=slots)
        old.use_fake_user = fake_user
        if new.users == 0:
            bpy.data.meshes.remove(new)
        bpy.context.view_layer.update()
        raise
    print(json.dumps({"scalp_source_triangles": sum(len(face) - 2 for face in tables["faces"]),
                      "scalp_evaluated_vertices": len(evaluated_scalp),
                      "scalp_max_z_m": max(p.z for p in evaluated_scalp),
                      "lip_control_vertices": len(deltas), "outside_body_max_delta_m": outside}))

transfer()