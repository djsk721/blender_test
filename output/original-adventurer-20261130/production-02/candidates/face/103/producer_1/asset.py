from array import array
from hashlib import sha256
from pathlib import Path
from mathutils.bvhtree import BVHTree

BODY = "SM_BaseBody"
KEY = "Tarin_CornealWrapAndDorsalProfile"
COUNT = 625
MICROMETRE = 1e-6
TRANSFER_TOL = 0.65 * MICROMETRE
DIGEST = "2afd53309ee595777508fe9fd535701a132525b89d30d74c729ad338d71a715b"

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def index_value(value):
    if type(value) is str and value.isascii() and value.isdecimal():
        value = int(value)
    if type(value) is not int or value < 0:
        raise ValueError("Invalid native vertex index")
    return value

def xyz_um(value):
    if isinstance(value, dict):
        fields = {k.casefold(): v for k, v in value.items()}
        for axes in (("x", "y", "z"), ("dx", "dy", "dz"),
                     ("x_um", "y_um", "z_um"), ("dx_um", "dy_um", "dz_um"),
                     ("world_dx_um", "world_dy_um", "world_dz_um")):
            if all(axis in fields for axis in axes):
                return xyz_um([fields[axis] for axis in axes])
        for field in ("delta_world_um", "world_xyz_um", "world_delta_um",
                      "offset_world_um", "offset_um", "xyz_um", "d_um", "delta_um",
                      "world_um", "delta", "offset", "xyz"):
            if field in fields:
                return xyz_um(fields[field])
        vectors = [v for v in fields.values() if isinstance(v, (dict, list))]
        if len(vectors) == 1:
            return xyz_um(vectors[0])
    if isinstance(value, list) and len(value) == 3 and all(type(a) is int for a in value):
        return tuple(value)
    raise ValueError("Expected three integer world offsets in micrometres")

def decode_row(row):
    if isinstance(row, dict):
        for field in ("vertex_index", "native_index", "vertex_idx", "vertex_id",
                      "source_index", "vertex", "index", "idx", "vid", "vi", "i", "id", "v"):
            if field in row:
                return index_value(row[field]), xyz_um(row)
        if len(row) == 1:
            index, offset = next(iter(row.items()))
            return index_value(index), xyz_um(offset)
    elif isinstance(row, list):
        if len(row) == 2:
            return index_value(row[0]), xyz_um(row[1])
        if len(row) == 4:
            return index_value(row[0]), xyz_um(row[1:])
    raise ValueError("Invalid displacement entry")

def tables(node):
    if not isinstance(node, (dict, list)):
        return
    if len(node) == COUNT:
        try:
            pairs = ([(index_value(i), xyz_um(v)) for i, v in node.items()]
                     if isinstance(node, dict) else [decode_row(row) for row in node])
            result = dict(pairs)
            if len(result) == COUNT:
                yield result
        except ValueError:
            pass
    for child in node.values() if isinstance(node, dict) else node:
        if isinstance(child, (dict, list)):
            yield from tables(child)

def read_controls():
    require(bool(bpy.data.filepath), "No registered Blender checkpoint")
    checkpoint = Path(bpy.data.filepath).resolve()
    path = checkpoint.parents[2] / "face-native-c114-cornea-and-dorsum-controls.json"
    data = path.read_bytes()
    require(sha256(data).hexdigest() == DIGEST, f"Control file hash mismatch: {path}")
    found = list(tables(json.loads(data)))
    require(bool(found) and all(t == found[0] for t in found), "Missing or ambiguous 625-entry control table")
    return found[0]

def float_layer(collection, property_name, width):
    values = array("f", [0.0]) * (len(collection) * width)
    collection.foreach_get(property_name, values)
    return values

def topology(mesh):
    return {
        "vertex_count": len(mesh.vertices),
        "edges": tuple(tuple(e.vertices) for e in mesh.edges),
        "faces": tuple(tuple(p.vertices) for p in mesh.polygons),
        "loops": tuple(l.vertex_index for l in mesh.loops),
        "assignments": tuple(p.material_index for p in mesh.polygons),
    }

def material_slots(obj):
    return tuple((s.link, s.material.as_pointer() if s.material else None)
                 for s in obj.material_slots)

def body_state(obj):
    mesh = obj.data
    return {
        "mesh": mesh.as_pointer(),
        "topology": topology(mesh),
        "source_coordinates": float_layer(mesh.vertices, "co", 3),
        "materials": material_slots(obj),
        "groups": tuple((g.name, g.index, g.lock_weight) for g in obj.vertex_groups),
        "weights": tuple(tuple((g.group, g.weight) for g in v.groups) for v in mesh.vertices),
        "uv_active": mesh.uv_layers.active_index,
        "uv": tuple((u.name, u.active_render, float_layer(u.uv, "vector", 2))
                    for u in mesh.uv_layers),
    }

def prior_keys(keys, names):
    states = {}
    for name in names:
        k = keys.key_blocks[name]
        states[name] = {
            "pointer": k.as_pointer(), "value": k.value, "mute": k.mute,
            "relative": k.relative_key.name, "group": k.vertex_group,
            "range": (k.slider_min, k.slider_max), "interpolation": k.interpolation,
            "coords": float_layer(k.data, "co", 3),
        }
    return states

def inventory():
    return {o.name: (o.as_pointer(), o.data.as_pointer(),
                     tuple(sorted(c.name for c in o.users_collection)))
            for o in scene.objects if o.type == "MESH"}

def evaluated(obj, depsgraph, triangulate=False):
    eo = obj.evaluated_get(depsgraph)
    matrix = eo.matrix_world.copy()
    mesh = eo.to_mesh()
    try:
        state = {
            "matrix": matrix,
            "vertices": [matrix @ v.co for v in mesh.vertices],
            "topology": topology(mesh),
        }
        if triangulate:
            mesh.calc_loop_triangles()
            state["triangles"] = [tuple(t.vertices) for t in mesh.loop_triangles]
            state["face_indices"] = [t.polygon_index for t in mesh.loop_triangles]
        return state
    finally:
        eo.to_mesh_clear()

def optics(objects, depsgraph):
    return {o.name: {"geometry": evaluated(obj=o, depsgraph=depsgraph),
                     "materials": material_slots(o)} for o in objects}

def surface_bvh(state):
    return BVHTree.FromPolygons(state["vertices"], state["triangles"],
                                all_triangles=True, epsilon=0.0)

def nonadjacent_pairs(state, tree, edited):
    touched = [i for i, tri in enumerate(state["triangles"]) if edited.intersection(tri)]
    if not touched:
        return set()
    patch = BVHTree.FromPolygons(state["vertices"], [state["triangles"][i] for i in touched],
                                 all_triangles=True, epsilon=0.0)
    owner = state["face_indices"]
    faces = [frozenset(p) for p in state["topology"]["faces"]]
    result = set()
    for local, remote in patch.overlap(tree):
        a, b = owner[touched[local]], owner[remote]
        if a != b and faces[a].isdisjoint(faces[b]):
            result.add((min(a, b), max(a, b)))
    return result

def mouth_witness(before_tree, after_tree, front_y):
    forward = Vector((0.0, 1.0, 0.0))
    baseline_hits = 0
    changed_hit_state = 0
    max_shift = 0.0
    for iz in range(37):
        z = 1.573 + 0.00065 * iz
        for ix in range(-26, 27):
            ray = Vector((0.001 * ix, front_y, z))
            a = before_tree.ray_cast(ray, forward, 1.0)[3]
            b = after_tree.ray_cast(ray, forward, 1.0)[3]
            baseline_hits += a is not None
            if (a is None) != (b is None):
                changed_hit_state += 1
            elif a is not None:
                max_shift = max(max_shift, abs(b - a))
    return {"baseline_hits": baseline_hits, "changed_hit_state": changed_hit_state,
            "max_front_surface_shift_um": max_shift / MICROMETRE}

def repair():
    offsets = read_controls()
    body = scene.objects.get(BODY)
    require(body is not None and body.type == "MESH" and body.mode == "OBJECT",
            "Continuous checkpoint body is not available in Object Mode")
    keys = body.data.shape_keys
    require(keys is not None and keys.use_relative and keys.reference_key is not None,
            "Checkpoint requires its original relative shape keys")
    basis = keys.reference_key
    require(basis.name == "Basis" and keys.key_blocks.get(KEY) is None and not body.show_only_shape_key,
            "Expected original Basis, active key mix, and an unused repair key name")
    require(len(basis.data) == len(body.data.vertices) and max(offsets) < len(basis.data),
            "Controls do not fit the native body vertex indices")
    require(body.vertex_groups.get("ANAT_Head") is not None, "Missing ANAT_Head")
    eye_objects = [o for o in scene.objects if o.type == "MESH" and o != body
                   and any(label in o.name.casefold() for label in
                           ("eye", "iris", "pupil", "sclera", "cornea", "optic"))]
    require(bool(eye_objects), "No companion optical meshes found")
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    existing_meshes = inventory()
    source = body_state(obj=body)
    names = tuple(k.name for k in keys.key_blocks)
    saved_keys = prior_keys(keys=keys, names=names)
    saved_active = body.active_shape_key_index
    eye_before = optics(objects=eye_objects, depsgraph=dg)
    before = evaluated(obj=body, depsgraph=dg, triangulate=True)
    require(before["topology"] == source["topology"], "Native indices are not exposed on the evaluated body")
    inv_linear = before["matrix"].to_3x3().inverted()
    world_delta = {i: Vector(tuple(a * MICROMETRE for a in xyz)) for i, xyz in offsets.items()}
    zero = Vector((0.0, 0.0, 0.0))
    edited = {i for i, delta in world_delta.items() if delta.length_squared > 0.0}
    require(bool(edited), "Control table has no nonzero edits")
    before_tree = surface_bvh(state=before)
    original_pairs = nonadjacent_pairs(state=before, tree=before_tree, edited=edited)
    key = body.shape_key_add(name=KEY, from_mix=False)
    try:
        require(key.name == KEY, "Unexpected repair key name")
        key.relative_key = basis
        for i, datum in enumerate(key.data):
            delta = world_delta.get(i)
            datum.co = key.relative_key.data[i].co if delta is None else (
                key.relative_key.data[i].co + inv_linear @ delta)
        key.value = 1.0
        body.active_shape_key_index = keys.key_blocks.find(KEY)
        body.update_tag(refresh={"DATA"})
        bpy.context.view_layer.update()
        dg = bpy.context.evaluated_depsgraph_get()
        after = evaluated(obj=body, depsgraph=dg, triangulate=True)
        require(after["topology"] == before["topology"] and after["matrix"] == before["matrix"],
                "Evaluated topology or object transform changed")
        require(body_state(obj=body) == source and inventory() == existing_meshes,
                "Source topology, UVs, material bindings, weights, or mesh inventory changed")
        require(tuple(k.name for k in keys.key_blocks) == names + (KEY,)
                and prior_keys(keys=keys, names=names) == saved_keys,
                "An existing shape key or its weight changed")
        require(body.active_shape_key == key and key.relative_key == basis and key.value == 1.0,
                "Repair key is not the active full-strength Basis-relative layer")
        require(optics(objects=eye_objects, depsgraph=dg) == eye_before, "Mounted optical geometry changed")
        transfer_error = 0.0
        protected_drift = 0.0
        for i, (old, new) in enumerate(zip(before["vertices"], after["vertices"])):
            actual = new - old
            if i in edited:
                transfer_error = max(transfer_error, (actual - world_delta[i]).length)
            else:
                protected_drift = max(protected_drift, actual.length)
                require(key.data[i].co == basis.data[i].co, f"Non-edited Basis datum changed: {i}")
        require(transfer_error <= TRANSFER_TOL and protected_drift <= TRANSFER_TOL,
                f"Evaluated transfer error={transfer_error / MICROMETRE:.3f} um; "
                f"protected drift={protected_drift / MICROMETRE:.3f} um")
        after_tree = surface_bvh(state=after)
        mouth = mouth_witness(before_tree=before_tree, after_tree=after_tree,
                              front_y=min(v.y for v in before["vertices"]) - 0.03)
        require(mouth["baseline_hits"] > 0 and mouth["changed_hit_state"] == 0
                and mouth["max_front_surface_shift_um"] <= 2.0,
                f"Previously sealed mouth witness changed: {mouth}")
        final_pairs = nonadjacent_pairs(state=after, tree=after_tree, edited=edited)
        new_pairs = sorted(final_pairs - original_pairs)
        return {
            "phase": PHASE, "body": BODY, "key": KEY, "controls_sha256": DIGEST,
            "controls": len(offsets), "moved_vertices": len(edited),
            "max_evaluated_transfer_error_um": transfer_error / MICROMETRE,
            "max_protected_drift_um": protected_drift / MICROMETRE,
            "source_triangles": sum(len(p) - 2 for p in source["topology"]["faces"]),
            "evaluated_triangles": len(after["triangles"]),
            "mesh_inventory_unchanged": True, "source_topology_uv_groups_unchanged": True,
            "previous_shape_keys_unchanged": True, "optical_meshes_unchanged": sorted(eye_before),
            "mouth_closure_witness": mouth,
            "nonadjacent_pairs_touching_edit": {
                "before": len(original_pairs), "after": len(final_pairs),
                "new": len(new_pairs), "new_face_pairs_sample": new_pairs[:24],
            },
            "technical_status": "review_new_skin_overlap" if new_pairs else "passed",
            "visual_review": "pending_locked_harness_renders_and_three_independent_assessments",
        }
    except Exception:
        body.shape_key_remove(key)
        body.active_shape_key_index = saved_active
        bpy.context.view_layer.update()
        raise

print(json.dumps(repair(), sort_keys=True))