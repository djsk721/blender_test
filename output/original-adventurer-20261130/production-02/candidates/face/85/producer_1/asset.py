from array import array
from collections import defaultdict
from hashlib import sha256
from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
mesh = body.data
keys = mesh.shape_keys
assert (len(mesh.vertices), len(mesh.polygons)) == (11896, 12149), "Expected the ckpt_095 native topology"
assert keys and keys.use_relative and not body.show_only_shape_key
inventory = sorted(obj.name for obj in scene.objects if obj.type == "MESH")
active_index = body.active_shape_key_index
source_faces = [tuple(p.vertices) for p in mesh.polygons]
edge_faces = defaultdict(list)
for fi, face in enumerate(source_faces):
    for a, b in zip(face, face[1:] + face[:1]):
        edge_faces[min(a, b), max(a, b)].append(fi)
boundary = {i for edge, faces in edge_faces.items() if len(faces) == 1 for i in edge}
head = body.vertex_groups.get("ANAT_Head")

def key_state(*, key):
    coords = array("f", [0.0]) * (3 * len(key.data))
    key.data.foreach_get("co", coords)
    return (sha256(coords.tobytes()).hexdigest(), key.relative_key.name, key.value,
            key.mute, key.vertex_group, key.slider_min, key.slider_max)

prior = {key.name: key_state(key=key) for key in keys.key_blocks}
assert not any(name in prior for name in ("TV_MedialLigament_095", "TV_LabialHull_095", "TV_CheekJawTurn_095"))
deps = bpy.context.evaluated_depsgraph_get()

def snapshot(*, obj):
    evaluated = obj.evaluated_get(deps)
    data = evaluated.to_mesh()
    try:
        points = [evaluated.matrix_world @ v.co for v in data.vertices]
        faces = [tuple(p.vertices) for p in data.polygons]
    finally:
        evaluated.to_mesh_clear()
    return {"points": points, "faces": faces}

def tree(*, data):
    return BVHTree.FromPolygons(data["points"], data["faces"], all_triangles=False)

def merge(*, parts):
    result = {"points": [], "faces": []}
    for part in parts:
        offset = len(result["points"])
        result["points"].extend(part["points"])
        result["faces"].extend(tuple(i + offset for i in f) for f in part["faces"])
    return result

def smooth(*, a, b, x):
    t = min(1.0, max(0.0, (x - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)

def band(*, x, start, full, stay, end):
    return smooth(a=start, b=full, x=x) * (1.0 - smooth(a=stay, b=end, x=x))

def front_y(*, surface, x_mm, z_mm):
    point, _, _, _ = surface.ray_cast(Vector((x_mm * .001, -.35, z_mm * .001)), Vector((0, 1, 0)), .55)
    return point.y * 1000.0 if point is not None else None

def central_profile(*, surface, heights):
    return {z: front_y(surface=surface, x_mm=0.0, z_mm=z) for z in heights}

def spline(*, knots):
    xs = sorted(knots)
    ys = [knots[x] for x in xs]
    slopes = [(ys[i + 1] - ys[i]) / (xs[i + 1] - xs[i]) for i in range(len(xs) - 1)]
    tangents = [0.0] + [2*a*b/(a+b) if a*b > 0 else 0.0 for a, b in zip(slopes, slopes[1:])] + [0.0]
    def sample(*, x):
        if x <= xs[0] or x >= xs[-1]:
            return 0.0
        i = next(i for i in range(len(xs)-1) if x < xs[i+1])
        h = xs[i+1] - xs[i]
        t = (x-xs[i])/h
        u = 1-t
        return u*u*((1+2*t)*ys[i]+t*h*tangents[i]) + t*t*((3-2*t)*ys[i+1]-u*h*tangents[i+1])
    return sample

bpy.context.view_layer.update()
before = snapshot(obj=body)
before_tree = tree(data=before)
if before["faces"] == source_faces and len(before["points"]) == len(mesh.vertices):
    native = before["points"]
else:
    mixed = body.shape_key_add(name="TV_TemporaryNativeMix", from_mix=True)
    native = [body.matrix_world @ v.co for v in mixed.data]
    body.shape_key_remove(mixed)
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()
native_tree = before_tree if native is before["points"] else tree(data={"points": native, "faces": source_faces})
inverse = body.matrix_world.to_3x3().inverted()

def apply_field(*, key, field):
    relative = key.relative_key
    zero = Vector((0, 0, 0))
    local = {i: inverse @ (Vector(delta) * .001) for i, delta in field.items()}
    coords = array("f")
    for i, vertex in enumerate(relative.data):
        coords.extend(vertex.co + local.get(i, zero))
    key.data.foreach_set("co", coords)
    key.value = 1.0
    keys.update_tag()
    body.update_tag(refresh={"DATA"})
    bpy.context.view_layer.update()

def add_field(*, name, field):
    key = body.shape_key_add(name=name, from_mix=False)
    key.relative_key = keys.reference_key
    apply_field(key=key, field=field)
    return key

medial_text = """
9169,-.10239,-.09215,-.02340 9322,.27405,-.24665,-.06264 9395,.11346,-.10212,-.02593 9397,.20086,-.18077,-.04591 9400,.08254,-.07429,-.01887
9720,-.01871,-.01684,-.00428 9958,.09296,-.08366,-.02125 9960,.44232,-.39808,-.10110 9961,.40007,-.36006,-.09144 9963,.65481,-.58933,-.14967
9967,.68571,-.61714,-.15674 9977,.36417,-.32776,-.08324 10319,-.00393,-.00353,-.00090 10383,-.59973,-.53976,-.13708 10677,-.67643,-.60878,-.15461
11391,-.20070,-.18063,-.04587 11392,-.02494,-.02245,-.00570 11395,-.32840,-.29556,-.07506 11396,-.11365,-.10229,-.02598 11399,-.45260,-.40734,-.10345
11400,-.27409,-.24668,-.06265 11403,-.58088,-.52279,-.13277 11404,-.25438,-.22894,-.05814 11407,-.50951,-.45856,-.11646 11559,.10235,-.09212,-.02339
11560,.01345,-.01210,-.00307 11562,.41422,-.37280,-.09468 11563,.05975,-.05377,-.01366 11565,.63360,-.57024,-.14482 11566,.44083,-.39675,-.10076
11569,.66740,-.60066,-.15255 11570,.30484,-.27436,-.06968 11572,.59862,-.53876,-.13683 11573,.58090,-.52281,-.13278 11574,.25403,-.22862,-.05806
11576,.47194,-.42474,-.10787 11577,.44082,-.39674,-.10076 11579,.32837,-.29554,-.07506 11580,.01593,-.01434,-.00364 11582,.17974,-.16177,-.04108
11584,.12231,-.11008,-.02796 11587,.00390,-.00351,-.00089 11674,-.12099,-.10889,-.02765 11675,-.08240,-.07416,-.01883 11676,-.06562,-.05906,-.01500
11681,-.24317,-.21885,-.05558 11682,-.17974,-.16177,-.04108 11685,-.36340,-.32706,-.08306 11686,-.30968,-.27871,-.07078 11687,-.01593,-.01434,-.00364
11689,-.47188,-.42469,-.10786 11690,-.44073,-.39666,-.10074 11691,-.08867,-.07980,-.02027 11693,-.58914,-.53023,-.13466 11694,-.43897,-.39507,-.10034
11697,-.66739,-.60065,-.15255 11698,-.30488,-.27439,-.06969 11700,-.65475,-.58928,-.14966 11701,-.63364,-.57028,-.14483 11702,-.62109,-.55898,-.14196
11703,-.44057,-.39651,-.10070 11704,-.22045,-.19841,-.05039 11708,-.44680,-.40212,-.10212 11709,-.41519,-.37367,-.09490 11710,-.40020,-.36018,-.09147
11711,-.22860,-.20574,-.05225 11712,-.05981,-.05383,-.01367 11714,-.12347,-.11112,-.02822 11715,-.09310,-.08379,-.02128 11716,-.01350,-.01215,-.00309
11854,.22867,-.20580,-.05227 11856,.62102,-.55892,-.14195 11857,.22060,-.19854,-.05042 11859,.67596,-.60836,-.15450 11860,.50957,-.45861,-.11647
11863,.58913,-.53022,-.13466 11864,.43893,-.39504,-.10033 11867,.45260,-.40734,-.10345 11868,.08861,-.07975,-.02025 11870,.30966,-.27870,-.07078
11872,.24472,-.22025,-.05594 11873,.02495,-.02246,-.00570 11875,.06565,-.05909,-.01501 11877,.01925,-.01733,-.00440
"""
medial = {}
for row in medial_text.split():
    index, dx, dy, dz = row.split(",")
    medial[int(index)] = (float(dx), float(dy), float(dz))
seams = [(10461, 10521), (9106, 9166), (8788, 8789)]
assert len(medial) == 84 and not set(medial).intersection(i for edge in seams for i in edge)
assert all(.014 < abs(native[i].x) < .031 and 1.644 < native[i].z < 1.665
           and native[i].x * delta[0] > 0 for i, delta in medial.items()), "Medial controls do not match ckpt_095"

target = {1574: -80.60, 1575: -81.45, 1576: -82.03, 1577: -82.18, 1578: -82.07, 1579: -81.75, 1580: -81.31}
heights = [1572, 1573, *target, 1581, 1582, 1583, 1584, 1585, 1586, 1587, 1588]
profile = central_profile(surface=before_tree, heights=heights)
assert all(profile[z] is not None for z in target)
upper_peak = min(profile[z] for z in (1584, 1585, 1586, 1587) if profile[z] is not None)
upper_gain = min(.56, max(.0, -82.52 - upper_peak))
residual = {1572.8: 0.0, 1581.45: 0.0}
residual.update({z: min(1.94, max(-.38, y-profile[z])) for z, y in target.items()})
lip_controls, planes = {}, {}
for i, p in enumerate(native):
    x, y, z = p * 1000.0
    ax = abs(x)
    if ax < 20 and 1572.8 < z < 1588.2 and y < -69 and i not in boundary:
        hit = front_y(surface=native_tree, x_mm=x, z_mm=z)
        if hit is not None:
            outer = 1.0 - smooth(a=.16, b=1.62, x=y-hit)
            taper = 1.0 - smooth(a=3.0, b=20.0, x=ax)
            upper = band(x=z, start=1582.9, full=1585.15, stay=1586.25, end=1588.2)
            if outer*taper > 0:
                lip_controls[i] = {"z": z, "weight": outer*taper, "upper": upper}
    cheek = 1.17 * band(x=ax, start=46, full=52, stay=58, end=65) * band(x=z, start=1606, full=1612, stay=1617, end=1625)
    jaw = 1.35 * band(x=ax, start=16, full=22, stay=29, end=35) * band(x=z, start=1550, full=1554, stay=1559, end=1564)
    if cheek + jaw > 0 and i not in boundary:
        hit = front_y(surface=native_tree, x_mm=x, z_mm=z)
        if hit is not None:
            turn = cheek*(1-smooth(a=2, b=19, x=y-hit)) + jaw*(1-smooth(a=.7, b=8, x=y-hit))
            if turn > 0:
                planes[i] = (0.0, turn, 0.0)

def lip_field(*, residual):
    curve = spline(knots=residual)
    return {i: (0.0, row["weight"]*(curve(x=row["z"])+upper_gain*row["upper"]), 0.0)
            for i, row in lip_controls.items()}

def normal(*, face, points):
    origin = points[face[0]]
    n = Vector((0, 0, 0))
    for j in range(1, len(face)-1):
        n += (points[face[j]]-origin).cross(points[face[j+1]]-origin)
    return n.normalized()

def audit(*, fields):
    trial = list(native)
    moved = set()
    for field in fields:
        for i, delta in field.items():
            trial[i] = trial[i] + Vector(delta)*.001
            moved.add(i)
    adjacent = [pair for edge, pair in edge_faces.items() if len(pair) == 2 and moved.intersection(edge)]
    relevant = {i for pair in adjacent for i in pair}
    a = {i: normal(face=source_faces[i], points=native) for i in relevant}
    b = {i: normal(face=source_faces[i], points=trial) for i in relevant}
    limit = math.cos(math.radians(100))
    return {"new_hinges_over_100": sum(a[i].dot(a[j]) >= limit > b[i].dot(b[j]) for i, j in adjacent),
            "normal_reversals": sum(a[i].dot(b[i]) <= 0 for i in relevant)}

lip = lip_field(residual=residual)
assert lip and planes
for _ in range(4):
    if not any(audit(fields=[medial, lip, planes]).values()):
        break
    planes = {i: (0, dy*.65, 0) for i, (_, dy, _) in planes.items()}
add_field(name="TV_MedialLigament_095", field=medial)
labial = add_field(name="TV_LabialHull_095", field=lip)
add_field(name="TV_CheekJawTurn_095", field=planes)
after = snapshot(obj=body)
after_tree = tree(data=after)
fitted = central_profile(surface=after_tree, heights=heights)
refined = dict(residual)
for z, y in target.items():
    error = y - fitted[z]
    refined[z] = min(1.94, max(-.38, residual[z] + max(-.35, min(.35, .75*error))))
trial_lip = lip_field(residual=refined)
def error_sq(*, profile):
    return sum((profile[z]-y)**2 for z, y in target.items())
if not any(audit(fields=[medial, trial_lip, planes]).values()):
    apply_field(key=labial, field=trial_lip)
    candidate = snapshot(obj=body)
    candidate_tree = tree(data=candidate)
    candidate_profile = central_profile(surface=candidate_tree, heights=heights)
    if error_sq(profile=candidate_profile) < error_sq(profile=fitted):
        after, after_tree, fitted, lip = candidate, candidate_tree, candidate_profile, trial_lip
    else:
        apply_field(key=labial, field=lip)
        after = snapshot(obj=body)
        after_tree = tree(data=after)

focus = Vector((.00001372396946, .008266426623, 1.640435379744))
views = {"front": (0, -.906681132317, .004317529202),
         "quarter_R": (-.598409547329, -.670944037914, .008635058403),
         "quarter_L": (.598409547329, -.670944037914, .008635058403),
         "side_R": (-.906681132317, 0, .004317529202), "side_L": (.906681132317, 0, .004317529202)}
optic, cover = [], []
for obj in scene.objects:
    if obj.type != "MESH" or obj.hide_render or obj == body:
        continue
    name = obj.name.lower()
    if name.startswith("sm_eye") and not any(word in name for word in ("lid", "rim", "lash", "brow", "tear", "caruncle")):
        optic.append(snapshot(obj=obj))
    elif name.startswith(("sm_eye", "sm_lash", "sm_brow", "sm_hair")):
        cover.append(snapshot(obj=obj))

def mask_stats(*, cells, step):
    todo, sizes = set(cells), []
    while todo:
        queue = [todo.pop()]
        for a, b in queue:
            for neighbor in ((a-1,b), (a+1,b), (a,b-1), (a,b+1)):
                if neighbor in todo:
                    todo.remove(neighbor)
                    queue.append(neighbor)
        sizes.append(len(queue))
    return {"area_mm2": round(len(cells)*(step*1000)**2, 2),
            "islands_mm2": [round(n*(step*1000)**2, 2) for n in sorted(sizes, reverse=True)[1:]]}

eye_report = {}
if optic:
    optical = merge(parts=optic)
    optical_tree = tree(data=optical)
    cover_tree = tree(data=merge(parts=cover)) if cover else None
    step = .00045
    for name, offset in views.items():
        direction = -Vector(offset).normalized()
        u = direction.cross(Vector((0, 0, 1))).normalized()
        v = u.cross(direction)
        bounds = [[(p-focus).dot(axis)/step for p in optical["points"]] for axis in (u, v)]
        masks = {stage: {side: set() for side in ("R", "L")} for stage in ("before", "after")}
        gaps = {"before": [], "after": []}
        for a in range(math.floor(min(bounds[0])), math.ceil(max(bounds[0]))+1):
            for b in range(math.floor(min(bounds[1])), math.ceil(max(bounds[1]))+1):
                origin = focus + Vector(offset) + step*(a*u+b*v)
                hit, _, _, depth = optical_tree.ray_cast(origin, direction, 1.2)
                if hit is None:
                    continue
                cover_depth = cover_tree.ray_cast(origin, direction, 1.2)[3] if cover_tree else None
                distances = {"before": before_tree.ray_cast(origin, direction, 1.2)[3],
                             "after": after_tree.ray_cast(origin, direction, 1.2)[3]}
                side = "R" if hit.x < 0 else "L"
                for stage, skin_depth in distances.items():
                    if (skin_depth is None or depth < skin_depth) and (cover_depth is None or depth < cover_depth):
                        masks[stage][side].add((a, b))
                base = distances["before"]
                if (name == "quarter_"+side and .017 <= abs(hit.x) <= .028 and 1.648 <= hit.z <= 1.661
                        and base is not None and 0 < base-depth < .003 and distances["after"] is not None):
                    for stage in gaps:
                        gaps[stage].append((distances[stage]-depth)*1000)
        eye_report[name] = {stage: {side: mask_stats(cells=cells, step=step) for side, cells in sides.items()}
                            for stage, sides in masks.items()}
        eye_report[name]["paired_medial_step_mm"] = {stage: {"count": len(values), "max": round(max(values), 3),
            "p90": round(sorted(values)[math.ceil(.9*len(values))-1], 3)} for stage, values in gaps.items() if values}

body.active_shape_key_index = active_index
bpy.context.view_layer.update()
assert source_faces == [tuple(p.vertices) for p in mesh.polygons]
assert before["faces"] == after["faces"] and len(before["points"]) == len(after["points"])
assert inventory == sorted(obj.name for obj in scene.objects if obj.type == "MESH")
assert all(key_state(key=keys.key_blocks[name]) == state for name, state in prior.items())
outside = max(((q-p).length for p, q in zip(before["points"], after["points"])
               if p.z < 1.535 or p.z > 1.679 or abs(p.x) > .083 or p.y > .055), default=0.0)
assert outside < .00002, "Unexpected deformation outside the scoped face"
print(json.dumps({"phase": "Facial structure", "basis": "ckpt_095", "mesh": body.name,
                  "landmarks_focus_m": list(focus), "head_group": head.name if head else None,
                  "source_triangles": sum(len(f)-2 for f in source_faces),
                  "evaluated_triangles": sum(len(f)-2 for f in after["faces"]),
                  "outside_face_max_mm": outside*1000, "medial_gain": 1.0, "medial_controls": len(medial),
                  "labial_controls": len(lip), "plane_controls": len(planes),
                  "source_shape_audit": audit(fields=[medial, lip, planes]),
                  "central_profile_y_mm": {"target": target, "before": profile, "after": fitted},
                  "locked_view_ray_audit": eye_report, "visual_review": "pending harness renders"}, sort_keys=False))