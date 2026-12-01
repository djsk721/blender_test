from hashlib import sha256
from pathlib import Path
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

def file_sha256(*, path):
    digest = sha256()
    with path.open(mode="rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def inventory(*, target_scene):
    return {obj.name: obj.as_pointer() for obj in target_scene.objects}

def key_state(*, obj):
    keys = obj.data.shape_keys
    return {
        key.name: {
            "value": key.value,
            "relative": key.relative_key.name if key.relative_key else None,
            "vertex_group": key.vertex_group,
            "mute": key.mute,
        }
        for key in keys.key_blocks
    } if keys else {}

def surface_delta(*, before, after):
    if not before or len(before) != len(after):
        raise RuntimeError("The protected evaluated vertex count changed.")
    tree = KDTree(len(before))
    for index, point in enumerate(before):
        tree.insert(point, index)
    tree.balance()
    return max(tree.find(point)[2] for point in after)

def triangle_counts(*, obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        return {
            "source": sum(len(poly.vertices) - 2 for poly in obj.data.polygons),
            "evaluated": sum(len(poly.vertices) - 2 for poly in mesh.polygons),
        }
    finally:
        evaluated.to_mesh_clear()

def world_surface(*, obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        world = evaluated.matrix_world.copy()
        vertices = [world @ vertex.co for vertex in mesh.vertices]
        polygons = [list(poly.vertices) for poly in mesh.polygons]
    finally:
        evaluated.to_mesh_clear()
    return BVHTree.FromPolygons(vertices, polygons, all_triangles=False)

def smoothstep(*, value, start, end):
    t = max(0.0, min(1.0, (value - start) / (end - start)))
    return t * t * (3.0 - 2.0 * t)

def ear_plan(*, obj):
    points = bt.evaluated_world_vertices(obj=obj)
    low = min(p.z for p in points)
    high = max(p.z for p in points)
    sign = 1.0 if obj.name.endswith("_L") else -1.0
    if not 0.025 < high - low < 0.090 or sign * sum(p.x for p in points) <= 0.0:
        raise RuntimeError(f"Unexpected evaluated ear bounds: {obj.name}")
    drop = max(0.010, min(0.015, (high - low) * 0.26))
    sides = sorted(sign * p.x for p in points)
    return {
        "object": obj, "sign": sign, "low": low, "high": high,
        "cut": low + drop, "bottom": low + 0.002,
        "y_min": min(p.y for p in points), "y_max": max(p.y for p in points),
        "fallback": sides[len(sides) // 8] - 0.001,
    }

def seat_side(*, surface, plan, y, z):
    sign = plan["sign"]
    z0, z1 = plan["low"] - 0.012, plan["low"] - 0.006
    direction = Vector((-sign, 0.0, 0.0))
    a = surface.ray_cast(Vector((sign * 0.22, y, z0)), direction, 0.21)[0]
    b = surface.ray_cast(Vector((sign * 0.22, y, z1)), direction, 0.21)[0]
    if b is None:
        return sign * a.x if a is not None else plan["fallback"]
    if a is None:
        return sign * b.x
    slope = max(-0.30, min(0.34, sign * (b.x - a.x) / (z1 - z0)))
    return sign * b.x + max(-0.004, min(0.004, (z - z1) * slope))

def host_mask(*, point, plan):
    if plan["sign"] * point.x < 0.038:
        return 0.0
    return (
        smoothstep(value=point.y, start=plan["y_min"] - 0.006, end=plan["y_min"])
        * (1.0 - smoothstep(value=point.y, start=plan["y_max"], end=plan["y_max"] + 0.006))
        * smoothstep(value=point.z, start=plan["low"] - 0.008, end=plan["low"] - 0.001)
        * (1.0 - smoothstep(value=point.z, start=plan["cut"], end=plan["cut"] + 0.007))
    )

def fit_host(*, obj, surface, plans):
    keys = obj.data.shape_keys
    if keys is not None and not keys.use_relative:
        raise RuntimeError("Expected relative body shape keys.")
    if keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    key = obj.shape_key_add(name="C134_LowerEarSeat", from_mix=True)
    mixed = [point.co.copy() for point in key.data]
    world = obj.matrix_world.copy()
    to_local = world.inverted().to_3x3()
    changed = 0
    peak = 0.0
    for index, co in enumerate(mixed):
        point = world @ co
        dx = 0.0
        for plan in plans:
            mask = host_mask(point=point, plan=plan)
            if mask > 0.0:
                sign = plan["sign"]
                limit = seat_side(surface=surface, plan=plan, y=point.y, z=point.z) + 0.0003
                dx -= sign * max(0.0, sign * point.x - limit) * mask
        key.data[index].co = key.relative_key.data[index].co + to_local @ Vector((dx, 0.0, 0.0))
        changed += abs(dx) > 0.000001
        peak = max(peak, abs(dx))
    if not changed:
        raise RuntimeError("No projecting host controls were found at the lower ear seats.")
    key.slider_min, key.slider_max, key.value = 0.0, 1.0, 1.0
    return {"key": key.name, "changed_controls": changed, "max_inward_m": peak}

def section_components(*, edges):
    neighbors = {}
    for edge in edges:
        for vertex in edge.verts:
            neighbors.setdefault(vertex, set()).add(edge)
    if any(len(incident) > 2 for incident in neighbors.values()):
        raise RuntimeError("The lobe section contains a branched boundary.")
    pending = set(edges)
    while pending:
        seed = pending.pop()
        component = [seed]
        for edge in component:
            for vertex in edge.verts:
                adjacent = neighbors[vertex] & pending
                pending.difference_update(adjacent)
                component.extend(adjacent)
        yield component

def rebuild_lobe(*, plan, surface):
    obj = plan["object"]
    mesh = obj.data
    world, inverse = obj.matrix_world.copy(), obj.matrix_world.inverted()
    sign = plan["sign"]
    bm = bmesh.new()
    try:
        bm.from_mesh(mesh)
        original_faces = len(bm.faces)
        original_nonmanifold = sum(len(e.link_faces) > 2 for e in bm.edges)
        uv_layers = list(bm.loops.layers.uv.values())
        shape_layers = list(bm.verts.layers.shape.values())
        deform = bm.verts.layers.deform.active
        heights = [(world @ v.co).z for v in bm.verts]
        fraction = (plan["cut"] - plan["low"]) / (plan["high"] - plan["low"])
        cut = min(heights) + fraction * (max(heights) - min(heights))
        depth = plan["cut"] - plan["bottom"]
        normal = world.to_3x3().transposed() @ Vector((0.0, 0.0, 1.0))
        bmesh.ops.bisect_plane(
            bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
            dist=0.0000001, plane_co=inverse @ Vector((0.0, 0.0, cut)),
            plane_no=normal.normalized(), clear_inner=False, clear_outer=False,
        )
        below = [v for v in bm.verts if (world @ v.co).z < cut - 0.0000002]
        bmesh.ops.delete(bm, geom=below, context="VERTS")
        edges = [
            e for e in bm.edges if e.is_boundary
            and all(abs((world @ v.co).z - cut) < 0.000001 for v in e.verts)
        ]
        if not edges:
            raise RuntimeError(f"No sewable lower section in {obj.name}")
        retained_faces = len(bm.faces)
        profile = [
            {"drop": 0.14, "width": 1.01, "inset": 0.02},
            {"drop": 0.34, "width": 0.99, "inset": 0.09},
            {"drop": 0.55, "width": 0.88, "inset": 0.24},
            {"drop": 0.73, "width": 0.71, "inset": 0.48},
            {"drop": 0.87, "width": 0.48, "inset": 0.74},
            {"drop": 0.96, "width": 0.24, "inset": 0.92},
        ]
        for component in section_components(edges=edges):
            roots = list(dict.fromkeys(v for e in component for v in e.verts))
            points = {v: world @ v.co for v in roots}
            center = sum(points.values(), Vector((0.0, 0.0, 0.0))) / len(roots)
            seat = seat_side(surface=surface, plan=plan, y=center.y, z=plan["bottom"])
            terminal_x = sign * min(sign * center.x - 0.001, seat - 0.0013)
            tip = bm.verts.new(inverse @ Vector((terminal_x, center.y, cut - depth)))
            if deform is not None:
                for index, weight in roots[0][deform].items():
                    tip[deform][index] = weight
            for layer in shape_layers:
                tip[layer] = tip.co.copy()
            rings = [{v: v for v in roots}]
            for row in profile:
                ring = {}
                for v in roots:
                    point = center.lerp(Vector((terminal_x, center.y, cut)), row["inset"])
                    point += (points[v] - center) * row["width"]
                    point.z = cut - depth * row["drop"]
                    new = bm.verts.new(inverse @ point)
                    for layer in shape_layers:
                        new[layer] = new.co + (v[layer] - v.co) * (1.0 - row["inset"])
                    if deform is not None:
                        for index, weight in v[deform].items():
                            new[deform][index] = weight
                    ring[v] = new
                rings.append(ring)
            stitch = [e.link_loops[0] for e in component]
            for loop in stitch:
                following = loop.link_loop_next
                a, b = loop.vert, following.vert
                material = loop.face.material_index
                uv_data = {}
                for layer in uv_layers:
                    ua, ub = loop[layer].uv.copy(), following[layer].uv.copy()
                    da = ua - loop.link_loop_prev[layer].uv
                    db = ub - following.link_loop_next[layer].uv
                    for delta in (da, db):
                        if delta.length > 0.065:
                            delta.length = 0.065
                    uv_data[layer] = {"a": ua, "b": ub, "tip": (ua + ub + da + db) * 0.5}
                drops = [0.0] + [row["drop"] for row in profile]
                for i, (upper, lower) in enumerate(zip(rings, rings[1:])):
                    face = bm.faces.new((upper[b], upper[a], lower[a], lower[b]))
                    face.smooth, face.material_index = True, material
                    for layer, uv in uv_data.items():
                        coords = {
                            upper[b]: uv["b"].lerp(uv["tip"], drops[i]),
                            upper[a]: uv["a"].lerp(uv["tip"], drops[i]),
                            lower[a]: uv["a"].lerp(uv["tip"], drops[i + 1]),
                            lower[b]: uv["b"].lerp(uv["tip"], drops[i + 1]),
                        }
                        for corner in face.loops:
                            corner[layer].uv = coords[corner.vert]
                last = rings[-1]
                face = bm.faces.new((last[b], last[a], tip))
                face.smooth, face.material_index = True, material
                for layer, uv in uv_data.items():
                    coords = {
                        last[b]: uv["b"].lerp(uv["tip"], drops[-1]),
                        last[a]: uv["a"].lerp(uv["tip"], drops[-1]),
                        tip: uv["tip"],
                    }
                    for corner in face.loops:
                        corner[layer].uv = coords[corner.vert]
        if sum(len(e.link_faces) > 2 for e in bm.edges) > original_nonmanifold:
            raise RuntimeError(f"Non-manifold lobe join in {obj.name}")
        bm.normal_update()
        bm.to_mesh(mesh)
        mesh.update()
        return {
            "source_faces_before": original_faces, "retained_faces_after_cut": retained_faces,
            "new_lobe_faces": len(bm.faces) - retained_faces, "section_z_m": plan["cut"],
            "lobe_drop_m": depth, "preserved_uv_layers": list(mesh.uv_layers.keys()),
        }
    finally:
        bm.free()

if not bpy.data.filepath:
    raise RuntimeError("Expected Blender to be running on ckpt_134.")

checkpoint = Path(bpy.data.filepath).resolve(strict=True)
if file_sha256(path=checkpoint) != "c2f1642176f7ba22bce5083ee6e56348b8a5f30d9ab2ccf9d18da1ed97779398":
    raise RuntimeError("The loaded file does not match the approved ckpt_134 digest.")

root = checkpoint.parents[2]
source_path = (root / "diagnostics/c134-integrated-ear-lobe/apply_editable_ear_seat_in_blender.py").resolve()
source_path.relative_to(root)
source_present = source_path.is_file()
if source_present and file_sha256(path=source_path) != "c10d1350206817dd40a0a805f81ce40e78d04668e9789e8a70faad3067d1ec39":
    raise RuntimeError("The staged ear-seat source does not match its approved digest.")

scope_names = ("SM_BaseBody", "SM_Ear_ConchaHelix_L", "SM_Ear_ConchaHelix_R")
scoped = {name: scene.objects.get(name) for name in scope_names}
if any(obj is None or obj.type != "MESH" for obj in scoped.values()):
    raise RuntimeError("The checkpoint is missing one or more scoped meshes.")

body = scoped["SM_BaseBody"]
original_inventory = inventory(target_scene=scene)
original_keys = key_state(obj=body)
original_groups = set(body.vertex_groups.keys())
original_uvs = set(body.data.uv_layers.keys())
if "ANAT_Head" not in original_groups:
    raise RuntimeError("The continuous body is missing ANAT_Head.")

bpy.context.view_layer.update()
depsgraph = bpy.context.evaluated_depsgraph_get()
plans = [ear_plan(obj=scoped[name]) for name in scope_names[1:]]
surface = world_surface(obj=body, depsgraph=depsgraph)
counts_before = {name: triangle_counts(obj=obj, depsgraph=depsgraph) for name, obj in scoped.items()}
before = bt.evaluated_world_vertices(obj=body)
protected = [p for p in before if not any(host_mask(point=p, plan=plan) for plan in plans)]

host_report = fit_host(obj=body, surface=surface, plans=plans)
ear_reports = {plan["object"].name: rebuild_lobe(plan=plan, surface=surface) for plan in plans}

bpy.context.view_layer.update()
if inventory(target_scene=scene) != original_inventory:
    raise RuntimeError("The edit changed the scene object inventory or replaced an object.")
current_keys = key_state(obj=body)
if any(current_keys.get(name) != state for name, state in original_keys.items()):
    raise RuntimeError("The edit changed existing body shape-key settings.")
if not original_groups.issubset(body.vertex_groups.keys()) or not original_uvs.issubset(body.data.uv_layers.keys()):
    raise RuntimeError("The edit dropped a body vertex group or UV layer.")

after = bt.evaluated_world_vertices(obj=body)
protected_after = [p for p in after if not any(host_mask(point=p, plan=plan) for plan in plans)]
delta = surface_delta(before=protected, after=protected_after)
if delta > 0.000002:
    raise RuntimeError(f"Evaluated body drift outside the ear seats: {delta:.8f} m.")

depsgraph = bpy.context.evaluated_depsgraph_get()
print(json.dumps({
    "phase": PHASE, "checkpoint": "ckpt_134", "scope": scope_names,
    "implementation": "inline lower-lobe section rebuild and editable host seat",
    "staged_replay_source_digest_verified": source_present,
    "staged_transfer_replayed": False,
    "host_seat": host_report, "lobe_sections": ear_reports,
    "body_shape_keys_preserved": len(original_keys),
    "max_evaluated_body_drift_outside_ear_seats_m": delta,
    "triangles_before": counts_before,
    "triangles_after": {name: triangle_counts(obj=obj, depsgraph=depsgraph) for name, obj in scoped.items()},
    "pending_harness_review": {
        "fixed_body_clay_views": ["front", "right_side", "rear", "front_three_quarter"],
        "fixed_face_clay_views": ["front", "right_side", "front_three_quarter"],
        "fixed_face_material_views": ["front", "front_three_quarter"],
        "reviewer_model": "GPT-6.2 Sol", "independent_reviews_requested": 3,
        "verify": "Rounded rim and bowl, continuous lobe seat, no host tabs or new hair overlap.",
        "unchanged_defects": ["R1-D1", "R3-D2"],
    },
}, default=str))