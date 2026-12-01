import bpy
import json
import math
from array import array
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import chain
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def verified(path, digest):
    require(path.is_file(), f"Missing required input: {path}")
    payload = path.read_bytes()
    require(sha256(payload).hexdigest() == digest, f"SHA-256 mismatch: {path}")
    return payload

def snapshot(obj):
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh(preserve_all_data_layers=True, depsgraph=graph)
    try:
        mesh.calc_loop_triangles()
        return dict(points=[v.co.copy() for v in mesh.vertices], triangles=[tuple(t.vertices) for t in mesh.loop_triangles],
                    owners=[t.polygon_index for t in mesh.loop_triangles], faces=[tuple(p.vertices) for p in mesh.polygons],
                    materials=[p.material_index for p in mesh.polygons])
    finally:
        evaluated.to_mesh_clear()

def edge_key(a, b):
    return min(a, b), max(a, b)

def edge_defects(faces):
    incidence = defaultdict(list)
    for face in faces:
        for a, b in zip(face, face[1:] + face[:1]):
            incidence[edge_key(a, b)].append(a < b)
    return {e: (len(s), min(sum(s), len(s)-sum(s))) for e, s in incidence.items()
            if len(s) != 2 or s[0] == s[1]}, set(incidence)

def zero_faces(snap):
    points, areas = snap["points"], Counter()
    for (a, b, c), f in zip(snap["triangles"], snap["owners"]):
        areas[f] += (points[b]-points[a]).cross(points[c]-points[a]).length
    return {f for f in range(len(snap["faces"])) if areas[f] <= 1e-12}

def audit_surface(snap, split):
    origin = snap["points"][snap["triangles"][-1][0]]
    verts, tris, patch = [], [], []
    for tri, face in zip(snap["triangles"], snap["owners"]):
        a, b, c = [snap["points"][i]-origin for i in tri]
        center = (a+b+c)/3
        if face >= split:
            patch.append(len(tris))
        tris.append(tuple(range(len(verts), len(verts)+3)))
        verts.extend(v.lerp(center, 0.00015) for v in (a, b, c))
    full = BVHTree.FromPolygons(verts, tris, all_triangles=True)
    local = BVHTree.FromPolygons(verts, [tris[i] for i in patch], all_triangles=True)
    clashes = [(patch[a], b) for a, b in local.overlap(full) if patch[a] != b]
    require(not clashes, f"New surface intersections: {clashes[:8]}")

def uv_overlap(a, b):
    for tri in (a, b):
        for p, q in zip(tri, tri[1:] + tri[:1]):
            u, v = q[0]-p[0], q[1]-p[1]
            pa, pb = [v*x-u*y for x, y in a], [v*x-u*y for x, y in b]
            if min(max(pa), max(pb))-max(min(pa), min(pb)) <= 1e-8*math.hypot(u, v):
                return False
    return True

def audit_uv(mesh, split):
    mesh.calc_loop_triangles()
    uv = mesh.uv_layers["UVMap"].uv
    grid, patch, triangles = defaultdict(list), [], []
    for tri in mesh.loop_triangles:
        coords = tuple(tuple(uv[i].vector) for i in tri.loops)
        require(all(math.isfinite(v) for p in coords for v in p), "Non-finite UVMap")
        (x, y), (u, v), (s, t) = coords
        area = abs((u-x)*(t-y)-(v-y)*(s-x))
        is_new = tri.polygon_index >= split
        require(not is_new or area > 1e-13, f"Patch UV collapse at face {tri.polygon_index}")
        if area <= 1e-13:
            continue
        ranges = [range(math.floor(48*min(p[d] for p in coords)),
                        math.floor(48*max(p[d] for p in coords))+1) for d in range(2)]
        cells = [(u, v) for u in ranges[0] for v in ranges[1]]
        i = len(triangles)
        triangles.append(coords)
        for cell in cells:
            grid[cell].append(i)
        if is_new:
            patch.append((i, cells))
    for i, cells in patch:
        near = {j for cell in cells for j in grid[cell] if i != j}
        require(not any(uv_overlap(a=triangles[i], b=triangles[j]) for j in near), f"Patch UV overlap at triangle {i}")

def copy_uv(old, new, loops, values):
    require(set(old.uv_layers.keys()) == set(values), "UV layers differ from transfer")
    for src in old.uv_layers:
        dst = new.uv_layers.new(name=src.name, do_init=False)
        tail, count = values[src.name], len(new.loops)-len(loops)
        if len(tail) == 2*count and isinstance(tail[0], (int, float)):
            tail = list(zip(tail[::2], tail[1::2]))
        require(len(tail) == count and all(len(row) == 2 for row in tail), f"Invalid UVs: {src.name}")
        for i, j in enumerate(loops):
            dst.uv[i].vector = src.uv[j].vector
        for i, xy in enumerate(tail, start=len(loops)):
            dst.uv[i].vector = xy
    new.uv_layers.active_index = old.uv_layers.active_index
    for src in old.uv_layers:
        for flag in ("active_render", "active_clone"):
            if getattr(src, flag, False):
                setattr(new.uv_layers[src.name], flag, True)

def copy_attributes(old, new, maps, samples):
    fields = dict(FLOAT="value", INT="value", INT8="value", BOOLEAN="value",
                  FLOAT_VECTOR="vector", FLOAT2="vector", FLOAT_COLOR="color", BYTE_COLOR="color")
    for src in list(old.attributes):
        field = fields.get(src.data_type)
        if not field or src.is_required or src.domain not in maps or src.name in old.uv_layers or src.name == "material_index":
            continue
        dst = new.attributes.get(src.name)
        if dst is None:
            dst = new.attributes.new(name=src.name, type=src.data_type, domain=src.domain)
        for i, j in enumerate(maps[src.domain]):
            if j is not None:
                setattr(dst.data[i], field, getattr(src.data[j], field))
        if src.domain == "POINT":
            for i, (ids, w) in enumerate(samples, start=len(maps["POINT"])):
                vals = [getattr(src.data[j], field) for j in ids]
                if src.data_type == "FLOAT":
                    value = sum(a*b for a, b in zip(vals, w))
                elif field in {"vector", "color"}:
                    value = [sum(a[d]*b for a, b in zip(vals, w)) for d in range(len(vals[0]))]
                else:
                    value = vals[max(range(3), key=w.__getitem__)]
                setattr(dst.data[i], field, value)

def restore_groups(obj, specs, weights, active):
    obj.vertex_groups.clear()
    groups = [obj.vertex_groups.new(name=name) for name, locked in specs]
    for i, row in enumerate(weights):
        for g, w in row.items():
            groups[g].add(index=[i], weight=min(1.0, w), type='REPLACE')
    for group, (_, locked) in zip(groups, specs):
        group.lock_weight = locked
    obj.vertex_groups.active_index = active

def blend(points, ids, weights):
    return sum((points[j]*w for j, w in zip(ids, weights)), Vector((0, 0, 0)))

def transfer_coordinates(coords, retained, offsets, targets, samples, evaluated):
    return chain((coords[j]+offsets[j] if j in offsets else coords[j] for j in retained),
                 (p+blend(coords, ids, w)-blend(evaluated, ids, w) for p, (ids, w) in zip(targets, samples)))

def key_settings(key):
    return dict(name=key.name, relative=key.relative_key.name, slider_min=key.slider_min, slider_max=key.slider_max,
                interpolation=key.interpolation, vertex_group=key.vertex_group, value=key.value, mute=key.mute)

def restore_keys(obj, source, transfer):
    made = {}
    for src in source.key_blocks:
        dst = obj.shape_key_add(name=src.name, from_mix=False)
        points = transfer_coordinates(coords=[v.co.copy() for v in src.data], **transfer)
        dst.data.foreach_set("co", array('f', chain.from_iterable(points)))
        dst.slider_min = min(src.slider_min, dst.slider_min)
        dst.slider_max, dst.slider_min = src.slider_max, src.slider_min
        dst.interpolation, dst.vertex_group = src.interpolation, src.vertex_group
        dst.value, dst.mute = src.value, src.mute
        made[src.name] = dst
    keys = obj.data.shape_keys
    keys.use_relative = True
    for src in source.key_blocks:
        made[src.name].relative_key = made[src.relative_key.name]
    if source.animation_data and source.animation_data.action:
        src = source.animation_data
        dst = keys.animation_data_create()
        dst.action = src.action
        if getattr(src, "action_slot", None) is not None:
            dst.action_slot = src.action_slot
    return list(made.values())

def add_relative(obj, name, table, ear=False):
    basis = obj.data.shape_keys.reference_key
    require(obj.data.shape_keys.use_relative and name not in obj.data.shape_keys.key_blocks, f"Unexpected key stack: {obj.name}")
    inv = obj.matrix_world.to_3x3().inverted()
    require(all(0 <= int(i) < len(basis.data) and len(v) == 3 and all(math.isfinite(x) for x in v)
                for i, v in table.items()), f"Invalid offsets: {obj.name}")
    key = obj.shape_key_add(name=name, from_mix=False)
    key.relative_key = basis
    for i, q in enumerate(basis.data):
        v = Vector(table.get(str(i), (0, 0, 0)))
        key.data[i].co = q.co + (inv @ (v*1e-6) if ear else (inv @ v)*1e-6)
    key.value = 1.0
    obj.update_tag(refresh={'DATA'})
    return key

def remodel(doc, fairing):
    body = scene.objects.get("SM_BaseBody")
    require(body is not None and body.type == 'MESH' and body.mode == 'OBJECT', "Missing object-mode SM_BaseBody")
    old, before, plan = body.data, snapshot(obj=body), doc["mesh"]
    keys = old.shape_keys
    require(len(old.vertices) == 12353 and keys and keys.use_relative and len(keys.key_blocks) == 38, "Unexpected body source")
    original = {k.name: key_settings(k) for k in keys.key_blocks}
    anim = keys.animation_data
    require(not anim or not (len(anim.drivers) or len(anim.nla_tracks)), "Unexpected shape-key drivers or NLA")
    groups = [(g.name, g.lock_weight) for g in body.vertex_groups]
    require(len(groups) == 13 and "ANAT_Head" in dict(groups), "Unexpected deform groups")
    require(len(before["points"]) == len(old.vertices), "Evaluated source indices are not native")
    ears = doc["ear_shape_tables"]
    require(set(ears) == {"SM_Ear_ConchaHelix_L", "SM_Ear_ConchaHelix_R"}, "Unexpected ear tables")
    for n, shapes in ears.items():
        ear = scene.objects[n]
        require(ear.type == 'MESH' and ear.mode == 'OBJECT' and len(ear.data.vertices) == 770 and len(shapes) == 1
                and ear.data.shape_keys and ear.data.shape_keys.use_relative, f"Unexpected ear source: {n}")
    retained, kept = plan["retained_source_vertex_ids"], plan["retained_source_polygon_ids"]
    remap = {j: i for i, j in enumerate(retained)}
    world = body.matrix_world.copy()
    inverse = world.inverted()
    inv3, linear = inverse.to_3x3(), world.to_3x3()
    offsets = {int(i): inv3 @ Vector(v) for i, v in plan["retained_world_position_offsets_m"].items()}
    targets = [inverse @ Vector(p) for p in plan["added_world_vertices_m"]]
    tail = [tuple(p) for p in plan["added_mesh_faces"]]
    require((len(remap), len(kept), len(offsets), len(targets), len(tail)) == (12057, 12250, 0, 1045, 2148), "Transfer counts differ")
    samples = []
    for t, row in plan["nearest_source_triangulation_and_barycentric_weights"]:
        require(0 <= t < len(before["triangles"]) and len(row) == 3 and all(math.isfinite(w) and w >= -1e-5 for w in row),
                "Invalid barycentric source")
        w = [max(0., v) for v in row]
        total = sum(w)
        require(total > 0, "Empty barycentric row")
        samples.append((before["triangles"][t], [v/total for v in w]))
    require(len(samples) == len(targets), "Incomplete transfer")
    transfer = dict(retained=retained, offsets=offsets, targets=targets, samples=samples, evaluated=before["points"])
    native = [tuple(p.vertices) for p in old.polygons]
    faces, split = [tuple(remap[j] for j in native[i]) for i in kept]+tail, len(kept)
    base_defects, native_edges = edge_defects(faces=native)
    defects, _ = edge_defects(faces=faces)
    require(all(max(e) < len(retained) and base_defects.get(edge_key(*(retained[i] for i in e))) == mode
                for e, mode in defects.items()), "New open, non-manifold or inconsistently wound edge")
    loose = [tuple(remap[i] for i in e.vertices) for e in old.edges if tuple(sorted(e.vertices)) not in native_edges
             and all(i in remap for i in e.vertices)]
    source_weights = [{g.group: g.weight for g in v.groups} for v in old.vertices]
    weights = [source_weights[i] for i in retained]
    for ids, w in samples:
        row = defaultdict(float)
        for j, k in zip(ids, w):
            for g, val in source_weights[j].items():
                row[g] += k*val
        weights.append({g: v for g, v in row.items() if v > 0})
    eval_target = [before["points"][j]+offsets.get(j, Vector()) for j in retained]+targets
    ref = BVHTree.FromPolygons(before["points"], before["triangles"], all_triangles=True)
    nearest, face_map = [], list(kept)
    native_lookup = {tuple(sorted(f)): i for i, f in enumerate(native)}
    for f in tail:
        center = sum((eval_target[i] for i in f), Vector())/len(f)
        _, _, tri_id, _ = ref.find_nearest(center)
        require(tri_id is not None, "Missing source skin for patch face")
        pid = before["owners"][tri_id]
        nearest.append(before["materials"][pid])
        face_map.append(native_lookup.get(tuple(sorted(before["faces"][pid]))))
    slots = [(s.link, s.material) for s in body.material_slots]
    active = dict(group=body.vertex_groups.active_index, key=body.active_shape_key_index,
                  material=body.active_material_index, solo=body.show_only_shape_key)
    new = bpy.data.meshes.new(name=old.name+"_FairEarSeats")
    raw = [v.co.copy() for v in old.vertices]
    new.from_pydata(vertices=list(transfer_coordinates(coords=raw, **transfer)), edges=loose, faces=faces)
    new.update(calc_edges=True)
    for mat in old.materials:
        new.materials.append(mat)
    for i, p in enumerate(new.polygons):
        src = old.polygons[kept[i]] if i < split else None
        p.material_index = src.material_index if src is not None else nearest[i-split]
        p.use_smooth = src.use_smooth if src is not None else True
    loops = [j for i in kept for j in old.polygons[i].loop_indices]
    copy_uv(old=old, new=new, loops=loops, values=doc["new_polygon_uv_values_in_loop_order"])
    old_edges = {tuple(sorted(e.vertices)): e.index for e in old.edges}
    edges = [old_edges.get(edge_key(*(retained[i] for i in e.vertices))) if max(e.vertices) < len(retained) else None for e in new.edges]
    copy_attributes(old=old, new=new, maps=dict(POINT=retained, EDGE=edges, FACE=face_map, CORNER=loops), samples=samples)
    for i, j in enumerate(edges):
        if j is not None:
            new.edges[i].use_seam, new.edges[i].use_edge_sharp = old.edges[j].use_seam, old.edges[j].use_edge_sharp
    audit_uv(mesh=new, split=split)
    def set_slots():
        for slot, (link, mat) in zip(body.material_slots, slots):
            slot.link = link
            if link == 'OBJECT':
                slot.material = mat
        body.active_material_index = active["material"]
    edited, pack = [], {}
    try:
        body.data = new
        set_slots()
        restore_groups(obj=body, specs=groups, weights=weights, active=active["group"])
        blocks = restore_keys(obj=body, source=keys, transfer=transfer)
        body.active_shape_key_index, body.show_only_shape_key = active["key"], active["solo"]
        for attempt in range(5):
            new.update()
            body.update_tag(refresh={'DATA'})
            after = snapshot(obj=body)
            require(after["faces"] == faces and len(after["points"]) == len(eval_target), "Unexpected evaluated topology")
            residual = [a-b for a, b in zip(eval_target, after["points"])]
            lengths = [(linear @ d).length for d in residual]
            retained_error, patch_error = max(lengths[:len(retained)]), max(lengths[len(retained):])
            if patch_error <= 1.3e-7 or attempt == 4:
                break
            for key in blocks:
                for i in range(len(retained), len(residual)):
                    if lengths[i] > 6e-8:
                        key.data[i].co = key.data[i].co + residual[i]
        require(max(retained_error, patch_error) <= 7e-7, f"Pose error: {retained_error}, {patch_error}")
        allowed_zero = {i for i, j in enumerate(kept) if j in zero_faces(snap=before)} if not kept else set()
        source_zero = zero_faces(snap=before)
        allowed_zero = {i for i, j in enumerate(kept) if j in source_zero}
        require(not (zero_faces(snap=after)-allowed_zero), "New zero-area face before fairing")
        audit_surface(snap=after, split=split)
        for n, shapes in ears.items():
            ear = scene.objects[n]
            name, table = next(iter(shapes.items()))
            index, count = ear.active_shape_key_index, len(ear.data.shape_keys.key_blocks)
            key = add_relative(obj=ear, name=name, table=table, ear=True)
            edited.append(dict(obj=ear, key=key, active=index))
            ear.active_shape_key_index = index
            require(len(ear.data.vertices) == 770 and len(ear.data.shape_keys.key_blocks) == count+1, f"Ear replay mismatch: {n}")
            pack[n] = len(table)
        name, table = fairing["editable_basis_relative_key"], fairing["world_offset_um"]
        added = add_relative(obj=body, name=name, table=table)
        body.active_shape_key_index = active["key"]
        final = snapshot(obj=body)
        audit_surface(snap=final, split=split)
        require(final["faces"] == faces and not (zero_faces(snap=final)-allowed_zero), "Final evaluated topology differs")
        moved = {int(i) for i in table}
        require(all(i in moved or (linear @ (a-b)).length <= 7e-7 for i, (a, b) in
                    enumerate(zip(after["points"], final["points"]))), "Fairing modified unlisted controls")
        final_keys = new.shape_keys.key_blocks
        require((len(new.vertices), len(new.polygons), len(final_keys)) == (13102, 14398, 39)
                and set(final_keys.keys()) == set(original)|{name} and added.name == name, "Final topology or shape count differs")
        require(all(key_settings(final_keys[n]) == settings for n, settings in original.items()), "Original shape-key settings changed")
        require([(g.name, g.lock_weight) for g in body.vertex_groups] == groups, "Deform groups changed")
    except Exception:
        for record in reversed(edited):
            record["obj"].shape_key_remove(record["key"])
            record["obj"].active_shape_key_index = record["active"]
        body.data = old
        restore_groups(obj=body, specs=groups, weights=source_weights, active=active["group"])
        set_slots()
        body.active_shape_key_index, body.show_only_shape_key = active["key"], active["solo"]
        raise
    old.use_fake_user = keys.use_fake_user = True
    new.calc_loop_triangles()
    return dict(mesh=new.name, protected_source_mesh_backup=old.name, vertices=len(new.vertices), polygons=len(new.polygons),
                source_triangles=len(new.loop_triangles), evaluated_triangles=len(final["triangles"]), shape_keys=len(final_keys),
                groups=len(groups), retained_error_m=retained_error, replacement_error_m=patch_error, primary_uv="passed",
                no_new_patch_triangle_intersections=True, lobe_controls=pack, localized_seat_controls=len(table), topology="passed")

def apply_verified_ear_seat():
    require(bool(bpy.data.filepath), "No loaded checkpoint path")
    checkpoint = Path(bpy.data.filepath).resolve()
    verified(path=checkpoint, digest="c2f1642176f7ba22bce5083ee6e56348b8a5f30d9ab2ccf9d18da1ed97779398")
    root = checkpoint.parents[2]
    replay = json.loads(verified(path=root/"face-native-c134-ear-head-uv-and-shape-transfer.json",
                                digest="4988a546187936430d893e710a51adf9b4b4024e396b749feaa4226a9aab85c1"))
    audit = json.loads(verified(path=root/"face-native-c134-faired-ear-seat-transfer-audit.json",
                                digest="869fd6c40d45c6625112976b5abaa8c732ffbc29afddc8990813b930037b240b"))
    return remodel(doc=replay["ckpt_134"]["form"], fairing=audit["ckpt_134"]["form"]["localized_ear_seat_fairing"])

result = apply_verified_ear_seat()
print(json.dumps(result))