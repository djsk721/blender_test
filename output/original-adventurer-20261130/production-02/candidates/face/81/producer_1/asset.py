from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
keys = body.data.shape_keys
assert keys and keys.use_relative and body.vertex_groups.get("ANAT_Head")
active_index = body.active_shape_key_index
inventory = tuple(sorted(o.name for o in col_export.objects if o.type == "MESH"))
signature = (len(body.data.vertices), len(body.data.edges), len(body.data.polygons), tuple(body.data.uv_layers.keys()))
focus = Vector((.00001372396946, .008266426623, 1.640435379744))
offsets = {"front": (0, -.906681132317, .004317529202)}
for sign, label in ((-1, "R"), (1, "L")):
    offsets["quarter_" + label] = (sign * .598409547329, -.670944037914, .008635058403)
    offsets["side_" + label] = (sign * .906681132317, 0, .004317529202)

def refresh():
    keys.update_tag()
    body.update_tag(refresh={"DATA"})
    bpy.context.view_layer.update()

def snapshot(*, obj, triangles=False):
    eo = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = eo.to_mesh()
    try:
        mw = eo.matrix_world.copy()
        vv = [mw @ v.co for v in me.vertices]
        pp = [tuple(p.vertices) for p in me.polygons]
        if triangles:
            me.calc_loop_triangles()
        tt = [tuple(t.vertices) for t in me.loop_triangles] if triangles else []
        return vv, pp, tt
    finally:
        eo.to_mesh_clear()

def tree(*, vertices, polygons):
    return BVHTree.FromPolygons(vertices, polygons, all_triangles=False)

def clamp(v, lo=0., hi=1.):
    return min(hi, max(lo, v))

def smooth(v):
    t = clamp(v)
    return t*t*t*(10. + t*(-15. + 6.*t))

def band(v, a, b, c, d):
    return smooth((v-a)/(b-a))*smooth((d-v)/(d-c))

def collect():
    eye = {-1: {"v": [], "p": []}, 1: {"v": [], "p": []}}
    other = {"v": [], "p": []}
    names = []
    for obj in scene.objects:
        if obj.type != "MESH" or obj.hide_render or obj == body:
            continue
        name = obj.name.lower()
        lid = any(word in name for word in ("lid", "lash", "brow", "socket", "orbit"))
        globe = not lid and (name.startswith(("sm_eye", "sm_eyes")) or
                             any(word in name for word in ("eyeball", "sclera", "iris", "pupil", "globe")))
        if not globe and not name.startswith(("sm_hair", "sm_ear", "sm_brow", "sm_lash", "sm_eye")):
            continue
        vv, pp, _ = snapshot(obj=obj)
        if not vv:
            continue
        if globe:
            cx = (min(v.x for v in vv)+max(v.x for v in vv))*.5
            if abs(cx) > .008:
                parts = {-1 if cx < 0 else 1: pp}
            else:
                parts = {s: [p for p in pp if s*sum(vv[i].x for i in p) > 0.] for s in eye}
            for s, polys in parts.items():
                if polys:
                    used = sorted({i for p in polys for i in p})
                    dst = eye[s]
                    remap = {i: j+len(dst["v"]) for j, i in enumerate(used)}
                    dst["v"].extend(vv[i] for i in used)
                    dst["p"].extend(tuple(remap[i] for i in p) for p in polys)
            names.append(obj.name)
        else:
            start = len(other["v"])
            other["v"].extend(vv)
            other["p"].extend(tuple(start+i for i in p) for p in pp
                              if max(vv[i].z for i in p) >= 1.625 and min(vv[i].z for i in p) <= 1.684)
    assert all(eye[s]["p"] for s in eye), "Both saved globe surfaces are required"
    for dst in eye.values():
        dst["tree"] = tree(vertices=dst["v"], polygons=dst["p"])
    static = tree(vertices=other["v"], polygons=other["p"]) if other["p"] else None
    return eye, static, sorted(names)

eyes, static, eye_names = collect()
step = .00032

def sample_rays(*, include_sides):
    batches = {}
    for mode, offset in offsets.items():
        if not include_sides and mode.startswith("side"):
            continue
        origin = focus + Vector(offset)
        axis = (focus-origin).normalized()
        right = axis.cross(Vector((0., 0., 1.))).normalized()
        up = right.cross(axis)
        for s, dst in eyes.items():
            depth = (Vector((s*.032, -.064, 1.655))-origin).dot(axis)
            projected = [((v-origin).dot(right)*depth/(v-origin).dot(axis),
                          (v-origin).dot(up)*depth/(v-origin).dot(axis)) for v in dst["v"]]
            us, vs = zip(*projected)
            rays = []
            for j in range(math.floor(min(vs)/step), math.ceil(max(vs)/step)+1):
                for i in range(math.floor(min(us)/step), math.ceil(max(us)/step)+1):
                    direction = (depth*axis+((i+.5)*step)*right+((j+.5)*step)*up).normalized()
                    distance = dst["tree"].ray_cast(origin, direction, 1.3)[3]
                    if distance is None:
                        continue
                    limit = max(0., distance-.000008)
                    if static and static.ray_cast(origin, direction, limit)[0] is not None:
                        continue
                    if mode.startswith("side") and eyes[-s]["tree"].ray_cast(origin, direction, limit)[0] is not None:
                        continue
                    rays.append((i, j, direction, limit))
            batches[mode + ("_eye_R" if s < 0 else "_eye_L")] = (origin, rays)
    return batches

rays = sample_rays(include_sides=True)

def exposure(*, skin, sides=False):
    values, islands = {}, {}
    for name, (origin, samples) in rays.items():
        if name.startswith("side") and not sides:
            continue
        seen = {(i, j) for i, j, d, t in samples if skin.ray_cast(origin, d, t)[0] is None}
        values[name] = len(seen)*step*step*1.e6
        sizes = []
        while seen:
            stack = [seen.pop()]
            n = 0
            while stack:
                i, j = stack.pop()
                n += 1
                for dx in (-1, 0, 1):
                    for dz in (-1, 0, 1):
                        ij = (i+dx, j+dz)
                        if ij in seen:
                            seen.remove(ij)
                            stack.append(ij)
            sizes.append(n)
        islands[name] = round((sum(sizes)-max(sizes, default=0))*step*step*1.e6, 2)
    return values, islands

def state(*, triangles=False):
    v, p, tris = snapshot(obj=body, triangles=triangles)
    return v, p, tris, tree(vertices=v, polygons=p)

refresh()
original, _, _, skin = state()
initial, _ = exposure(skin=skin, sides=True)
dorsal = keys.key_blocks.get("P2 Dorsal Break")
contact = keys.key_blocks.get("P2 Contact and Socket Depth")
palpebral = keys.key_blocks.get("P2 Palpebral Planes")
assert dorsal and contact and palpebral, "Expected ckpt_092 facial keys"
old_values = [(k, k.value) for k in (dorsal, contact, palpebral)]
dorsal.value = 0.
contact.value = palpebral.value = 1.
refresh()
base, polygons, tris, skin = state(triangles=True)
branch, branch_islands = exposure(skin=skin, sides=True)
if len(base) == signature[0] and len(polygons) == signature[2] and all(
        polygons[i] == tuple(body.data.polygons[i].vertices) for i in (0, len(polygons)//2, len(polygons)-1)):
    native = base
else:
    mixed = body.shape_key_add(name="P2 Evaluation Probe", from_mix=True)
    native = [body.matrix_world @ p.co for p in mixed.data]
    body.shape_key_remove(mixed)
    refresh()

forward = Vector((0., 1., 0.))

def frontal(*, surface, x, z):
    return surface.ray_cast(Vector((x*.001, -.32, z*.001)), forward, .47)[0]

def profile(*, surface):
    stations = {"ridge": {"x": 0., "z": (1640, 1646, 1650, 1653, 1656, 1660, 1663, 1667)},
                "malar_46": {"x": 46., "z": (1620, 1634, 1640)},
                "malar_52": {"x": 52., "z": (1620, 1634, 1640)},
                "lip": {"x": 0., "z": (1572, 1576, 1582, 1583, 1585, 1587, 1590)}}
    return {name: {z: round(hit.y*1000., 3) if hit is not None else None for z in spec["z"]
                   for hit in [frontal(surface=surface, x=spec["x"], z=z)]} for name, spec in stations.items()}

before_profile = profile(surface=skin)
columns = {-1: {}, 1: {}}
for s, dst in eyes.items():
    for ix in range(46, 154):
        x = s*ix*.34
        runs, run = [], []
        for iz in range(104):
            z = 1643.+iz*.23
            g = frontal(surface=dst["tree"], x=x, z=z)
            f = frontal(surface=skin, x=x, z=z) if g is not None else None
            if g is not None and (f is None or f.y > g.y+.000012):
                run.append(z)
            elif run:
                runs.append(run)
                run = []
        run = max(runs+[run], key=len)
        if len(run) >= 3:
            columns[s][ix] = (run[0]-.115, run[-1]+.115)

protected = (10461, 10521, 9106, 9166, 8788, 8789)
pins = [native[i] for i in protected if i < len(native)]
rows = []
for p in native:
    x, y, z = (1000.*abs(p.x), 1000.*p.y, 1000.*p.z)
    s = -1 if p.x < 0 else 1
    gate = smooth((-y-32.)/17.) if x < 59. and 1567. < z < 1671. else 0.
    if gate and any((p-q).length_squared < 1.6e-8 for q in pins):
        gate = 0.
    cheek = (.94*band(x, 38, 49, 54, 59)*band(z+.14*(x-51.), 1626, 1633, 1635, 1640)
             -.52*band(x, 36, 43, 51, 58)*band(z+.10*(x-48.), 1635.5, 1639, 1641, 1644.3))
    lip = (.34*band(x, -1, 0, 9, 21)*band(z, 1582.15, 1582.95, 1583.35, 1585.)
           -.37*band(x, 2, 6, 11, 19)*band(z, 1583.8, 1585.15, 1586.6, 1590.1)
           +.14*band(x, 14, 18, 21, 24)*band(z, 1582.6, 1584.2, 1585.9, 1588.6)
           +.23*band(x, -1, 0, 10, 22)*band(z, 1568, 1571.8, 1573.4, 1576.))
    lip *= smooth((-y-76.5)/4.)
    lid = 0.
    ix = round(x/.34)
    col = columns[s].get(ix)
    if gate and col and 1643. < z < 1669.:
        low, high = col
        upper = z > (low+high)*.5
        t = z-high if upper else low-z
        if -.18 < t < 3.65:
            gp = frontal(surface=eyes[s]["tree"], x=s*x, z=z)
            fp = frontal(surface=skin, x=s*x, z=z)
            if gp is not None and fp is not None and abs(p.y-fp.y) < .00145:
                gap = gp.y*1000.-y
                end = smooth((high-low-.50)/2.40)
                roll = clamp((gap-.46)*.27, -.14, .31)
                lid = end*((1. if upper else .72)*roll*band(t, -.18, .45, 1.36, 3.65)
                           -.085*band(t, .24, .62, 1.01, 1.75))*smooth((gap+.16)/.52)
    shoulder = band(x, 1.5, 4.5, 6.65, 13.)*band(z, 1648.3, 1652.15, 1657.2, 1660.1)
    center = (1.-smooth((x-1.5)/5.0))*band(z, 1649.0, 1652.2, 1656.3, 1659.75)
    convex = (1.-smooth((x-2.)/8.8))*(.45*band(z, 1643., 1646.0, 1647., 1649.3)
                                      +.42*band(z, 1660.55, 1662.45, 1663.5, 1666.))
    rows.append({"gate": gate*.001, "side": s, "shoulder": shoulder, "center": center,
                 "convex": convex, "cheek": cheek, "lip": lip, "lid": lid})

inv = body.matrix_world.to_3x3().inverted()

def make_key(*, name):
    key = body.shape_key_add(name=name, from_mix=False)
    key.relative_key = keys.reference_key
    return key

def write(*, key, deltas):
    points = key.relative_key.data
    key.data.foreach_set("co", [c for p, delta in zip(points, deltas) for c in (p.co+inv @ Vector(delta))])
    key.value = 1.

cheek_key = make_key(name="P2 Malar Plane Turn")
lip_key = make_key(name="P2 Quiet Vermilion Sculpt")
lid_key = make_key(name="P2 Globe Fitted Lid Turn")
nose_key = make_key(name="P2 Transverse Nasal Ridge")
write(key=cheek_key, deltas=((0., r["gate"]*r["cheek"], 0.) for r in rows))
write(key=lip_key, deltas=((0., r["gate"]*r["lip"], 0.) for r in rows))
write(key=lid_key, deltas=((0., r["gate"]*r["lid"], 0.) for r in rows))

def apply_trial(*, spec):
    lid_key.value = spec["lid"]
    write(key=nose_key, deltas=((-r["side"]*r["gate"]*.43*r["shoulder"]*spec["shoulder"],
                               r["gate"]*(spec["shoulder"]*r["shoulder"]+spec["center"]*r["center"]
                                          -spec["convex"]*r["convex"]), 0.) for r in rows))
    refresh()

outside = [i for i, p in enumerate(original) if p.z < 1.567 or p.z > 1.677 or abs(p.x) > .060 or p.y > -.031]
checks = []
for a, b, c in tris:
    if not any(1.568 < base[i].z < 1.675 and abs(base[i].x) < .061 and base[i].y < -.030 for i in (a,b,c)):
        continue
    n = (base[b]-base[a]).cross(base[c]-base[a])
    if n.length_squared > 4.e-18:
        checks.append((a, b, c, n))

def integrity(*, points):
    drift = max(((points[i]-original[i]).length for i in outside), default=0.)
    folds = 0
    for a, b, c, n in checks:
        m = (points[b]-points[a]).cross(points[c]-points[a])
        folds += int(m.dot(n) < .12*n.length_squared)
    return drift, folds

far = ("quarter_R_eye_L", "quarter_L_eye_R")
held = ("front_eye_R", "front_eye_L", "quarter_R_eye_R", "quarter_L_eye_L")
trials = []
best = None
for spec in [
    {"shoulder": 1.09, "center": 0., "convex": 1., "lid": .85},
    {"shoulder": 1.30, "center": 0., "convex": 1., "lid": 1.},
    {"shoulder": 1.10, "center": .46, "convex": 1., "lid": 1.},
    {"shoulder": 1.30, "center": .69, "convex": 1., "lid": 1.},
    {"shoulder": 1.34, "center": .87, "convex": .82, "lid": .72},
    {"shoulder": 1.16, "center": .63, "convex": 1., "lid": 0.},
    {"shoulder": .67, "center": .41, "convex": .71, "lid": .50},
]:
    apply_trial(spec=spec)
    v, _, _, candidate = state()
    area, islands = exposure(skin=candidate)
    drift, folds = integrity(points=v)
    held_loss = sum(max(0., branch[k]-area[k]-1.1) for k in held)
    far_gains = [area[k]-branch[k] for k in far]
    fragmentation = sum(max(0., islands[k]-branch_islands[k]-.30) for k in area)
    merit = 1.6*min(far_gains)+.52*sum(far_gains)-2.6*held_loss-2.2*fragmentation-.60*spec["center"]+.22*spec["lid"]
    valid = drift < .000004 and folds == 0 and min(far_gains) >= -1.0 and held_loss <= 6.
    trials.append({"parameters": spec, "projected_mm2": area, "islands_mm2": islands,
                   "outside_max_m": drift, "folds": folds, "valid": valid, "merit": round(merit, 3)})
    if valid and (best is None or merit > best["merit"]):
        best = {"merit": merit, "parameters": spec}

if best is not None:
    apply_trial(spec=best["parameters"])
else:
    for k in (nose_key, lid_key, lip_key, cheek_key):
        body.shape_key_remove(k)
    for k, value in old_values:
        k.value = value
    refresh()
body.active_shape_key_index = min(active_index, len(keys.key_blocks)-1)
final, _, _, final_skin = state()
measured, islands = exposure(skin=final_skin, sides=True)
after_profile = profile(surface=final_skin)
assert inventory == tuple(sorted(o.name for o in col_export.objects if o.type == "MESH"))
assert signature == (len(body.data.vertices), len(body.data.edges), len(body.data.polygons), tuple(body.data.uv_layers.keys()))
LANDMARKS = {}
for name, x, z, surf in (("nasal_root", 0., 1660., final_skin), ("nose_lower_ridge", 0., 1640., final_skin),
                         ("upper_lip", 0., 1585., final_skin), ("lower_lip", 0., 1576., final_skin),
                         ("right_globe_front", -32., 1655., eyes[-1]["tree"]),
                         ("left_globe_front", 32., 1655., eyes[1]["tree"])):
    hit = frontal(surface=surf, x=x, z=z)
    if hit is not None:
        LANDMARKS[name] = tuple(hit)
print("TARIN_PHASE2", json.dumps({"eye_objects_preserved": eye_names, "initial_mm2": initial,
    "dorsal_disabled_mm2": branch, "trial_log": trials, "selected": best, "final_mm2": measured,
    "final_islands_mm2": islands, "profiles_before_y_mm": before_profile, "profiles_final_y_mm": after_profile,
    "outside_max_m": integrity(points=final)[0], "source_topology_uv_inventory_unchanged": True}))