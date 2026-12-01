from hashlib import sha256
from pathlib import Path

BODY = "SM_BaseBody"
KEY = "Tarin_FairedEyelidSectionsAndContinuousProfile"
SOURCE_SHA = "5d7ccde6a8a38b6b25305b0e96f6f99d2d985af7150d72336414bd12b7913d47"
CONTROL_SHA = "0af025df611c93172889ef8fb7c446345cfbcaacec32e4be0eadc3cb58fb3410"
CONTROL_FILE = "face-native-c142-faired-lids-and-continuous-profile-controls.json"
CONTROL_COUNT = 2089
TOLERANCE_M = 0.000002

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def verify_source(path):
    digest = sha256()
    with path.open(mode="rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    require(digest.hexdigest() == SOURCE_SHA, f"ckpt_142 source mismatch: {path}")

def containers(value):
    yield value
    if isinstance(value, dict):
        for child in value.values():
            if isinstance(child, (dict, list)):
                yield from containers(value=child)
    elif isinstance(value, list):
        for child in value:
            if isinstance(child, (dict, list)):
                yield from containers(value=child)

def xyz(value):
    if isinstance(value, dict):
        for axes in (("x", "y", "z"), ("dx", "dy", "dz"),
                     ("x_um", "y_um", "z_um"), ("dx_um", "dy_um", "dz_um")):
            if all(axis in value for axis in axes):
                return xyz(value=[value[axis] for axis in axes])
    if isinstance(value, list) and len(value) == 3:
        if all(type(component) in (int, float) and math.isfinite(component) for component in value):
            return tuple(value)
    raise ValueError("Expected a signed XYZ control vector")

def record(row):
    if isinstance(row, dict):
        id_fields = ("vertex_id", "vertex_index", "vertex", "index", "id", "i", "vid", "v")
        field = next(field for field in id_fields if field in row)
        index = row[field]
        try:
            return index, xyz(value=row)
        except ValueError:
            vectors = []
            for name, value in row.items():
                if name != field:
                    try:
                        vectors.append(xyz(value=value))
                    except ValueError:
                        pass
            if len(vectors) == 1:
                return index, vectors[0]
    elif isinstance(row, list):
        if len(row) == 4:
            return row[0], xyz(value=row[1:])
        if len(row) == 2:
            return row[0], xyz(value=row[1])
    raise ValueError("Unrecognized vertex control record")

def table(rows, vertex_count):
    offsets = {}
    for index, delta in rows:
        if isinstance(index, str) and index.isascii() and index.isdecimal():
            index = int(index)
        if type(index) is not int or not 0 <= index < vertex_count or index in offsets:
            raise ValueError(f"Invalid or duplicate native vertex ID: {index}")
        offsets[index] = delta
    if len(offsets) != CONTROL_COUNT:
        raise ValueError("Unexpected native control count")
    return offsets

def read_controls(path, vertex_count):
    payload = path.read_bytes()
    require(sha256(payload).hexdigest() == CONTROL_SHA, f"Control checksum mismatch: {path}")
    body_doc = json.loads(payload)[BODY]
    named_nodes = []
    for node in containers(value=body_doc):
        if isinstance(node, dict):
            if KEY in node:
                named_nodes.append(node[KEY])
            if any(node.get(field) == KEY for field in ("name", "key", "key_name", "shape_key", "shape_key_name")):
                named_nodes.append(node)
    candidates = []
    for root in named_nodes:
        for node in containers(value=root):
            try:
                if isinstance(node, dict):
                    if len(node) == CONTROL_COUNT:
                        rows = ((index, xyz(value=delta)) for index, delta in node.items())
                        candidates.append(table(rows=rows, vertex_count=vertex_count))
                    arrays = [value for value in node.values() if isinstance(value, list) and len(value) == CONTROL_COUNT]
                    if len(arrays) == 2:
                        ids = next(array for array in arrays if type(array[0]) in (int, str))
                        vectors = next(array for array in arrays if array is not ids)
                        rows = ((index, xyz(value=delta)) for index, delta in zip(ids, vectors))
                        candidates.append(table(rows=rows, vertex_count=vertex_count))
                elif isinstance(node, list) and len(node) == CONTROL_COUNT:
                    candidates.append(table(rows=(record(row=row) for row in node), vertex_count=vertex_count))
            except (ValueError, TypeError, StopIteration):
                continue
    require(bool(candidates), f"No valid {CONTROL_COUNT}-vertex table for {KEY}")
    require(all(candidate == candidates[0] for candidate in candidates), f"Ambiguous controls for {KEY}")
    return candidates[0]

def evaluated_snapshot(obj):
    graph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh()
    try:
        transform = evaluated.matrix_world.copy()
        faces = tuple(tuple(poly.vertices) for poly in mesh.polygons)
        return {
            "points": [transform @ vertex.co for vertex in mesh.vertices],
            "faces": faces,
            "edges": tuple(tuple(edge.vertices) for edge in mesh.edges),
            "triangles": sum(len(face) - 2 for face in faces),
        }
    finally:
        evaluated.to_mesh_clear()

def mesh_inventory(target_scene):
    return tuple(sorted(obj.name for obj in target_scene.objects if obj.type == "MESH"))

require(bool(bpy.data.filepath), "No loaded ckpt_142 file to verify")
source = Path(bpy.data.filepath).resolve()
verify_source(path=source)
body = scene.objects.get(BODY)
require(body is not None and body.type == "MESH", f"Missing continuous body: {BODY}")
keys = body.data.shape_keys
require(keys is not None and keys.use_relative and keys.reference_key is not None, "Expected the approved relative Basis stack")
require(keys.key_blocks.get(KEY) is None, f"Control key already exists: {KEY}")
basis = keys.reference_key
vertex_count = len(body.data.vertices)
require(len(basis.data) == vertex_count, "Basis vertex count does not match native body")
controls = read_controls(path=source.parents[2] / CONTROL_FILE, vertex_count=vertex_count)
original_values = {block.name: float(block.value) for block in keys.key_blocks}
original_inventory = mesh_inventory(target_scene=scene)
bpy.context.view_layer.update()
before = evaluated_snapshot(obj=body)
raw_triangles = sum(len(poly.vertices) - 2 for poly in body.data.polygons)
raw_quads = sum(len(poly.vertices) == 4 for poly in body.data.polygons)
inverse_world = body.matrix_world.to_3x3().inverted()
world_offsets = {index: Vector(delta) * 1e-6 for index, delta in controls.items()}
local_offsets = {index: inverse_world @ delta for index, delta in world_offsets.items()}
zero = Vector((0.0, 0.0, 0.0))
native_evaluation = not any(mod.show_viewport for mod in body.modifiers)
new_key = None

try:
    new_key = body.shape_key_add(name=KEY, from_mix=False)
    require(new_key.name == KEY, "Unexpected shape-key name")
    new_key.relative_key = basis
    for index in range(vertex_count):
        new_key.data[index].co = new_key.relative_key.data[index].co + local_offsets.get(index, zero)
    new_key.value = 1.0
    bpy.context.view_layer.update()
    after = evaluated_snapshot(obj=body)
    require(len(after["points"]) == len(before["points"]), "Evaluated vertex count changed")
    require(after["faces"] == before["faces"] and after["edges"] == before["edges"], "Evaluated topology changed")
    require(mesh_inventory(target_scene=scene) == original_inventory, "Scene mesh inventory changed")
    require(len(keys.key_blocks) == len(original_values) + 1, "Unexpected shape-key stack change")
    require(all(keys.key_blocks[name].value == value for name, value in original_values.items()), "An approved shape value changed")
    max_change = 0.0
    max_outside = 0.0
    max_native_error = 0.0
    for index, (old, new) in enumerate(zip(before["points"], after["points"])):
        displacement = new - old
        distance = displacement.length
        max_change = max(max_change, distance)
        outside = old.z < 1.48 or old.z > 1.79 or abs(old.x) > 0.12
        if outside or (native_evaluation and index not in controls):
            max_outside = max(max_outside, distance)
        if native_evaluation:
            max_native_error = max(max_native_error, (displacement - world_offsets.get(index, zero)).length)
    require(max_change > TOLERANCE_M, "Control key made no measurable evaluated change")
    require(max_outside <= TOLERANCE_M, "Evaluated vertices outside the facial edit moved")
    require(max_native_error <= TOLERANCE_M, "Evaluated offsets do not match the verified controls")
except Exception:
    if new_key is not None:
        body.shape_key_remove(key=new_key)
        bpy.context.view_layer.update()
    raise

print(json.dumps({
    "phase": PHASE,
    "source_sha256": SOURCE_SHA,
    "controls_sha256": CONTROL_SHA,
    "object": body.name,
    "shape_key": KEY,
    "shape_value": new_key.value,
    "native_control_ids": len(controls),
    "source_triangles": raw_triangles,
    "source_quads": raw_quads,
    "evaluated_triangles": after["triangles"],
    "max_evaluated_change_mm": round(max_change * 1000.0, 6),
    "max_outside_change_mm": round(max_outside * 1000.0, 6),
    "max_native_offset_error_mm": round(max_native_error * 1000.0, 6) if native_evaluation else None,
    "evaluated_topology_unchanged": True,
    "mesh_inventory_unchanged": True,
}, sort_keys=True))