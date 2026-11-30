from array import array
from collections import Counter
from mathutils.bvhtree import BVHTree

ROWS = """
8829,0,128,101 8830,0,140,1260 8831,0,0,1150 8832,0,0,1150 8846,0,340,46 8848,0,340,12 8849,0,-352,-40 8850,0,-91,96 8851,0,-145,523 8852,0,0,1150
8853,0,340,0 8854,0,340,244 8855,0,340,499 8856,0,67,393 8859,0,0,113 8865,0,-160,1185 8867,0,340,0 8868,0,340,10 8869,0,280,205 8870,0,-160,1185
8871,0,340,68 8872,0,340,0 8954,0,85,83 8955,0,35,28 8962,0,-1209,136 8975,0,-1615,-173 8985,0,180,66 8988,0,0,46 9201,0,0,175 9202,0,0,136
9203,0,0,-68 9204,0,0,-25 9250,0,-133,-16 9251,0,-1244,134 9381,0,140,185 9557,0,-1309,35 9558,0,-1077,44 9559,0,0,-30 9560,0,0,-30 9651,0,0,1150
9652,0,0,1150 9659,0,-647,20 9660,0,-1033,3 9671,0,-1151,-60 9672,0,-1267,184 9681,0,0,1150 10188,0,0,1150 10189,0,0,1150 10190,0,0,1150 10204,0,340,343
10206,0,340,34 10207,0,-495,-119 10208,0,-225,-23 10209,0,-14,814 10210,0,0,1150 10211,0,340,0 10212,0,340,213 10213,0,340,459 10214,0,-321,299 10217,0,0,45
10218,0,0,406 10223,0,0,1150 10225,0,340,0 10226,0,340,37 10227,0,340,537 10228,0,0,1150 10229,0,340,360 10230,0,340,0 10312,0,0,-174 10320,0,-1173,229
10333,0,-1580,-187 10343,0,0,94 10346,0,0,46 10559,0,58,277 10561,0,0,21 10609,0,-1318,150 10739,0,211,0 10914,0,0,46 10915,0,-1150,-55 10916,0,-1338,-74
11009,0,0,1150 11010,0,0,1150 11017,0,-1061,4 11018,0,-1247,-28 11029,0,-1041,13 11030,0,-1203,251 11039,0,0,1150
"""

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def inventory(target_scene):
    return {o.name: o.as_pointer() for o in target_scene.objects}

def polygons(mesh):
    return tuple(tuple(p.vertices) for p in mesh.polygons)

def key_state(block):
    coords = array("f", [0.0]) * (3 * len(block.data))
    block.data.foreach_get("co", coords)
    return {
        "name": block.name, "value": block.value, "mute": block.mute,
        "relative": block.relative_key.name, "mask": block.vertex_group,
        "minimum": block.slider_min, "maximum": block.slider_max,
        "coordinates": coords.tobytes(),
    }

def snapshot(obj, native_faces):
    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        require(len(mesh.vertices) == len(obj.data.vertices) and polygons(mesh) == native_faces,
                "Evaluated body does not retain native vertex and polygon indices")
        mesh.calc_loop_triangles()
        matrix = evaluated.matrix_world.copy()
        return {
            "vertices": [matrix @ v.co for v in mesh.vertices],
            "triangles": [tuple(t.vertices) for t in mesh.loop_triangles],
            "face_ids": [t.polygon_index for t in mesh.loop_triangles],
            "matrix": matrix,
        }
    finally:
        evaluated.to_mesh_clear()

def bounds(points, pad):
    return {
        "low": Vector([min(p[a] for p in points) - pad[a] for a in range(3)]),
        "high": Vector([max(p[a] for p in points) + pad[a] for a in range(3)]),
    }

def intersects_bounds(points, box):
    return all(max(p[a] for p in points) >= box["low"][a] and
               min(p[a] for p in points) <= box["high"][a] for a in range(3))

def contains(point, box):
    return all(box["low"][a] <= point[a] <= box["high"][a] for a in range(3))

def normal(points):
    return (points[1] - points[0]).cross(points[2] - points[0])

def plane_interval(points, origin, plane_normal, axis, eps):
    distances = [plane_normal.dot(p - origin) for p in points]
    if min(distances) >= -eps or max(distances) <= eps:
        return None
    samples = [axis.dot(p - origin) for p, d in zip(points, distances) if abs(d) <= eps]
    for i, d in enumerate(distances):
        j = (i + 1) % 3
        e = distances[j]
        if (d < -eps and e > eps) or (e < -eps and d > eps):
            point = points[i].lerp(points[j], d / (d - e))
            samples.append(axis.dot(point - origin))
    return (min(samples), max(samples)) if len(samples) >= 2 else None

def transverse(a, b):
    na, nb = normal(points=a), normal(points=b)
    if min(na.length_squared, nb.length_squared) < 1e-26:
        return False
    na.normalize()
    nb.normalize()
    axis = na.cross(nb)
    if axis.length_squared < 1e-10:
        return False
    axis.normalize()
    eps = 2e-7
    aa = plane_interval(points=a, origin=b[0], plane_normal=nb, axis=axis, eps=eps)
    bb = plane_interval(points=b, origin=a[0], plane_normal=na, axis=axis, eps=eps)
    if aa is None or bb is None:
        return False
    shift = axis.dot(a[0] - b[0])
    return min(aa[1], bb[1] + shift) - max(aa[0], bb[0] + shift) > eps

def overlap_sets(sample, box, edited_faces, native_faces):
    vertices = sample["vertices"]
    local = []
    for ids, face in zip(sample["triangles"], sample["face_ids"]):
        points = [vertices[i] for i in ids]
        if intersects_bounds(points=points, box=box):
            local.append({"ids": ids, "points": points, "face": face})
    tree = BVHTree.FromPolygons(vertices, [item["ids"] for item in local],
                               all_triangles=True, epsilon=0.0)
    groups = {"broad_nonadjacent": set(), "broad_transverse": set(),
              "controlled_nonadjacent": set(), "controlled_transverse": set()}
    for i, j in tree.overlap(tree):
        if i >= j:
            continue
        a, b = local[i], local[j]
        p, q = a["face"], b["face"]
        if p == q:
            continue
        common = len(native_faces[p].intersection(native_faces[q]))
        if common >= 2:
            continue
        pair = (min(p, q), max(p, q))
        controlled = p in edited_faces or q in edited_faces
        for tag, qualifies in (
            ("nonadjacent", common == 0),
            ("transverse", transverse(a=a["points"], b=b["points"])),
        ):
            if qualifies:
                groups["broad_" + tag].add(pair)
                if controlled:
                    groups["controlled_" + tag].add(pair)
    return groups

def pair_changes(before, after):
    return {name: {
        "source_count": len(old), "result_count": len(after[name]),
        "removed_native_face_pairs": sorted(old - after[name]),
        "remaining_native_face_pairs": sorted(old & after[name]),
        "new_native_face_pairs": sorted(after[name] - old),
    } for name, old in before.items()}

def ray_sweep(before, after, box):
    trees = [BVHTree.FromPolygons(s["vertices"], s["triangles"], all_triangles=True)
             for s in (before, after)]
    lo, hi = box["low"], box["high"]
    center = (lo + hi) * 0.5
    extent = (hi - lo) * 0.5
    views = [
        {"name": "front", "azimuth": 0, "elevation": 0},
        {"name": "near_quarter_R", "azimuth": -32, "elevation": 0},
        {"name": "near_quarter_L", "azimuth": 32, "elevation": 0},
        {"name": "lower", "azimuth": 0, "elevation": -7},
        {"name": "upper", "azimuth": 0, "elevation": 7},
    ]
    results = []
    for view in views:
        az, el = math.radians(view["azimuth"]), math.radians(view["elevation"])
        direction = Vector((-math.sin(az)*math.cos(el), math.cos(az)*math.cos(el), -math.sin(el)))
        right = Vector((math.cos(az), math.sin(az), 0))
        up = right.cross(direction)
        width = sum(abs(right[a]) * extent[a] for a in range(3))
        height = sum(abs(up[a]) * extent[a] for a in range(3))
        origin = center - direction * 0.20
        for pitch in (0.000270, 0.000190, 0.000205, 0.000165):
            stats = {side: {"source_rays": 0, "misses": 0, "nonoral_hits": 0,
                            "retreat_over_2mm": 0, "retreat_over_4mm": 0,
                            "max_retreat_mm": 0.0, "max_advance_mm": 0.0} for side in ("R", "L")}
            nx, nz = math.ceil(width / pitch), math.ceil(height / pitch)
            columns = [right * (i * pitch) for i in range(-nx, nx + 1)]
            for j in range(-nz, nz + 1):
                row = origin + up * (j * pitch)
                for column in columns:
                    start = row + column
                    source, _, _, d0 = trees[0].ray_cast(start, direction, 0.28)
                    if source is None or not contains(point=source, box=box):
                        continue
                    side = stats["R" if source.x < 0 else "L"]
                    side["source_rays"] += 1
                    target, _, _, d1 = trees[1].ray_cast(start, direction, 0.28)
                    if target is None:
                        side["misses"] += 1
                        continue
                    side["nonoral_hits"] += int(not contains(point=target, box=box))
                    retreat = 1000.0 * (d1 - d0)
                    side["retreat_over_2mm"] += int(retreat > 2.0)
                    side["retreat_over_4mm"] += int(retreat > 4.0)
                    side["max_retreat_mm"] = max(side["max_retreat_mm"], retreat)
                    side["max_advance_mm"] = max(side["max_advance_mm"], -retreat)
            results.append({"view": view["name"], "pitch_m": pitch, "sides": stats})
    return results

def repair(target_scene):
    body = target_scene.objects.get("SM_BaseBody")
    require(body is not None and body.type == "MESH" and body.mode == "OBJECT",
            "Load the editable c103 scene with SM_BaseBody in Object Mode")
    mesh = body.data
    require(len(mesh.vertices) == 11478 and len(mesh.polygons) == 11630,
            "Body topology does not match c103; refusing indexed repair")
    require(body.vertex_groups.get("ANAT_Head") is not None and not body.show_only_shape_key,
            "Expected ANAT_Head and normal relative shape-key evaluation")
    keys = mesh.shape_keys
    label = "FACE_Oral_ConnectedWall_c103"
    require(keys is not None and keys.use_relative and keys.reference_key is not None and
            keys.key_blocks.get(label) is None, "Expected original relative keys without the repair")
    deltas = {}
    for row in ROWS.split():
        vertex_id, dx, dy, dz = (int(v) for v in row.split(","))
        require(0 <= vertex_id < len(mesh.vertices) and vertex_id not in deltas and any((dx, dy, dz)),
                "Invalid or repeated oral control")
        deltas[vertex_id] = Vector((dx, dy, dz)) * 1e-6
    require(len(deltas) == 87, "Incomplete oral control table")
    faces = polygons(mesh=mesh)
    source = snapshot(obj=body, native_faces=faces)
    points = [source["vertices"][i] for i in deltas]
    require(all(abs(p.x) < 0.065 and 1.54 < p.z < 1.64 for p in points),
            "Control locations do not match the neutral mouth")
    native_sets = [set(f) for f in faces]
    controlled = {i for i, f in enumerate(native_sets) if f.intersection(deltas)}
    box = bounds(points=points, pad=(0.006, 0.009, 0.006))
    objects = inventory(target_scene=target_scene)
    matrix, parent = body.matrix_world.copy(), body.parent
    uv_slots = tuple(layer.name for layer in mesh.uv_layers)
    saved_keys = [key_state(block=b) for b in keys.key_blocks]
    basis = keys.reference_key
    inverse = matrix.to_3x3().inverted()
    key = body.shape_key_add(name=label, from_mix=False)
    key.relative_key = basis
    zero = Vector((0.0, 0.0, 0.0))
    for i, item in enumerate(basis.data):
        local_delta = inverse @ deltas[i] if i in deltas else zero
        key.data[i].co = item.co + local_delta
    key.value = 1.0
    body.active_shape_key_index = keys.key_blocks.find(label)
    body.update_tag(refresh={"DATA"})
    result = snapshot(obj=body, native_faces=faces)
    readback = {i: matrix.to_3x3() @ (key.data[i].co - basis.data[i].co) for i in deltas}
    key_error = max((v - deltas[i]).length for i, v in readback.items())
    key_elsewhere = max((key.data[i].co - basis.data[i].co).length
                        for i in range(len(mesh.vertices)) if i not in deltas)
    motion = [b - a for a, b in zip(source["vertices"], result["vertices"])]
    outside = max(d.length for i, d in enumerate(motion) if i not in deltas)
    target_error = max((motion[i] - d).length for i, d in deltas.items())
    require(key.value == 1.0 and body.active_shape_key == key and key_error < 3e-7 and key_elsewhere == 0,
            "Native shape-key readback differs from the work order")
    require(outside <= 1e-8 and target_error < 5e-7,
            "Evaluated motion does not match the scoped controls")
    require(body.data == mesh and body.parent == parent and body.matrix_world == matrix and
            source["matrix"] == result["matrix"] and inventory(target_scene=target_scene) == objects and
            tuple(layer.name for layer in mesh.uv_layers) == uv_slots and polygons(mesh=mesh) == faces and
            [key_state(block=b) for b in keys.key_blocks if b != key] == saved_keys,
            "Original data or scene inventory changed")
    edge_uses = Counter(tuple(sorted((f[j - 1], v))) for f in faces for j, v in enumerate(f))
    reversed_faces, collapsed_faces = set(), set()
    for tri, face in zip(source["triangles"], source["face_ids"]):
        if face not in controlled:
            continue
        a = normal(points=[source["vertices"][i] for i in tri])
        b = normal(points=[result["vertices"][i] for i in tri])
        if a.length_squared > 1e-26:
            if b.length_squared <= 1e-26:
                collapsed_faces.add(face)
            elif a.dot(b) < 0:
                reversed_faces.add(face)
    crossings = [overlap_sets(sample=s, box=box, edited_faces=controlled, native_faces=native_sets)
                 for s in (source, result)]
    rays = ray_sweep(before=source, after=result, box=box)
    return {
        "source_scene_path": bpy.data.filepath,
        "expected_checkpoint_sha256": "980ffd1fd9b5d22962c07d60532c4226c2d49b540184778767dafc1eb6d2174b",
        "checkpoint_hash_verified": False,
        "key": key.name, "value": key.value, "native_vertices": len(mesh.vertices),
        "native_polygons": len(faces), "controlled_vertices": len(deltas),
        "native_readback_um": {i: [round(c * 1e6, 3) for c in d] for i, d in readback.items()},
        "maximum_native_control_error_m": key_error, "maximum_evaluated_control_error_m": target_error,
        "maximum_evaluated_displacement_outside_controls_m": outside,
        "evaluated_vertices_changed_outside_controls": sum(d.length_squared != 0 for i, d in enumerate(motion) if i not in deltas),
        "native_edges_with_face_count_not_two_unchanged": sum(n != 2 for n in edge_uses.values()),
        "reversed_native_faces": sorted(reversed_faces), "collapsed_native_faces": sorted(collapsed_faces),
        "oral_overlap": pair_changes(before=crossings[0], after=crossings[1]),
        "oral_rays": rays,
        "valid_source_rays": sum(s["source_rays"] for r in rays for s in r["sides"].values()),
        "visual_evidence": "Nine fixed harness images and three independent reviews are external to this producer; not verified here.",
    }

REPAIR_REPORT = repair(target_scene=scene)
print(json.dumps(REPAIR_REPORT, sort_keys=True))