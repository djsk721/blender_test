from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
bpy.context.view_layer.update()
keys = body.data.shape_keys
assert keys and keys.use_relative and not body.show_only_shape_key
assert body.vertex_groups.get("ANAT_Head") is not None

def snapshot(*, obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    try:
        return [(ev.matrix_world @ v.co) * 1000.0 for v in mesh.vertices], [tuple(p.vertices) for p in mesh.polygons]
    finally:
        ev.to_mesh_clear()

def mm(*, point):
    return [round(float(c), 5) for c in point] if point is not None else None

p, polys = snapshot(obj=body)
assert len(p) == len(body.data.vertices) and polys == [tuple(f.vertices) for f in body.data.polygons]
facepolys = [f for f in polys if max(p[i].z for i in f) > 1525]
eye_v, eye_f, eye_names = [], [], []
for obj in col_export.all_objects:
    n = obj.name.lower()
    if obj.type != "MESH" or obj.hide_render or any(k in n for k in ("lid", "lash", "brow", "socket", "cornea")):
        continue
    if not (n.startswith(("sm_eye", "sm_iris", "sm_sclera", "sm_pupil")) or "eyeball" in n):
        continue
    v, f = snapshot(obj=obj)
    if not f or not all(abs(q.x) < 81 and -110 < q.y < 10 and 1605 < q.z < 1705 for q in v):
        continue
    eye_f.extend(tuple(i + len(eye_v) for i in t) for t in f)
    eye_v.extend(v)
    eye_names.append(obj.name)
assert eye_f, "No detached checkpoint eye surfaces found"
eyes = BVHTree.FromPolygons(eye_v, eye_f)
rest = BVHTree.FromPolygons(p, facepolys)

def ramp(*, v, lo, hi):
    t = max(0.0, min(1.0, (v - lo) / (hi - lo)))
    return t * t * (3.0 - 2.0 * t)

def window(*, v, lo, a, b, hi):
    return ramp(v=v, lo=lo, hi=a) * (1.0 - ramp(v=v, lo=b, hi=hi))

def bell(*, q):
    return max(0.0, 1.0 - q * q)**2

def support(*, point):
    x0, y, z = point
    x, s = abs(x0), 1 if x0 >= 0 else -1
    lift = 3.18 * ramp(v=z, lo=1549, hi=1560) * (1-.27*ramp(v=z, lo=1565, hi=1575)) * (1-ramp(v=z, lo=1570, hi=1588))
    jaw = lift * window(v=x, lo=30, a=41, b=66, hi=74)
    jaw *= (.57*window(v=y, lo=-47, a=-28, b=-9, hi=20) + .43*window(v=y, lo=-32, a=-15, b=-8, hi=9))
    under = 1.12 * bell(q=(z-1549.5-.08*(y+15))/9.3) * bell(q=(y+16)/21) * bell(q=(x-43)/17)
    cheek = 1.06 * window(v=x, lo=46, a=55, b=65, hi=75) * window(v=y, lo=-48, a=-34, b=-16, hi=1)
    cheek *= window(v=z, lo=1586, a=1601, b=1615, hi=1631)
    plane = Vector((s*(jaw-under-.88*cheek), .20*jaw+.22*under+.38*cheek, .29*under))
    upper = .92 * window(v=x, lo=3.3, a=6.2, b=10.5, hi=16.5) * window(v=z, lo=1583.8, a=1586.5, b=1588.1, hi=1591.5)
    lower = .63 * (1-ramp(v=x, lo=11, hi=23)) * window(v=z, lo=1572.6, a=1576.2, b=1578.4, hi=1580.5)
    lip = Vector((0, -(upper+lower)*(1-ramp(v=y, lo=-81, hi=-74.5)), 0))
    return plane, lip

def orbital(*, point):
    x0, y, z = point
    x, s = abs(x0), 1 if x0 >= 0 else -1
    t = z-1655.65
    lateral = bell(q=(x-45.1+.045*t)/10.4) * bell(q=(y+51.5-.78*(x-45.1))/9.4)
    lateral *= window(v=z, lo=1643.2, a=1652.8, b=1658.4, hi=1668.7)
    nasal = bell(q=(x-21.1)/7.9) * bell(q=(y+53.1+.49*(x-21.1))/9.5) * bell(q=(z-1652.9)/10.3)
    hood = window(v=x, lo=19.5, a=26, b=34, hi=41) * bell(q=(y+57.8-.34*(x-31))/9.6)
    hood *= window(v=z, lo=1654.9, a=1659.5, b=1663.1, hi=1670.3)
    tangent = Vector((-1.19*s, -1.33, 0))
    if lateral > .04:
        loc, _, _, dist = eyes.find_nearest(point)
        if loc is not None and .7 < dist < 9.5:
            v = loc-point
            v.z *= .18
            if v.length > .001 and v.normalized().dot(tangent.normalized()) > .81:
                tangent = tangent.lerp(v.normalized()*tangent.length, .24)
    return tangent*lateral, Vector((.98*s,-.96,.075))*nasal, Vector((.46*s,-1.23,-.15))*hood

adj, ef = {}, {}
for j, f in enumerate(facepolys):
    for a, b in zip(f, f[1:]+f[:1]):
        adj.setdefault(a, set()).add(b)
        adj.setdefault(b, set()).add(a)
        ef.setdefault(tuple(sorted((a,b))), []).append(j)

fields = {"mandible_malar": {}, "vermilion": {}, "lateral": {}, "medial": {}, "hood": {}}
for i, q in enumerate(p):
    if not (1538 < q.z < 1671 and q.y < 20 and abs(q.x) < 80):
        continue
    values = support(point=q) + orbital(point=q)
    for name, value in zip(fields, values):
        if value.length > 1e-5:
            fields[name][i] = value

zero = Vector((0,0,0))
orbit_names = ("lateral","medial","hood")
for name in orbit_names:
    raw = fields[name]
    for _ in range(2):
        smoothed = {}
        for i, d in raw.items():
            wsum, avg = 0.0, Vector((0,0,0))
            for j in adj.get(i, ()):
                w = 1.0/max(1.25, (p[i]-p[j]).length)
                avg += raw.get(j, zero)*w
                wsum += w
            smoothed[i] = d.lerp(avg/wsum, .21) if wsum else d
        raw = smoothed
    fields[name] = raw

orbital_ids = set().union(*(fields[n] for n in orbit_names))
edges = {e:f for e,f in ef.items() if len(f)==2 and any(i in orbital_ids for i in e)}
face_ids = set(j for f in edges.values() for j in f)
def normal(*, coords, f):
    a = coords[f[0]]
    return sum(((coords[f[k]]-a).cross(coords[f[k+1]]-a) for k in range(1,len(f)-1)), Vector((0,0,0))).normalized()

def folds(*, coords):
    normals = {j:normal(coords=coords, f=facepolys[j]) for j in face_ids}
    return {e:math.degrees(math.acos(max(-1.,min(1.,normals[f[0]].dot(normals[f[1]]))))) for e,f in edges.items()}

initial_folds = folds(coords=p)
def sculpt(*, settings):
    local = {}
    for name, field in fields.items():
        gain = settings.get(name, 1.0)
        for i, d in field.items():
            v = d*gain
            if name in orbit_names:
                v.x *= settings["x_gain"]
            local[i] = local.get(i, zero)+v
    for _ in range(5):
        coords = [q+local[i] if i in local else q for i,q in enumerate(p)]
        angles = folds(coords=coords)
        bad = [e for e,a in angles.items() if a > max(99.0, initial_folds[e]+.12)]
        if not bad:
            return local, coords
        trim = set(i for e in bad for j in edges[e] for i in facepolys[j])
        for i in trim & orbital_ids:
            local[i] *= .72
    return local, [q+local[i] if i in local else q for i,q in enumerate(p)]

target = Vector((.01372396946,8.266426623,1640.435379744))
views = {"front":{"offset":(0,-906.681132317,4.317529202),"kind":"front","side":0}}
for s, tag in ((1,"L"),(-1,"R")):
    views["turn_"+tag] = {"offset":(s*598.409547329,-670.944037914,8.635058403),"kind":"turn","side":s}
    views["profile_"+tag] = {"offset":(s*906.681132317,0,4.317529202),"kind":"profile","side":s}

def camera_rays(*, specs, step):
    result = {}
    for label, spec in specs.items():
        cam = spec["origin"] if "origin" in spec else target + Vector(spec["offset"])
        fwd = spec.get("forward", (target-cam).normalized())
        right = spec.get("right", fwd.cross(Vector((0,0,1))).normalized())
        up = right.cross(fwd).normalized()
        kind, side = spec["kind"], spec["side"]
        for s, tag in ((1,"L"),(-1,"R")):
            if kind=="profile" and s!=side:
                continue
            rows, w, h = [], (20 if kind!="profile" else 15), (10.5 if kind=="front" else 11.5)
            nx, ny = int(2*w/step), int(2*h/step)
            anchor = Vector((s*32,-57,1656))
            for j in range(ny):
                for i in range(nx):
                    ray = (anchor+right*((i+.5)*step-w)+up*((j+.5)*step-h)-cam).normalized()
                    loc, _, _, dist = eyes.ray_cast(cam, ray, 1250)
                    e = dist if loc is not None and loc.x*s>4 else None
                    rows.append((ray, e, loc if e is not None else None))
            result[label+"_"+tag] = {"camera":cam,"rows":rows,"nx":nx,"ny":ny,"kind":kind,"side":s,"far":s!=side,"step":step}
    return result

def scan(*, tree, rays):
    out = {}
    for label, data in rays.items():
        cam, rows, nx, ny = (data[k] for k in ("camera","rows","nx","ny"))
        area, central, top, shown, skin = 0, 0, 0, [], []
        for ray, e, el in rows:
            sk, _, face, d = tree.ray_cast(cam, ray, 1250)
            seen = e is not None and (sk is None or e < d)
            shown.append(seen)
            skin.append((sk, d, face))
            if seen:
                area += 1
                central += int(26 < abs(el.x) < 38 and 1652 < el.z < 1660)
                top += int(abs(el.x)>24 and 1657.8<el.z<1665)
        count, peak, loss, pair = 0, 0.0, 0.0, None
        for i, seen in enumerate(shown):
            if not seen:
                continue
            el, e = rows[i][2], rows[i][1]
            for j in (i-1 if i%nx else -1, i+1 if i%nx<nx-1 else -1, i-nx, i+nx):
                if not 0<=j<nx*ny or shown[j] or skin[j][0] is None:
                    continue
                sk, d, face = skin[j]
                if sk.x*data["side"]<0 or not 1644<sk.z<1668:
                    continue
                if data["kind"]=="turn" and (not (37<abs(sk.x)<52 and abs(el.x)>35) if data["far"] else not (15<abs(sk.x)<29 and abs(el.x)<30)):
                    continue
                if data["kind"]=="profile" and not (22<abs(sk.x)<45 and sk.z>1656.5):
                    continue
                jump = d-e
                count += int(jump>2)
                loss += max(0., jump-1.3)**2
                if jump>peak:
                    peak, pair = jump, {"eye":mm(point=el),"skin":mm(point=sk),"source_face":list(facepolys[face])}
        unit = data["step"]**2
        out[label] = {"area_mm2":area*unit,"central_mm2":central*unit,"upper_mm2":top*unit,"jumps_over_2mm":count,
                      "peak_mm":peak,"worst_pair_mm":pair,"jump_cost":loss*data["step"]}
    return out

def aperture_ok(*, prior, new):
    return all(abs(new[k]["area_mm2"]-v["area_mm2"])<=max(.35,.03*v["area_mm2"])
               and new[k]["central_mm2"]>=v["central_mm2"]-max(.3,.015*v["central_mm2"]) for k,v in prior.items() if k.startswith("front"))

def merit(*, prior, new):
    score = 0.0
    for k,b in prior.items():
        a = new[k]
        if k.startswith("front"):
            score += 1.5*abs(a["area_mm2"]-b["area_mm2"])/max(1,b["area_mm2"])
        elif k.startswith("turn"):
            score += .48*a["jump_cost"]/max(4,b["jump_cost"]) + .24*a["peak_mm"]/max(2,b["peak_mm"])
            score += 1.8*abs(a["area_mm2"]-b["area_mm2"])/max(5,b["area_mm2"])
        else:
            score += .18*a["upper_mm2"]/max(2,b["upper_mm2"]) + .6*max(0,.55*b["area_mm2"]-a["area_mm2"])/max(1,b["area_mm2"])
    return score

coarse = camera_rays(specs=views, step=.46)
old = scan(tree=rest, rays=coarse)
candidates = [
    {"lateral":1.12,"medial":1.0,"hood":.90,"x_gain":1.0},
    {"lateral":1.26,"medial":.78,"hood":1.13,"x_gain":.64},
    {"lateral":.91,"medial":1.19,"hood":1.25,"x_gain":.80},
    {"lateral":1.07,"medial":.65,"hood":.86,"x_gain":.33},
    {"lateral":.69,"medial":.62,"hood":.68,"x_gain":.70},
    {"lateral":.48,"medial":.45,"hood":.45,"x_gain":.4}]
ranked = []
for c in candidates:
    d, pts = sculpt(settings=c)
    tree = BVHTree.FromPolygons(pts,facepolys)
    test = scan(tree=tree,rays=coarse)
    ranked.append((merit(prior=old,new=test)+(.0 if aperture_ok(prior=old,new=test) else .65), c, d, pts))
fine_front = camera_rays(specs={"front":views["front"]},step=.235)
front_before = scan(tree=rest,rays=fine_front)
ranked.sort(key=lambda entry:entry[0])
chosen, delta, preview = ranked[-1][1:]
for _, c, d, pts in ranked:
    result = scan(tree=BVHTree.FromPolygons(pts,facepolys),rays=fine_front)
    if aperture_ok(prior=front_before,new=result):
        chosen, delta, preview = c, d, pts
        break

active = body.active_shape_key_index
old_key_state = [(k.name,k.relative_key.name,k.value,k.mute) for k in keys.key_blocks]
key = body.shape_key_add(name="P02_C085_OrbitalWrap_MandibularPlanes", from_mix=False)
key.relative_key = keys.reference_key
key.slider_min, key.slider_max = 0.0, 1.0
inv = body.matrix_world.to_3x3().inverted()
for i, v in enumerate(key.data):
    v.co = key.relative_key.data[i].co + inv @ (delta.get(i,zero)*.001)
key.value = 1.0
body.active_shape_key_index = active
bpy.context.view_layer.update()
after, newpolys = snapshot(obj=body)
assert newpolys == polys and old_key_state == [(k.name,k.relative_key.name,k.value,k.mute) for k in list(keys.key_blocks)[:-1]]
outside = max(((a-b).length for i,(a,b) in enumerate(zip(after,p)) if i not in delta), default=0.)
assert outside < .012, f"Unexpected outside-sculpt motion: {outside} mm"
final_tree = BVHTree.FromPolygons(after,facepolys)
for cam in scene.objects:
    label = cam.name.lower()
    if cam.type!="CAMERA" or cam.data.type!="PERSP" or not any(k in label for k in ("face","portrait","head")):
        continue
    origin, quat = cam.matrix_world.translation*1000, cam.matrix_world.to_quaternion()
    fwd = quat @ Vector((0,0,-1))
    if 300 < (target-origin).length < 2200 and (target-origin).normalized().dot(fwd)>.95:
        kind = "profile" if abs(fwd.x)>.90 else "turn" if abs(fwd.x)>.18 else "front"
        views[cam.name] = {"origin":origin,"forward":fwd,"right":quat @ Vector((1,0,0)),"kind":kind,"side":1 if origin.x>0 else -1}
rays = camera_rays(specs=views,step=.235)
before_opt, after_opt = scan(tree=rest,rays=rays), scan(tree=final_tree,rays=rays)

def sections(*, tree):
    jaw = {f"{s}:{y}:{z}":mm(point=tree.ray_cast(Vector((s*109,y,z)),Vector((-s,0,0)),109)[0])
           for s in (-1,1) for y in (-30,-20,-10,0) for z in (1548,1553,1558,1563,1568,1573,1578,1588)}
    center = {str(z):mm(point=tree.ray_cast(Vector((0,-150,z)),Vector((0,1,0)),220)[0]) for z in (1540,1576,1582,1587,1640,1660)}
    return {"jaw_xyz_mm":jaw,"sagittal_xyz_mm":center}

controls = {}
for name, field in fields.items():
    ids = sorted(field,key=lambda i:field[i].length,reverse=True)[:3]
    controls[name] = [{"index":i,"before":mm(point=p[i]),"after":mm(point=after[i])} for i in ids]
moved = [(a-b).length for a,b in zip(after,p)]
final_folds = folds(coords=after)
ref_ids = {11506,11503,11793,11796,8891,8886,8885,10127,11800,8878,8877,9910,11569,11856,11565,11859,11702,11697,10677,11701,10359,10363,9406,11885,11881,11594,9004,11294,9718}
tracked = {e for e in edges if all(i in ref_ids for i in e)}
print(json.dumps({"phase":PHASE,"key":key.name,"eyes_unchanged":eye_names,"settings":chosen,
 "moved_controls":sum(v>.007 for v in moved),"max_delta_mm":max(moved),"outside_delta_mm":outside,"sample_controls_xyz_mm":controls,
 "aperture_within_tolerance":aperture_ok(prior=front_before,new={k:v for k,v in after_opt.items() if k in front_before}),
 "optics_before":before_opt,"optics_after":after_opt,"sections_before":sections(tree=rest),"sections_after":sections(tree=final_tree),
 "tracked_orbital_folds_deg":[{"edge":list(e),"before":initial_folds[e],"after":final_folds[e]} for e in sorted(tracked)],
 "new_or_worsened_folds_over_100":sum(a>100 and a>initial_folds[e]+.12 for e,a in final_folds.items())}, separators=(",",":")))