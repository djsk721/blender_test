from array import array
from hashlib import sha256
from bisect import bisect_right
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform

body = bpy.data.objects["SM_BaseBody"]
eyes = {s: bpy.data.objects["SM_Eye_Seated_" + tag] for s, tag in ((1, "L"), (-1, "R"))}
scope = [body, *eyes.values()]
inventory = sorted(o.name for o in scene.objects)
key_name = "Corrective_075_OrbitalHood"
target = Vector((.00001372396946, .008266426623, 1.640435379744))
front = Vector((0, -.906681132317, .004317529202))
pitch = .0002

def clamp(x, lo=0., hi=1.):
    return max(lo, min(hi, x))

def fade(x):
    t = clamp(x)
    return t*t*t*(10+t*(-15+6*t))

def mix(a, b, t):
    return a+(b-a)*t

def digest(*, obj, initial_keys=None):
    m = obj.data
    h = sha256()
    for layer in m.uv_layers:
        values = array('f', [0])*(2*len(layer.uv))
        layer.uv.foreach_get("vector", values)
        h.update(layer.name.encode()+values.tobytes())
    for collection, attr, width, kind in ((m.vertices, "co", 3, 'f'), (m.edges, "vertices", 2, 'i'),
                                          (m.loops, "vertex_index", 1, 'i'), (m.polygons, "loop_total", 1, 'i'),
                                          (m.polygons, "material_index", 1, 'i')):
        vals = array(kind, [0])*(width*len(collection))
        collection.foreach_get(attr, vals)
        h.update(vals.tobytes())
    keys = list(m.shape_keys.key_blocks) if m.shape_keys else []
    keys = keys if initial_keys is None else keys[:initial_keys]
    for k in keys:
        vals = array('f', [0])*(3*len(k.data))
        k.data.foreach_get("co", vals)
        h.update(repr((k.name, k.value, k.mute, k.relative_key.name, k.vertex_group)).encode()+vals.tobytes())
    return h.hexdigest(), len(keys)

def snapshot(*, obj, optics=False):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = ev.to_mesh()
    try:
        m.calc_loop_triangles()
        pts = [ev.matrix_world @ v.co for v in m.vertices]
        triangles = [tuple(t.vertices) for t in m.loop_triangles]
        result = dict(pts=pts, tree=BVHTree.FromPolygons(pts, triangles, all_triangles=True), tris=len(triangles))
        if optics:
            uv = m.uv_layers.active
            result.update(faces=triangles, mats=[slot.name for slot in ev.material_slots],
                          indices=[t.material_index for t in m.loop_triangles],
                          uvs=[tuple(Vector((*uv.uv[i].vector, 0)) for i in t.loops) for t in m.loop_triangles] if uv else None)
        return result
    finally:
        ev.to_mesh_clear()

def source(*, obj):
    if not obj.data.shape_keys:
        return [obj.matrix_world @ v.co for v in obj.data.vertices]
    probe = obj.shape_key_add(name="Orbital_EvaluatedMixProbe", from_mix=True)
    pts = [obj.matrix_world @ p.co for p in probe.data]
    obj.shape_key_remove(probe)
    return pts

def corrective(*, obj):
    if not obj.data.shape_keys:
        obj.shape_key_add(name="Basis", from_mix=False)
    key = obj.shape_key_add(name=key_name, from_mix=False)
    key.relative_key = obj.data.shape_keys.reference_key
    return key

def write(*, obj, key, shifts):
    inv = obj.matrix_world.to_3x3().inverted()
    relative = key.relative_key.data
    for i, delta in enumerate(shifts):
        key.data[i].co = relative[i].co + inv @ delta
    key.value = 1.
    obj.update_tag()

def cast(*, snap, x, z):
    return snap["tree"].ray_cast(Vector((x, -.31, z)), Vector((0, 1, 0)), .54)

def depth(*, snap, x, z):
    p = cast(snap=snap, x=x, z=z)[0]
    return p.y if p is not None else None

def visible(*, skin, eye, origin, ray):
    e = eye["tree"].ray_cast(origin, ray, 1.4)
    if e[0] is None:
        return False
    h = skin["tree"].ray_cast(origin, ray, 1.4)
    return h[0] is None or h[3] > e[3]+.000015

def trace(*, s, skin, eye):
    def hit(u, z):
        return visible(skin=skin, eye=eye, origin=Vector((s*u, -.31, z)), ray=Vector((0, 1, 0)))
    rows = []
    for i in range(97):
        u = .011+i*.00045
        zs = [1.643+j*.00035 for j in range(78)]
        good = [j for j, z in enumerate(zs) if hit(u, z)]
        if not good:
            continue
        def edge(j, step):
            a, b = zs[j], zs[j]+step*.00035
            for _ in range(6):
                mid = (a+b)*.5
                if hit(u, mid): a = mid
                else: b = mid
            return (a+b)*.5
        rows.append(dict(u=u, low=edge(good[0], -1), high=edge(good[-1], 1)))
    return rows

def bounds(*, rows, u):
    i = max(0, min(len(rows)-2, bisect_right([r["u"] for r in rows], u)-1))
    a, b = rows[i:i+2]
    t = clamp((u-a["u"])/(b["u"]-a["u"]))
    return mix(a["low"], b["low"], t), mix(a["high"], b["high"], t)

def contour(*, rows):
    a, b = rows[0]["u"]-.00016, rows[-1]["u"]+.00016
    loop = []
    for i in range(84):
        ang = math.tau*i/84
        u = mix(a, b, .5-.5*math.cos(ang))
        samples = [bounds(rows=rows, u=u+d) for d in (-.00080, -.00040, 0., .00040, .00080)]
        lo, hi = [sum(p[k]*w for p, w in zip(samples, (1, 2, 4, 2, 1)))/10 for k in (0, 1)]
        taper = fade(abs(math.sin(ang))/.31)
        loop.append(Vector((u, (lo+hi)*.5 + (hi-lo)*.5*taper*(1 if i < 42 else -1))))
    return loop

def exposure(*, s, skin, eye, offset):
    ray = -offset.normalized()
    right = ray.cross(Vector((0, 0, 1))).normalized()
    up = right.cross(ray)
    center = Vector((s*.032, -.057, 1.656))
    origin = target+offset+right*((center-target).dot(right))+up*((center-target).dot(up))
    us, vs = [(p-center).dot(right) for p in eye["pts"]], [(p-center).dot(up) for p in eye["pts"]]
    count = sum(visible(skin=skin, eye=eye, origin=origin+right*(i*pitch)+up*(j*pitch), ray=ray)
                for i in range(math.floor(min(us)/pitch), math.ceil(max(us)/pitch)+1)
                for j in range(math.floor(min(vs)/pitch), math.ceil(max(vs)/pitch)+1))
    return round(count*pitch*pitch*1e6, 2)

def areas(*, skin, globes):
    return {s: dict(front=exposure(s=s, skin=skin, eye=e, offset=front),
                    near=exposure(s=s, skin=skin, eye=e, offset=Vector((s*.598409547329,-.670944037914,.008635058403))))
            for s, e in globes.items()}

signatures = {o.name: digest(obj=o) for o in scope}
assert all(key_name not in o.data.shape_keys.key_blocks for o in scope if o.data.shape_keys)
initial = snapshot(obj=body)
globes0 = {s: snapshot(obj=o, optics=True) for s, o in eyes.items()}
traces = {s: trace(s=s, skin=initial, eye=e) for s, e in globes0.items()}
assert all(len(rows) > 25 for rows in traces.values()), "The checkpoint does not have two measurable seated apertures"
area0 = areas(skin=initial, globes=globes0)
control = source(obj=body)
loops = {s: contour(rows=rows) for s, rows in traces.items()}
for s, o in eyes.items():
    pts = source(obj=o)
    ys = [p.y for p in pts]
    front_y, middle_y = min(ys), (min(ys)+max(ys))*.5
    shifts = []
    for p in pts:
        r = math.hypot(p.x-s*.032, (p.z-1.656)*.91)
        cap = mix(.00069, .00164, fade((r-.0045)/.009))
        shifts.append(Vector((0, cap*fade((middle_y+.007-p.y)/max(.008, middle_y+.007-front_y)), 0)))
    write(obj=o, key=corrective(obj=o), shifts=shifts)

bpy.context.view_layer.update()
globes = {s: snapshot(obj=o, optics=True) for s, o in eyes.items()}
key = corrective(obj=body)
rails = [-4.6,-2.45,-1.10,-.42,0.,.78,1.52,2.65,4.10,5.80,8.10,10.6,12.7]

def section(*, s, p, n, gain):
    u, z = p
    upper = fade((n.y+.20)/.92)
    central = fade((u-.016)/.010)*fade((.050-u)/.012)
    lift = central*mix(.00028+.001*gain, .00012+.00027*gain, upper)
    lift *= .38+.62*abs(n.y)
    pos = p+n*lift
    ey = depth(snap=globes[s], x=s*pos.x, z=pos.y)
    if ey is None:
        q = pos-n*.00085
        ey = depth(snap=globes[s], x=s*q.x, z=q.y)
    crest = ey-mix(.00048,.00086,upper) if ey is not None else None
    out = []
    for j, d in enumerate(rails):
        a, b = p+n*(d*.001), pos+n*(d*.001)
        old = depth(snap=initial, x=s*a.x, z=a.y)
        before = depth(snap=globes0[s], x=s*a.x, z=a.y)
        after = depth(snap=globes[s], x=s*b.x, z=b.y)
        y = 0.
        if old is not None and ey is not None:
            support = fade((u-.013)/.007)*fade((.054-u)/.010)
            if j <= 4:
                seal = after if after is not None else ey
                clearance = (.0013,.00085,.00039,.00018,.00002)[j]
                t = (0.,.36,.70,.90,.96)[j]
                if before is not None:
                    t *= mix(.47,1.,fade((.009-abs(old-before))/.007))
                y = (seal+clearance-old)*t
            elif j <= 7:
                ledge = crest+(.00004,.00023,.00118)[j-5]*upper+(.00002,.00038,.00084)[j-5]*(1-upper)
                y = (ledge-old)*mix((.84,.72,.36)[j-5],(.97,.96,.88)[j-5],upper)
            elif j <= 10:
                fold = crest+(.00204,.00142,.00020)[j-8]
                cuff = min(old, crest+(.00137,.00193,.0030)[j-8])
                y = upper*(fold-old)*(.91,.56,.15)[j-8]+(1-upper)*(cuff-old)*(.57,.29,.09)[j-8]
            if 5 <= j <= 10:
                y -= (1-upper)*support*math.exp(-((u-.042)/.009)**2)*(.02,.09,.25,.48,.43,.17)[j-5]*.001
            y = clamp(y,-.0036,.0036)*mix(.48,1.,support)
        out.append(y)
    return dict(profile=out, lift=lift)

def spline(*, values, d):
    i = min(len(rails)-2, max(0,bisect_right(rails,d)-1))
    a, b = rails[i:i+2]
    t = clamp((d-a)/(b-a))
    def slope(k):
        if not 0 < k < len(rails)-1:
            return 0.
        l = (values[k]-values[k-1])/(rails[k]-rails[k-1])
        r = (values[k+1]-values[k])/(rails[k+1]-rails[k])
        return 2*l*r/(l+r) if l*r > 0 else 0.
    return mix(values[i],values[i+1],t*t*(3-2*t))+(b-a)*t*(1-t)*((1-t)*slope(i)-t*slope(i+1))

patch = {}
for i, p in enumerate(control):
    if not (.007 < abs(p.x) < .068 and 1.632 < p.z < 1.675 and p.y < -.031):
        continue
    s = 1 if p.x > 0 else -1
    ring, q = loops[s], Vector((abs(p.x),p.z))
    best = float("inf")
    for j, a in enumerate(ring):
        b = ring[(j+1)%len(ring)]
        v = b-a
        t = clamp((q-a).dot(v)/v.length_squared)
        r = q-a-v*t
        if r.length_squared < best:
            best = r.length_squared
            idx, frac, n = j, t, Vector((-v.y,v.x)).normalized()
            d = math.copysign(r.length*1000,r.dot(n))
    y = depth(snap=initial,x=p.x,z=p.z)
    if rails[0] < d < rails[-1] and y is not None:
        w = fade((.010-max(0.,p.y-y))/.0075)*fade((1.675-p.z)/.006)*fade((p.z-1.632)/.007)
        patch[i] = dict(s=s,j=idx,t=frac,n=n,d=d,w=w)

def sculpt(*, gain):
    fields = {}
    for s, ring in loops.items():
        N = len(ring)
        samples = [section(s=s,p=p,n=Vector((-v.y,v.x)).normalized(),gain=gain)
                   for j,p in enumerate(ring) for v in [ring[(j+1)%N]-ring[j-1]]]
        fields[s] = [dict(lift=samples[j]["lift"],
                          profile=[.20*samples[j-1]["profile"][k]+.60*samples[j]["profile"][k]+.20*samples[(j+1)%N]["profile"][k]
                                   for k in range(len(rails))]) for j in range(N)]
    shifts = [Vector((0,0,0)) for _ in control]
    for i,f in patch.items():
        rows, j, t, d = fields[f["s"]],f["j"],f["t"],f["d"]
        a,b = rows[j],rows[(j+1)%len(rows)]
        v = mix(a["lift"],b["lift"],t)*fade((d+4.6)/4.6)*fade((10.5-d)/10.5)
        dy = mix(spline(values=a["profile"],d=d),spline(values=b["profile"],d=d),t)
        shifts[i] = f["w"]*Vector((f["s"]*f["n"].x*v,dy,f["n"].y*v))
    write(obj=body,key=key,shifts=shifts)
    bpy.context.view_layer.update()
    snap = snapshot(obj=body)
    return dict(skin=snap, area=areas(skin=snap,globes=globes),shifts=shifts)

def score(*, result):
    return sum(((v["front"]-176.5)/6)**2+.55*((v["near"]-134.5)/6)**2 for v in result["area"].values())

gain = clamp((176.5-sum(v["front"] for v in area0.values())*.5)/32,-.35,.60)
first = sculpt(gain=gain)
error = 176.5-sum(v["front"] for v in first["area"].values())*.5
second = sculpt(gain=clamp(gain+clamp(error/18,-.47,.57),-.60,1.09)) if abs(error)>2.5 else first
best = min((first,second),key=lambda r: score(result=r))
if best is not second:
    write(obj=body,key=key,shifts=best["shifts"])
bpy.context.view_layer.update()
final = snapshot(obj=body)

def sections(*, skin, globe, s):
    rows = trace(s=s,skin=skin,eye=globe)
    result = {}
    if len(rows)<2: return result
    for u in (.029,.032,.038):
        _, z = bounds(rows=rows,u=u)
        samples = [{"z": round((z+k*.0002)*1000,3), "y": round(p.y*1000,3)}
                   for k in range(28) for p in [cast(snap=skin,x=s*u,z=z+k*.0002)[0]] if p is not None]
        if len(samples)==28:
            result[str(u)] = dict(crest=min(samples[2:14],key=lambda p:p["y"]), crease=max(samples[14:27],key=lambda p:p["y"]))
    return result

def optical(*, snap, s):
    p, _, i, _ = cast(snap=snap,x=s*.032,z=1.656)
    if p is None: return None
    uv = snap["uvs"][i] if snap["uvs"] else None
    xyz = [snap["pts"][j] for j in snap["faces"][i]]
    return dict(world_m=list(p), uv=list(barycentric_transform(p,*xyz,*uv))[:2] if uv else None,
                material=snap["mats"][snap["indices"][i]] if snap["mats"] else None)

assert sorted(o.name for o in scene.objects)==inventory
assert all(digest(obj=o,initial_keys=signatures[o.name][1])==signatures[o.name] for o in scope)
unchanged = max(((a-b).length for a,b in zip(initial["pts"],final["pts"]) if a.z<1.625 or a.z>1.682 or abs(a.x)>.074),default=0.)
assert len(initial["pts"])==len(final["pts"]) and initial["tris"]==final["tris"] and unchanged<.000002
LANDMARKS = {eyes[s].name: (s*.032,-.057,1.656) for s in eyes}
print(json.dumps(dict(phase=PHASE, aperture_mm2=dict(before=area0,after=best["area"]),
    before={s:dict(sections_mm=sections(skin=initial,globe=globes0[s],s=s),optical_center=optical(snap=globes0[s],s=s)) for s in eyes},
    after={s:dict(sections_mm=sections(skin=final,globe=globes[s],s=s),optical_center=optical(snap=globes[s],s=s)) for s in eyes},
    preserved_keys={o.name:signatures[o.name][1] for o in scope}, evaluated_body_tris=final["tris"],
    outside_orbit_max_delta_m=unchanged, body_sole_min_m=min(p.z for p in final["pts"]), edited_source_vertices=len(patch))))