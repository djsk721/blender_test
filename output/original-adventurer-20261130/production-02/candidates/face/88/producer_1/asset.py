from mathutils.bvhtree import BVHTree

table = """
8614,1,-20,-1 8624,66,66,-103 8634,100,-70,-86 8644,9,-90,-48 8645,0,-141,0 8646,0,128,0 8654,116,-133,-71 8655,75,120,-94 8657,5,-58,-49 8665,0,37,0
8666,0,352,0 8676,18,-96,-126 8742,-57,63,-87 8764,7,-164,-39 8777,14,206,-132 8786,0,249,0 8797,-18,256,-126 8819,-31,172,-56 8897,5,4,-5 8898,3,7,-3
8900,0,-17,0 8903,28,21,-35 8904,13,61,-19 8906,6,-139,-9 8907,0,-54,0 8909,30,173,-56 8910,12,-255,-27 8912,78,50,-120 8914,16,-307,-44 8964,0,84,0
8971,0,870,0 8988,8,136,-127 9060,-1,-20,-2 9169,-20,85,56 9181,-38,120,154 9183,2,185,-3 9186,-11,169,83 9405,1,-21,-2 9420,62,187,-135 9460,-55,182,-99
9465,-62,202,-115 9466,0,-451,0 9468,0,-319,0 9472,0,158,0 9473,-29,20,-35 9567,0,133,0 9569,85,160,-126 9572,0,-416,0 9573,0,524,0 9576,111,16,-120
9577,12,-200,-47 9578,0,-338,0 9582,101,-74,-82 9583,113,9,-115 9716,0,-31,0 9935,4,316,-2 9937,-30,148,79 9941,2,228,-4 9945,-5,159,84 9946,0,219,-4
9948,0,400,0 9949,13,106,161 9953,-2,180,-2 9956,0,161,0 9960,49,54,48 9963,33,23,20 9967,9,6,4 9998,74,130,-123 10008,31,119,-130 10009,8,54,-47
10010,0,1044,0 10018,3,194,-132 10040,-5,-106,-49 10147,0,-142,0 10158,0,175,0 10224,7,325,-134 10226,-1,27,-50 10227,0,904,0 10230,0,193,-130 10231,-2,391,-135
10232,0,259,0 10234,-14,403,-137 10235,-6,40,-49 10236,0,237,0 10237,0,860,0 10239,-30,120,-133 10241,-8,61,-47 10242,0,316,0 10243,0,1068,0 10245,-54,71,-138
10246,-7,16,-45 10247,0,111,0 10249,-73,154,-132 10250,-4,-50,-43 10252,0,56,0 10255,-53,40,-84 10256,-69,111,-115 10258,-7,-187,-39 10259,0,-734,0 10260,0,71,0
10263,-40,29,-59 10264,-7,-202,-25 10265,0,-468,0 10266,0,25,0 10269,-31,26,-42 10473,3,11,3 10522,-4,15,-50 10523,0,927,0 10524,-13,206,-132 10539,-55,58,-96
10541,0,-481,0 10677,-4,5,2 10750,-3,286,-4 10752,56,76,95 10753,-4,313,-1 10755,49,114,93 10758,-3,75,0 10760,12,77,19 10761,-1,-18,0 10815,-63,77,130
10820,0,115,160 10821,0,210,-5 10825,11,164,83 10827,36,122,152 10828,0,167,0 10920,-70,72,-105 10923,-59,226,-119 10924,-16,-372,-44 10927,0,-108,0 10929,-13,61,-19
10930,0,-68,0 10931,0,23,0 10932,-5,4,-5 10933,-3,7,-3 10934,0,-13,0 11073,30,201,-121 11075,2,21,-50 11246,0,205,0 11259,-30,318,-139 11265,-52,246,-142
11267,0,678,0 11288,-27,15,-33 11290,-4,-93,-10 11292,0,-172,0 11295,-5,4,-6 11406,-35,-19,-3 11407,0,-28,1 11471,12,141,83 11472,-1,264,-3 11475,33,134,69
11476,-2,214,-4 11478,98,99,128 11481,50,110,97 11482,0,506,0 11485,0,257,0 11486,58,40,86 11489,28,18,34 11490,0,-7,0 11492,6,2,6 11493,0,-7,0
11519,-5,3,6 11523,-28,20,37 11525,0,-30,0 11527,-63,50,91 11529,0,44,0 11531,-48,70,83 11533,0,364,0 11535,-57,86,91 11537,0,520,0 11538,-115,91,118
11543,0,427,0 11545,0,431,0 11549,0,168,85 11551,-1,206,-4 11553,0,308,0 11554,17,149,82 11556,36,51,88 11557,-2,162,-2 11559,39,65,79 11560,5,-46,0
11562,23,38,28 11563,0,-195,0 11565,14,18,11 11566,1,-102,4 11570,0,-40,0 11589,5,4,-6 11590,0,-31,0 11591,27,17,-32 11592,32,29,-42 11593,4,-93,-10
11596,52,64,-74 11597,7,-181,-25 11598,0,14,0 11599,56,50,-88 11600,0,-745,0 11601,71,170,-132 11602,0,-543,0 11604,46,76,-96 11606,5,33,-46 11607,0,-160,0
11608,0,841,0 11610,32,317,-137 11611,0,297,0 11613,15,401,-137 11615,6,38,-49 11616,0,252,0 11617,0,909,0 11620,4,391,-137 11621,4,23,-50 11622,0,896,0
11625,-6,141,-94 11626,-9,286,-132 11628,1,31,-50 11629,0,231,0 11630,0,898,0 11632,-13,121,-91 11634,-2,10,-50 11635,0,188,0 11636,0,682,0 11639,-29,95,-77
11640,-39,225,-111 11642,0,46,0 11643,0,328,0 11644,-47,77,-61 11646,-9,-127,-48 11647,0,-144,0 11648,0,409,0 11650,-12,-250,-47 11651,0,306,0 11652,-60,82,-113
11654,0,85,0 11655,-74,60,-105 11656,-12,-269,-27 11659,-6,-139,-9 11663,-1,-19,-1 11698,0,-40,0 11700,-31,24,19 11701,-13,18,11 11703,-1,-106,4 11704,0,-67,0
11708,-53,69,46 11709,-24,52,28 11711,-2,-177,5 11712,0,-79,0 11714,-40,95,100 11716,-5,-33,0 11717,0,-6,0 11720,-42,115,145 11721,-20,138,79 11723,1,214,-2
11724,0,258,0 11727,-17,154,82 11729,0,111,0 11731,-26,132,155 11733,1,250,-2 11734,0,346,0 11738,-18,112,161 11739,-6,163,85 11741,1,216,-4 11742,0,348,0
11746,-8,113,162 11747,-1,156,85 11749,1,203,-5 11750,0,411,0 11754,11,108,159 11755,5,160,85 11757,0,226,-4 11758,0,397,0 11761,62,76,129 11763,0,424,0
11765,145,38,69 11767,0,404,0 11769,26,134,82 11770,0,439,0 11774,52,59,87 11775,-4,209,-3 11777,24,181,47 11778,0,20,0 11783,0,-12,0 11810,-2,11,3
11811,0,-11,0 11814,-12,78,19 11815,1,-17,0 11818,-26,181,48 11819,3,88,0 11822,-47,122,90 11823,4,223,-3 11826,-49,119,94 11829,4,282,-4 11830,0,441,0
11831,-145,50,74 11832,-33,142,70 11834,-13,141,82 11835,1,259,-3 11837,-15,107,158 11838,0,390,0 11842,6,147,85 11843,0,386,0 11844,24,133,155 11845,-1,247,-2
11849,39,72,88 11851,58,27,65 11852,0,-27,0 11854,2,-184,5 11857,0,-148,0 11859,4,5,2 11860,0,-28,1 11884,0,-82,0 11886,56,26,-70 11888,0,-194,0
11892,53,66,-95 11893,3,-31,-43 11894,0,262,0
"""
rows = [tuple(map(int, token.split(","))) for token in table.split()]
lid_field = {i: Vector((dx, dy, dz)) * 1e-6 for i, dx, dy, dz in rows}
body = scene.objects.get("SM_BaseBody")
if body is None or body.type != "MESH" or not body.data.shape_keys:
    raise RuntimeError("Expected the live, keyed SM_BaseBody from c099.")
mesh, keys = body.data, body.data.shape_keys
n = len(mesh.vertices)
if (n, len(mesh.polygons), len(rows), len(lid_field)) != (11896, 12149, 313, 313):
    raise RuntimeError("The c099 native topology or lid table does not match.")
if not keys.use_relative or body.show_only_shape_key or not body.vertex_groups.get("ANAT_Head"):
    raise RuntimeError("Expected the c099 relative-key mix and ANAT_Head.")
if min(lid_field) < 0 or max(lid_field) >= n:
    raise RuntimeError("Lid table contains an out-of-range native ID.")

lid_name, cheek_name = "P02_C100_AnatomicalLidReturn", "P02_C100_ZygomaticSidePlane"
if any(name in keys.key_blocks for name in (lid_name, cheek_name)):
    raise RuntimeError("c100 keys already exist; start from the unchanged c099 candidate.")
basis = keys.reference_key
active_index = body.active_shape_key_index
faces = [tuple(p.vertices) for p in mesh.polygons]
edges = {tuple(sorted(e.vertices)) for e in mesh.edges}
uv_names = tuple(layer.name for layer in mesh.uv_layers)
inventory = tuple(sorted(o.name for o in scene.objects if o.type == "MESH"))
seams = ((10461, 10521), (9106, 9166), (8788, 8789))
if not all(edge in edges for edge in seams):
    raise RuntimeError("c099 repaired edges are missing.")
seam_skin = {
    edge: {i for face in faces if edge[0] in face and edge[1] in face for i in face}
    for edge in seams
}
protected = set(lid_field).union(*seam_skin.values())
if any(i in lid_field for edge in seams for i in edge):
    raise RuntimeError("Lid map must not move the repaired edge endpoints.")
world3 = body.matrix_world.to_3x3()
local3 = world3.inverted()
zero = Vector((0.0, 0.0, 0.0))

def poses():
    return [(k.name, k.value, k.mute, k.relative_key.name, k.vertex_group) for k in keys.key_blocks]

def read_body():
    bpy.context.view_layer.update()
    coords = bt.evaluated_world_vertices(obj=body)
    if len(coords) != n:
        raise RuntimeError("Evaluated body does not retain the native vertex count.")
    return coords

def read_surface(*, obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    tmp = ev.to_mesh()
    try:
        matrix = ev.matrix_world.copy()
        return [matrix @ v.co for v in tmp.vertices], [tuple(p.vertices) for p in tmp.polygons]
    finally:
        ev.to_mesh_clear()

def write_field(*, key, field, dose):
    ref = key.relative_key.data
    local = {i: local3 @ (v * dose) for i, v in field.items()}
    for i in range(n):
        key.data[i].co = ref[i].co + local.get(i, zero)
    keys.update_tag()

def add_field(*, name, field):
    key = body.shape_key_add(name=name, from_mix=False)
    key.relative_key = basis
    write_field(key=key, field=field, dose=1.0)
    key.value = 1.0
    return key

def drift(*, before, after, indices):
    return max(((after[i] - before[i]).length for i in indices), default=0.0)

def smooth(*, a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)

def band(*, x, a, b, c, d):
    return smooth(a=a, b=b, x=x) * (1.0 - smooth(a=c, b=d, x=x))

def area_vec(*, coords, face):
    a = coords[face[0]]
    v = zero.copy()
    for j in range(1, len(face) - 1):
        v += (coords[face[j]] - a).cross(coords[face[j + 1]] - a)
    return v

def quality(*, before, after, field):
    ratio, facing, count = 1.0, 1.0, 0
    for face in faces:
        if not any(i in field for i in face):
            continue
        a = area_vec(coords=before, face=face)
        b = area_vec(coords=after, face=face)
        if a.length > 1e-12:
            count += 1
            ratio = min(ratio, b.length / a.length)
            facing = min(facing, a.normalized().dot(b.normalized()) if b.length > 1e-12 else -1.0)
    return {"faces_tested": count, "min_area_ratio": ratio, "min_normal_dot": facing}

def is_eye(*, obj):
    name = obj.name.lower()
    if any(s in name for s in ("lash", "brow", "lid", "socket", "tear")):
        return False
    return name.startswith("sm_eye") or any(
        slot.material and any(s in slot.material.name.lower() for s in ("sclera", "iris", "cornea", "pupil"))
        for slot in obj.material_slots
    )

def combine(*, surfaces):
    verts, polys = [], []
    for vv, pp in surfaces:
        start = len(verts)
        verts.extend(vv)
        polys.extend(tuple(start + i for i in p) for p in pp)
    return verts, polys

baseline = read_body()
old_poses = poses()
eyes = [o for o in scene.objects if o.type == "MESH" and o != body and is_eye(obj=o)]
eye_surfaces = {o.name: read_surface(obj=o) for o in eyes}
eye_slots = {o.name: tuple(slot.material for slot in o.material_slots) for o in eyes}
ev, ep = combine(surfaces=eye_surfaces.values())
eye_tree = BVHTree.FromPolygons(ev, ep) if ep else None
eye_side = ["L" if sum(ev[i].x for i in p) > 0 else "R" for p in ep]
side_vertices = {s: {i for p, side in zip(ep, eye_side) if side == s for i in p} for s in ("R", "L")}
ocv, ocp = combine(surfaces=(
    read_surface(obj=o) for o in scene.objects
    if o.type == "MESH" and o not in eyes and o.name.lower().startswith(("sm_hair", "sm_brow", "sm_lash", "sm_ear"))
))
extra_tree = BVHTree.FromPolygons(ocv, ocp) if ocp else None
focus = Vector((.00001372396946, .008266426623, 1.640435379744))
views = {
    "front": (0.0, -.906681132317, .004317529202),
    "quarter_R": (-.598409547329, -.670944037914, .008635058403),
    "quarter_L": (.598409547329, -.670944037914, .008635058403),
    "profile_R": (-.906681132317, 0.0, .004317529202),
    "profile_L": (.906681132317, 0.0, .004317529202),
}

def aperture(*, coords):
    if eye_tree is None:
        return {}
    skin = BVHTree.FromPolygons(coords, faces)
    step = .00030
    result = {}
    for name, offset in views.items():
        camera = focus + Vector(offset)
        direction = -Vector(offset).normalized()
        horizontal = direction.cross(Vector((0.0, 0.0, 1.0))).normalized()
        vertical = horizontal.cross(direction).normalized()
        measured = {}
        for side, indices in side_vertices.items():
            uv = [((ev[i] - focus).dot(horizontal), (ev[i] - focus).dot(vertical)) for i in indices]
            if not uv:
                measured[side] = None
                continue
            uu, vv = zip(*uv)
            count = 0
            for u in range(math.floor(min(uu) / step), math.ceil(max(uu) / step)):
                row = camera + horizontal * ((u + .5) * step)
                for v in range(math.floor(min(vv) / step), math.ceil(max(vv) / step)):
                    origin = row + vertical * ((v + .5) * step)
                    _, _, index, distance = eye_tree.ray_cast(origin, direction, 1.2)
                    if index is None or eye_side[index] != side:
                        continue
                    limit = max(0.0, distance - 1e-6)
                    if skin.ray_cast(origin, direction, limit)[2] is not None:
                        continue
                    if extra_tree and extra_tree.ray_cast(origin, direction, limit)[2] is not None:
                        continue
                    count += 1
            measured[side] = round(count * step * step * 1e6, 2)
        result[name] = measured
    return result

def aperture_shift(*, before, after):
    return max((abs(v - after[view][s]) for view, sides in before.items() for s, v in sides.items()
                if v is not None), default=0.0)

tol = 2e-6
optics_before = aperture(coords=baseline)
lid = add_field(name=lid_name, field=lid_field)
post_lid = read_body()
measured = {i: post_lid[i] - baseline[i] for i in lid_field}
stored = {i: world3 @ (lid.data[i].co - lid.relative_key.data[i].co) for i in range(n)}
stored_count = sum(v.length > .5e-6 for v in stored.values())
evaluated_count = sum((q - p).length > .5e-6 for p, q in zip(baseline, post_lid))
key_error = max((v - lid_field.get(i, zero)).length for i, v in stored.items())
fit_error = max((v - lid_field[i]).length for i, v in measured.items())
lid_outside = drift(before=baseline, after=post_lid, indices=set(range(n)) - lid_field.keys())
if stored_count != 313 or evaluated_count != 313 or max(key_error, fit_error, lid_outside) > tol:
    raise RuntimeError("c100 native or evaluated lid transfer failed verification.")
optics_lid = aperture(coords=post_lid)
head = body.vertex_groups["ANAT_Head"].index
cheek_field = {}
for vertex in mesh.vertices:
    i = vertex.index
    if i in protected or not any(g.group == head for g in vertex.groups):
        continue
    x, y, z = post_lid[i]
    w = band(x=abs(x), a=.044, b=.055, c=.064, d=.075)
    w *= band(x=z, a=1.598, b=1.609, c=1.622, d=1.633)
    w *= 1.0 - smooth(a=-.029, b=.006, x=y)
    if w > .004:
        cheek_field[i] = Vector((-math.copysign(.00112 * w, x), .00053 * w, 0.0))
if not cheek_field:
    raise RuntimeError("No native cheek controls in the prescribed side-plane band.")
cheek = add_field(name=cheek_name, field=cheek_field)
for dose in (1.0, .75, .5, .25, 0.0):
    cheek.value = dose
    candidate = read_body()
    cheek_quality = quality(before=post_lid, after=candidate, field=cheek_field)
    if cheek_quality["min_area_ratio"] < .70 or cheek_quality["min_normal_dot"] < .85:
        continue
    if aperture_shift(before=optics_lid, after=aperture(coords=candidate)) <= .45:
        break
write_field(key=cheek, field=cheek_field, dose=dose)
cheek.value = 1.0
body.active_shape_key_index = active_index
final = read_body()
optics_final = aperture(coords=final)
untouched = set(range(n)) - lid_field.keys() - cheek_field.keys()
outside = drift(before=baseline, after=final, indices=untouched)
lid_drift = drift(before=post_lid, after=final, indices=lid_field)
cheek_error = max((final[i] - post_lid[i] - v * dose).length for i, v in cheek_field.items())
topology_ok = (len(mesh.vertices) == n and [tuple(p.vertices) for p in mesh.polygons] == faces
               and {tuple(sorted(e.vertices)) for e in mesh.edges} == edges)
assert topology_ok and uv_names == tuple(l.name for l in mesh.uv_layers)
assert inventory == tuple(sorted(o.name for o in scene.objects if o.type == "MESH"))
assert poses()[:len(old_poses)] == old_poses and max(outside, lid_drift, cheek_error) <= tol
eye_drift = {}
for eye in eyes:
    old_v, old_p = eye_surfaces[eye.name]
    new_v, new_p = read_surface(obj=eye)
    assert old_p == new_p and len(old_v) == len(new_v)
    assert eye_slots[eye.name] == tuple(slot.material for slot in eye.material_slots)
    eye_drift[eye.name] = 1000 * drift(before=old_v, after=new_v, indices=range(len(old_v)))
assert max(eye_drift.values(), default=0.0) <= .002
seam_report = [
    {"edge": edge, "edge_delta_mm": 1000 * drift(before=baseline, after=final, indices=edge),
     "incident_delta_mm": 1000 * drift(before=baseline, after=final, indices=seam_skin[edge])}
    for edge in seams
]
print(json.dumps({
    "phase": PHASE, "body": body.name, "native_vertices": n, "native_polygons": len(faces),
    "native_triangles": sum(len(f) - 2 for f in faces), "topology_unchanged": topology_ok,
    "lid": {"key": lid.name, "value": lid.value, "active_controls": evaluated_count,
            "max_delta_mm": 1000 * max(v.length for v in measured.values()),
            "anterior_y_mm": 1000 * min(v.y for v in measured.values()),
            "posterior_y_mm": 1000 * max(v.y for v in measured.values()),
            "max_transfer_error_mm": 1000 * max(key_error, fit_error),
            "geometry": quality(before=baseline, after=post_lid, field=lid_field)},
    "cheek": {"key": cheek.name, "value": cheek.value, "dose": dose,
              "active_controls": sum((final[i] - post_lid[i]).length > .5e-6 for i in cheek_field),
              "max_delta_mm": 1000 * drift(before=post_lid, after=final, indices=cheek_field),
              "geometry": quality(before=post_lid, after=final, field=cheek_field)},
    "outside_delta_mm": 1000 * outside, "repaired_edges": seam_report, "eye_mesh_drift_mm": eye_drift,
    "projected_eye_area_mm2": {"c099": optics_before, "lid_only": optics_lid, "final": optics_final},
    "review_pending": ["fixed renders including opposite profile", "saved checkpoint", "independent visual review"]
}, sort_keys=True))