from array import array
from hashlib import sha256
from pathlib import Path
from mathutils.bvhtree import BVHTree

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def unique_fields(pairs):
    result = {}
    for name, value in pairs:
        require(name not in result, f"Duplicate JSON field: {name}")
        result[name] = value
    return result

def is_native_index(name):
    return name.isascii() and name.isdecimal()

def find_control_maps(node, path="$"):
    if not isinstance(node, dict):
        return
    entries = {name: row for name, row in node.items() if is_native_index(name=name)}
    if entries:
        yield dict(path=path, entries=entries)
    for name, value in node.items():
        if not is_native_index(name=name) and isinstance(value, dict):
            yield from find_control_maps(node=value, path=f"{path}.{name}")

require(bool(bpy.data.filepath), "The harness must load the editable checkpoint first")
controls_path = Path(bpy.data.filepath).resolve().parents[2] / "face-native-c115-jaw-and-lip-controls.json"
payload = controls_path.read_bytes()
digest = sha256(payload).hexdigest()
require(digest == "506d2cbbba19b63d7e2e2bf5e96919114e14f6aa42f5b017e625e46c3a07a4a5",
        "Native control file SHA-256 mismatch")
document = json.loads(payload, object_pairs_hook=unique_fields)
require(isinstance(document, dict) and bool(document), "Expected a nonempty native control document")
expected_controls = 554
maps = list(find_control_maps(node=document))
matches = [item for item in maps if len(item["entries"]) == expected_controls]
found_counts = {item["path"]: len(item["entries"]) for item in maps}
require(len(matches) == 1,
        f"Expected one native index map with {expected_controls} entries; found {found_counts}")
control_map = matches[0]
controls = control_map["entries"]

body = scene.objects.get("SM_BaseBody")
require(body is not None and body.type == "MESH" and body.mode == "OBJECT", "Missing editable SM_BaseBody")
mesh = body.data
keys = mesh.shape_keys
head = body.vertex_groups.get("ANAT_Head")
key_name = "Tarin_JawAndVermilionPlanes"
require(keys is not None and keys.use_relative and head is not None, "Checkpoint anatomy stack is missing")
require(not body.show_only_shape_key and keys.key_blocks.get(key_name) is None, "Unexpected shape-key state")
basis = keys.reference_key
count = len(mesh.vertices)
require(len(basis.data) == count, "Basis and native mesh point counts differ")

def coordinates(points):
    values = array("f", [0.0]) * (3 * len(points))
    points.foreach_get("co", values)
    return values

def topology(data):
    return tuple(tuple(polygon.vertices) for polygon in data.polygons)

def pointer(item):
    return item.as_pointer() if item is not None else None

def source_state():
    uvs = {}
    for layer in mesh.uv_layers:
        values = array("f", [0.0]) * (2 * len(layer.uv))
        layer.uv.foreach_get("vector", values)
        uvs[layer.name] = dict(values=values, render=layer.active_render)
    return dict(
        identity=pointer(item=mesh), coordinates=coordinates(points=mesh.vertices),
        topology=topology(data=mesh), edges=tuple(tuple(edge.vertices) for edge in mesh.edges),
        uvs=uvs, active_uv=mesh.uv_layers.active_index,
        materials=tuple((slot.link, pointer(item=slot.material)) for slot in body.material_slots),
        faces=tuple((p.material_index, p.use_smooth) for p in mesh.polygons),
        head=tuple((v.index, g.weight) for v in mesh.vertices for g in v.groups if g.group == head.index),
        modifiers=tuple((m.as_pointer(), m.name, m.type, m.show_viewport, m.show_render) for m in body.modifiers),
        frame=(scene.frame_current, scene.frame_subframe), key_animation=pointer(item=keys.animation_data))

def upstream_state():
    return {
        key.name: dict(identity=key.as_pointer(), relative=pointer(item=key.relative_key),
                       value=key.value, mute=key.mute, group=key.vertex_group,
                       coordinates=sha256(coordinates(points=key.data).tobytes()).hexdigest())
        for key in keys.key_blocks if key.name != key_name
    }

def inventory():
    return {obj.name: (obj.as_pointer(), pointer(item=obj.data), obj.type) for obj in scene.objects}

def evaluated_skin():
    evaluated = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    data = evaluated.to_mesh()
    try:
        world = evaluated.matrix_world.copy()
        data.calc_loop_triangles()
        return dict(points=[world @ vertex.co for vertex in data.vertices], topology=topology(data=data),
                    triangles=[tuple(triangle.vertices) for triangle in data.loop_triangles])
    finally:
        evaluated.to_mesh_clear()

def companion_state():
    return {
        obj.name: sha256(array("f", (component for pt in bt.evaluated_world_vertices(obj=obj)
                                     for component in pt)).tobytes()).hexdigest()
        for obj in scene.objects if obj.type == "MESH" and obj != body
    }

bpy.context.view_layer.update()
inverse = body.matrix_world.to_3x3().inverted()
offsets = {}
for name, row in controls.items():
    index = int(name)
    require(0 <= index < count and index not in offsets, f"Invalid or repeated native index: {name}")
    require(isinstance(row, list) and len(row) == 3 and all(type(c) is int for c in row),
            f"Expected three signed integer micrometre components at {index}")
    offsets[index] = Vector(row) * 1e-6

touched = {index for index, delta in offsets.items() if delta.length_squared > 0.0}
require(bool(touched), "The verified control map has no nonzero offsets")

source_before = source_state()
upstream_before = upstream_state()
inventory_before = inventory()
companions_before = companion_state()
before = evaluated_skin()
require(len(before["points"]) == count and before["topology"] == source_before["topology"],
        "Evaluated skin does not preserve native point correspondence")
initial = coordinates(points=basis.data)
edited = initial[:]
for index, world_delta in offsets.items():
    local_delta = inverse @ world_delta
    for axis in range(3):
        component = 3 * index + axis
        edited[component] = initial[component] + local_delta[axis]

def triangle_normal(points, triangle):
    a, b, c = (points[index] for index in triangle)
    return (b - a).cross(c - a)

def overlap_pairs(points, triangles, touched):
    indices = tuple(sorted(touched))
    low = [min(points[i][axis] for i in indices) - .009 for axis in range(3)]
    high = [max(points[i][axis] for i in indices) + .009 for axis in range(3)]
    near = {i for i, point in enumerate(points) if all(low[a] <= point[a] <= high[a] for a in range(3))}
    local = [triangle for triangle in triangles if near.intersection(triangle)]
    changed = {i for i, triangle in enumerate(local) if touched.intersection(triangle)}
    tree = BVHTree.FromPolygons(points, local, all_triangles=True)
    return {
        tuple(sorted((local[a], local[b]))) for a, b in tree.overlap(tree)
        if a < b and (a in changed or b in changed) and not set(local[a]).intersection(local[b])
    }

def cast(tree, origin, direction, distance):
    return tree.ray_cast(origin, direction, distance)[0]

front = Vector((0.0, 1.0, 0.0))

def front_hit(tree, x, z):
    return cast(tree=tree, origin=Vector((x, -.24, z)), direction=front, distance=.32)

def crease(tree, x, middle, radius):
    candidates = []
    for sample in range(33):
        z = middle + radius * (sample / 16 - 1)
        point = front_hit(tree=tree, x=x, z=z)
        lower = front_hit(tree=tree, x=x, z=z - .0027)
        upper = front_hit(tree=tree, x=x, z=z + .0027)
        if point is not None and lower is not None and upper is not None:
            score = point.y - (lower.y + upper.y) * .5 - .028 * abs(z - middle)
            candidates.append((score, point))
    require(bool(candidates), "Cannot locate the native mouth seam")
    return max(candidates, key=lambda item: item[0])[1]

def mouth_audit(tree_before, tree_after, stationary):
    center = crease(tree=tree_before, x=0.0, middle=1.583, radius=.010)
    results = []
    for i in range(11):
        x = (i - 5) * .0038
        seam = crease(tree=tree_before, x=x, middle=center.z, radius=.0042)
        sign = 1 if i <= 5 else -1
        angle = math.radians(50 + 3 * (i % 4))
        direction = Vector((sign * math.sin(angle), math.cos(angle), (i % 3 - 1) * .045)).normalized()
        candidates = sorted(
            (p for p in stationary if abs(p.x - x) < .005 and abs(p.z - seam.z) < .0032
             and .0028 < p.y - seam.y < .015),
            key=lambda p: (p - seam).length_squared)
        target = None
        for candidate in candidates:
            origin = candidate - direction * .085
            hit = cast(tree=tree_before, origin=origin, direction=direction, distance=.0802)
            if hit is not None and (hit - seam).length < .006:
                target = candidate
                break
        native = target is not None
        if not native:
            target = seam + direction * .006
        origin = target - direction * .085
        hit = cast(tree=tree_after, origin=origin, direction=direction, distance=.0845)
        results.append(dict(sample=i + 1, x_m=x, seam_z_m=seam.z, native_vertex_target=native,
                            occluded=hit is not None,
                            skin_before_target_m=None if hit is None else (target - hit).dot(direction)))
    return results

def plane_samples(tree):
    return dict(
        right_jaw=cast(tree=tree, origin=Vector((-.16, -.016, 1.564)),
                       direction=Vector((1.0, 0.0, 0.0)), distance=.16),
        chin_terrace=front_hit(tree=tree, x=.021, z=1.552),
        submental=front_hit(tree=tree, x=0.0, z=1.541),
        lower_lip=front_hit(tree=tree, x=0.0, z=1.576))

active_before = body.active_shape_key_index
key = None
try:
    key = body.shape_key_add(name=key_name, from_mix=False)
    require(key.name == key_name, "Unexpected native key name")
    key.relative_key = basis
    key.data.foreach_set("co", edited)
    key.value = 1.0
    body.active_shape_key_index = keys.key_blocks.find(key_name)
    mesh.update()
    bpy.context.view_layer.update()
    after = evaluated_skin()
    require(coordinates(points=key.data) == edited, "Native coordinates did not persist")
    require(source_state() == source_before and upstream_state() == upstream_before,
            "Source topology, UVs, materials, or upstream state changed")
    require(inventory() == inventory_before and companion_state() == companions_before,
            "An unscoped object changed")
    require(len(after["points"]) == count and after["topology"] == before["topology"],
            "Evaluated topology changed")

    motion = [new - old for old, new in zip(before["points"], after["points"])]
    residual = max((motion[i] - offsets[i]).length for i in offsets)
    off_scope = max((delta.length for i, delta in enumerate(motion) if i not in touched), default=0.0)
    require(residual <= .00006 and off_scope <= .000002, "Settled world motion differs from the native repair")
    triangles = before["triangles"]
    agreement = []
    for triangle in triangles:
        if touched.intersection(triangle):
            old_normal = triangle_normal(points=before["points"], triangle=triangle)
            new_normal = triangle_normal(points=after["points"], triangle=triangle)
            if old_normal.length > 1e-11:
                require(new_normal.length > 1e-11, "A repair triangle collapsed")
                agreement.append(old_normal.normalized().dot(new_normal.normalized()))
    require(bool(agreement) and min(agreement) >= .90, "Lower-face surface continuity failed")
    overlaps_before = overlap_pairs(points=before["points"], triangles=triangles, touched=touched)
    overlaps_after = overlap_pairs(points=after["points"], triangles=after["triangles"], touched=touched)
    new_overlaps = overlaps_after - overlaps_before

    tree_before = BVHTree.FromPolygons(before["points"], triangles, all_triangles=True)
    tree_after = BVHTree.FromPolygons(after["points"], after["triangles"], all_triangles=True)
    stationary = [p for i, p in enumerate(before["points"]) if i not in touched
                  and abs(p.x) < .032 and 1.568 < p.z < 1.604]
    mouth = mouth_audit(tree_before=tree_before, tree_after=tree_after, stationary=stationary)
    samples_before = plane_samples(tree=tree_before)
    samples_after = plane_samples(tree=tree_after)
    LANDMARKS = {name: tuple(point) for name, point in samples_after.items() if point is not None}
    planes = {
        name: dict(before_m=tuple(samples_before[name]), after_m=tuple(point),
                   delta_m=tuple(point - samples_before[name]))
        for name, point in samples_after.items() if point is not None and samples_before[name] is not None
    }
    print(json.dumps(dict(
        stage="Phase 2 / Correction 104", object=body.name, active_key=key.name,
        controls=len(offsets), documented_controls=expected_controls, displaced_controls=len(touched),
        control_count_source="SHA-256-verified native map", controls_sha256=digest,
        controls_json_path=control_map["path"],
        maximum_world_error_m=residual, maximum_unscoped_motion_m=off_scope,
        minimum_triangle_normal_agreement=min(agreement),
        new_local_nonadjacent_overlaps=len(new_overlaps), plane_samples=planes,
        source_triangles=sum(len(face) - 2 for face in source_before["topology"]),
        evaluated_triangles=len(after["triangles"]), topology_uv_material_inventory_unchanged=True,
        mouth_probe_type="Baseline-derived shallow-angle skin occlusion",
        mouth_all_probes_occluded=all(probe["occluded"] for probe in mouth),
        mouth_probes=mouth,
        visual_verdict="Pending the nine fixed native views and three independent reviews")))
except Exception:
    if key is not None:
        body.shape_key_remove(key)
        body.active_shape_key_index = active_before
        mesh.update()
        bpy.context.view_layer.update()
    raise