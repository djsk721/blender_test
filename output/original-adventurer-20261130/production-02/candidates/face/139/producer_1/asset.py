from hashlib import sha256
from pathlib import Path
from mathutils.bvhtree import BVHTree

KEY_NAME = "Tarin_ClarifiedLipAndMuzzlePlanes"
UV_NAME = "AnteriorBrowProjection"
CONTROL_SHA = "e7d0fe8684fc1f77b2b35b15f678c5c81be1a04c6757d681b9f905eb66fac2ad"


def controls(*, mapping, count, dimension, limit):
    if not isinstance(mapping, dict) or len(mapping) != count:
        raise ValueError(f"Expected {count} native control entries")
    result = {}
    for native_id, values in mapping.items():
        index = int(native_id)
        if index in result or not 0 <= index < limit:
            raise ValueError(f"Invalid native index: {native_id}")
        if len(values) != dimension or not all(math.isfinite(value) for value in values):
            raise ValueError(f"Invalid control values at index {index}")
        result[index] = tuple(float(value) for value in values)
    return result


def snapshot(*, obj, head_group):
    evaluated = obj.evaluated_get(depsgraph=bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        world = evaluated.matrix_world.copy()
        points = [world @ vertex.co for vertex in mesh.vertices]
        head = [
            vertex.index for vertex in mesh.vertices
            if any(group.group == head_group and group.weight > 0 for group in vertex.groups)
        ]
        return {
            "points": points,
            "head": head,
            "faces": [tuple(poly.vertices) for poly in mesh.polygons],
            "triangles": [tuple(triangle.vertices) for triangle in mesh.loop_triangles],
        }
    finally:
        evaluated.to_mesh_clear()


def intersections(*, points, triangles, changed):
    if not changed:
        return set()
    local_tree = BVHTree.FromPolygons(
        points, [triangles[i] for i in changed], all_triangles=True
    )
    full_tree = BVHTree.FromPolygons(points, triangles, all_triangles=True)
    pairs = set()
    for local_id, other_id in local_tree.overlap(full_tree):
        tri_id = changed[local_id]
        if tri_id != other_id and not set(triangles[tri_id]).intersection(triangles[other_id]):
            pairs.add(tuple(sorted((tri_id, other_id))))
    return pairs


def audit(*, before, after):
    old, new = before["points"], after["points"]
    if len(old) != len(new) or before["faces"] != after["faces"]:
        raise RuntimeError("Evaluated mesh connectivity changed")
    distances = [(b - a).length for a, b in zip(old, new)]
    moved = {i for i, distance in enumerate(distances) if distance > 2e-7}
    if not moved:
        raise RuntimeError("The correction did not reach the evaluated surface")
    head = set(before["head"])
    neck_limit = min(1.52, min(old[i].z for i in head) - 0.015)
    outside = max(
        (distance for i, distance in enumerate(distances)
         if i not in head and old[i].z < neck_limit),
        default=0.0,
    )
    if outside > 2e-7:
        raise RuntimeError(f"Unexpected displacement below the head and upper neck: {outside:.8g} m")
    triangles = before["triangles"]
    changed = [i for i, tri in enumerate(triangles) if moved.intersection(tri)]
    degenerate = reversed_normals = 0
    for i in changed:
        a, b, c = triangles[i]
        n0 = (old[b] - old[a]).cross(old[c] - old[a])
        n1 = (new[b] - new[a]).cross(new[c] - new[a])
        if n0.length_squared > 1e-24:
            degenerate += n1.length_squared <= 1e-24
            reversed_normals += n1.dot(n0) < 0
    added = intersections(points=new, triangles=triangles, changed=changed) - intersections(
        points=old, triangles=triangles, changed=changed
    )
    return {
        "evaluated_vertices": len(new),
        "evaluated_triangles": len(after["triangles"]),
        "moved_evaluated_vertices": len(moved),
        "max_displacement_m": max(distances),
        "max_displacement_outside_head_and_upper_neck_m": outside,
        "new_degenerate_triangles": degenerate,
        "local_triangle_normal_reversals": reversed_normals,
        "new_nonadjacent_triangle_intersections": len(added),
    }


def apply_face_planes():
    if not bpy.data.filepath:
        raise RuntimeError("The harness must supply the loaded ckpt_150 checkpoint")
    checkpoint = Path(bpy.data.filepath).resolve()
    control_file = checkpoint.parents[2] / "face-native-c150-selected-face-planes-controls.json"
    payload = control_file.read_bytes()
    if sha256(payload).hexdigest() != CONTROL_SHA:
        raise ValueError(f"Control checksum mismatch: {control_file}")
    doc = json.loads(payload)

    body = scene.objects.get("SM_BaseBody")
    if body is None or body.type != "MESH" or body.mode != "OBJECT":
        raise RuntimeError("Expected the continuous SM_BaseBody in Object Mode")
    mesh = body.data
    if any(obj != body and obj.type == "MESH" and obj.data == mesh for obj in bpy.data.objects):
        raise RuntimeError("SM_BaseBody must not share its editable mesh")
    head = body.vertex_groups.get("ANAT_Head")
    keys = mesh.shape_keys
    layer = mesh.uv_layers.get(UV_NAME)
    if head is None or keys is None or not keys.use_relative or layer is None:
        raise RuntimeError("Missing checkpoint head group, relative keys, or brow UV layer")
    if KEY_NAME in keys.key_blocks or body.show_only_shape_key:
        raise RuntimeError("Expected the uncorrected checkpoint with its full shape-key mix active")

    offsets = controls(
        mapping=doc["SM_BaseBody"][KEY_NAME],
        count=807, dimension=3, limit=len(mesh.vertices),
    )
    brow = controls(
        mapping=doc["brow_uv"]["loop_indices"],
        count=6638, dimension=2, limit=len(mesh.loops),
    )
    prior_uv = {index: tuple(layer.uv[index].vector) for index in brow}
    active_key_index = body.active_shape_key_index
    bpy.context.view_layer.update()
    before = snapshot(obj=body, head_group=head.index)
    if not before["head"]:
        raise RuntimeError("No evaluated ANAT_Head vertices")
    inverse_linear = body.matrix_world.to_3x3().inverted()
    local_deltas = {
        index: inverse_linear @ (Vector(delta) * 1e-6)
        for index, delta in offsets.items()
    }

    key = body.shape_key_add(name=KEY_NAME, from_mix=False)
    try:
        key.relative_key = keys.reference_key
        relative = key.relative_key.data
        zero = Vector((0.0, 0.0, 0.0))
        for index, point in enumerate(key.data):
            point.co = relative[index].co + local_deltas.get(index, zero)
        key.value = 1.0
        body.active_shape_key_index = active_key_index
        uv = mesh.uv_layers[UV_NAME].uv
        for index, value in brow.items():
            uv[index].vector = value
        mesh.update()
        bpy.context.view_layer.update()
        after = snapshot(obj=body, head_group=head.index)
        report = audit(before=before, after=after)
    except Exception:
        body.shape_key_remove(key=key)
        body.active_shape_key_index = active_key_index
        uv = mesh.uv_layers[UV_NAME].uv
        for index, value in prior_uv.items():
            uv[index].vector = value
        mesh.update()
        bpy.context.view_layer.update()
        raise

    print(json.dumps({
        "object": body.name,
        "shape_key": KEY_NAME,
        "native_vertex_controls": len(offsets),
        "uv_layer": UV_NAME,
        "native_brow_loop_controls": len(brow),
        **report,
    }, sort_keys=True))


apply_face_planes()