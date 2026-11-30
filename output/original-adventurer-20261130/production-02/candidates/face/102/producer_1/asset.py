from array import array
from hashlib import sha256
from pathlib import Path
from mathutils.bvhtree import BVHTree

BODY = "SM_BaseBody"
LEFT = "SM_Ear_ConchaHelix_L"
RIGHT = "SM_Ear_ConchaHelix_R"
COUNTS = {BODY: [2, 141], LEFT: [768], RIGHT: [768]}
SOURCE_SHA = "6b74ce682f67e857acbaa9c34b8b13f00aaef1ef12c76f23d8917522ff99baa6"
CONTROL_SHA = "2a741e499573f9b9ed0d921f8df8ada809d672e388913d605fb77abde7f354fe"
CONTROL_FILE = "face-native-c113-ear-attachment-and-mouth-controls.json"

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def unique_fields(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate JSON fields")
    return result

def entries(node, mesh_name):
    if isinstance(node, dict):
        if mesh_name in node:
            yield node[mesh_name]
        elif any(node.get(field) == mesh_name for field in ("object", "object_name", "mesh", "mesh_name", "name")):
            yield {k: v for k, v in node.items() if v != mesh_name}
        else:
            for child in node.values():
                yield from entries(node=child, mesh_name=mesh_name)
    elif isinstance(node, list):
        for child in node:
            yield from entries(node=child, mesh_name=mesh_name)

INDEX_FIELDS = ("index", "vertex_index", "vertex", "vid", "i", "id")
DELTA_FIELDS = ("delta_world_um", "world_delta_um", "delta_um", "world_xyz_um", "xyz_um", "delta", "xyz")

def vertex_rows(node):
    if isinstance(node, dict) and node and all(k.isdecimal() for k in node):
        return [(int(k), v) for k, v in node.items()]
    if not isinstance(node, list) or not node:
        return None
    if all(isinstance(row, list) and len(row) == 4 and type(row[0]) is int for row in node):
        return [(row[0], row[1:]) for row in node]
    if all(isinstance(row, list) and len(row) == 2 and type(row[0]) is int for row in node):
        return [(row[0], row[1]) for row in node]
    if all(isinstance(row, list) and len(row) == 3 and all(type(v) is int for v in row) for row in node):
        return list(enumerate(node))
    if all(isinstance(row, dict) and any(k in row for k in INDEX_FIELDS) for row in node):
        return [(next(row[k] for k in INDEX_FIELDS if k in row),
                 next((row[k] for k in DELTA_FIELDS if k in row), [row.get(k) for k in ("x", "y", "z")]))
                for row in node]
    return None

def controls(node, label=None):
    explicit = ("shape_key_name", "shape_key", "key_name", "key", "name")
    if isinstance(node, dict):
        label = next((node[k] for k in explicit if isinstance(node.get(k), str)), label)
    rows = vertex_rows(node=node)
    if rows is not None:
        require(isinstance(label, str) and label.strip(), "Missing explicit shape-key name")
        yield label, rows
    elif isinstance(node, dict):
        wrappers = ("shape", "key", "control", "delta", "displacement", "offset", "vertex", "micromet",
                    "world", "xyz", "data", "edit", "um", "adjustment")
        for field, child in node.items():
            if isinstance(child, (dict, list)):
                wrapper = field.lower().replace("-", "_").split("_")[0]
                carry = field.isdecimal() or any(wrapper.startswith(w) for w in wrappers)
                yield from controls(node=child, label=label if carry else field)
    elif isinstance(node, list):
        for child in node:
            yield from controls(node=child, label=label)

def load_controls():
    require(bool(bpy.data.filepath), "The registered ckpt_113 must already be loaded")
    checkpoint = Path(bpy.data.filepath).resolve()
    with checkpoint.open(mode="rb") as stream:
        digest = sha256()
        for chunk in iter(lambda: stream.read(1048576), b""):
            digest.update(chunk)
    require(digest.hexdigest() == SOURCE_SHA, "Open scene is not the verified ckpt_113 source")
    candidate = checkpoint.parents[2] / CONTROL_FILE
    if not candidate.is_file():
        candidate = Path("/home/jhkim/tools/blender_test/output/original-adventurer-20261130") / CONTROL_FILE
    raw = candidate.read_bytes()
    require(sha256(raw).hexdigest() == CONTROL_SHA, "C113 control file checksum mismatch")
    payload = json.loads(raw, object_pairs_hook=unique_fields)
    result = {}
    for mesh_name, expected in COUNTS.items():
        records = list(entries(node=payload, mesh_name=mesh_name))
        require(len(records) == 1, f"Expected one control record for {mesh_name}")
        found = list(controls(node=records[0]))
        require(sorted(len(rows) for _, rows in found) == expected, f"Unexpected control counts for {mesh_name}")
        spec = {}
        for name, rows in found:
            require(name not in spec, f"Duplicate control key: {name}")
            values = {}
            for index, xyz in rows:
                require(type(index) is int and index >= 0 and index not in values, f"Invalid vertex index in {name}")
                require(isinstance(xyz, list) and len(xyz) == 3 and all(type(v) is int for v in xyz),
                        f"Invalid world micrometre displacement in {name}:{index}")
                values[index] = Vector(xyz) * 1e-6
            if mesh_name == BODY and len(rows) == 2:
                require(set(values) == {9671, 9672}, "Oral return indices do not match C113")
            spec[name] = values
        result[mesh_name] = spec
    return result

def packed(items, field, width, kind="f"):
    values = array(kind, [0]) * (len(items) * width)
    items.foreach_get(field, values)
    return values

def source_signature(obj):
    mesh = obj.data
    return {
        "vertices": packed(items=mesh.vertices, field="co", width=3),
        "loops": packed(items=mesh.loops, field="vertex_index", width=1, kind="i"),
        "faces": tuple((p.loop_start, p.loop_total, p.material_index) for p in mesh.polygons),
        "groups": tuple((g.name, g.lock_weight) for g in obj.vertex_groups),
        "weights": tuple(tuple((g.group, g.weight) for g in v.groups) for v in mesh.vertices),
        "transform": tuple(tuple(row) for row in obj.matrix_world),
        "uv": tuple((layer.name, layer.active, layer.active_render, packed(items=layer.uv, field="vector", width=2))
                    for layer in mesh.uv_layers),
        "materials": tuple(slot.material for slot in obj.material_slots),
    }

def key_signature(obj, names):
    blocks = obj.data.shape_keys.key_blocks if obj.data.shape_keys else ()
    return {n: (blocks[n].relative_key.name, blocks[n].value, blocks[n].mute, blocks[n].vertex_group,
                packed(items=blocks[n].data, field="co", width=3)) for n in names}

def evaluated(obj, graph, topology=True):
    eo = obj.evaluated_get(graph)
    mesh = eo.to_mesh()
    try:
        world = eo.matrix_world.copy()
        points = [world @ v.co for v in mesh.vertices]
        if not topology:
            return {"points": points}
        mesh.calc_loop_triangles()
        return {"points": points, "triangles": [tuple(t.vertices) for t in mesh.loop_triangles],
                "faces": [tuple(p.vertices) for p in mesh.polygons]}
    finally:
        eo.to_mesh_clear()

def tree_for(sample):
    return BVHTree.FromPolygons(sample["points"], sample["triangles"], all_triangles=True, epsilon=0.0)

def self_pairs(sample, tree):
    tris = [set(t) for t in sample["triangles"]]
    return {(i, j) for i, j in tree.overlap(tree) if i < j and tris[i].isdisjoint(tris[j])}

def visible_profile_area(samples, trees, occluders):
    points = samples["before"][LEFT]["points"] + samples["after"][LEFT]["points"]
    pitch = 0.0004
    y0 = math.floor(min(v.y for v in points) / pitch)
    y1 = math.ceil(max(v.y for v in points) / pitch)
    z0 = math.floor(min(v.z for v in points) / pitch)
    z1 = math.ceil(max(v.z for v in points) / pitch)
    x = max(v.x for v in points) + 0.25
    direction = Vector((-1.0, 0.0, 0.0))
    area = {}
    for state, by_mesh in trees.items():
        ear = by_mesh[LEFT]
        others = [by_mesh[BODY], by_mesh[RIGHT], *occluders]
        hits = 0
        for j in range(y0, y1):
            for k in range(z0, z1):
                origin = Vector((x, (j + 0.5) * pitch, (k + 0.5) * pitch))
                _, _, _, depth = ear.ray_cast(origin, direction, 1.0)
                if depth is not None and all(o.ray_cast(origin, direction, max(0.0, depth - 1e-7))[0] is None for o in others):
                    hits += 1
        area[state] = round(hits * (pitch * 1000.0) ** 2, 2)
    return area

data = load_controls()
objects = {name: scene.objects.get(name) for name in COUNTS}
require(all(o and o.type == "MESH" and o.data.users == 1 and o.mode == "OBJECT" and not o.show_only_shape_key
            for o in objects.values()), "Expected three editable, single-user C113 meshes in Object Mode")
require(objects[BODY].vertex_groups.get("ANAT_Head") is not None, "Missing approved ANAT_Head region")
inventory = {o.name: o.as_pointer() for o in scene.objects}
source = {name: source_signature(obj=o) for name, o in objects.items()}
original_names = {name: [k.name for k in o.data.shape_keys.key_blocks] if o.data.shape_keys else []
                  for name, o in objects.items()}
original_keys = {name: key_signature(obj=o, names=original_names[name]) for name, o in objects.items()}
active_indices = {name: o.active_shape_key_index for name, o in objects.items()}
for name, obj in objects.items():
    require(not obj.data.shape_keys or obj.data.shape_keys.use_relative, f"Nonrelative key stack on {name}")
    require(not set(data[name]).intersection(original_names[name]), f"Control key already exists on {name}")
    require(all(i < len(obj.data.vertices) for field in data[name].values() for i in field), f"Invalid topology on {name}")

bpy.context.view_layer.update()
graph = bpy.context.evaluated_depsgraph_get()
samples = {"before": {name: evaluated(obj=o, graph=graph) for name, o in objects.items()}, "after": {}}
hair = [tree_for(sample=evaluated(obj=o, graph=graph)) for o in scene.objects
        if o.type == "MESH" and o.name.startswith("SM_Hair") and not o.hide_render]
trees = {"before": {n: tree_for(sample=s) for n, s in samples["before"].items()}, "after": {}}
added = {name: [] for name in objects}
log = {"checkpoint_sha256": SOURCE_SHA, "controls_sha256": CONTROL_SHA, "meshes": {},
       "production_views": "pending harness capture", "independent_visual_reviews": "pending three fresh reviews"}
try:
    for name, obj in objects.items():
        if not original_names[name]:
            basis = obj.shape_key_add(name="Basis", from_mix=False)
            added[name].append(basis.name)
        inverse = obj.matrix_world.to_3x3().inverted()
        for label, field in data[name].items():
            key = obj.shape_key_add(name=label, from_mix=False)
            added[name].append(key.name)
            require(key.name == label, f"Blender could not preserve key name: {label}")
            key.relative_key = obj.data.shape_keys.reference_key
            base = packed(items=key.relative_key.data, field="co", width=3)
            coords = base[:]
            for index, world_delta in field.items():
                local = inverse @ world_delta
                for axis in range(3):
                    coords[index * 3 + axis] = base[index * 3 + axis] + local[axis]
            key.data.foreach_set("co", coords)
            require(packed(items=key.data, field="co", width=3) == coords, f"Incomplete editable key: {label}")
            key.value = 0.0
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    for name, obj in objects.items():
        neutral = evaluated(obj=obj, graph=graph, topology=False)["points"]
        before = samples["before"][name]["points"]
        require(len(neutral) == len(before) and all((a - b).length < 5e-7 for a, b in zip(neutral, before)),
                f"Zero-strength keys changed the approved pose on {name}")

    for name, obj in objects.items():
        for label in data[name]:
            obj.data.shape_keys.key_blocks[label].value = 1.0
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    for name, obj in objects.items():
        require(source_signature(obj=obj) == source[name], f"Source geometry, groups, transform or maps changed on {name}")
        require(key_signature(obj=obj, names=original_names[name]) == original_keys[name], f"Original keys changed on {name}")
        basis = obj.data.shape_keys.reference_key
        for label in data[name]:
            key = obj.data.shape_keys.key_blocks[label]
            require(key.value == 1.0 and key.relative_key == basis and not key.mute and not key.vertex_group,
                    f"Inactive or non-Basis-relative key: {label}")
        before, after = samples["before"][name], evaluated(obj=obj, graph=graph)
        require(before["faces"] == after["faces"] and len(before["points"]) == len(after["points"]),
                f"Evaluated connectivity changed on {name}")
        after["triangles"] = before["triangles"]
        samples["after"][name] = after
        trees["after"][name] = tree_for(sample=after)
        old = self_pairs(sample=before, tree=trees["before"][name])
        new = self_pairs(sample=after, tree=trees["after"][name])
        require(not new.difference(old), f"New nonadjacent self-overlap on {name}: {sorted(new - old)[:8]}")
        moves = [b - a for a, b in zip(before["points"], after["points"])]
        magnitudes = [v.length for v in moves]
        require(max(magnitudes) > 1e-6, f"No evaluated geometric change on {name}")
        expected = {}
        for field in data[name].values():
            for index, delta in field.items():
                expected[index] = expected.get(index, Vector((0, 0, 0))) + delta
        direct = not any(m.show_viewport for m in obj.modifiers) and len(moves) == len(obj.data.vertices)
        error = max((v - expected.get(i, Vector((0, 0, 0)))).length for i, v in enumerate(moves)) if direct else None
        require(error is None or error < 8e-7, f"Evaluated displacement differs from C113 controls on {name}")
        if name == BODY:
            require(all(d < 8e-7 for p, d in zip(before["points"], magnitudes) if p.z < 1.48),
                    "Evaluated displacement escaped the face and upper neck")
        log["meshes"][name] = {"active_controls": {k: len(v) for k, v in data[name].items()},
                               "evaluated_moved_vertices": sum(d > 8e-7 for d in magnitudes),
                               "max_displacement_mm": round(max(magnitudes) * 1000, 5),
                               "max_control_error_um": None if error is None else round(error * 1e6, 4),
                               "self_pairs_before": len(old), "self_pairs_after": len(new), "new_self_pairs": 0}
    require(inventory == {o.name: o.as_pointer() for o in scene.objects}, "Scene object inventory changed")
    log["positive_x_visible_left_ear_mm2"] = visible_profile_area(samples=samples, trees=trees, occluders=hair)
    log["ear_head_contact_pairs"] = {state: {n: len(by_mesh[n].overlap(by_mesh[BODY])) for n in (LEFT, RIGHT)}
                                    for state, by_mesh in trees.items()}
except Exception:
    for name, obj in objects.items():
        for label in reversed(added[name]):
            obj.shape_key_remove(obj.data.shape_keys.key_blocks[label])
        obj.active_shape_key_index = active_indices[name]
    bpy.context.view_layer.update()
    raise

objects[BODY]["C113_FacialStructureValidation"] = json.dumps(log, sort_keys=True)
print(json.dumps(log, sort_keys=True))