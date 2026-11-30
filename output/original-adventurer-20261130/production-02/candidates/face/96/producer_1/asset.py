from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
bpy.context.view_layer.update()
world = body.matrix_world.copy()
inverse = world.to_3x3().inverted()
inventory = frozenset(o.name for o in scene.objects)
assert body.vertex_groups.get("ANAT_Head") is not None
assert body.data.shape_keys and body.data.shape_keys.use_relative
blocks = body.data.shape_keys.key_blocks
basis = body.data.shape_keys.reference_key
original = tuple((k.name, k.value, k.mute, k.relative_key.name) for k in blocks)
body.data.calc_loop_triangles()
source = dict(vertices=len(body.data.vertices), polygons=len(body.data.polygons),
              triangles=len(body.data.loop_triangles), uv_layers=tuple(u.name for u in body.data.uv_layers))
up = Vector((0, 0, 1))
forward_ray = Vector((0, 1, 0))
step = .0005

def snapshot():
    bpy.context.view_layer.update()
    ob = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ob.to_mesh()
    try:
        pts = [ob.matrix_world @ v.co for v in mesh.vertices]
        faces = [tuple(p.vertices) for p in mesh.polygons]
        mesh.calc_loop_triangles()
        quality = {}
        for tri in mesh.loop_triangles:
            a, b, c = [pts[i] for i in tri.vertices]
            p = (a + b + c) / 3
            if not (1.620 < p.z < 1.711 and abs(p.x) < .065 and p.y < -.026):
                continue
            ab, ac, bc = b-a, c-a, c-b
            normal = ab.cross(ac)
            edges = [e.length_squared for e in (ab, ac, bc)]
            q = 2 * math.sqrt(3) * normal.length / max(sum(edges), 1e-20)
            h = normal.length / math.sqrt(max(max(edges), 1e-20))
            rec = quality.setdefault(tri.polygon_index, dict(q=1., h=1., n=Vector((0, 0, 0))))
            rec["q"], rec["h"], rec["n"] = min(rec["q"], q), min(rec["h"], h), rec["n"] + normal
        return dict(pts=pts, tree=BVHTree.FromPolygons(pts, faces), quality=quality, triangles=len(mesh.loop_triangles))
    finally:
        ob.to_mesh_clear()

def install(*, name, field):
    assert blocks.get(name) is None
    key = body.shape_key_add(name=name, from_mix=False)
    key.relative_key = basis
    for i, v in enumerate(key.data):
        ref = key.relative_key.data[i].co
        delta = field.get(i)
        v.co = ref if delta is None else ref + inverse @ delta
    key.value = 1.
    return key

def ease(t):
    t = min(1., max(0., t))
    return t*t*t*(10 + t*(-15 + 6*t))

def clip(v, limit):
    return max(-limit, min(limit, v))

def front_y(tree, x, z):
    p, _, _, _ = tree.ray_cast(Vector((x, -.35, z)), forward_ray, .48)
    return None if p is None else p.y

def risk(before, after):
    out = dict(new_thin=0, worsened_thin=0, new_collapse=0, flipped=0)
    for i in before.keys() & after.keys():
        a, b = before[i], after[i]
        out["new_thin"] += int(a["q"] >= .115 > b["q"])
        out["worsened_thin"] += int(b["q"] < .115 and b["q"] < a["q"]*.89)
        out["new_collapse"] += int(a["h"] >= .00004 > b["h"])
        out["flipped"] += int(a["n"].dot(b["n"]) < 0)
    return out

def ocular_geometry():
    points, polygons = [], []
    dg = bpy.context.evaluated_depsgraph_get()
    for o in scene.objects:
        name = o.name.lower()
        if o.type != 'MESH' or o == body or o.hide_render or not (
            name.startswith("sm_eye") or any(token in name for token in ("sclera", "eyeball", "iris", "pupil"))
        ) or any(token in name for token in ("lash", "eyelid", "tearline", "brow")):
            continue
        eo = o.evaluated_get(dg)
        mesh = eo.to_mesh()
        try:
            data = [eo.matrix_world @ v.co for v in mesh.vertices]
            if not data or not all(abs(p.x) < .095 and 1.61 < p.z < 1.70 for p in data):
                continue
            start = len(points)
            points.extend(data)
            polygons.extend(tuple(start+i for i in f.vertices) for f in mesh.polygons)
        finally:
            eo.to_mesh_clear()
    return points, BVHTree.FromPolygons(points, polygons) if polygons else None

def projection(points, tree, direction):
    h = direction.cross(up).normalized()
    v = h.cross(direction).normalized()
    origin = Vector((0, -.07, 1.655)) - direction*.35
    span = [[(p-origin).dot(axis)/step for p in points] for axis in (h, v)]
    u0, u1 = math.floor(min(span[0]))-2, math.ceil(max(span[0]))+3
    v0, v1 = math.floor(min(span[1]))-2, math.ceil(max(span[1]))+3
    hits = {}
    for i in range(u0, u1):
        for j in range(v0, v1):
            ray = origin + step*(i*h+j*v)
            p, _, _, distance = tree.ray_cast(ray, direction, .65)
            if p is not None:
                hits[i, j] = dict(sign=1 if p.x > 0 else -1, depth=distance)
    return dict(h=h, v=v, d=direction, origin=origin, hits=hits)

def component(cells):
    left = set(cells)
    largest = set()
    while left:
        item = left.pop()
        queue = [item]
        for x, y in queue:
            for n in ((x+1, y), (x-1, y), (x, y+1), (x, y-1)):
                if n in left:
                    left.remove(n)
                    queue.append(n)
        if len(queue) > len(largest):
            largest = set(queue)
    return largest

def exposure(tree, views):
    out = {}
    for name, view in views.items():
        origin, h, v, d = (view[k] for k in ("origin", "h", "v", "d"))
        def depth(i, j):
            p, _, _, distance = tree.ray_cast(origin + step*(i*h + j*v), d, .65)
            return .65 if p is None else distance
        visible = {-1: set(), 1: set()}
        for (i, j), hit in view["hits"].items():
            if depth(i, j) >= hit["depth"]-.00004:
                visible[hit["sign"]].add((i, j))
        for sign, pixels in visible.items():
            cells = component(pixels)
            rows = {}
            for i, j in cells:
                rows.setdefault(j, []).append(i)
            contact = []
            for j, indices in rows.items():
                if len(indices) < 3:
                    continue
                i = min(indices) if sign > 0 else max(indices)
                skin = depth(i-sign, j)
                if skin < .65:
                    contact.append((skin-view["hits"][i, j]["depth"])*1000)
            contact.sort()
            width = (1 + max(i for i, j in cells) - min(i for i, j in cells))*step*1000 if cells else 0.
            out[name, sign] = dict(cells=cells, area_mm2=len(cells)*(step*1000)**2, width_mm=width,
                                   medial_step_p90_mm=contact[int(.9*(len(contact)-1))] if contact else None,
                                   contact_samples=len(contact))
    return out

def acceptable(before, after):
    for pair, a in before.items():
        b = after[pair]
        view, sign = pair
        far = (view == "oblique_pos" and sign < 0) or (view == "oblique_neg" and sign > 0)
        floor = max(.94*a["area_mm2"], min(90., a["area_mm2"])) if far else .94*a["area_mm2"]
        if b["area_mm2"] < floor or (view == "front" and abs(b["width_mm"]-a["width_mm"]) > 1.51):
            return False
        old, new = a["medial_step_p90_mm"], b["medial_step_p90_mm"]
        if old is not None and (new is None or new > max(0., old)+.38):
            return False
    return True

start = snapshot()
assert len(start["pts"]) == source["vertices"]
controls = """8644,540,-72,0 8645,97,-92,0 8646,-900,-115,0 8647,-1263,-81,0 8648,-70,-4,0 8654,1243,-165,0 8655,212,-243,0 8656,-2088,-250,0
8657,-2238,-144,0 8658,-66,-4,0 8665,705,-94,0 8666,-45,-243,0 8667,-2192,-229,0 8668,-2304,-148,0 8669,-120,-8,0 8676,75,-10,0
8677,-30,-14,0 8902,271,-36,0 9944,832,-111,0 9950,206,-27,0 9961,218,-29,0 9968,558,-74,0 10002,-560,-74,0 10003,-97,-87,0
10004,874,-113,0 10005,1257,-81,0 10006,74,-5,0 10012,-1330,-177,0 10013,-224,-239,0 10014,2077,-250,0 10015,2260,-146,0 10016,69,-4,0
10023,-903,-120,0 10024,38,-244,0 10025,2204,-231,0 10026,2343,-151,0 10027,124,-8,0 10034,-70,-9,0 10035,31,-15,0 10260,-227,-30,0
11300,-771,-102,0 11399,-531,-71,0 11410,-196,-26,0 11417,-865,-115,0"""
medial = {}
for entry in controls.split():
    i, x, y, z = map(int, entry.split(","))
    p = start["pts"][i]
    assert abs(p.x) < .059 and 1.628 < p.z < 1.686 and p.y < -.025, (i, tuple(p))
    medial[i] = Vector((x, y, z))*1e-6
assert len(medial) == 44

eye_points, eye_tree = ocular_geometry()
direction = Vector((-math.sin(math.radians(40)), math.cos(math.radians(40)), 0))
for camera in sorted(scene.objects, key=lambda o: o.name):
    name = camera.name.lower()
    if camera.type == 'CAMERA' and camera.data.type == 'ORTHO' and "face" in name and ("quarter" in name or "3q" in name):
        d = camera.matrix_world.to_quaternion() @ Vector((0, 0, -1))
        if .3 < abs(d.x) < .85 and d.y > .45:
            direction = Vector((-abs(d.x), d.y, d.z)).normalized()
            break
views = {}
if eye_tree is not None:
    views = {name: projection(eye_points, eye_tree, d) for name, d in
             dict(front=forward_ray, oblique_pos=direction, oblique_neg=Vector((-direction.x, direction.y, direction.z))).items()}

exact = install(name="P2_C106_MedialOrbit_44", field=medial)
oriented = snapshot()
measured = [1.652, 1.656, 1.660, 1.664, 1.672, 1.676, 1.680, 1.686]
knots = [{"z": z, "y": y*.001} for z, y in ((1.648, 0), (1.660, -1.10), (1.665, -.62),
         (1.675, 2.62), (1.679, 2.44), (1.686, 1.06), (1.699, 0))]
nose = {}
for i, p in enumerate(oriented["pts"]):
    if not knots[0]["z"] < p.z < knots[-1]["z"] or abs(p.x) >= .024 or p.y > -.046:
        continue
    y = front_y(oriented["tree"], p.x, p.z)
    if y is None or abs(y-p.y) > .003:
        continue
    for a, b in zip(knots, knots[1:]):
        if p.z <= b["z"]:
            t = ease((p.z-a["z"])/(b["z"]-a["z"]))
            dy = (a["y"]*(1-t) + b["y"]*t) * (1-ease((abs(p.x)-.007)/.017))
            nose[i] = Vector((0, dy, 0))
            break

def fair_key(*, name, field, base):
    base_eye = exposure(base["tree"], views)
    if not field:
        return 0., base, base_eye
    key = install(name=name, field=field)
    for gain in (1., .82, .65, .48, .32):
        key.value = gain
        state = snapshot()
        if any(risk(base["quality"], state["quality"]).values()):
            continue
        eyes = exposure(state["tree"], views)
        if acceptable(base_eye, eyes):
            return gain, state, eyes
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
    return 0., base, base_eye

nose_gain, profile, profile_eyes = fair_key(name="P2_Glabella_FairedProfile", field=nose, base=oriented)
lids = {}
for sign in (-1, 1):
    curve = {}
    for i, j in profile_eyes.get(("front", sign), {}).get("cells", ()):
        curve.setdefault(i, []).append(j)
    if len(curve) < 15:
        continue
    near, far = min(abs(i) for i in curve), max(abs(i) for i in curve)
    for i, p in enumerate(profile["pts"]):
        if p.x*sign <= 0 or not (1.635 < p.z < 1.680 and p.y < -.037):
            continue
        col = round(p.x/step)
        samples = [j for c in range(col-1, col+2) for j in curve.get(c, ())]
        if not samples:
            continue
        low, high = 1.655 + (min(samples)-.5)*step, 1.655 + (max(samples)+.5)*step
        y = front_y(profile["tree"], p.x, p.z)
        if y is None or abs(y-p.y) > .0028:
            continue
        t = (abs(p.x)/step-near)/max(1, far-near)
        taper = ease((t-.10)/.20)*ease((1.-t)/.18)
        lower, upper = low-p.z, p.z-high
        shelf = ease((lower-.0002)/.0019)*(1-ease((lower-.0028)/.0052))
        roll = ease((upper-.0003)/.0023)*(1-ease((upper-.0030)/.0053))
        dy = -taper*(.00116*roll + .00085*shelf)
        if .003 < lower < .010 and t > .44:
            a = front_y(profile["tree"], p.x, low-.003)
            b = front_y(profile["tree"], p.x, low-.010)
            if a is not None and b is not None:
                w = (lower-.003)/.007
                dy += clip(a*(1-w)+b*w-y, .00085)*math.sin(math.pi*w)**2*ease((t-.44)/.39)
        if abs(dy) > 1e-7:
            lids[i] = Vector((0, dy, 0))

lid_gain, _, _ = fair_key(name="P2_PalpebralFold_MalarShelf", field=lids, base=profile)
body.active_shape_key_index = blocks.find(exact.name)
final = snapshot()
initial_eyes = exposure(start["tree"], views)
exact_eyes = exposure(oriented["tree"], views)
final_eyes = exposure(final["tree"], views)
scoped = set(medial) | (set(nose) if nose_gain else set()) | (set(lids) if lid_gain else set())
outside = max(((q-p).length for i, (p, q) in enumerate(zip(start["pts"], final["pts"])) if i not in scoped), default=0.)
assert outside < .000002 and frozenset(o.name for o in scene.objects) == inventory
assert tuple((k.name, k.value, k.mute, k.relative_key.name) for k in list(blocks)[:len(original)]) == original
assert final["triangles"] == start["triangles"]
body.data.calc_loop_triangles()
assert source == dict(vertices=len(body.data.vertices), polygons=len(body.data.polygons),
                      triangles=len(body.data.loop_triangles), uv_layers=tuple(u.name for u in body.data.uv_layers))

def report_eyes(table):
    return {f"{view}:{'left' if sign > 0 else 'right'}": {k: v for k, v in data.items() if k != "cells"}
            for (view, sign), data in table.items()}

profile_mm = {}
LANDMARKS = {}
for z in measured:
    y0, y1 = (front_y(state["tree"], 0., z) for state in (start, final))
    if y0 is not None and y1 is not None:
        profile_mm[str(round(z*1000))] = dict(before=y0*1000, after=y1*1000, delta=(y1-y0)*1000)
        LANDMARKS[f"midline_{round(z*1000)}"] = (0., y1, z)
far_areas = [final_eyes[p]["area_mm2"] for p in (("oblique_pos", -1), ("oblique_neg", 1)) if p in final_eyes]
print(json.dumps(dict(phase=PHASE, exact_controls=len(medial), nose_gain=nose_gain, lid_gain=lid_gain,
    source=source, evaluated_triangles=final["triangles"], outside_delta_um=outside*1e6,
    mouth_delta_um=1e6*max(((q-p).length for p, q in zip(start["pts"], final["pts"]) if abs(p.x)<.034 and 1.565<p.z<1.61), default=0.),
    exact_triangle_risk=risk(start["quality"], oriented["quality"]), final_triangle_risk=risk(start["quality"], final["quality"]),
    profile_y_mm=profile_mm, eye_before=report_eyes(initial_eyes), eye_exact=report_eyes(exact_eyes), eye_final=report_eyes(final_eyes),
    far_area_pass=None if len(far_areas)!=2 else min(far_areas)>=90., render_review="pending harness"), sort_keys=True))