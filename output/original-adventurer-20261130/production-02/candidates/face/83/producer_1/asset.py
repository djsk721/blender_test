from array import array
from collections import defaultdict
from hashlib import sha256
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

rail_table = """
8644,-0.08332 8645,0.52732 8646,-0.61205 8656,-0.01922 8657,-0.06603 8665,0.54588 8666,-0.74847 8753,-0.08149 8764,-0.05571 8766,-0.01936 8775,-0.02454 8776,0.05198
8786,0.54842 8907,0.02649 8908,-0.02256 8914,-0.02730 8944,0.09231 8945,-0.05526 8964,0.56243 8971,-0.79162 8974,0.04325 9028,-0.01723 9116,0.03243 9167,-0.01882
9182,-0.17704 9183,-0.33097 9184,-0.41081 9186,-0.04563 9459,0.14565 9466,0.37671 9468,0.22689 9469,0.15744 9472,-0.12983 9567,-0.08279 9572,0.26276 9573,-0.23897
9574,0.11152 9577,-0.06736 9578,0.42814 9579,0.17062 9716,0.01707 9717,-0.02279 9721,-0.17729 9722,-0.09039 9723,-0.07114 9724,0.05324 9727,0.05804 9740,-0.18842
9745,0.07073 9935,-0.37259 9936,0.06119 9937,-0.03610 9939,-0.16037 9941,-0.30543 9944,-0.44162 9945,-0.05395 9946,-0.29306 9948,-0.63891 9950,-0.48663 9951,0.09162
9952,-0.17050 9953,-0.33363 9955,0.06249 9956,-0.55631 9958,0.03344 9959,-0.09204 9999,-0.34816 10007,-0.01811 10009,-0.05869 10010,-0.73233 10019,-0.02409 10029,-0.03368
10040,-0.04771 10147,0.11034 10158,-0.45367 10225,-0.02644 10226,-0.05774 10227,-0.79497 10228,-0.01953 10232,0.52242 10235,-0.05666 10236,0.53109 10237,-0.74056 10238,0.09980
10240,-0.02150 10241,-0.06154 10242,0.54422 10243,-0.77990 10246,-0.05651 10247,0.50138 10250,-0.04534 10252,-0.61989 10253,0.02852 10257,-0.02453 10258,-0.03738 10259,0.34480
10260,-0.42575 10264,-0.01824 10265,0.19339 10266,-0.18235 10299,0.09096 10300,-0.06709 10329,0.03396 10415,-0.27271 10471,0.04606 10522,-0.05011 10523,-0.75392 10536,-0.02291
10537,-0.21314 10538,-0.03253 10540,-0.02457 10541,0.45424 10750,-0.32585 10751,-0.46675 10753,-0.37565 10756,-0.23730 10758,-0.31381 10759,-0.07629 10761,-0.18588 10814,-0.43807
10821,-0.30137 10823,0.08366 10824,-0.22753 10825,-0.03780 10826,-0.41695 10828,-0.64766 10921,-0.03013 10922,0.10630 10927,0.10805 10930,0.03343 10931,-0.06364 11071,0.13110
11074,-0.01622 11075,-0.08064 11076,-0.19393 11077,-0.07506 11078,-0.09181 11079,0.05048 11082,0.06459 11095,-0.22069 11100,0.07347 11246,0.53392 11251,-0.02579 11254,-0.02468
11263,0.04638 11267,-0.78160 11292,0.07029 11471,-0.05111 11472,-0.28111 11473,-0.43612 11475,-0.04152 11476,-0.29565 11477,-0.46457 11479,0.10663 11482,-0.63985 11483,0.04396
11484,0.04094 11485,-0.53246 11488,0.09562 11490,-0.13789 11493,-0.03105 11521,-0.03255 11525,-0.14231 11528,0.02740 11529,-0.32140 11530,0.04165 11532,0.05532 11533,-0.51257
11534,0.11465 11536,0.09128 11537,-0.62439 11539,0.08948 11540,-0.45384 11542,0.07060 11543,-0.64011 11544,0.05705 11545,-0.64772 11547,0.07895 11548,-0.42309 11549,-0.05706
11550,-0.38818 11551,-0.30873 11553,-0.64308 11554,-0.02656 11555,-0.39803 11557,-0.31986 11560,-0.24440 11563,-0.14075 11566,-0.04960 11567,0.02563 11594,-0.02668 11597,-0.03650
11598,-0.11787 11600,0.39400 11602,0.49121 11603,0.03008 11605,-0.02018 11606,-0.06743 11607,0.51856 11608,-0.78654 11611,0.52635 11614,-0.02559 11615,-0.05283 11616,0.53100
11617,-0.74964 11618,0.08605 11621,-0.05928 11622,-0.79589 11627,-0.02409 11628,-0.05865 11629,0.55055 11630,-0.80091 11633,-0.02512 11634,-0.05835 11635,0.55035 11636,-0.79922
11641,-0.02832 11642,0.51512 11643,-0.77441 11645,-0.03077 11646,-0.03960 11647,0.48222 11648,-0.63169 11650,-0.02539 11651,-0.42556 11653,-0.02395 11654,-0.25486 11703,-0.04355
11704,-0.02665 11710,0.04034 11711,-0.12795 11712,-0.14931 11715,0.06524 11716,-0.22822 11717,-0.34635 11718,-0.10052 11721,-0.02224 11722,0.08569 11723,-0.31830 11724,-0.54867
11727,-0.03455 11728,0.08839 11729,-0.63411 11732,0.09124 11733,-0.32104 11734,-0.63635 11735,-0.45771 11736,-0.11472 11739,-0.05030 11740,0.09355 11741,-0.31265 11742,-0.64062
11743,-0.44134 11744,-0.24692 11747,-0.04911 11748,0.08114 11749,-0.29904 11750,-0.64362 11751,-0.43387 11752,-0.36567 11755,-0.05240 11756,0.08083 11757,-0.29895 11758,-0.64699
11759,-0.44663 11760,-0.31826 11762,0.05996 11763,-0.64371 11764,-0.28224 11766,0.06786 11767,-0.63637 11768,-0.32684 11770,-0.63866 11771,-0.16554 11772,0.08525 11773,-0.39265
11775,-0.38145 11776,0.15824 11778,-0.32515 11783,-0.07786 11784,0.02541 11787,-0.02345 11807,-0.01977 11811,-0.07176 11815,-0.17568 11816,-0.02550 11819,-0.29547 11820,-0.09832
11823,-0.38053 11824,-0.25766 11827,-0.41895 11829,-0.33235 11830,-0.63184 11832,-0.04835 11833,-0.33103 11834,-0.05403 11835,-0.27758 11836,-0.29213 11838,-0.64867 11839,-0.34351
11840,0.08944 11841,-0.43926 11842,-0.03819 11843,-0.63699 11845,-0.31755 11847,0.08941 11850,-0.27939 11852,-0.34363 11854,-0.13482 11857,-0.02465 11884,0.06544 11888,0.20137
11890,-0.01961 11893,-0.05854 11894,-0.69066
"""
rail_mm = {int(i): float(v) for i, v in (token.split(",") for token in rail_table.split())}
assert len(rail_mm) == 315 and max(map(abs, rail_mm.values())) == 0.80091
body = scene.objects["SM_BaseBody"]
mesh = body.data
keys = mesh.shape_keys
assert (len(mesh.vertices), len(mesh.polygons)) == (11896, 12149)
assert keys and keys.use_relative and not body.show_only_shape_key
head_group = body.vertex_groups["ANAT_Head"]
basis = keys.reference_key
active_index = body.active_shape_key_index
native_faces = [tuple(p.vertices) for p in mesh.polygons]
native_checks = {11815: {8878,10106,10095,8877}, 11814: {10106,10938,11667,10095},
                 11908: {10935,10931,10930,10934}, 11909: {10939,10935,10934,11668}}
assert all(set(native_faces[f]) == ids for f, ids in native_checks.items())
seams = [(10461,10521), (9106,9166), (8788,8789)]
edge_faces = defaultdict(list)
for f, ids in enumerate(native_faces):
    for j, i in enumerate(ids):
        edge_faces[tuple(sorted((i, ids[j-1])))].append(f)
source_edges = {tuple(sorted(e.vertices)): e.index for e in mesh.edges}
assert all(e in source_edges and len(edge_faces[e]) == 2 for e in seams)
protected = {8787,8933,9575,9580,11558,11561,11725,11730,11848}
protected.update(i for e in seams for f in edge_faces[e] for i in native_faces[f])
inventory = sorted(o.name for o in scene.objects if o.type == "MESH")
old_names = [k.name for k in keys.key_blocks]
rail_name, corner_name = "TV_LidRail_NativeFit", "TV_OuterCanthus_Transition"
assert rail_name not in old_names and corner_name not in old_names

def digest(data, count):
    buffer = array("f", [0.0]) * (3 * count)
    data.foreach_get("co", buffer)
    return sha256(buffer.tobytes()).hexdigest()

def key_state(key):
    return (key.name, key.relative_key.name, key.value, key.mute, key.vertex_group,
            key.slider_min, key.slider_max, key.interpolation, digest(key.data, len(mesh.vertices)))

old_states = [key_state(keys.key_blocks[name]) for name in old_names]
old_mesh = digest(mesh.vertices, len(mesh.vertices))
inverse_world = body.matrix_world.to_3x3().inverted()

def evaluated(obj, triangles=False):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(depsgraph)
    world = ev.matrix_world.copy()
    me = ev.to_mesh()
    try:
        points = [world @ v.co for v in me.vertices]
        polys = [tuple(p.vertices) for p in me.polygons]
        if triangles:
            me.calc_loop_triangles()
        return points, polys, [tuple(t.vertices) for t in me.loop_triangles] if triangles else []
    finally:
        ev.to_mesh_clear()

def body_points():
    bpy.context.view_layer.update()
    points, polys, _ = evaluated(obj=body)
    assert len(points) == len(mesh.vertices) and polys == native_faces
    return points

def add_layer(name, deltas, value):
    key = body.shape_key_add(name=name, from_mix=False)
    key.relative_key = basis
    local = {i: inverse_world @ co for i, co in deltas.items()}
    zero = Vector((0,0,0))
    for i, p in enumerate(key.data):
        p.co = key.relative_key.data[i].co + local.get(i, zero)
    key.value = value
    body.update_tag(refresh={"DATA"})
    return key

def delta_check(before, after, expected, gain=1.0):
    outside, error, peak = 0.0, 0.0, 0.0
    for i, p in enumerate(after):
        d = p - before[i]
        peak = max(peak, d.length)
        if i in expected:
            error = max(error, (d - expected[i] * gain).length)
        else:
            outside = max(outside, d.length)
    assert outside < 3e-7 and error < 5e-7, (outside, error)
    return {"max_mm": peak * 1000, "outside_mm": outside * 1000, "fit_error_mm": error * 1000}

before = body_points()
_, _, tris = evaluated(obj=body, triangles=True)
assert all(abs(before[i].x) < .070 and before[i].y < -.023 and 1.63 < before[i].z < 1.69 for i in rail_mm)
rail = {i: Vector((0, dy * .001, 0)) for i, dy in rail_mm.items()}
rail_key = add_layer(name=rail_name, deltas=rail, value=1.0)
fitted = body_points()
rail_live = delta_check(before=before, after=fitted, expected=rail)
print("TARIN_RAIL", json.dumps({"vertices": len(rail), "gain": rail_key.value, **rail_live}))

def normal(points, ids):
    p = points[ids[0]]
    return sum(((points[ids[k]] - p).cross(points[ids[k+1]] - p)
                for k in range(1, len(ids)-1)), Vector((0,0,0)))

def topology_check(a, b, support):
    changed = [j for j, t in enumerate(tris) if support.intersection(t)]
    ns = [(normal(points=a, ids=tris[j]), normal(points=b, ids=tris[j])) for j in changed]
    area = min((v.length / u.length for u,v in ns if u.length > 1e-12), default=1.0)
    flips = sum(u.dot(v) <= 0 for u,v in ns if u.length > 1e-12)
    subset = [tris[j] for j in changed]
    def crossings(points):
        full = BVHTree.FromPolygons(points, tris, all_triangles=True)
        cut = BVHTree.FromPolygons(points, subset, all_triangles=True)
        return {tuple(sorted((i, changed[j]))) for i,j in full.overlap(cut) if set(tris[i]).isdisjoint(subset[j])}
    def angle(points, fs):
        u,v = [normal(points=points, ids=native_faces[f]) for f in fs]
        return math.degrees(u.angle(v, 0.0))
    steep = 0
    for edge, fs in edge_faces.items():
        if len(fs) == 2 and any(support.intersection(native_faces[f]) for f in fs):
            new = angle(points=b, fs=fs)
            steep += new > 29.0 and new - angle(points=a, fs=fs) > 7.0
    return {"min_area_ratio": area, "reversed": flips, "new_crossings": len(crossings(points=b) - crossings(points=a)),
            "new_steep_edges": steep, "seam_degrees": [angle(points=b, fs=edge_faces[e]) for e in seams]}

rail_topo = topology_check(a=before, b=fitted, support=set(rail))
assert not rail_topo["reversed"] and not rail_topo["new_crossings"] and rail_topo["min_area_ratio"] >= .55

eye_points, eye_faces = [], []
for obj in scene.objects:
    if obj.type == "MESH" and obj.name.startswith(("SM_Eye_", "SM_Eyes_")) and not obj.hide_render:
        pts, polys, _ = evaluated(obj=obj)
        start = len(eye_points)
        eye_points.extend(pts)
        eye_faces.extend(tuple(start+i for i in p) for p in polys)

target = Vector((.00001372396946,.008266426623,1.640435379744))
directions = {"front": (0,-.906681132317,.004317529202)}
for side, label in ((1,"L"),(-1,"R")):
    directions[f"quarter_{label}"] = (side*.598409547329,-.670944037914,.008635058403)
    directions[f"side_{label}"] = (side*.906681132317,0,.004317529202)
pitch = .00025
ray_cache = {}
if eye_faces:
    eyebvh = BVHTree.FromPolygons(eye_points, eye_faces)
    for label, coords in directions.items():
        outward = Vector(coords).normalized()
        across = Vector((0,0,1)).cross(outward).normalized()
        up = outward.cross(across)
        indices = set()
        for side in (-1,1):
            center = Vector((side*.032,-.054,1.655)) - target
            u,v = round(center.dot(across)/pitch), round(center.dot(up)/pitch)
            indices.update((i,j) for i in range(u-88,u+89) for j in range(v-62,v+63))
        hits = []
        for i,j in sorted(indices):
            origin = target + outward*.30 + across*((i+.5)*pitch) + up*((j+.5)*pitch)
            hit, _, _, distance = eyebvh.ray_cast(origin, -outward, .48)
            if hit is not None:
                hits.append((origin, distance, int(hit.x > 0)))
        ray_cache[label] = (-outward, hits)

def exposure(bvh):
    areas = {}
    for label, (direction, hits) in ray_cache.items():
        samples = [0,0]
        for origin, dist, side in hits:
            limit = max(0.0, dist - .000002)
            if bvh.ray_cast(origin, direction, limit)[0] is None:
                samples[side] += 1
        areas[label] = [n*(pitch*1000)**2 for n in samples]
    return areas

fitted_bvh = BVHTree.FromPolygons(fitted, native_faces)
base_area = exposure(bvh=BVHTree.FromPolygons(before, native_faces))
rail_area = exposure(bvh=fitted_bvh)
print("TARIN_RAIL_QA", json.dumps({"topology": rail_topo, "before_mm2_RL": base_area, "rail_mm2_RL": rail_area,
                                  "native_edges": [source_edges[e] for e in seams]}))

def center(face_ids):
    verts = set(i for f in face_ids for i in native_faces[f])
    return sum((fitted[i] for i in verts), Vector((0,0,0))) / len(verts)

left = [Vector((.044975,-.050485,1.655770)), center(face_ids=[11814]), center(face_ids=[11908,11909])]
right = []
for p in left:
    mirrored = Vector((-p.x,p.y,p.z))
    hit, _, _, _ = fitted_bvh.find_nearest(mirrored, .006)
    assert hit is not None and hit.x < 0
    right.append(hit.copy())

anchors = KDTree(len(protected))
for n,i in enumerate(sorted(protected)):
    anchors.insert(fitted[i], n)
anchors.balance()

def smoothstep(t):
    t = min(1.0, max(0.0, t))
    return t*t*(3.0-2.0*t)

def rail_weight(p, center, radii):
    d = p-center
    r = math.sqrt(sum((d[j]/radii[j])**2 for j in range(3)))
    return smoothstep((1-r)/.83)

corner = {}
for i,p in enumerate(fitted):
    if i in protected or not (.034 < abs(p.x) < .067 and p.y < -.030 and 1.645 < p.z < 1.669):
        continue
    main, blend, profile = left if p.x > 0 else right
    q = rail_weight(p=p, center=main, radii=(.0065,.0062,.0058))
    r = .32*rail_weight(p=p, center=blend, radii=(.0056,.0058,.0055))
    s = .84*rail_weight(p=p, center=profile, radii=(.0058,.0065,.0053))
    w = (1-(1-q)*(1-r)*(1-s))*smoothstep(anchors.find(p)[2]/.0021)
    if w > .002:
        sign = 1 if p.x > 0 else -1
        corner[i] = Vector((-sign*.00030*w,.00053*w,0))
assert corner and not protected.intersection(corner)

def exposure_ok(candidate):
    if not rail_area or min(rail_area["front"]) < 100:
        return False
    for view, old in rail_area.items():
        for side, a in enumerate(old):
            b = candidate[view][side]
            if view == "front":
                if abs(a-b) > 1.25 or (168 <= a <= 175 and not 168 <= b <= 175):
                    return False
            elif view.startswith("quarter"):
                far = side == (0 if view.endswith("_L") else 1)
                if abs(a-b) > (.80 if far else 1.25) or (far and 92 <= a <= 94 and not 91.75 <= b <= 94.25):
                    return False
            elif abs(a-b) > max(.75, .02*a):
                return False
    return True

corner_key = add_layer(name=corner_name, deltas=corner, value=0.0)
accepted = None
for gain in (1.0,.84,.68,.52,.38,.26,.16):
    corner_key.value = gain
    trial = body_points()
    stats = topology_check(a=fitted, b=trial, support=set(corner))
    area = exposure(bvh=BVHTree.FromPolygons(trial, native_faces))
    if (stats["min_area_ratio"] >= .68 and not any(stats[k] for k in ("reversed","new_crossings","new_steep_edges"))
            and max(stats["seam_degrees"]) < 29.0 and exposure_ok(candidate=area)):
        accepted = {"gain": gain, "topology": stats, "opening_mm2_RL": area,
                    **delta_check(before=fitted, after=trial, expected=corner, gain=gain)}
        accepted["moved_mm"] = {i: [round(1000*d,5) for d in trial[i]-fitted[i]] for i in sorted(corner)}
        break
if accepted is None:
    body.shape_key_remove(corner_key)
    delta_check(before=fitted, after=body_points(), expected={})
    accepted = {"gain": 0.0, "status": "No corner trial passed the geometry and aperture checks"}

body.active_shape_key_index = active_index
bpy.context.view_layer.update()
assert rail_key.value == 1.0 and rail_key.relative_key == basis
assert [key_state(keys.key_blocks[name]) for name in old_names] == old_states
assert digest(mesh.vertices, len(mesh.vertices)) == old_mesh
assert sorted(o.name for o in scene.objects if o.type == "MESH") == inventory
assert body.vertex_groups["ANAT_Head"].index == head_group.index
LANDMARKS = {"canthus_L_fit_probe": tuple(left[0]), "canthus_R_fit_probe": tuple(right[0])}
print("TARIN_CORNER_QA", json.dumps(accepted))