import math
from mathutils import Vector
from array import array
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import chain
from pathlib import Path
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
    eo = obj.evaluated_get(graph)
    data = eo.to_mesh(preserve_all_data_layers=True, depsgraph=graph)
    try:
        data.calc_loop_triangles()
        return dict(points=[v.co.copy() for v in data.vertices],
                    triangles=[tuple(t.vertices) for t in data.loop_triangles],
                    owners=[t.polygon_index for t in data.loop_triangles],
                    faces=[tuple(p.vertices) for p in data.polygons],
                    materials=[p.material_index for p in data.polygons])
    finally:
        eo.to_mesh_clear()

def edge_key(a, b):
    return (min(a, b), max(a, b))

def edge_defects(faces):
    incidence = defaultdict(list)
    for face in faces:
        for a, b in zip(face, face[1:] + face[:1]):
            incidence[edge_key(a, b)].append(a < b)
    return {e: (len(s), min(sum(s), len(s)-sum(s))) for e, s in incidence.items()
            if len(s) != 2 or s[0] == s[1]}, set(incidence)

def zero_faces(snap):
    p = snap["points"]
    areas = Counter()
    for (a, b, c), f in zip(snap["triangles"], snap["owners"]):
        areas[f] += (p[b]-p[a]).cross(p[c]-p[a]).length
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
    require(not clashes, f"New surface intersects at evaluated triangle pairs: {clashes[:8]}")

def cross(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])

def uv_overlap(a, b):
    for tri in (a, b):
        for p, q in zip(tri, tri[1:] + tri[:1]):
            u, v = q[0]-p[0], q[1]-p[1]
            eps = 1e-8*math.hypot(u, v)
            pa, pb = [v*x-u*y for x, y in a], [v*x-u*y for x, y in b]
            if min(max(pa), max(pb))-max(min(pa), min(pb)) <= eps:
                return False
    return True

def audit_uv(mesh, split):
    mesh.calc_loop_triangles()
    uv = mesh.uv_layers["UVMap"].uv
    grid, patch, triangles = defaultdict(list), [], []
    for tri in mesh.loop_triangles:
        coords = tuple(tuple(uv[i].vector) for i in tri.loops)
        require(all(math.isfinite(v) for p in coords for v in p), "Non-finite UVMap coordinate")
        is_new = tri.polygon_index >= split
        area = abs(cross(*coords))
        require(not is_new or area > 1e-13, f"New UVMap collapse at face {tri.polygon_index}")
        if area <= 1e-13:
            continue
        ranges = [range(math.floor(48*min(p[d] for p in coords)),
                        math.floor(48*max(p[d] for p in coords))+1) for d in range(2)]
        cells = [(x, y) for x in ranges[0] for y in ranges[1]]
        i = len(triangles)
        triangles.append(coords)
        for cell in cells:
            grid[cell].append(i)
        if is_new:
            patch.append((i, cells))
    for i, cells in patch:
        near = {j for cell in cells for j in grid[cell] if j != i}
        require(not any(uv_overlap(triangles[i], triangles[j]) for j in near),
                f"Primary UV overlap involving patch triangle {i}")

def copy_uv(old, new, loops, values):
    require(set(old.uv_layers.keys()) == set(values), "UV transfer layers do not match source")
    for src in old.uv_layers:
        dst = new.uv_layers.new(name=src.name, do_init=False)
        tail = values[src.name]
        count = len(new.loops)-len(loops)
        if len(tail) == 2*count and isinstance(tail[0], (int, float)):
            tail = list(zip(tail[::2], tail[1::2]))
        require(len(tail) == count and all(len(row) == 2 for row in tail), f"Invalid loop UVs: {src.name}")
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
        if not field or src.domain not in maps or src.name in {"position", "material_index"} or src.name in old.uv_layers:
            continue
        if src.is_required:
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
                 (p+blend(coords, ids, w)-blend(evaluated, ids, w)
                  for p, (ids, w) in zip(targets, samples)))

def restore_keys(obj, source, retained, offsets, targets, samples, evaluated):
    made = {}
    for src in source.key_blocks:
        dst = obj.shape_key_add(name=src.name, from_mix=False)
        coords = [v.co.copy() for v in src.data]
        points = transfer_coordinates(coords, retained, offsets, targets, samples, evaluated)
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
        if src.action_slot is not None:
            dst.action_slot = src.action_slot
    return list(made.values())

def remodel():
    require(bool(bpy.data.filepath), "No loaded checkpoint path")
    checkpoint = Path(bpy.data.filepath).resolve()
    verified(checkpoint, "c2f1642176f7ba22bce5083ee6e56348b8a5f30d9ab2ccf9d18da1ed97779398")
    transfer = checkpoint.parents[2] / "face-native-c134-ear-head-uv-and-shape-transfer.json"
    doc = json.loads(verified(transfer, '4988a546187936430d893e710a51adf9b4b4024e396b749feaa4226a9aab85c1'))['ckpt_134']['form']
    body = bpy.data.objects.get("SM_BaseBody")
    require(body is not None and body.type == 'MESH' and body.mode == 'OBJECT', "Missing object-mode SM_BaseBody")
    old, before, plan = body.data, snapshot(body), doc["mesh"]
    keys = old.shape_keys
    require(keys and keys.use_relative and len(keys.key_blocks) == 38, "Unexpected native shape stack")
    anim = keys.animation_data
    require(not anim or not (len(anim.drivers) or len(anim.nla_tracks)), "Unexpected shape-key drivers or NLA")
    groups = [(g.name, g.lock_weight) for g in body.vertex_groups]
    require(len(groups) == 13 and "ANAT_Head" in dict(groups), "Unexpected native deform groups")
    require(len(before["points"]) == len(old.vertices), "Source evaluated vertex indices are not native")
    retained = plan["retained_source_vertex_ids"]
    kept = plan["retained_source_polygon_ids"]
    remap = {j: i for i, j in enumerate(retained)}
    world = body.matrix_world.copy()
    inverse = world.inverted()
    inv3, linear = inverse.to_3x3(), world.to_3x3()
    deltas = {int(i): Vector(v) for i, v in plan["retained_world_position_offsets_m"].items()}
    offsets = {i: inv3 @ v for i, v in deltas.items()}
    targets = [inverse @ Vector(p) for p in plan["added_world_vertices_m"]]
    tail = [tuple(p) for p in plan["added_mesh_faces"]]
    require((len(remap),len(kept),len(offsets),len(targets),len(tail)) == (12057,12250,0,1045,2148),
            "Unexpected transfer counts")
    require(set(offsets) <= remap.keys(), "A seam offset refers to a removed vertex")
    samples = []
    for t, row in plan["nearest_source_triangulation_and_barycentric_weights"]:
        require(0 <= t < len(before["triangles"]) and len(row) == 3
                and all(math.isfinite(w) and w >= -1e-5 for w in row), "Invalid source triangle or barycentrics")
        w = [max(0., v) for v in row]
        total = sum(w)
        require(total > 0, "Empty barycentric row")
        samples.append((before["triangles"][t], [v/total for v in w]))
    require(len(samples) == len(targets), "Incomplete per-vertex transfer")
    source_zero = zero_faces(before)
    raw = [v.co.copy() for v in old.vertices]
    native_faces = [tuple(p.vertices) for p in old.polygons]
    faces = [tuple(remap[j] for j in native_faces[i]) for i in kept] + tail
    split = len(kept)
    base_defects, native_edges = edge_defects(native_faces)
    defects, _ = edge_defects(faces)
    require(all(max(e) < len(retained) and base_defects.get(edge_key(*(retained[i] for i in e))) == mode
                for e, mode in defects.items()), "New open, non-manifold, or inconsistently wound edge")
    loose = [tuple(remap[i] for i in e.vertices) for e in old.edges if tuple(sorted(e.vertices)) not in native_edges
             and all(i in remap for i in e.vertices)]
    source_weights = [{g.group:g.weight for g in v.groups} for v in old.vertices]
    weights = [source_weights[i] for i in retained]
    for ids, w in samples:
        row = defaultdict(float)
        for j, k in zip(ids, w):
            for g, value in source_weights[j].items():
                row[g] += k*value
        weights.append({g:v for g,v in row.items() if v > 0})
    eval_target = [before["points"][j]+offsets.get(j, Vector((0,0,0))) for j in retained]+targets
    ref = BVHTree.FromPolygons(before["points"], before["triangles"], all_triangles=True)
    nearest, face_map = [], list(kept)
    native_lookup = {tuple(sorted(f)): i for i, f in enumerate(native_faces)}
    for f in tail:
        center = sum((eval_target[i] for i in f), Vector((0,0,0)))/len(f)
        _, _, tri_id, _ = ref.find_nearest(center)
        require(tri_id is not None, "No source skin hit for a new polygon")
        pid = before["owners"][tri_id]
        nearest.append(before["materials"][pid])
        face_map.append(native_lookup.get(tuple(sorted(before["faces"][pid]))))
    slots = [(s.link, s.material) for s in body.material_slots]
    active = (body.vertex_groups.active_index, body.active_shape_key_index, body.active_material_index)
    show_key = body.show_only_shape_key
    new = bpy.data.meshes.new(name=old.name+"_FairEarSeats")
    verts = transfer_coordinates(raw, retained, offsets, targets, samples, before["points"])
    new.from_pydata(vertices=list(verts), edges=loose, faces=faces)
    new.update(calc_edges=True)
    for mat in old.materials:
        new.materials.append(mat)
    for i, p in enumerate(new.polygons):
        src = old.polygons[kept[i]] if i < split else None
        p.material_index = src.material_index if src is not None else nearest[i-split]
        p.use_smooth = src.use_smooth if src is not None else True
    loop_map = [j for i in kept for j in old.polygons[i].loop_indices]
    copy_uv(old, new, loop_map, doc["new_polygon_uv_values_in_loop_order"])
    old_edges = {tuple(sorted(e.vertices)): e.index for e in old.edges}
    edges = [old_edges.get(edge_key(*(retained[i] for i in e.vertices)))
             if max(e.vertices) < len(retained) else None for e in new.edges]
    copy_attributes(old, new, dict(POINT=retained, EDGE=edges, FACE=face_map, CORNER=loop_map), samples)
    for i, j in enumerate(edges):
        if j is not None:
            new.edges[i].use_seam = old.edges[j].use_seam
            new.edges[i].use_edge_sharp = old.edges[j].use_edge_sharp
    audit_uv(new, split)
    old.use_fake_user = keys.use_fake_user = True
    def set_slots():
        for slot, (link, mat) in zip(body.material_slots, slots):
            slot.link = link
            if link == 'OBJECT':
                slot.material = mat
        body.active_material_index = active[2]
    try:
        body.data = new
        set_slots()
        restore_groups(body, groups, weights, active[0])
        blocks = restore_keys(body, keys, retained, offsets, targets, samples, before["points"])
        body.active_shape_key_index, body.show_only_shape_key = active[1], show_key
        for attempt in range(5):
            new.update()
            body.update_tag(refresh={'DATA'})
            after = snapshot(body)
            require(after["faces"] == faces and len(after["points"]) == len(eval_target), "Unexpected evaluated topology")
            residual = [a-b for a,b in zip(eval_target, after["points"])]
            lengths = [(linear @ d).length for d in residual]
            retained_error, patch_error = max(lengths[:len(retained)]), max(lengths[len(retained):])
            if patch_error <= 1.3e-7 or attempt == 4:
                break
            corrections = [(i, residual[i]) for i in range(len(retained),len(residual)) if lengths[i] > 6e-8]
            for key in blocks:
                for i, delta in corrections:
                    key.data[i].co = key.data[i].co + delta
        require(max(retained_error,patch_error) <= 7e-7, f"Pose error in metres: {retained_error}, {patch_error}")
        require(not (zero_faces(after)-{i for i,j in enumerate(kept) if j in source_zero}),
                "New zero-area face")
        audit_surface(after, split)
        require(len(blocks) == 38 and [(g.name,g.lock_weight) for g in body.vertex_groups] == groups,
                "Native shape stack or groups were not restored")
    except Exception:
        body.data = old
        restore_groups(body, groups, source_weights, active[0])
        set_slots()
        body.active_shape_key_index, body.show_only_shape_key = active[1], show_key
        raise
    new.calc_loop_triangles()
    pack={}
    for n,shapes in doc['ear_shape_tables'].items():
        ear=scene.objects[n]
        basis=ear.data.shape_keys.reference_key
        assert len(basis.data)==770, n
        name,table=next(iter(shapes.items()))
        inv=ear.matrix_world.to_3x3().inverted()
        key=ear.shape_key_add(name=name,from_mix=False)
        key.relative_key=basis
        for i,q in enumerate(basis.data):
            v=table.get(str(i))
            key.data[i].co=q.co+(inv@(Vector(v)*1e-6) if v else Vector())
        key.value=1.
        ear.update_tag(refresh={'DATA'})
        pack[n]=len(table)
    bpy.context.view_layer.update()
    return {'mesh':new.name,'protected_source_mesh_backup':old.name,'vertices':len(new.vertices),
            'polygons':len(new.polygons),'shape_keys':len(blocks),'groups':len(groups),
            'retained_error_m':retained_error,'replacement_error_m':patch_error,
            'primary_uv':'passed','no_new_patch_triangle_intersections':True,
            'lobe_controls':pack,'topology':'passed','uv_allocator':doc['measured_uv_island_layout']}

def fair_lower_ear_seat(body):
    from math import cos, sin, pi, hypot
    import numpy as np

    q,ts,ids,fs,first=mesh_eval(body)
    samples={}
    cy,cz=18.0,1608.5
    for sign in (-1,1):
        rows=[]; heights=[]
        for ring in (6.9,8.25,9.35):
            for j in range(24):
                t=j*pi/12.
                a,b=ring*cos(t),ring*sin(t)
                loc,n,poly,d=first.ray_cast(Vector((sign*.151,(cy+a)*.001,(cz+b)*.001)),
                                             Vector((-sign,0,0)),.14)
                if loc is not None:
                    rows.append([1,a,b,a*a,a*b,b*b])
                    heights.append(sign*loc.x*1000)
        fit=np.linalg.lstsq(rows,heights,rcond=None)[0]
        samples[sign]=fit
    shape=body.data.shape_keys.reference_key
    key=body.shape_key_add(name='Tarin_FairedLateralHeadToEar',from_mix=False)
    key.relative_key=shape
    inv=body.matrix_world.to_3x3().inverted()
    moved={}
    for i,(v,co) in enumerate(zip(shape.data,q)):
        x,y,z=co*1000
        a,b=y-cy,z-cz
        r=hypot(a,b)
        s=1 if x>0 else -1
        if r<7.9 and 62.0<abs(x)<76.5:
            x_target=float(np.array((1,a,b,a*a,a*b,b*b))@samples[s])
            f=max(0.,min(1.,(7.9-r)/5.05))
            w=f*f*(3-2*f)
            gap=max(-.91,min(.91,x_target-abs(x)))
            dx=round(s*1000*w*gap)
            if abs(dx)>2:moved[i]=[dx,0,0]
        key.data[i].co=v.co+inv@Vector(moved.get(i,(0,0,0)))*.000001
    key.value=1.
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    current=snapshot(body)
    audit_surface(current,12250)
    tuned=mesh_eval(body)[0]
    affected=[j for j,t in enumerate(ts) if any(i in moved for i in t)]
    previous=[(q[j]-q[i]).cross(q[k]-q[i]) for i,j,k in (ts[t] for t in affected)]
    next_norm=[(tuned[j]-tuned[i]).cross(tuned[k]-tuned[i]) for i,j,k in (ts[t] for t in affected)]
    assert max((tuned[i]-v).length for i,v in enumerate(q) if i not in moved)<7e-7
    qa=min((b.length/a.length for a,b in zip(previous,next_norm) if a.length>1e-12),default=1.)
    norm=min((a.normalized().dot(b.normalized()) for a,b in zip(previous,next_norm,strict=True) if a.length>1e-12),default=1.)
    assert qa>.60 and norm>.53,(qa,norm)
    return {'editable_basis_relative_key':key.name,'world_offset_um':moved,'minimum_area_ratio':qa,'minimum_normal_dot':norm}

start={o.name:bc.evaluated_mesh_fingerprint(o) for o in scene.objects if o.type=='MESH' and
       o.name not in ('SM_BaseBody','SM_Ear_ConchaHelix_L','SM_Ear_ConchaHelix_R')}
new=remodel()
new['localized_ear_seat_fairing']=fair_lower_ear_seat(scene.objects['SM_BaseBody'])
after={o.name:bc.evaluated_mesh_fingerprint(o) for o in scene.objects if o.name in start}
assert start==after and len(start)==40
rays={}
new_mesh=mesh_eval(scene.objects['SM_BaseBody'])
for m,angle in enumerate(((0,1,0),(0,.994,.109),(-.4,.902,.146),(.4,.902,.146),(-.48,.86,-.11),(.48,.86,-.11))):
    d=Vector(angle).normalized();h=d.cross(Vector((0,0,1))).normalized();u=h.cross(d).normalized()
    cam=Vector((0,-.076,1.5821))-d*.14
    hits=misses=0;max_shift=0.
    for i in range(-173,174):
        for j in range(-30,31):
            q=cam+(h*i+u*j)*.00016
            before=origin.ray_cast(q,d,.24)[3]
            if before is None or before>.16:continue
            actual=new_mesh[-1].ray_cast(q,d,.24)[3]
            hits+=1
            if actual is None or actual>before+.017:misses+=1
            if actual is not None:max_shift=max(max_shift,abs(actual-before))
    rays[str(m)]={'sample_count':hits,'new_openings':misses,'depth_max_delta_mm':max_shift*1000}
assert not any(x['new_openings'] or x['depth_max_delta_mm']>.0005 for x in rays.values())
frame={'min':[-.537,-.2685,0],'max':[.537,.2685,1.79],'center':[0,0,.895],'size':[1.074,.537,1.79]}
stills=[]
for mode in ('clay','lookdev'):
    stills+=bt.render_standard_views(scene,diagnostic_render_dir,'faired_ear_attachment' if mode=='clay' else 'faired_ear_attachment_material',
            views=['face_front','face_side','face_three_quarter'],res=(480,600),samples=8,focus_boxes=bc.face_focus_boxes(scene),
            use_gpu=True,mode=mode,verify_framing=True,comparison_bounds=frame)['renders']
with open(report_path,'x') as f:
    json.dump({**new,'verified_protected_meshes':sorted(start),'six_closed_mouth_rays':rays,'fixed_renders':stills},f,indent=2)
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'protected_meshes':len(start)}))
