from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
keys = body.data.shape_keys
assert keys and keys.use_relative
inventory = set(scene.objects.keys())
active = body.active_shape_key_index
world = body.matrix_world.copy()
to_local = world.to_3x3().inverted()
focus = Vector((.00001372396946, .008266426623, 1.640435379744)) * 1000
views = {
    "front": (0, -.906681132317, .004317529202),
    "left_34": (.598409547329, -.670944037914, .008635058403),
    "right_34": (-.598409547329, -.670944037914, .008635058403),
    "left_profile": (.906681132317, 0, .004317529202),
    "right_profile": (-.906681132317, 0, .004317529202),
}
signs = (-1, 1)
forward = Vector((0, 1, 0))
up = Vector((0, 0, 1))

def evaluated(obj):
    dg = bpy.context.evaluated_depsgraph_get()
    eo = obj.evaluated_get(dg)
    mesh = eo.to_mesh()
    try:
        return ([(eo.matrix_world @ v.co) * 1000 for v in mesh.vertices],
                [tuple(p.vertices) for p in mesh.polygons])
    finally:
        eo.to_mesh_clear()

bpy.context.view_layer.update()
before, faces = evaluated(obj=body)
skin = BVHTree.FromPolygons(before, faces)
eye_points, eye_faces = [], []
for ob in scene.objects:
    name = ob.name.lower()
    labels = [m.name.lower() for m in ob.data.materials if m] if ob.type == 'MESH' else []
    eye_name = name.startswith("sm_eye") or "sclera" in name or "iris" in name
    if ob.type != 'MESH' or ob == body or ob.hide_render or any(k in name for k in ("lid", "lash", "brow")):
        continue
    if not (eye_name or any("sclera" in m or "iris" in m for m in labels)):
        continue
    p, f = evaluated(obj=ob)
    if not p or max(v.z for v in p) < 1635 or min(v.z for v in p) > 1675:
        continue
    n = len(eye_points)
    eye_points.extend(p)
    eye_faces.extend(tuple(n + i for i in face) for face in f)

optics = {}
for s in signs:
    fs = [f for f in eye_faces if s * sum(eye_points[i].x for i in f) > 0]
    if fs:
        points = [eye_points[i] for i in sorted({i for f in fs for i in f})]
        optics[s] = {"tree": BVHTree.FromPolygons(eye_points, fs), "points": points}
assert len(optics) == 2, "Both companion eyes are required for the orbital clearance check"

def smooth(a, b, t):
    u = max(0.0, min(1.0, (t - a) / (b - a)))
    return u*u*u*(10 + u*(-15 + 6*u))

def band(t, l0, l1, r1, r0):
    return smooth(l0, l1, t) * (1 - smooth(r1, r0, t))

def pulse(t, radius):
    return 1 - smooth(0, radius, abs(t))

def frontal(tree, x, z):
    return tree.ray_cast(Vector((x, -400, z)), forward, 600)[0]

guide = [
    {"x": 19.5, "lo": 1654.12, "hi": 1654.12},
    {"x": 20.5, "lo": 1653.81, "hi": 1654.61},
    {"x": 22.5, "lo": 1651.97, "hi": 1656.76},
    {"x": 29., "lo": 1650.17, "hi": 1658.96},
    {"x": 32., "lo": 1650.04, "hi": 1659.32},
    {"x": 37., "lo": 1650.62, "hi": 1659.31},
    {"x": 42., "lo": 1652.72, "hi": 1657.97},
    {"x": 44., "lo": 1654.32, "hi": 1656.53},
    {"x": 45.5, "lo": 1655.51, "hi": 1655.51},
]

def interp(rows, x):
    for a, b in zip(rows, rows[1:]):
        if x <= b["x"]:
            t = max(0., (x - a["x"]) / (b["x"] - a["x"]))
            return {k: a[k] + (b[k] - a[k])*t for k in a if k != "x"}
    return rows[-1]

rails = {}
for s in signs:
    trace = []
    for col in range(54):
        a = 19.5 + col*.5
        ref = interp(rows=guide, x=a)
        runs, run = [], []
        for j in range(105):
            z = 1647.5 + j*.125
            if not ref["lo"] - 2 <= z <= ref["hi"] + 2:
                continue
            e = frontal(tree=optics[s]["tree"], x=s*a, z=z)
            h = frontal(tree=skin, x=s*a, z=z) if e is not None else None
            if e is not None and (h is None or e.y < h.y):
                run.append(z)
            elif run:
                runs.append(run)
                run = []
        run = max(runs + [run], key=len)
        lo = run[0] - .0625 if run else ref["lo"]
        hi = run[-1] + .0625 if run else ref["hi"]
        high = frontal(tree=skin, x=s*a, z=hi + .39)
        low = frontal(tree=skin, x=s*a, z=lo - .39)
        trace.append({"x": a, "lo": lo, "hi": hi,
                      "uy": high.y if high is not None else -55.,
                      "ly": low.y if low is not None else -55.})
    rails[s] = trace

snap = body.shape_key_add(name="TV_095_MixedCoordinates", from_mix=True)
native = [(world @ d.co)*1000 for d in snap.data]
body.shape_key_remove(snap)
body.active_shape_key_index = active
seeds = {i for i in (10461, 10521, 9106, 9166, 8788, 8789) if i < len(native)}
polys = [tuple(p.vertices) for p in body.data.polygons]
guard_faces = [p for p in polys if seeds.intersection(p)]
fixed = seeds.union(*(set(p) for p in guard_faces))
adj = [set() for _ in native]
for e in body.data.edges:
    i, j = e.vertices
    adj[i].add(j)
    adj[j].add(i)
soft = {j for i in fixed for j in adj[i]} - fixed
soft2 = {j for i in soft for j in adj[i]} - fixed - soft
protected = {i: 0. for i in fixed} | {i: .46 for i in soft} | {i: .81 for i in soft2}

def orbit_at(i, p, recipe):
    x, y, z = p
    a, s = abs(x), 1 if x >= 0 else -1
    w = band(a, 17.7, 20., 44.8, 48.6) * band(z, 1643., 1648., 1660., 1667.)
    w *= protected.get(i, 1.)
    if not w:
        return Vector((0, 0, 0))
    r = interp(rows=rails[s], x=a)
    du, dl = z - r["hi"], z - r["lo"]
    blend = smooth(-1.6, 1.6, z - .5*(r["hi"] + r["lo"]))
    edge_y = r["ly"] + blend*(r["uy"] - r["ly"])
    w *= 1 - smooth(3.5, 13., y - edge_y)
    outer = smooth(34., 43.8, a)
    inner = 1 - smooth(20.6, 24.0, a)
    span = band(a, 23.7, 28., 37., 41.2)
    corner = band(z, r["lo"]-5., r["lo"]-1.3, r["hi"]+1.4, r["hi"]+6.2)
    upper = pulse(du, 6.1 if du >= 0 else 3.1) * blend
    lower = pulse(dl, 4.8 if dl <= 0 else 2.2) * (1-blend)
    dz = recipe["axis"] * corner * (.60*outer - .33*inner)
    dz += recipe["upper"] * (-.56*span*upper + .14*outer*lower)
    medial = band(a, 19.9, 21.5, 23.1, 25.5) * band(z, 1650.4, 1653., 1657., 1659.7)
    if medial:
        globe = frontal(tree=optics[s]["tree"], x=x, z=z)
        reserve = .84 if globe is None else .53 + .47*smooth(.12, 1.18, globe.y - y)
        medial *= reserve
    dy = recipe["depth"] * (.92*medial + .17*outer*corner)
    dy += span*(-.19*pulse(du-.69, 2.24)*blend + .12*pulse(du+1.28, 1.70)*blend)
    dy += band(a, 22., 26., 39.5, 44.) * (-.28*pulse(dl+.48, 1.63) + .095*pulse(dl+2.64, 1.68))
    return Vector((s*.15*medial*recipe["depth"], dy, dz)) * w

def planes_at(p):
    x, y, z = p
    a = abs(x)
    cheek = band(a, 43.5, 51.8, 59.6, 68.) * band(z-.19*(a-55.), 1600., 1611., 1623., 1633.)
    cheek *= 1 - smooth(-23., -8., y)
    jaw = band(a, 12., 19., 29., 39.) * band(z, 1545., 1551., 1559., 1566.)
    jaw *= band(y, -50., -43., -28., -19.)
    lip = (1-smooth(7., 16.5, a)) * band(z, 1581.8, 1585.2, 1587.2, 1592.6)
    if lip:
        h = frontal(tree=skin, x=x, z=z)
        lip *= 0. if h is None else 1-smooth(.42, 2.9, y-h.y)
    return Vector((0, 1.46*cheek + 1.32*jaw + 1.45*lip, 0))

def key_for(name):
    assert name not in keys.key_blocks
    k = body.shape_key_add(name=name, from_mix=False)
    k.relative_key = keys.reference_key
    k.slider_min, k.slider_max = 0., 1.
    return k

def write_key(key, field):
    ref = key.relative_key
    coords = []
    for i, d in enumerate(field):
        coords.extend(ref.data[i].co + to_local @ (d*.001))
    key.data.foreach_set("co", coords)
    body.data.update()
    bpy.context.view_layer.update()

def open_screen(tree, profiles=False):
    data = {}
    step = .40
    for name, off in views.items():
        if "profile" in name and not profiles:
            continue
        n = Vector(off).normalized()
        u = up.cross(n).normalized()
        v = n.cross(u)
        origin = focus + n*420.
        for s, eye in optics.items():
            xz = [((p-focus).dot(u), (p-focus).dot(v)) for p in eye["points"]]
            x0, x1 = min(p[0] for p in xz), max(p[0] for p in xz)
            z0, z1 = min(p[1] for p in xz), max(p[1] for p in xz)
            mask, high = set(), 0
            for i in range(math.floor(x0/step), math.ceil(x1/step)+1):
                start = origin + u*(i*step)
                for j in range(math.floor(z0/step), math.ceil(z1/step)+1):
                    o = start + v*(j*step)
                    e = eye["tree"].ray_cast(o, -n, 550)
                    if e[0] is None:
                        continue
                    h = tree.ray_cast(o, -n, e[3]+.001)
                    if h[0] is None or h[3] > e[3]:
                        mask.add((i, j))
                        high += int(e[0].z > 1660.)
            rest, sizes = mask.copy(), []
            while rest:
                stack, count = [rest.pop()], 0
                while stack:
                    i, j = stack.pop()
                    count += 1
                    for di, dj in ((-1,0),(1,0),(0,-1),(0,1),(-1,-1),(-1,1),(1,-1),(1,1)):
                        q = (i+di, j+dj)
                        if q in rest:
                            rest.remove(q)
                            stack.append(q)
                sizes.append(count)
            data[name+("_L" if s > 0 else "_R")] = {
                "area_mm2": round(len(mask)*step*step, 2), "components": len(sizes),
                "detached_px": len(mask)-max(sizes, default=0), "above_1660_px": high}
    return data

base = open_screen(tree=skin, profiles=True)
planes = key_for(name="TV_096_Malar_UpperLip_Mandible")
orb = key_for(name="TV_096_CanthalAxis_and_LidWrap")
plane_field = [planes_at(p=p) for p in native]
planes.value = orb.value = 1.
write_key(key=planes, field=plane_field)
trials = [
    {"axis": 1., "upper": 1., "depth": 1.},
    {"axis": 1.10, "upper": .86, "depth": .84},
    {"axis": .92, "upper": 1.09, "depth": .72},
    {"axis": .86, "upper": .75, "depth": .64},
]
best_score, chosen, chosen_field = float("inf"), None, None
for trial in trials:
    field = [orbit_at(i=i, p=p, recipe=trial) for i, p in enumerate(native)]
    write_key(key=orb, field=field)
    points, fs = evaluated(obj=body)
    score = .65*abs(1-trial["axis"]) + .7*abs(1-trial["upper"]) + .8*abs(1-trial["depth"])
    obs = open_screen(tree=BVHTree.FromPolygons(points, fs))
    for label, row in obs.items():
        a, old = row["area_mm2"], base[label]["area_mm2"]
        score += 4*max(0, row["detached_px"]-base[label]["detached_px"])
        score += 2*max(0, row["above_1660_px"]-base[label]["above_1660_px"])
        if label.startswith("front"):
            score += .12*abs(a-min(165., old)) + 2*max(0, min(159., old-1.)-a, a-171.)
        else:
            near = label in {"left_34_L", "right_34_R"}
            low = min(118. if near else 88., old-1.)
            score += .9*max(0, low-a) + .18*max(0, a-old)
    for left, right in (("front_L","front_R"), ("left_34_L","right_34_R"), ("left_34_R","right_34_L")):
        score += .25*abs(obs[left]["area_mm2"]-obs[right]["area_mm2"])
    if score < best_score:
        best_score, chosen, chosen_field = score, trial, field

write_key(key=orb, field=chosen_field)
body.active_shape_key_index = active
after, end_faces = evaluated(obj=body)
assert faces == end_faces and len(before) == len(after) and inventory == set(scene.objects.keys())
outside = max(((p-q).length for p, q in zip(before, after)
               if p.z < 1538. or p.z > 1675. or abs(p.x) > 81. or p.y > 50.), default=0.)
assert outside < .01
assert max(v.length for v in chosen_field) > .3 and max(v.length for v in plane_field) > 1.
assert all(chosen_field[i].length == 0. and plane_field[i].length == 0. for i in fixed)
screen = open_screen(tree=BVHTree.FromPolygons(after, end_faces), profiles=True)
print(json.dumps({"checkpoint": "ckpt_095", "orbit_fit": chosen, "before": base, "after": screen,
                  "protected_native_faces": len(guard_faces), "outside_drift_mm": outside,
                  "evaluated_max_delta_mm": max((p-q).length for p,q in zip(before, after)),
                  "source_triangles": sum(len(f)-2 for f in polys),
                  "evaluated_triangles": sum(len(f)-2 for f in end_faces)}))