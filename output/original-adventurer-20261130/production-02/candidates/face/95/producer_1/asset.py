from collections import defaultdict
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

body = bpy.data.objects["SM_BaseBody"]
assert body.type == "MESH" and body.vertex_groups.get("ANAT_Head") is not None
assert body.data.shape_keys and body.data.shape_keys.use_relative
inventory = sorted(o.name for o in scene.objects if o.type == "MESH")
original_keys = {k.name: (k.value, k.mute, k.relative_key.name) for k in body.data.shape_keys.key_blocks}
inv = body.matrix_world.to_3x3().inverted()
front = Vector((0, 1, 0))
step = .0005

def snapshot(*, obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    try:
        mesh.calc_loop_triangles()
        return dict(points=[ev.matrix_world @ v.co for v in mesh.vertices],
                    triangles=[tuple(t.vertices) for t in mesh.loop_triangles],
                    faces=[t.polygon_index for t in mesh.loop_triangles],
                    labels=[mesh.materials[t.material_index].name.lower()
                            if t.material_index < len(mesh.materials) and mesh.materials[t.material_index] else ""
                            for t in mesh.loop_triangles])
    finally:
        ev.to_mesh_clear()

def tree(*, snap):
    return BVHTree.FromPolygons(snap["points"], snap["triangles"], all_triangles=True)

def posed_source():
    probe = body.shape_key_add(name="TMP_C106_ControlSample", from_mix=True)
    coords = [body.matrix_world @ p.co for p in probe.data]
    body.shape_key_remove(probe)
    return coords

def new_key(*, name, offsets):
    keys = body.data.shape_keys.key_blocks
    assert keys.get(name) is None
    key = body.shape_key_add(name=name, from_mix=False)
    key.relative_key = keys[0]
    for i, p in enumerate(key.relative_key.data):
        delta = offsets.get(i)
        key.data[i].co = p.co if delta is None else p.co + inv @ delta
    return key

def sample(*, key=None, strength=1.0):
    if key is not None:
        key.value = strength
        body.update_tag()
    bpy.context.view_layer.update()
    return snapshot(obj=body)

def ray(*, bvh, x, z):
    return bvh.ray_cast(Vector((x, -.35, z)), front, .60)

def pinned_delta(*, first, after):
    if len(first["points"]) != len(after["points"]):
        return float("inf")
    return max(((q-p).length for p, q in zip(first["points"], after["points"])
                if p.z < 1.610 or p.z > 1.700 or abs(p.x) > .064 or p.y > -.025), default=0.0)

def topology(*, first, after):
    a, b = first["points"], after["points"]
    if len(a) != len(b) or len(first["triangles"]) != len(after["triangles"]):
        return dict(match=False)
    moving = {i for i, (p, q) in enumerate(zip(a, b)) if (p-q).length_squared > 1e-14}
    def pairs(*, snap):
        points = snap["points"]
        local = [(t, f) for t, f in zip(snap["triangles"], snap["faces"])
                 if any(points[i].z > 1.610 and abs(points[i].x) < .068 and points[i].y < -.030 for i in t)]
        bv = BVHTree.FromPolygons(points, [t for t, f in local], all_triangles=True)
        found = set()
        for i, j in bv.overlap(bv):
            if i >= j:
                continue
            t, f = local[i]
            u, g = local[j]
            if f != g and not set(t).intersection(u) and moving.intersection(t + u):
                found.add((min(f, g), max(f, g)))
        return found
    def cross(*, points, tri):
        i, j, k = tri
        return (points[j]-points[i]).cross(points[k]-points[i])
    ratios, flipped = [], 0
    for t in first["triangles"]:
        if not moving.intersection(t):
            continue
        v, w = cross(points=a, tri=t), cross(points=b, tri=t)
        if v.length > 1e-11:
            ratios.append(w.length / v.length)
            flipped += int(v.dot(w) <= 0.0)
    return dict(match=True, altered_evaluated_vertices=len(moving), minimum_relative_area=min(ratios, default=1.0),
                flipped=flipped, new_nonadjacent_overlap_pairs=sorted(pairs(snap=after)-pairs(snap=first)))

def eye_surfaces():
    data = {s: dict(points=[], triangles=[], iris=[]) for s in (-1, 1)}
    for obj in scene.objects:
        n = obj.name.lower()
        if (obj.type != "MESH" or obj.hide_render or
            not (n.startswith("sm_eye") or any(w in n for w in ("eyeball", "sclera", "_iris"))) or
            any(w in n for w in ("lid", "lash", "liner", "duct", "tear", "socket", "brow", "crease"))):
            continue
        d = snapshot(obj=obj)
        for t, label in zip(d["triangles"], d["labels"]):
            ps = [d["points"][i] for i in t]
            c = sum(ps, Vector((0, 0, 0))) / 3
            if not (.008 < abs(c.x) < .072 and 1.625 < c.z < 1.685 and c.y < -.024):
                continue
            e = data[1 if c.x > 0 else -1]
            i = len(e["points"])
            e["points"].extend(ps)
            e["triangles"].append((i, i+1, i+2))
            e["iris"].append(any(w in n or w in label for w in ("iris", "pupil")))
    for s, e in list(data.items()):
        if not e["points"]:
            del data[s]
            continue
        p = e["points"]
        e["center"] = Vector([(min(v[i] for v in p)+max(v[i] for v in p))*.5 for i in range(3)])
        e["bvh"] = tree(snap=e)
    return data

views = {"front": front, "quarter_R": Vector((.530, .848, 0)).normalized(),
         "quarter_L": Vector((-.530, .848, 0)).normalized(),
         "profile_R": Vector((1, 0, 0)), "profile_L": Vector((-1, 0, 0))}
for obj in scene.objects:
    if obj.type == "CAMERA" and obj.data.type == "ORTHO" and any(w in obj.name.lower() for w in ("face", "portrait")):
        views[obj.name] = (obj.matrix_world.to_quaternion() @ Vector((0, 0, -1))).normalized()

def aperture(*, skin, eye, direction):
    across = direction.cross(Vector((0, 0, 1))).normalized()
    up = across.cross(direction).normalized()
    start = eye["center"] - direction*.35
    hit, iris = set(), set()
    for i in range(-46, 47):
        col = start + across*(i*step)
        for j in range(-30, 31):
            p = col + up*(j*step)
            _, _, idx, e = eye["bvh"].ray_cast(p, direction, .50)
            if idx is None:
                continue
            _, _, f, _ = skin.ray_cast(p, direction, e)
            if f is None:
                hit.add((i, j))
                if eye["iris"][idx]:
                    iris.add((i, j))
    remaining, main, sizes = set(hit), set(), []
    while remaining:
        seed = remaining.pop()
        comp, queue = {seed}, [seed]
        for i, j in queue:
            for a in (-1, 0, 1):
                for b in (-1, 0, 1):
                    k = (i+a, j+b)
                    if k in remaining:
                        remaining.remove(k)
                        queue.append(k)
                        comp.add(k)
        sizes.append(len(comp))
        if len(comp) > len(main):
            main = comp
    return dict(area_mm2=len(main)*.25, width_mm=(max(i for i, j in main)-min(i for i, j in main)+1)*.5 if main else 0,
                island_samples=len(hit)-len(main), iris_mm2=len(iris & main)*.25 if any(eye["iris"]) else None,
                mask=main)

def sight(*, skin, inspection=False):
    return {name: {s: aperture(skin=skin, eye=e, direction=d) for s, e in eyes.items()}
            for name, d in views.items() if inspection or d.y > .70}

def summary(*, scans):
    return {v: {s: {k: val for k, val in e.items() if k != "mask"} for s, e in sides.items()} for v, sides in scans.items()}

def window(*, x, lo, hi, ramp):
    t = max(0., min(1., (x-lo)/ramp, (hi-x)/ramp))
    return t*t*(3.-2.*t)

def clamp(*, val, limit):
    return max(-limit, min(limit, val))

def fit_plane(*, p, points, kd):
    cells = []
    for q, _, _ in kd.find_range(p, .008):
        dx, dy, dz = q-p
        h = (dx*dx+dz*dz)**.5
        if .0002 < h < .007 and abs(dy) < .0014+.88*h:
            cells.append((dx, dz, dy, math.exp(-.5*(h/.0035)**2)*(1-(h/.007)**2)**2))
    total = sum(w for x, z, y, w in cells)
    if len(cells) < 5 or total < .3:
        return 0.
    x0, z0, y0 = [sum(c[i]*c[3] for c in cells)/total for i in (0, 1, 2)]
    xx, zz, xz, xy, zy = [sum(w*(c-u)*(d-v) for x, z, y, w in cells
                             for c, d in [(x, x) if k==0 else (z, z) if k==1 else (x, z) if k==2 else (x, y) if k==3 else (z, y)])
                          for k, (u, v) in enumerate(((x0,x0),(z0,z0),(x0,z0),(x0,y0),(z0,y0)))]
    xx += total*3e-7
    zz += total*3e-7
    det = xx*zz-xz*xz
    return y0-((xy*zz-zy*xz)*x0+(zy*xx-xy*xz)*z0)/det

def controls(*, skin, scans, malar):
    points = posed_source()
    kd = KDTree(len(points))
    for i, p in enumerate(points):
        kd.insert(p, i)
    kd.balance()
    rims = {}
    for s, e in eyes.items():
        cols = defaultdict(list)
        for i, j in scans["front"][s]["mask"]:
            cols[i].append(j)
        rims[s] = {i: (min(zs), max(zs)) for i, zs in cols.items()}
    out = {}
    for i, p in enumerate(points):
        x, z, s = abs(p.x), p.z, 1 if p.x > 0 else -1
        if p.y > -.045 or not (.015 < x < .057 and 1.625 < z < 1.670):
            continue
        h, normal, _, _ = ray(bvh=skin, x=p.x, z=z)
        if h is None or abs(p.y-h.y) > .0028:
            continue
        if malar:
            w = window(x=x, lo=.040, hi=.054, ramp=.0032)*window(x=z, lo=1.626, hi=1.643, ramp=.004)
            dy = w*clamp(val=.70*fit_plane(p=p, points=points, kd=kd), limit=.00058) if w else 0.
        elif rims.get(s):
            center = eyes[s]["center"]
            u = (p.x-center.x)/step
            ix = min(rims[s], key=lambda j: abs(j-u))
            lo, hi = (center.z+v*step for v in rims[s][ix])
            end = max(0., 1.-abs(ix-u)/6.)
            upper = window(x=z-hi, lo=-.00035, hi=.0048, ramp=.0017)
            lower = window(x=lo-z, lo=-.00030, hi=.0051, ramp=.0019)
            medial = window(x=x, lo=.0175, hi=.0235, ramp=.0018)*window(x=z, lo=1.649, hi=1.662, ramp=.0032)
            facing = abs(normal.dot(Vector((s*.530, -.848, 0))))
            shoulder = end*(.00034*upper+.00031*lower)
            dy = -max(shoulder, .00030*medial*(1.-.55*facing))
            if upper or lower or medial:
                dy += max(end*max(upper, lower), medial)*clamp(val=.22*fit_plane(p=p, points=points, kd=kd), limit=.00010)
            globe = ray(bvh=eyes[s]["bvh"], x=p.x, z=z)[0]
            if globe is not None:
                gap = p.y-globe.y
                if gap >= 0.:
                    dy = max(dy, -max(0., gap-.00015))
                else:
                    dy = min(dy, max(0., -gap-.00013))
        else:
            continue
        if abs(dy) > .000003:
            out[i] = Vector((0, dy, 0))
    return out

def retains(*, before, after):
    for v, sides in before.items():
        for s, b in sides.items():
            a = after[v][s]
            far = views[v].x*s > .30
            if a["island_samples"] > b["island_samples"] or a["area_mm2"] < b["area_mm2"]-1.75:
                return False
            if far and a["area_mm2"] < min(90., b["area_mm2"]):
                return False
            if v == "front" and abs(a["width_mm"]-b["width_mm"]) > .5:
                return False
            if b["iris_mm2"] is not None and a["iris_mm2"] < b["iris_mm2"]-.75:
                return False
    return True

def elective(*, name, current, measured_scans, malar):
    offsets = controls(skin=tree(snap=current), scans=measured_scans, malar=malar)
    if not offsets:
        return current, dict(strength=0., controls=0)
    key = new_key(name=name, offsets=offsets)
    for gain in (1., .55, .25):
        trial = sample(key=key, strength=gain)
        q = topology(first=current, after=trial)
        if (q["match"] and q["minimum_relative_area"] >= .76 and not q["flipped"] and
            not q["new_nonadjacent_overlap_pairs"] and pinned_delta(first=original, after=trial) < 2e-6 and
            retains(before=measured_scans, after=sight(skin=tree(snap=trial)))):
            return trial, dict(strength=key.value, controls=len(offsets), topology=q)
    body.shape_key_remove(key)
    return sample(), dict(strength=0., controls=len(offsets), accepted=False)

rows = """
8644,-264,-247,0 8645,-338,-316,0 8646,-424,-396,0 8647,-300,-280,0 8648,-17,-16,0 8654,-676,-663,0 8655,-896,-870,0 8656,-919,-888,0 8657,-531,-510,0 8658,-16,-15,0
8665,-426,-464,0 8666,-895,-979,0 8667,-842,-921,0 8668,-546,-597,0 8669,-28,-31,0 8676,-37,-40,0 8677,-53,-58,0 8902,-132,-127,0 9009,0,-718,0 9060,0,-45,0
9066,0,-691,0 9067,0,-1456,0 9098,0,-336,0 9159,0,-2063,0 9426,0,-82,0 9943,0,-28,0 9944,-452,-461,0 9945,0,-120,0 9948,0,-209,0 9950,-271,-291,0
9961,-118,-112,0 9968,-498,-501,0 10002,274,-256,0 10003,322,-301,0 10004,417,-390,0 10005,298,-278,0 10006,18,-16,0 10012,651,-637,0 10013,878,-852,0 10014,919,-887,0
10015,536,-514,0 10016,16,-16,0 10023,442,-481,0 10024,896,-980,0 10025,848,-928,0 10026,556,-608,0 10027,30,-32,0 10034,34,-38,0 10035,55,-60,0 10260,111,-107,0
10367,0,-700,0 10418,0,-40,0 10424,0,-675,0 10425,0,-1448,0 10456,0,-331,0 10517,0,-2051,0 10784,0,-77,0 11299,0,-27,0 11300,377,-383,0 11301,0,-118,0
11304,0,-208,0 11359,0,-1534,0 11360,0,-2232,0 11361,0,-563,0 11397,0,-254,0 11399,260,-278,0 11410,96,-90,0 11417,423,-425,0
"""
offsets = {}
for row in rows.split():
    i, dx, dy, dz = map(int, row.split(","))
    offsets[i] = Vector((dx, dy, dz))*1e-6
original = sample()
native = posed_source()
assert len(offsets) == 68 and max(offsets) < len(native)
assert sum(abs(native[i].x)<.037 and native[i].y<-.040 and 1.633<native[i].z<1.690 for i in offsets) >= 62
eyes = eye_surfaces()
primary = new_key(name="C106_MedialCanopy_NasalRoot", offsets=offsets)
measured = sample(key=primary)
measured_scans = sight(skin=tree(snap=measured))
current, lid_report = elective(name="C106_OrbitalReturn", current=measured, measured_scans=measured_scans, malar=False)
final, cheek_report = elective(name="C106_MalarFairing", current=current, measured_scans=measured_scans, malar=True)
body.active_shape_key_index = body.data.shape_keys.key_blocks.find(primary.name)
assert sorted(o.name for o in scene.objects if o.type == "MESH") == inventory
assert all((k.value, k.mute, k.relative_key.name) == original_keys[k.name]
           for k in body.data.shape_keys.key_blocks if k.name in original_keys)
def root_profile(*, snap):
    bvh = tree(snap=snap)
    return {str(z): None if p is None else round(p.y*1000, 3)
            for z in (1652, 1660, 1672)
            for p in [ray(bvh=bvh, x=0., z=z*.001)[0]]}
assert pinned_delta(first=original, after=final) < 2e-6
print(json.dumps(dict(stage="Facial structure", key_values={k.name:k.value for k in body.data.shape_keys.key_blocks},
                      prescribed_controls=len(offsets), lid=lid_report, cheek=cheek_report,
                      measured_topology=topology(first=original, after=measured),
                      final_topology=topology(first=original, after=final),
                      pinned_world_delta_m=pinned_delta(first=original, after=final),
                      root_y_mm=dict(before=root_profile(snap=original), after=root_profile(snap=final)),
                      aperture_sample_mm=.5, measured_apertures=summary(scans=measured_scans),
                      final_apertures=summary(scans=sight(skin=tree(snap=final), inspection=True)),
                      review_status="Geometry probed; fixed renders and independent visual review pending harness.")))