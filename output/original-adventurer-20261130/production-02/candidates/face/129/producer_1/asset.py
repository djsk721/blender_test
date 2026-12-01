from array import array
from hashlib import sha256
from math import isfinite
from pathlib import Path

COUNTS = {
    "SM_BaseBody": 953,
    "SM_Hair_CroppedScalp": 102,
    "SM_Hair_CrownRoll": 16,
    "SM_Hair_BrowRoll": 11,
    "SM_Hair_NapeRoll": 59,
}
CHECKPOINT_SHA = "15707ed743e455e6380f4d2c14909953ba29c4514298d78ba87f5441a848137f"
TABLE_SHA = "033c660e43d4b035ef890c33d1a817d5e58e523c31f7bfbe3f4215e8ca23755e"
TABLE_FILE = "face-native-c140-lip-and-hairline-editable-controls.json"
KEY_FIELDS = ("shape_key_name", "key_name", "new_key_name", "shape_key", "new_key", "key", "name")
ID_FIELDS = ("vertex_id", "vertex_index", "vertex", "vid", "index", "id", "i", "v")

def require(*, condition, message):
    if not condition:
        raise RuntimeError(message)

def checked_controls(*, filepath):
    require(condition=bool(filepath), message="The harness must load ckpt_140 before applying its vertex tables.")
    checkpoint = Path(filepath).resolve(strict=True)
    digest = sha256()
    with checkpoint.open(mode="rb") as source:
        while True:
            chunk = source.read(1048576)
            if not chunk:
                break
            digest.update(chunk)
    require(condition=digest.hexdigest() == CHECKPOINT_SHA, message=f"Unexpected checkpoint bytes: {checkpoint}")
    path = checkpoint.parents[2] / TABLE_FILE
    payload = path.read_bytes()
    require(condition=sha256(payload).hexdigest() == TABLE_SHA, message=f"Control table checksum mismatch: {path}")
    return json.loads(payload)["shape_key_tables"]

def index_of(*, value):
    if type(value) is int and value >= 0:
        return value
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        return int(value)
    raise ValueError("Expected a native vertex ID")

def xyz_um(*, value):
    if isinstance(value, dict):
        for fields in (("x", "y", "z"), ("dx", "dy", "dz"),
                       ("x_um", "y_um", "z_um"), ("dx_um", "dy_um", "dz_um")):
            if all(field in value for field in fields):
                return xyz_um(value=[value[field] for field in fields])
        for field in ("world_xyz_um", "delta_world_um", "world_delta_um", "offset_world_um",
                      "offset_um", "delta_um", "xyz_um", "delta", "offset"):
            if field in value:
                return xyz_um(value=value[field])
    if isinstance(value, list) and len(value) == 3:
        if all(type(component) in (int, float) and isfinite(component) for component in value):
            return tuple(value)
    raise ValueError("Expected three finite world-space micrometre offsets")

def control_row(*, row):
    if isinstance(row, dict):
        for field in ID_FIELDS:
            if field in row:
                return index_of(value=row[field]), xyz_um(value=row)
    if isinstance(row, list) and len(row) in (2, 4):
        delta = row[1] if len(row) == 2 else row[1:]
        return index_of(value=row[0]), xyz_um(value=delta)
    raise ValueError("Expected a vertex ID and three offsets")

def native_table(*, table, name, count, vertex_count):
    candidates = []

    def accept(*, pairs, key_name):
        deltas = dict(pairs)
        if len(deltas) == count and all(index < vertex_count for index in deltas):
            candidates.append({"key_name": key_name, "deltas": deltas})

    def visit(*, node, key_name=None):
        if isinstance(node, list):
            if len(node) == count:
                try:
                    accept(pairs=[control_row(row=row) for row in node], key_name=key_name)
                except ValueError:
                    pass
            elif len(node) == 1 and isinstance(node[0], dict):
                visit(node=node[0], key_name=key_name)
            return
        if not isinstance(node, dict):
            return
        explicit_name = next((node[field] for field in KEY_FIELDS
                              if isinstance(node.get(field), str) and node[field].strip()), None)
        key_name = explicit_name or key_name
        indexed = [field for field in node if field.isascii() and field.isdecimal()]
        if len(indexed) == count:
            try:
                accept(pairs=[(index_of(value=field), xyz_um(value=node[field])) for field in indexed],
                       key_name=key_name)
            except ValueError:
                pass
        columns = [value for value in node.values() if isinstance(value, list) and len(value) == count]
        for ids in columns:
            try:
                indices = [index_of(value=value) for value in ids]
            except ValueError:
                continue
            for offsets in columns:
                if offsets is not ids:
                    try:
                        vectors = [xyz_um(value=value) for value in offsets]
                        accept(pairs=list(zip(indices, vectors)), key_name=key_name)
                    except ValueError:
                        pass
        for field, child in node.items():
            if field not in indexed and isinstance(child, (dict, list)):
                nested_name = field if len(node) == 1 and field.startswith(("C140", "CKPT140", "SK_")) else None
                visit(node=child, key_name=key_name or nested_name)

    visit(node=table)
    require(condition=bool(candidates), message=f"{name}: expected {count} unique, in-range native controls")
    selected = candidates[0]
    require(condition=all(item["deltas"] == selected["deltas"] for item in candidates),
            message=f"{name}: ambiguous vertex control tables")
    label = "ClosedLip_JawPlane" if name == "SM_BaseBody" else "HairlineSeat"
    selected["key_name"] = next((item["key_name"] for item in candidates if item["key_name"]), f"C140_{label}")
    return selected

def topology(*, mesh):
    loops = array("i", [0]) * len(mesh.loops)
    sizes = array("i", [0]) * len(mesh.polygons)
    mesh.loops.foreach_get("vertex_index", loops)
    mesh.polygons.foreach_get("loop_total", sizes)
    return {
        "vertices": len(mesh.vertices), "edges": len(mesh.edges), "loops": loops,
        "polygon_sizes": sizes, "tris": len(loops) - 2 * len(sizes),
    }

def snapshot(*, objects):
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    result = {}
    for name, obj in objects.items():
        evaluated = obj.evaluated_get(depsgraph=graph)
        mesh = evaluated.to_mesh()
        try:
            world = evaluated.matrix_world.copy()
            result[name] = {
                "points": [tuple(world @ vertex.co) for vertex in mesh.vertices],
                "evaluated_topology": topology(mesh=mesh),
                "source_tris": len(obj.data.loops) - 2 * len(obj.data.polygons),
            }
        finally:
            evaluated.to_mesh_clear()
    return result

def add_edit(*, obj, control, created):
    if obj.data.shape_keys is None:
        basis = obj.shape_key_add(name="Basis", from_mix=False)
        created.append({"object": obj, "key": basis})
    basis = obj.data.shape_keys.reference_key
    key = obj.shape_key_add(name=control["key_name"], from_mix=False)
    created.append({"object": obj, "key": key})
    require(condition=key.name == control["key_name"], message=f"{obj.name}: key name was altered")
    key.relative_key = basis
    coordinates = array("f", [0.0]) * (3 * len(basis.data))
    basis.data.foreach_get("co", coordinates)
    inverse_linear = obj.matrix_world.to_3x3().inverted()
    for index, offset in control["deltas"].items():
        delta = inverse_linear @ (Vector(offset) * 1e-6)
        start = 3 * index
        coordinates[start:start + 3] = array("f", (coordinates[start + axis] + delta[axis] for axis in range(3)))
    key.data.foreach_set("co", coordinates)
    key.value = 1.0
    obj.data.update()

def apply_checkpoint_edit():
    tables = checked_controls(filepath=bpy.data.filepath)
    objects = {obj.name: obj for obj in scene.objects if obj.type == "MESH"}
    require(condition=all(name in objects and name in tables for name in COUNTS),
            message="A scoped mesh or its control table is missing")
    require(condition=objects["SM_BaseBody"].vertex_groups.get("ANAT_Head") is not None,
            message="SM_BaseBody is missing ANAT_Head")
    edits = {}
    source = {}
    selection = {}
    for name, count in COUNTS.items():
        obj = objects[name]
        data = obj.data
        keys = data.shape_keys
        require(condition=data.users == 1, message=f"{name}: shape key edit would affect shared mesh data")
        control = native_table(table=tables[name], name=name, count=count, vertex_count=len(data.vertices))
        require(condition=keys is None or (keys.use_relative and keys.key_blocks.get(control["key_name"]) is None),
                message=f"{name}: expected relative keys and a new control name")
        edits[name] = control
        source[name] = topology(mesh=data)
        selection[name] = obj.active_shape_key_index

    before = snapshot(objects=objects)
    created = []
    changes = {}
    try:
        for name, control in edits.items():
            add_edit(obj=objects[name], control=control, created=created)
        for name, index in selection.items():
            objects[name].active_shape_key_index = index
        require(condition={obj.name: obj for obj in scene.objects if obj.type == "MESH"} == objects,
                message="The mesh-object inventory changed")
        after = snapshot(objects=objects)
        for name, old in before.items():
            new = after[name]
            require(condition=new["evaluated_topology"] == old["evaluated_topology"],
                    message=f"{name}: evaluated connectivity changed")
            if name not in edits:
                require(condition=new["points"] == old["points"], message=f"{name}: out-of-scope geometry changed")
                continue
            require(condition=topology(mesh=objects[name].data) == source[name],
                    message=f"{name}: source connectivity changed")
            moved = [(a, b) for a, b in zip(old["points"], new["points"]) if a != b]
            require(condition=bool(moved), message=f"{name}: new shape key has no evaluated effect")
            if name == "SM_BaseBody":
                require(condition=all(min(a[2], b[2]) >= 1.50 for a, b in moved),
                        message="Body geometry changed below the upper neck")
            changes[name] = {
                "key": edits[name]["key_name"], "native_controls": len(edits[name]["deltas"]),
                "evaluated_vertices_moved": len(moved),
                "peak_evaluated_delta_mm": round(1000 * max(math.dist(a, b) for a, b in moved), 5),
            }
    except Exception:
        for item in reversed(created):
            item["object"].shape_key_remove(key=item["key"])
        for name, index in selection.items():
            objects[name].active_shape_key_index = index
        bpy.context.view_layer.update()
        raise

    hair = [name for name in objects if name.startswith("SM_Hair_")]
    crown_before = max(point[2] for name in hair for point in before[name]["points"])
    crown_after = max(point[2] for name in hair for point in after[name]["points"])
    print(json.dumps({
        "stage": "ckpt_140_closed_lip_and_hairline",
        "changes": changes,
        "untouched_meshes_verified": len(objects) - len(edits),
        "source_tris": sum(record["source_tris"] for record in after.values()),
        "evaluated_tris": sum(record["evaluated_topology"]["tris"] for record in after.values()),
        "crown_before_m": crown_before,
        "crown_after_m": crown_after,
        "fixed_view_review": "pending_harness",
    }, sort_keys=True))

apply_checkpoint_edit()