from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
source = body.data
matrix = body.matrix_world.copy()
to_local = matrix.inverted().to_3x3()
optics = {s: bpy.data.objects["SM_Eye_Seated_" + side] for s, side in ((1, "L"), (-1, "R"))}
assert source.shape_keys and source.shape_keys.use_relative
key_name = "P02_Orbital_Roll_63"
assert not source.shape_keys.key_blocks.get(key_name)

def snapshot(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        points = [evaluated.matrix_world @ v.co for v in mesh.vertices]
        faces = [tuple(p.vertices) for p in mesh.polygons]
        return points, faces
    finally:
        evaluated.to_mesh_clear()

def smooth(t):
    t = min(1.0, max(0.0, t))
    return t*t*(3.0-2.0*t)

def bell(t):
    return math.exp(-t*t)

forward_y = Vector((0, 1, 0))
def sample(skin, optic, x, z):
    origin = Vector((x, -.220, z))
    a, _, face, _ = skin.ray_cast(origin, forward_y, .34)
    b, normal, _, _ = optic.ray_cast(origin, forward_y, .34)
    gap = a.y-b.y+.00005 if a is not None and b is not None else -1.0
    return {"skin": a, "optic": b, "normal": normal, "face": face, "gap": gap}

step = .00025
def column(skin, optic, x, start, stop):
    gaps = [sample(skin=skin, optic=optic, x=x, z=k*step)["gap"] for k in range(start, stop+1)]
    hits = [i for i, g in enumerate(gaps) if g > 0]
    if not hits:
        return None
    i, j = hits[0], hits[-1]
    a = gaps[i]/(gaps[i]-gaps[i-1]) if i and gaps[i-1] > -.1 else .5
    b = gaps[j]/(gaps[j]-gaps[j+1]) if j+1 < len(gaps) and gaps[j+1] > -.1 else .5
    return {"low": (start+i-a)*step, "high": (start+j+b)*step, "first": start+i, "last": start+j}

bpy.context.view_layer.update()
initial, faces = snapshot(obj=body)
assert faces == [tuple(p.vertices) for p in source.polygons]
before = BVHTree.FromPolygons(initial, faces)
eye_tree = {s: BVHTree.FromPolygons(*snapshot(obj=obj)) for s, obj in optics.items()}
rows = {}
edges = set()
for s, optic in eye_tree.items():
    rows[s] = {"upper": set(), "lower": set()}
    for j in range(77, 182, 2):
        x = s*j*step
        c = column(skin=before, optic=optic, x=x, start=6590, stop=6650)
        if not c:
            continue
        for name, k, direction in (("lower", c["first"], -1), ("upper", c["last"], 1)):
            for stride in (1, 4, 8, 13, 17):
                r = sample(skin=before, optic=optic, x=x, z=(k+direction*stride)*step)
                if r["skin"] is not None and r["skin"].y < -.042 and r["gap"] <= 0:
                    rows[s][name].add(r["face"])
    for group in rows[s].values():
        assert group
        for i in group:
            edges.update(tuple(sorted(edge)) for edge in source.polygons[i].edge_keys)

base = [v.co.copy() for v in source.vertices]
old_by_co = {tuple(co): i for i, co in enumerate(base)}
assert len(old_by_co) == len(base)
source.calc_loop_triangles()
local_faces = {p.index for p in source.polygons if any(tuple(sorted(e)) in edges for e in p.edge_keys)}
tris = [tuple(t.vertices) for t in source.loop_triangles if t.polygon_index in local_faces]
local = BVHTree.FromPolygons(base, tris, all_triangles=True)
trial = source.copy()
assert trial.shape_keys and trial.shape_keys != source.shape_keys
bm = bmesh.new()
try:
    bm.from_mesh(trial)
    selected = [e for e in bm.edges if tuple(sorted(v.index for v in e.verts)) in edges]
    assert len(selected) == len(edges)
    bmesh.ops.subdivide_edges(bm, edges=selected, cuts=1, use_grid_fill=True, smooth=0.0)
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    bm.to_mesh(trial)
finally:
    bm.free()
trial.update()

def weights(p, a, b, c):
    u, v, w = b-a, c-a, p-a
    uu, vv, uv = u.dot(u), v.dot(v), u.dot(v)
    k = uu*vv-uv*uv
    assert k > 0
    j, l = (vv*u.dot(w)-uv*v.dot(w))/k, (uu*v.dot(w)-uv*u.dot(w))/k
    return 1-j-l, j, l

remap, transfer = {}, {}
fit_error = 0.0
for v in trial.vertices:
    co = v.co.copy()
    old_i = old_by_co.get(tuple(co))
    if old_i is not None:
        remap[old_i] = v.index
    else:
        p, _, i, dist = local.find_nearest(co)
        assert i is not None and dist < .002
        ids = tris[i]
        w = weights(p, *(base[j] for j in ids))
        transfer[v.index] = {"co": co, "blend": list(zip(ids, w))}
        fit_error = max(fit_error, dist)
assert len(remap) == len(base) and transfer

def groups(v):
    return sorted((g.group, g.weight) for g in v.groups)

assert all(groups(source.vertices[i]) == groups(trial.vertices[j]) for i, j in remap.items())
assert list(source.uv_layers.keys()) == list(trial.uv_layers.keys())
old_keys, new_keys = source.shape_keys.key_blocks, trial.shape_keys.key_blocks
assert list(old_keys.keys()) == list(new_keys.keys())
for old in old_keys:
    new = new_keys[old.name]
    assert new.relative_key.name == old.relative_key.name and new.value == old.value
    coords = [v.co.copy() for v in old.data]
    for i, j in remap.items():
        new.data[j].co = coords[i]
    for j, record in transfer.items():
        delta = sum(((coords[i]-base[i])*w for i, w in record["blend"]), Vector((0, 0, 0)))
        new.data[j].co = record["co"] + delta
    assert all(new.data[j].co == coords[i] for i, j in remap.items())
trial.update()
active = body.active_shape_key_index
body.data = trial
bpy.context.view_layer.update()
restored, sf = snapshot(obj=body)
drift = max((restored[j]-initial[i]).length for i, j in remap.items())
if drift > .000001:
    body.data = source
    raise RuntimeError(f"Restored control drift: {drift:.8f} m")

rest_tree = BVHTree.FromPolygons(restored, sf)
chart = {}
for s, optic in eye_tree.items():
    raw = {j: column(skin=rest_tree, optic=optic, x=s*j*step, start=6570, stop=6680) for j in range(52, 237)}
    js = [j for j, c in raw.items() if c]
    mid = max(js, key=lambda j: raw[j]["high"]-raw[j]["low"])
    lo = hi = mid
    while raw.get(lo-1):
        lo -= 1
    while raw.get(hi+1):
        hi += 1
    curves = {}
    for name in ("low", "high"):
        curves[name] = []
        for j in range(lo, hi+1):
            ns = range(max(lo, j-3), min(hi, j+3)+1)
            curves[name].append(sum(raw[n][name]*(4-abs(n-j)) for n in ns)/sum(4-abs(n-j) for n in ns))
    chart[s] = {"lo": lo, "hi": hi, "curves": curves}

def interpolate(values, t):
    i = max(0, min(len(values)-2, math.floor(t)))
    f = min(1.0, max(0.0, t-i))
    return values[i]*(1-f)+values[i+1]*f

def tissue(p):
    zero = Vector((0, 0, 0))
    if not (1.633 < p.z < 1.681 and p.y < -.037 and .010 < abs(p.x) < .060):
        return zero
    s = 1 if p.x > 0 else -1
    c = chart[s]
    j = abs(p.x)/step
    end = min(j-c["lo"], c["hi"]-j)*step
    if end < -.0009:
        return zero
    t = j-c["lo"]
    lo, hi = (interpolate(values=c["curves"][n], t=t) for n in ("low", "high"))
    upper = p.z >= (hi+lo)*.5
    curve = c["curves"]["high" if upper else "low"]
    outward = 1 if upper else -1
    slope = (interpolate(values=curve, t=t+2)-interpolate(values=curve, t=t-2))/(4*step)
    d = outward*(p.z-(hi if upper else lo))/math.sqrt(1+slope*slope)
    if not -.0039 < d < .009:
        return zero
    r = sample(skin=rest_tree, optic=eye_tree[s], x=p.x, z=p.z)
    if r["skin"] is None:
        return zero
    sheet = 1-smooth(t=(p.y-r["skin"].y-.0012)/.004)
    span = smooth(t=(end+.0009)/.0044)
    corner = smooth(t=(end+.0009)/.0018)*(1-smooth(t=end/.0045))
    dz = -outward*sheet*((.00067*span if upper else 0)+.00028*corner)*bell(t=d/.0033)
    globe, normal, _, _ = eye_tree[s].ray_cast(Vector((p.x, -.220, p.z+dz)), forward_y, .34)
    dy = 0.0
    if globe is not None:
        crest = (.00104 if upper else .00043)*bell(t=(d-.00113)/.00135)
        gap = -math.tanh((d+.00006)/.00074)*(.00026+crest)
        target = globe.y+gap/max(.58, abs(normal.y))
        wrap = 1-smooth(t=(abs(d-.00025)-.0011)/.0029)
        dy = max(-.00155, min(.00155, target-p.y))*wrap*span*sheet
    if not upper:
        dy += .00080*bell(t=(d-.0038)/.0026)*smooth(t=(d-.001)/.002)*span*sheet
    return Vector((0, dy, dz))

key = body.shape_key_add(name=key_name, from_mix=False)
key.relative_key = trial.shape_keys.reference_key
deltas = [tissue(p=p) for p in restored]
assert max(d.length for d in deltas) > .00025
for i, delta in enumerate(deltas):
    key.data[i].co = key.relative_key.data[i].co + to_local @ delta
key.value = 1.0
body.active_shape_key_index = active
bpy.context.view_layer.update()
finished, ff = snapshot(obj=body)
after = BVHTree.FromPolygons(finished, ff)
protected = max((p-q).length for p, q, d in zip(restored, finished, deltas) if not d.length_squared)

target = Vector((.00001372396946, .008266426623, 1.640435379744))
def area(tree, optic, s, offset):
    cam, axis = target+offset, -offset.normalized()
    rotation = axis.to_track_quat('-Z', 'Y')
    right, up = rotation@Vector((1, 0, 0)), rotation@Vector((0, 1, 0))
    stride = Vector((s*.032, -.057, 1.656))-cam
    center = cam+stride*(stride.length/stride.dot(axis))
    count = 0
    for j in range(-46, 47):
        for k in range(-30, 31):
            ray = (center+right*(j*.0005)+up*(k*.0005)-cam).normalized()
            hit, _, _, d = optic.ray_cast(cam, ray, 1.3)
            if hit is not None:
                skin, _, _, depth = tree.ray_cast(cam, ray, 1.3)
                count += skin is None or d+.00005 < depth
    return count*.25

views = {"front": Vector((0, -.906681132317, .004317529202))}
for s in optics:
    views[f"quarter_{s}"] = Vector((s*.598409547329, -.670944037914, .008635058403))
    views[f"profile_{s}"] = Vector((s*.906681132317, 0, .004317529202))
print(json.dumps({"phase": PHASE, "vertices": [len(base), len(restored)], "faces": [len(faces), len(ff)],
                  "split_edges": len(edges), "local_source_tris": len(tris), "new_vertex_fit_mm": fit_error*1000,
                  "restore_mm": drift*1000, "protected_mm": protected*1000,
                  "changed_vertices": sum(d.length > .00001 for d in deltas),
                  "aperture_mm2_before_after": {name: {s: [area(tree=t, optic=o, s=s, offset=v) for t in (before, after)]
                                                      for s, o in eye_tree.items()} for name, v in views.items()}}))