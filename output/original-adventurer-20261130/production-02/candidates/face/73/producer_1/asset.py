from array import array
from hashlib import blake2b
from heapq import heappop, heappush
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

body = scene.objects["SM_BaseBody"]
bpy.context.view_layer.update()
mesh = body.data
keys = mesh.shape_keys
assert keys is not None and keys.use_relative and body.vertex_groups.get("ANAT_Head")
assert not keys.key_blocks.get("P2_OrbitalCheek_Bridge")
faces = [tuple(p.vertices) for p in mesh.polygons]
edges = [tuple(sorted(e.vertices)) for e in mesh.edges]
n = len(mesh.vertices)
adj = [[] for _ in range(n)]
incident = [[] for _ in range(n)]
hinges = {}
for fi, f in enumerate(faces):
    for j, i in enumerate(f):
        incident[i].append(fi)
        hinges.setdefault(tuple(sorted((f[j - 1], i))), []).append(fi)
for i, j in edges:
    adj[i].append(j)
    adj[j].append(i)

def digest(data, prop, stride):
    buf = array("f", [0.0]) * (stride * len(data))
    data.foreach_get(prop, buf)
    return blake2b(buf, digest_size=16).hexdigest()

def uvs(obj):
    return [(layer.name, digest(layer.data, "uv", 2)) for layer in obj.data.uv_layers]

def key_state(obj, names):
    blocks = obj.data.shape_keys.key_blocks if obj.data.shape_keys else {}
    return tuple((name, blocks[name].value, blocks[name].mute, blocks[name].vertex_group,
                  blocks[name].relative_key.name, digest(blocks[name].data, "co", 3)) for name in names)

def snapshot(obj):
    e = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    tmp = e.to_mesh()
    try:
        return [e.matrix_world @ v.co for v in tmp.vertices], [tuple(p.vertices) for p in tmp.polygons]
    finally:
        e.to_mesh_clear()

inventory = sorted(o.name for o in scene.objects if o.type == "MESH")
eyes = [scene.objects[name] for name in inventory
        if name.startswith("SM_") and any(t in name.lower() for t in ("eye", "ocular", "sclera", "globe", "iris", "pupil", "cornea"))
        and not any(t in name.lower() for t in ("lid", "lash", "brow", "tear", "rim", "carunc", "socket"))]
eye_saved = {}
ev, ef = [], []
for obj in eyes:
    v, f = snapshot(obj=obj)
    names = tuple(k.name for k in obj.data.shape_keys.key_blocks) if obj.data.shape_keys else ()
    eye_saved[obj.name] = (v, f, uvs(obj=obj), names, key_state(obj=obj, names=names))
    ef.extend(tuple(i + len(ev) for i in p) for p in f)
    ev.extend(v)
ocular = BVHTree.FromPolygons(ev, ef) if ef else None
old_names = tuple(k.name for k in keys.key_blocks)
old_state, old_uv = key_state(obj=body, names=old_names), uvs(obj=body)
old_world, old_faces = snapshot(obj=body)
skin = BVHTree.FromPolygons(old_world, old_faces)
mat = body.matrix_world.copy()
inverse = mat.to_3x3().inverted()
active = body.active_shape_key_index
key = body.shape_key_add(name="P2_OrbitalCheek_Bridge", from_mix=True)
pts = old_world if old_faces == faces else [mat @ v.co for v in key.data]
key.relative_key = keys.reference_key
base = [v.co.copy() for v in key.relative_key.data]
for i, p in enumerate(base):
    key.data[i].co = p
body.active_shape_key_index = active
front = Vector((0, 1, 0))

def ease(a, b, v):
    t = min(1.0, max(0.0, (v - a) / (b - a)))
    return t * t * (3.0 - 2.0 * t)

def trace(tree, x, z):
    return tree.ray_cast(Vector((x, -.32, z)), front, .40)

def optical(x, z):
    p, _, _, d = trace(tree=ocular, x=x, z=z)
    if p is None:
        return False
    _, _, _, h = trace(tree=skin, x=x, z=z)
    return h is None or d + .000015 < h

def margin(x, side):
    ax = abs(x)
    guess = 1.655 - .0056 * math.sqrt(max(0.0, 1.0 - ((ax - .032) / .017) ** 2))
    if ocular:
        for j in range(37):
            z = guess - .0028 + j * .0002
            if optical(x=side * ax, z=z) and optical(x=side * ax, z=z + .0002) and optical(x=side * ax, z=z + .0004):
                lo, hi = z - .0002, z
                for _ in range(5):
                    mid = (lo + hi) * .5
                    if optical(x=side * ax, z=mid):
                        hi = mid
                    else:
                        lo = mid
                return hi
    return guess

start, pitch, cols = .019, .00065, 46
atlas = {}
for s in (-1, 1):
    xx = [start + i * pitch for i in range(cols)]
    zz = [margin(x=x, side=s) for x in xx]
    zz = [(.5 * z + .25 * (zz[max(0, i - 1)] + zz[min(cols - 1, i + 1)])) for i, z in enumerate(zz)]
    rows = []
    for x, z in zip(xx, zz):
        hits = [trace(tree=skin, x=s * x, z=z - d)[0] for d in (.00055, .00075, .00095)]
        rows.append({"z": z, "rim_y": min((p.y for p in hits if p is not None), default=-.058)})
    atlas[s] = rows

def section(x):
    t = max(0.0, min(cols - 1.00001, (abs(x) - start) / pitch))
    j = int(t)
    a, b = atlas[1 if x >= 0 else -1][j:j + 2]
    return {name: a[name] + (b[name] - a[name]) * (t - j) for name in a}

def face_normal(f, points):
    a = points[f[0]]
    nr = Vector((0, 0, 0))
    for j in range(1, len(f) - 1):
        nr += (points[f[j]] - a).cross(points[f[j + 1]] - a)
    return nr

old_edge = (8787, 8788)
fan = {i for fi in hinges.get(old_edge, ()) for i in faces[fi]}
kd = KDTree(n)
for i, p in enumerate(pts):
    kd.insert(p, i)
kd.balance()

def reflected(i, tolerance=.001):
    p = pts[i]
    _, j, d = kd.find(Vector((-p.x, p.y, p.z)))
    return j if d <= tolerance else i

fixed = fan | {reflected(i=i, tolerance=.0007) for i in fan}
norms = [face_normal(f=f, points=pts) for f in faces]
samples, distance, queue = {}, {}, []
for i, p in enumerate(pts):
    x, y, z = p
    a = abs(x)
    if i in fixed or a >= .060 or not (1.622 < z < 1.684 and y < -.027):
        continue
    h, hn, _, _ = trace(tree=skin, x=x, z=z)
    if h is None or abs(y - h.y) >= .004:
        continue
    no = sum((norms[f] for f in incident[i]), Vector((0, 0, 0))).normalized()
    facing = ease(.08, .60, -no.y) * ease(.08, .53, -hn.y)
    if facing <= .01:
        continue
    sec = section(x=x)
    d = sec["z"] - z
    inner = ease(.0208, .026, a) * ease(.046, .0402, a)
    belt = inner * ease(.00082, .00163, d) * ease(.0105, .0049, d)
    target_y = sec["rim_y"] - .056 * max(0.0, d - .00072) - .00016 * ease(.001, .0026, d)
    fill = min(.00305, max(0.0, h.y - target_y)) * belt
    u = a + .22 * (z - 1.636)
    cheek = .00213 * ease(.0265, .038, u) * ease(.059, .049, u)
    cheek *= ease(1.623, 1.636, z) * ease(1.647, 1.637, z) * ease(.0032, .0068, d)
    bridge = .00228 * ease(.014, .0025, a) * ease(1.643, 1.6605, z) * ease(1.683, 1.664, z)
    confidence = facing * ease(.00165, .00022, abs(y - h.y))
    samples[i] = {"normal": no, "facing": facing, "depth_error": abs(y - h.y),
                  "belt": belt, "fill": fill, "cheek": cheek, "bridge": bridge}
    if confidence > .23:
        distance[i] = .00175 * (1.0 - confidence)
        heappush(queue, (distance[i], i))
while queue:
    gap, i = heappop(queue)
    if gap != distance[i]:
        continue
    for j in adj[i]:
        if j not in samples or samples[i]["normal"].dot(samples[j]["normal"]) < .46:
            continue
        d = gap + (pts[j] - pts[i]).length
        if d < min(.0041, distance.get(j, .0041)):
            distance[j] = d
            heappush(queue, (d, j))

sculpt = {}
for i, a in samples.items():
    if i not in distance:
        continue
    valid = a["facing"] * ease(.0041, .0011, distance[i]) * ease(.0038, .00055, a["depth_error"])
    neighbors = [j for j in adj[i] if j in distance and a["belt"] > .10 and samples[j]["belt"] > .10
                 and a["normal"].dot(samples[j]["normal"]) > .73]
    fill = a["fill"] if not neighbors else .89 * a["fill"] + .11 * sum(samples[j]["fill"] for j in neighbors) / len(neighbors)
    cheek, bridge = a["cheek"], a["bridge"]
    dx = max(-.29, min(.29, a["normal"].x * .44)) * cheek
    if fill + cheek + bridge > 1e-8:
        sculpt[i] = {"rim": Vector((0, -fill * valid, 0)),
                     "forms": Vector((dx, -cheek - bridge, 0)) * valid}

def fold(edge, points):
    f = hinges.get(edge, ())
    if len(f) != 2:
        return 0.0
    a, b = (face_normal(f=faces[i], points=points) for i in f)
    return math.degrees(a.angle(b)) if min(a.length, b.length) > 1e-12 else 180.0

def proposed(rim_gain, crease):
    displacement = {i: a["forms"] + a["rim"] * rim_gain for i, a in sculpt.items()}
    q = [p + displacement[i] if i in displacement else p.copy() for i, p in enumerate(pts)]
    log = []
    if crease and n > 11848:
        anchor, control = (10461, 10521), 11848
        for s in (1, -1):
            edge = anchor if s == 1 else tuple(sorted(reflected(i=i) for i in anchor))
            i = control if s == 1 else reflected(i=control)
            linked = hinges.get(edge, ())
            if i in fixed or not any(i in faces[f] for f in linked) or abs(abs(q[i].x) - .01744) > .004:
                continue
            direction = Vector((s * -.61568129, .06074712, .78565025)).normalized()
            angle, orig = fold(edge=edge, points=q), q[i].copy()
            nearby = {tuple(sorted((a, faces[f][j - 1]))) for f in incident[i] for j, a in enumerate(faces[f])}
            was = {e: fold(edge=e, points=q) for e in nearby if len(hinges.get(e, ())) == 2}
            for stroke in (.00040, .00026, .00013):
                q[i] = orig + direction * stroke
                new = fold(edge=edge, points=q)
                if angle > 65 and new < angle - .35 and all(fold(edge=e, points=q) <= max(v + 2.5, 91.0) for e, v in was.items()):
                    displacement[i] = q[i] - pts[i]
                    log.append({"edge": edge, "control": i, "before_deg": angle, "after_deg": new})
                    break
                q[i] = orig
    return displacement, log

target = Vector((.00001372396946, .008266426623, 1.640435379744))
views = {"front": (0, -.906681132317, .004317529202)}
for s in (-1, 1):
    views[f"oblique_{s:+}"] = (s * .598409547329, -.670944037914, .008635058403)
    views[f"profile_{s:+}"] = (s * .906681132317, 0, .004317529202)
rays = {}
if ocular:
    for name, off in views.items():
        offset = Vector(off)
        cam, forward = target + offset, -offset.normalized()
        right = forward.cross(Vector((0, 0, 1))).normalized() * .0002
        up = right.normalized().cross(forward).normalized() * .0002
        for s in (-1, 1):
            stride = Vector((s * .032, -.057, 1.656)) - cam
            aim = stride * (stride.length / stride.dot(forward))
            batch = []
            for j in range(-63, 64):
                row = aim + up * j
                for i in range(-108, 109):
                    ray = (row + right * i).normalized()
                    loc, _, _, dep = ocular.ray_cast(cam, ray, 1.2)
                    if loc is not None and s * loc.x > .010:
                        batch.append((ray, dep - .000015))
            rays[f"{name}_{s:+}"] = (cam, batch)

def exposure(tree):
    return {name: round(.04 * sum(tree.ray_cast(cam, d, limit)[0] is None for d, limit in batch), 3)
            for name, (cam, batch) in rays.items()}

def sections(tree):
    result = {}
    for s in (-1, 1):
        for x in (.029, .032, .038):
            result[f"{1000*s*x:+.0f}"] = {f"{z:.1f}": round(p.y * 1000, 3) if p is not None else None
                for z in (1649.4, 1648.6, 1647.8, 1647.0, 1646.2, 1645.4, 1644.6, 1642.2, 1637.0)
                for p in [trace(tree=tree, x=s*x, z=z*.001)[0]]}
    result["bridge"] = {str(z): round(p.y * 1000, 3) if p is not None else None
        for z in (1640, 1648, 1654, 1659, 1662, 1665, 1671, 1680)
        for p in [trace(tree=tree, x=0.0, z=z*.001)[0]]}
    return result

before_area = exposure(tree=skin)
prev = set()
trials = []
for rim_gain, crease in ((1.0, True), (1.0, False), (.78, False), (.50, False)):
    delta, seams = proposed(rim_gain=rim_gain, crease=crease)
    for i in prev | delta.keys():
        key.data[i].co = base[i] + inverse @ delta[i] if i in delta else base[i]
    prev = set(delta)
    key.value = 1.0
    bpy.context.view_layer.update()
    world, polygons = snapshot(obj=body)
    assert polygons == old_faces and len(world) == len(old_world)
    after = BVHTree.FromPolygons(world, polygons)
    after_area = exposure(tree=after)
    acceptable = all(abs(after_area[k] - a) <= max(.64, .018 * a) for k, a in before_area.items())
    trials.append({"rim_gain": rim_gain, "seam_count": len(seams), "apertures_within_tolerance": acceptable})
    if acceptable:
        break

outside = max(((p - q).length for p, q in zip(old_world, world)
               if not (abs(p.x) < .063 and 1.619 < p.z < 1.686 and p.y < -.024)), default=0.0)
assert outside <= .000002 and tuple(k.name for k in keys.key_blocks) == old_names + (key.name,)
assert key_state(obj=body, names=old_names) == old_state and uvs(obj=body) == old_uv
assert inventory == sorted(o.name for o in scene.objects if o.type == "MESH")
for obj in eyes:
    v, f, uv, names, state = eye_saved[obj.name]
    w, g = snapshot(obj=obj)
    assert f == g and len(v) == len(w) and all((p - q).length <= 1e-8 for p, q in zip(v, w))
    assert uv == uvs(obj=obj) and state == key_state(obj=obj, names=names)
invalid = sum(len(hinges.get(e, ())) != 2 or (pts[e[0]] - pts[e[1]]).length <= 1e-9 for e in edges)
assert faces == [tuple(p.vertices) for p in mesh.polygons] and not invalid
post_pts = world if old_faces == faces else [p + delta[i] if i in delta else p for i, p in enumerate(pts)]
assert fold(edge=old_edge, points=post_pts) <= fold(edge=old_edge, points=pts) + .15
LANDMARKS = {"eye_R": (-.032, -.057, 1.656), "eye_L": (.032, -.057, 1.656), "bridge": (0.0, -.076, 1.662)}
print(json.dumps({"phase": PHASE, "shape_key": key.name, "retained_keys": len(old_names),
    "source": {"vertices": n, "faces": len(faces), "triangles": sum(len(f)-2 for f in faces), "invalid_edges": invalid},
    "evaluated_body_triangles": sum(len(f)-2 for f in polygons), "outside_mask_max_mm": outside*1000,
    "optic_meshes_verified": [o.name for o in eyes], "fit_trials": trials, "outer_seams": seams,
    "verified_inner_edge_deg": [fold(edge=old_edge, points=p) for p in (pts, post_pts)],
    "section_z_to_y_mm": {"before": sections(tree=skin), "after": sections(tree=after)},
    "eye_exposure_mm2": {"before": before_area, "after": after_area, "pitch_mm": .20},
    "framing_changed": False, "visual_review_pending": True}))