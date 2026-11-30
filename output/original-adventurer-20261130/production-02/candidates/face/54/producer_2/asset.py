from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

X, Y, Z = (Vector(v) for v in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))
sides = ("L", "R")
body = bpy.data.objects["SM_BaseBody"]
hair = bpy.data.objects["SM_Hair_CroppedScalp"]
eyes = {s: bpy.data.objects[f"SM_Eye_Seated_{s}"] for s in sides}
ears = {s: bpy.data.objects[f"SM_Ear_ConchaHelix_{s}"] for s in sides}

def stats(tree, src, center, view, probe=None):
    h = .00052
    u, v, out = view["u"], view["v"], view["out"]
    nx, nz = [math.ceil((max(abs((p-center).dot(a)) for p in src["p"])+.002)/h) for a in (u, v)]
    hits, gaps, pairs, local = {}, [], [], []
    for i in range(-nx, nx+1):
        for j in range(-nz, nz+1):
            origin = center+u*(i*h)+v*(j*h)+out*.24
            e = src["tree"].ray_cast(origin, -out, .42)[3]
            b = tree.ray_cast(origin, -out, .42)[3]
            hits[i, j] = dict(optic=e, skin=b, visible=e is not None and (b is None or e < b))
    for (i, j), q in hits.items():
        if not q["visible"]: continue
        for di, dj in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            n = hits.get((i+di, j+dj))
            if not n or n["visible"] or n["skin"] is None: continue
            gap = 1000*abs(n["skin"]-q["optic"])
            gaps.append(gap)
            if n["optic"] is not None: pairs.append(1000*abs(n["skin"]-n["optic"]))
            if probe is not None and math.hypot((probe-center).dot(u)-i*h, (probe-center).dot(v)-j*h)<.0038: local.append(gap)
    def p90(values): return sorted(values)[int(.9*(len(values)-1))] if values else None
    return dict(area=sum(q["visible"] for q in hits.values())*h*h*1e6, p90=p90(values=gaps), peak=max(gaps, default=None), over2=sum(g>2 for g in gaps), paired_p90=p90(values=pairs), paired_count=len(pairs), probe_p90=p90(values=local), probe_count=len(local))

def clamp(x, a=0., b=1.): return max(a, min(b, x))

def ramp(x, a, b):
    t = clamp(x=(x-a)/(b-a))
    return t*t*(3-2*t)

def bell(x, c, r): return (1-min(1., ((x-c)/r)**2))**3

def snapshot(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    p = [ev.matrix_world @ w.co for w in me.vertices]
    f = [tuple(poly.vertices) for poly in me.polygons]
    ev.to_mesh_clear()
    return dict(p=p, f=f, tree=BVHTree.FromPolygons(p, f))

def front(tree, x, z): return tree.ray_cast(Vector((x, -.24, z)), Y, .39)

def mid(src):
    return Vector(tuple(.5*(min(p[k] for p in src["p"])+max(p[k] for p in src["p"])) for k in range(3)))

def local_points(obj, src):
    me = obj.data
    if len(src["p"])==len(me.vertices) and src["f"]==[tuple(f.vertices) for f in me.polygons]: return src["p"]
    keys = me.shape_keys
    if not keys or not keys.use_relative: return [obj.matrix_world @ v.co for v in me.vertices]
    blocks = [(k, obj.vertex_groups.get(k.vertex_group)) for k in keys.key_blocks if k != keys.reference_key and k.value and not k.mute]
    points = []
    for v in me.vertices:
        p = keys.reference_key.data[v.index].co.copy()
        weights = {g.group:g.weight for g in v.groups}
        for k, group in blocks:
            w = 1. if not k.vertex_group else weights.get(group.index, 0.) if group is not None else 0.
            p += (k.data[v.index].co-k.relative_key.data[v.index].co)*(k.value*w)
        points.append(obj.matrix_world @ p)
    return points

def keywriter(obj, name):
    if not obj.data.shape_keys: obj.shape_key_add(name="Basis", from_mix=False)
    key = obj.data.shape_keys.key_blocks.get(name) or obj.shape_key_add(name=name, from_mix=False)
    inv = obj.matrix_world.to_3x3().inverted()
    def write(deltas):
        ref = key.relative_key.data
        for i, d in enumerate(deltas): key.data[i].co = ref[i].co+inv @ d
        key.value = 1.
    return write

def rebuild(obj):
    name, cols = obj.name, list(obj.users_collection)
    new = obj.copy()
    new.data = obj.data.copy()
    bt.remove_object_if_exists(name=name)
    new.name = name
    for c in cols: c.objects.link(new)
    if col_export not in cols: bt.link_to_collection(obj=new, col=col_export)
    return new

def axes(deg):
    a = math.radians(deg)
    return dict(u=Vector((math.cos(a), math.sin(a), 0)), v=Z, out=Vector((math.sin(a), -math.cos(a), 0)))

bpy.context.view_layer.update()
base, cap = snapshot(obj=body), snapshot(obj=hair)
P = local_points(obj=body, src=base)
opt = {s:snapshot(obj=eyes[s]) for s in sides}
earbase = {s:snapshot(obj=ears[s]) for s in sides}
centers = {s:mid(src=opt[s]) for s in sides}
core = {str(a):axes(deg=a) for a in (0, -38, 38)}
views = {**core, **{str(a):axes(deg=a) for a in (-90, 90)}}
for o in scene.objects:
    if o.type=="CAMERA" and o.data.type=="ORTHO" and (o.data.ortho_scale<.65 or "face" in o.name.lower()):
        q = o.matrix_world.to_quaternion()
        views[o.name] = dict(u=q@X, v=q@Y, out=q@Z)

def measure(tree, optics, angles):
    return {f"{a}/{s}":stats(tree=tree, src=optics[s], center=centers[s], view=view, probe=Vector((-.04048, -.05552, 1.65505)) if a=="38" and s=="R" else None) for a, view in angles.items() for s in sides}

def rim(src, c):
    h, hits, rows = .00048, {}, []
    for i in range(-57, 58):
        for j in range(-32, 33):
            x, z = c.x+i*h, c.z+j*h
            p, n, _, t = front(tree=src["tree"], x=x, z=z)
            if t is None: continue
            b = front(tree=base["tree"], x=x, z=z)[3]
            if b is None or t<b+.000003: hits[i, j] = dict(p=p, n=n)
    disk = [(i, j) for i in range(-3, 4) for j in range(-3, 4) if i*i+j*j<=10]
    for (i, j), q in hits.items():
        if all((i+a, j+b) in hits for a, b in ((-1, 0), (1, 0), (0, -1), (0, 1))): continue
        u = sum((Vector((a, b)) for a, b in disk if (i+a, j+b) not in hits), Vector((0, 0)))
        if not u.length: continue
        u.normalize()
        p, n = q["p"], q["n"]
        if n.dot(p-c)<0: n = -n
        l = .0075+.0025*abs(u.y)
        end = front(tree=base["tree"], x=p.x+l*u.x, z=p.z+l*u.y)[0]
        if end is not None: rows.append(dict(p=p, u=u, n=n, end=end.y, reach=l))
    kd = KDTree(max(1, len(rows)))
    for i, q in enumerate(rows): kd.insert(Vector((q["p"].x, q["p"].z, 0)), i)
    kd.balance()
    return dict(rows=rows, kd=kd)

rims = {s:rim(src=opt[s], c=centers[s]) for s in sides}

def mouth_height(x):
    best, score = 1.582, -math.inf
    for j in range(43):
        z = 1.574+.00042*j
        q = [front(tree=base["tree"], x=x, z=z+d)[0] for d in (0., -.0023, .0023)]
        if any(p is None for p in q): continue
        k = min(.003, q[0].y-.5*(q[1].y+q[2].y))-.17*abs(z-1.582)
        if k>score: best, score = z, k
    return best

mouth = [mouth_height(x=.003*i) for i in range(-9, 10)]
mouth = [sum(mouth[max(0, i-2):i+3])/len(mouth[max(0, i-2):i+3]) for i in range(19)]
face, orbit = [], {}
for i, p in enumerate(P):
    x, y, z = p
    a, d = abs(x), Vector((0, 0, 0))
    if 1.545<z<1.677 and y<-.020:
        j = clamp(x=x/.003+9, a=0., b=17.999)
        seam = mouth[int(j)]*(1-j%1)+mouth[int(j)+1]*(j%1)
        fade, bow, lip = 1-ramp(y, -.046, -.020), bell(a, .008, .009), 1-ramp(a, .017, .027)
        up = bell(z-seam, .0032+.0011*bow, .0038)
        lo, crease = bell(z-seam, -.0039, .0044), bell(z-seam, -.0097, .005)
        d.y = fade*(-.0018*bell(x, 0, .012)*bell(z, 1.641, .012)+.00045*bell(x, 0, .010)*bell(z, 1.627, .005)+lip*(-(.0013+.00055*bow)*up-.00175*lo+.00155*crease))
        d.z = .0006*fade*lip*(bow-.26)*up
        cheek = bell(a, .049, .019)*bell(z, 1.606, .026)*bell(y, -.043, .041)
        turn = bell(a, .052, .019)*bell(z, 1.574, .018)*bell(y, -.022, .039)
        d.x = (-.0020*cheek+.00045*turn)*(1 if x>=0 else -1)
        d.y += .00115*cheek+.00110*turn+.00075*bell(a, .018, .014)*bell(z, 1.555, .010)*fade
    face.append(d)
    s = "L" if x>0 else "R"
    c, rset = centers[s], rims[s]
    if not rset["rows"] or abs(z-c.z)>.028 or abs(x-c.x)>.036 or y>c.y+.004: continue
    _, j, r = rset["kd"].find(Vector((x, z, 0)))
    row = rset["rows"][j]
    q, n, u, end, l = (row[k] for k in ("p", "n", "u", "end", "reach"))
    gate = 1-ramp(abs(y-q.y), .010, .021)
    if r>.014 or not gate: continue
    w = (x-q.x)*u.x+(z-q.z)*u.y
    t = clamp(x=w/l)
    slope = clamp(x=-(n.x*u.x+n.z*u.y)/min(-.18, n.y), a=-1., b=1.4)
    slope = math.copysign(min(abs(slope), 2.6*abs(end-q.y)/l), slope) if slope*(end-q.y)>0 else 0.
    section = q.y-.00012+(end-q.y+.00012)*t*t*(3-2*t)+l*slope*t*(1-t)**2
    support = ramp(w, -.0022, .0003)*(1-ramp(w, .0045, l))*gate
    under = ramp(-u.y, .06, .72)*bell(w, .0033, .0041)*support
    wall = bell(a, .04662, .011)*bell(z, 1.65511, .009)*ramp(y-q.y, .0004, .0045)*ramp(w, -.0005, .003)*gate
    near = front(tree=opt[s]["tree"], x=x, z=z)[0]
    limit = near.y-y-.00007 if near is not None and y<near.y-.00007 and w>.0005 else math.inf
    orbit[i] = dict(section=clamp(x=section-y, a=-.004, b=.004)*support, under=under, wall=wall, seat=gate*(1-ramp(r, .0014, .012)), limit=limit, fair=.27*ramp(r, .0011, .0045)*gate)
G = {i:[] for i in orbit}
for edge in body.data.edges:
    i, j = edge.vertices
    if i not in G and j not in G: continue
    w = 1/max(.00045, (P[i]-P[j]).length)
    if i in G: G[i].append((j, w))
    if j in G: G[j].append((i, w))
baseline = measure(tree=base["tree"], optics=opt, angles=views)
write = keywriter(obj=body, name="P2_R54_OrbitalCrossSections")
eye_write, eye_matrix, eye_profile = {}, {}, {}
for s in sides:
    obj, c = eyes[s], centers[s]
    ep = local_points(obj=obj, src=opt[s])
    nose = min(p.y for p in opt[s]["p"])
    eye_profile[s] = [Y*(ramp(math.hypot(p.x-c.x, .88*(p.z-c.z)), .0085, .017)*(1-ramp(p.y-nose, .005, .020))) for p in ep]
    eye_matrix[s] = obj.matrix_world.copy()
    eyes[s] = rebuild(obj=obj)
    eye_write[s] = keywriter(obj=eyes[s], name="P2_R54_ReprofiledOpticalShoulder")

def fit(cfg):
    f = {i:r["seat"]*cfg["seat"]+r["section"]*cfg["fit"]+r["under"]*cfg["lower"]-r["wall"]*cfg["wall"] for i, r in orbit.items()}
    for _ in range(2):
        f = {i:v+orbit[i]["fair"]*(sum(f.get(j, 0.)*w for j, w in G[i])/sum(w for j, w in G[i])-v) if G[i] else v for i, v in f.items()}
    write(deltas=[d+Y*min(f[i], orbit[i]["limit"]+cfg["seat"]) if i in f else d for i, d in enumerate(face)])
    for s in sides:
        wm = eye_matrix[s].copy()
        wm.translation += Y*(cfg["seat"] if rims[s]["rows"] else 0.)
        eyes[s].matrix_world = wm
        eye_write[s](deltas=[d*cfg["optic"] for d in eye_profile[s]])
    bpy.context.view_layer.update()

def loss(m):
    total = 0.
    for n, v in m.items():
        b, frontal = baseline[n], n.startswith("0/")
        area = max(0., abs(v["area"]-b["area"])-(8 if frontal else 5))/8
        if frontal: area += .24*max(0., 160-v["area"], v["area"]-195)
        depth = sum(w*((v[k] if v[k] is not None else b[k])-(b[k] or 0.)) for k, w in (("p90", .52), ("peak", .09), ("paired_p90", .16), ("probe_p90", .28)) if v[k] is not None or b[k] is not None)
        total += (2.2 if frontal else 1.)*(area+depth+.035*(v["over2"]-b["over2"]))
    return total

trials = []
for cfg in (dict(seat=0., fit=.42, lower=.0011, wall=.0030, optic=.00035), dict(seat=.00085, fit=.58, lower=.0014, wall=.0038, optic=.00050), dict(seat=.00135, fit=.67, lower=.00155, wall=.0046, optic=.00066), dict(seat=.00170, fit=.76, lower=.0017, wall=.0052, optic=.00080)):
    fit(cfg=cfg)
    m = measure(tree=snapshot(obj=body)["tree"], optics={s:snapshot(obj=eyes[s]) for s in sides}, angles=core)
    trials.append(dict(settings=cfg, score=loss(m=m), measure=m))
best = min(trials, key=lambda r:r["score"])
fit(cfg=best["settings"])
final = snapshot(obj=body)
ear_report = {}
for s in sides:
    obj, src = ears[s], earbase[s]
    ep, c, sign = local_points(obj=obj, src=src), mid(src=src), 1 if s=="L" else -1
    ry, rz = [max(.001, max(abs(p[k]-c[k]) for p in src["p"])) for k in (1, 2)]
    def trace(t, r):
        p = c+Vector((sign*.14, r*ry*math.cos(t), r*rz*math.sin(t)))
        return src["tree"].ray_cast(p, -sign*X, .30)[0]
    rings = []
    for j in range(64):
        t = j*math.tau/64
        r = next((1.18-.018*k for k in range(48) if trace(t=t, r=1.18-.018*k) is not None), .83)
        p = trace(t=t, r=.93*r)
        rings.append(dict(radius=r, depth=p.x if p is not None else c.x))
    def fair(j, field):
        w = [1+math.cos(math.pi*k/7) for k in range(-6, 7)]
        return sum(a*rings[(j+k)%64][field] for k, a in zip(range(-6, 7), w))/sum(w)
    dr = [fair(j=j, field="radius")-q["radius"] for j, q in enumerate(rings)]
    dx = [fair(j=j, field="depth")-q["depth"] for j, q in enumerate(rings)]
    ed = []
    for p in ep:
        u, v = (p.y-c.y)/ry, (p.z-c.z)/rz
        t, r = math.atan2(v, u), math.hypot(u, v)
        k = t*64/math.tau
        j, a = math.floor(k), k%1
        def interp(values): return (1-a)*values[j%64]+a*values[(j+1)%64]
        w = ramp(r, .48, .92)
        q = clamp(x=interp(values=dr)+.025*bell(math.sin(t), -1., .34), a=-.13, b=.13)*w
        ed.append(Vector((w*clamp(x=interp(values=dx), a=-.0017, b=.0017), q*ry*math.cos(t), q*rz*math.sin(t))))
    ears[s] = rebuild(obj=obj)
    keywriter(obj=ears[s], name="P2_R54_ReconstructedHelixSections")(deltas=ed)
    ear_report[s] = dict(peak_mm=1000*max(d.length for d in ed), center_y=c.y, top_z=max(p.z+d.z for p, d in zip(ep, ed)), height_m=max(p.z+d.z for p, d in zip(ep, ed))-min(p.z+d.z for p, d in zip(ep, ed)))
hd = []
for p in local_points(obj=hair, src=cap):
    s = "L" if p.x>0 else "R"
    e, sign = ear_report[s], 1 if s=="L" else -1
    w = ramp(abs(p.x), .050, .072)*bell(p.y, e["center_y"]+.009, .032)*bell(p.z, e["top_z"]+.002, .020)
    d = Vector((-sign*.0035*w, .0016*w, .0045*w))
    if w:
        old = base["tree"].ray_cast(Vector((sign*.17, p.y, p.z)), -sign*X, .15)[0]
        hit = final["tree"].ray_cast(Vector((sign*.17, p.y+d.y, p.z+d.z)), -sign*X, .15)[0]
        if old is not None and hit is not None: d.x = sign*max(sign*d.x, sign*(hit.x-p.x)+min(sign*(p.x-old.x), .0007))
    hd.append(d)
keywriter(obj=hair, name="P2_R54_TempleClearance")(deltas=hd)
bpy.context.view_layer.update()
def profile(src):
    return {str(z):[None if p is None else round(p.y*1000, 3) for p in (front(tree=src["tree"], x=x, z=z/1000)[0] for x in (0., .009, .019))] for z in (1550, 1569, 1574, 1578, 1582, 1586, 1590, 1628, 1634, 1638, 1642, 1646, 1651, 1661)}
actual = {s:snapshot(obj=eyes[s]) for s in sides}
parts = {"body":(body, base), "scalp":(hair, cap), **{f"ear_{s}":(ears[s], earbase[s]) for s in sides}, **{f"eye_{s}":(eyes[s], opt[s]) for s in sides}}
audit = {n:dict(source_tris=sum(len(f.vertices)-2 for f in o.data.polygons), evaluated_tris=sum(len(f)-2 for f in snap["f"]), same_evaluated_faces=snap["f"]==old["f"], uv_layers=len(o.data.uv_layers), materials=[m.name for m in o.data.materials if m]) for n, (o, old) in parts.items() for snap in [snapshot(obj=o)]}
outside = max(((a-b).length for a, b in zip(final["p"], base["p"]) if b.z<1.542 or b.z>1.686 or b.y>-.009), default=0.)
report = dict(baseline=baseline, candidates=trials, selection=dict(settings=best["settings"], reason="Lowest coupled front and bilateral oblique exposure and boundary-depth loss"), actual=measure(tree=final["tree"], optics=actual, angles=views), profile_y_mm=dict(before=profile(src=base), after=profile(src=final)), ear=ear_report, scalp_peak_mm=1000*max(d.length for d in hd), unchanged_region_peak_mm=1000*outside, mask=dict(orbit=len(orbit), facial_planes=sum(d.length>1e-6 for d in face), scalp=sum(d.length>1e-6 for d in hd)), topology=audit)
body["P2_R54_Measurements"] = json.dumps(report, allow_nan=False)
print(body["P2_R54_Measurements"])
LANDMARKS = {f"optic_{s}":tuple(mid(src=actual[s])) for s in sides}