from mathutils.bvhtree import BVHTree
from array import array

body = bpy.data.objects["SM_BaseBody"]
inventory = sorted(o.name for o in scene.objects if o.type == 'MESH')
meshes = [scene.objects[n] for n in inventory]
optics = [o for o in meshes if o.name.lower().startswith(("sm_eye", "sm_sclera", "sm_iris", "sm_pupil", "sm_cornea")) and not any(k in o.name.lower() for k in ("lid", "lash", "socket", "tearline"))]
opaque = [o for o in optics if "cornea" not in o.name.lower()] or optics
hair = [o for o in meshes if o.name.startswith("SM_Hair")]
assert opaque and body.vertex_groups.get("ANAT_Head")
mx = body.matrix_world.copy()
local = mx.inverted_safe().to_3x3()

def copied(o):
    e = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = e.to_mesh()
    try:
        return [e.matrix_world @ v.co for v in m.vertices], [tuple(p.vertices) for p in m.polygons]
    finally:
        e.to_mesh_clear()

def combined(objects):
    v, f = [], []
    for o in objects:
        a, b = copied(o)
        f.extend(tuple(i + len(v) for i in p) for p in b)
        v.extend(a)
    return BVHTree.FromPolygons(v, f) if f else None

def signature(o):
    m = o.data
    maps = []
    for u in m.uv_layers:
        buf = array('f', [0.0]) * (2 * len(m.loops))
        u.uv.foreach_get("vector", buf)
        maps.append((u.name, buf.tobytes()))
    bm = bmesh.new()
    bm.from_mesh(m)
    info = dict(vertices=len(m.vertices), faces=len(m.polygons), triangles=sum(len(p.vertices)-2 for p in m.polygons), boundary=sum(e.is_boundary for e in bm.edges), nonmanifold=sum(not e.is_manifold for e in bm.edges))
    bm.free()
    return info, maps

protected = {o.name: signature(o) for o in [body] + optics}
opt = combined(opaque)
scalp = combined(hair)
occluder = combined(hair + [o for o in meshes if o.name.startswith(("SM_Brow", "SM_Lash"))])
before, faces = copied(body)
skin0 = BVHTree.FromPolygons(before, faces)
known = Vector((.5984233, -.6626776, 1.6490704))
aim = Vector((0, -.061, 1.655))
gazes = {side: Vector((k*.032, -.068, 1.655)) for side,k in (("L",1),("R",-1))}
pitch = .00055

def setup(label, fallback):
    cameras = [o for o in scene.objects if o.type == 'CAMERA' and o.data.type == 'PERSP']
    c = min(cameras, key=lambda o:(o.matrix_world.translation-fallback).length, default=None)
    matched = c is not None and (c.matrix_world.translation-fallback).length < (.003 if label == "Q_L" else .055)
    pos = c.matrix_world.translation.copy() if matched else fallback.copy()
    forward = (c.matrix_world.to_quaternion() @ Vector((0,0,-1))) if matched else (aim-pos).normalized()
    right = forward.cross(Vector((0,0,1))).normalized()
    up = right.cross(forward).normalized()
    distance = (aim-pos).dot(forward)
    def uv(p):
        d = p-pos
        return (d.dot(right)*distance/d.dot(forward), d.dot(up)*distance/d.dot(forward))
    centers = {s:uv(p) for s,p in gazes.items()}
    xs, ys = zip(*centers.values())
    rays, relevant = {}, set()
    for i in range(math.floor((min(xs)-.025)/pitch), math.ceil((max(xs)+.025)/pitch)):
        for j in range(math.floor((min(ys)-.019)/pitch), math.ceil((max(ys)+.019)/pitch)):
            x, y = (i+.5)*pitch, (j+.5)*pitch
            d = (forward*distance + right*x + up*y).normalized()
            p, _, _, t = opt.ray_cast(pos, d, distance+.15)
            block = occluder.ray_cast(pos, d, distance+.15)[3] if occluder else None
            s = ("L" if p.x > 0 else "R") if p is not None else None
            visible = s is not None and (block is None or t < block)
            core = visible and math.hypot(x-centers[s][0], y-centers[s][1]) < .0038
            rays[i,j] = dict(d=d, scale=d.dot(forward), optic=t if visible else None, side=s, block=block, core=core)
            if visible:
                relevant.update(((i,j),(i+1,j),(i-1,j),(i,j+1),(i,j-1)))
    return dict(origin=pos, rays={k:rays[k] for k in relevant if k in rays}, source=c.name if matched else "perspective fallback", forward=forward)

views = {"Q_L":setup("Q_L", known), "Q_R":setup("Q_R", Vector((-known.x,known.y,known.z))), "Front":setup("Front", Vector((0,-.89,known.z)))}

def measure(tree, view):
    seen, wall = {}, {}
    for k,a in view["rays"].items():
        p, _, _, t = tree.ray_cast(view["origin"], a["d"], 2)
        if a["optic"] is not None and (t is None or a["optic"] < t):
            seen[k] = a
        elif p is not None and (a["block"] is None or t < a["block"]):
            wall[k] = (p,t*a["scale"])
    out = {}
    for s in gazes:
        cells = [(k,a) for k,a in seen.items() if a["side"] == s]
        steps = []
        for (i,j),a in cells:
            near = [wall[k] for k in ((i+1,j),(i-1,j),(i,j+1),(i,j-1)) if k in wall]
            near = [(p,a["optic"]*a["scale"]-depth) for p,depth in near if (p.x > 0) == (s=="L")]
            if near:
                steps.append(min(near,key=lambda q:abs(q[1])))
        vals = [d*1000 for p,d in steps]
        out[s] = dict(area_mm2=len(cells)*(pitch*1000)**2, central_samples=sum(a["core"] for k,a in cells), max_mm=max(map(abs,vals),default=0), signed_range_mm=[min(vals,default=0),max(vals,default=0)], steps_over_2=sum(abs(d)>2 for d in vals), pairs=len(vals), hits=steps)
    return out

def compare(tree):
    return {n:measure(tree,v) for n,v in views.items()}

base = compare(skin0)
anchor = Vector((-.046208,-.050422,1.655025))
hits = [(p,min(.005,-d)) for p,d in base["Q_L"]["R"]["hits"] if d < -.0017 and (p-anchor).length < .015 and p.x < -.040]
fit = sum((p*w for p,w in hits),Vector((0,0,0)))/sum(w for p,w in hits) if hits else anchor.copy()
fit = anchor.lerp(fit,.43)
fit.x = min(-.044,max(-.050,fit.x))

def ramp(x,a,b):
    t = max(0.,min(1.,(x-a)/(b-a)))
    return t*t*(3.-2.*t)

def band(x,a,b,c,d):
    return ramp(x,a,b)*(1.-ramp(x,c,d))

def bump(t):
    return max(0.,1.-t*t)**3

def lip_level(x):
    samples = []
    for i in range(15):
        z = 1.5785+i*.0005
        p = skin0.ray_cast(Vector((x,-.20,z)),Vector((0,1,0)),.2)[0]
        if p is not None:
            samples.append((p.y-.0005*((z-1.582)/.0035)**2,z))
    return max(samples,default=(0,1.582))[1]

levels = [lip_level(i*.004) for i in range(-5,6)]
levels = [max(1.5795,min(1.5845,sum(levels[max(0,i-1):i+2])/len(levels[max(0,i-1):i+2]))) for i in range(11)]

def planes(p):
    x,y,z = p
    a,s = abs(x), (-1 if x<0 else 1)
    face = 1-ramp(y,-.045,-.012)
    cheek = band(a,.030,.044,.052,.069)*band(z,1.582,1.595,1.617,1.639)*face
    malar = band(a,.043,.054,.065,.079)*band(z,1.609,1.625,1.631,1.644)*face
    jaw = band(a,.033,.043,.052,.066)*band(z,1.548,1.560,1.576,1.593)*(1-ramp(y,-.023,.002))
    u = min(9.9999,max(0.,x/.004+5))
    i = int(u)
    seam = levels[i]+(u-i)*(levels[i+1]-levels[i])
    h = z-seam
    lips = (1-ramp(a,.020,.027))*(1-ramp(y,-.061,-.043))
    bow = .00065*bump((a-.007)/.009)-.00028*bump(a/.0045)
    peak = bump((h-.0025-bow)/.0043)
    lower = bump((h+.0038)/.0055)
    recess = bump((h+.0102)/.0046)
    corner = band(a,.015,.021,.024,.029)*bump(h/.009)*(1-ramp(y,-.055,-.042))
    return Vector((s*(-.00255*cheek+.00075*malar+.00145*jaw),.00195*cheek-.0010*malar-.00055*jaw+lips*(-.00125*peak-.0015*lower+.00122*recess),.00085*corner+.00033*lips*peak*bump((a-.007)/.009)))

if body.data.shape_keys is None:
    body.shape_key_add(name="Basis",from_mix=False)
keys = body.data.shape_keys
assert keys.use_relative
prior = {k.name:k.value for k in keys.key_blocks}
form = body.shape_key_add(name="P2 Cheek planes and lip rows",from_mix=True)
group = body.vertex_groups["ANAT_Head"].index
mixed = [mx @ v.co for v in form.data]
source = before if len(before)==len(mixed) else mixed
mask = [any(g.group==group for g in v.groups) for v in body.data.vertices]
form.relative_key = keys.reference_key
orbit = body.shape_key_add(name="P2 Right outer orbital return",from_mix=False)
orbit.relative_key = keys.reference_key
form.value = orbit.value = 1.

def write(key, deltas):
    ref = key.relative_key.data
    for i,v in enumerate(key.data):
        v.co = ref[i].co + local @ deltas[i]

def trial():
    bpy.context.view_layer.update()
    v,f = copied(body)
    assert f==faces
    return v,compare(BVHTree.FromPolygons(v,f))

zero = Vector((0,0,0))
facial = [planes(p) if mask[i] else zero for i,p in enumerate(source)]
write(form,facial)
write(orbit,[zero]*len(source))
_, formed = trial()

def safe(m):
    for v in views:
        for s in gazes:
            old,new = base[v][s],m[v][s]
            if abs(new["area_mm2"]-old["area_mm2"]) > (4.5 if v=="Front" else 7.):
                return False
            if new["central_samples"] < old["central_samples"]-max(2,.05*old["central_samples"]):
                return False
    return m["Q_L"]["L"]["area_mm2"]>=137 and min(m["Front"][s]["area_mm2"] for s in gazes)>=170 and m["Q_L"]["L"]["max_mm"]<=max(2.5,base["Q_L"]["L"]["max_mm"]+.12)

def loss(m):
    f,n = m["Q_L"]["R"],m["Q_R"]["R"]
    return f["max_mm"]+.063*f["steps_over_2"]+.34*max(0,f["max_mm"]-5)+.32*max(0,n["max_mm"]-base["Q_R"]["R"]["max_mm"])+.034*sum(abs(m[v]["R"]["area_mm2"]-base[v]["R"]["area_mm2"]) for v in views)

if any(abs(formed[v][s]["area_mm2"]-base[v][s]["area_mm2"])>2.5 for v in views for s in gazes):
    facial = [d*.45 for d in facial]
    write(form,facial)
    _, formed = trial()
best = dict(amplitude_mm=0, score=loss(formed))
chosen = [zero]*len(source)
for spread in (.83,1.02,1.19):
    for amplitude in (.0028,.0038,.0047,.0055):
        c = fit if spread!=1.19 else fit.lerp(anchor,.53)
        camera = views["Q_L"]["origin"]
        def wall_delta(p):
            q = p-c
            r2 = sum((v/(r*spread))**2 for v,r in zip(q,(.016,.023,.0115)))
            w = max(0.,1.-.58*r2)**3 * ramp(-p.x,.041,.047) * (1-ramp(p.z,1.664,1.670))
            return (camera-p).normalized()*(amplitude*w) if w else zero
        d = [wall_delta(p) if mask[i] else zero for i,p in enumerate(source)]
        write(orbit,d)
        _, m = trial()
        if safe(m) and loss(m)<best["score"] and m["Q_L"]["R"]["max_mm"]<base["Q_L"]["R"]["max_mm"]-.10:
            chosen,best = d,dict(amplitude_mm=amplitude*1000, spread=spread, center=list(c), score=loss(m))
write(orbit,chosen)
after, result = trial()
outside = max(((a-b).length for a,b in zip(before,after) if a.z<1.539 or a.z>1.692 or a.y>.013),default=0)
crossed = 0
if scalp:
    for a,b in zip(before,after):
        d = b-a
        if d.length>1e-7 and scalp.ray_cast(a,d.normalized(),d.length)[0] is not None:
            crossed += 1
assert outside<.00005 and all(keys.key_blocks[n].value==v for n,v in prior.items())
assert inventory==sorted(o.name for o in scene.objects if o.type=='MESH')
assert all(signature(scene.objects[n])==sig for n,sig in protected.items())
def compact(m):
    return {v:{s:{k:x for k,x in row.items() if k!="hits"} for s,row in r.items()} for v,r in m.items()}

body["P2_FacialValidation"] = json.dumps(dict(candidate=best, source_checkpoint_expected="ckpt_065", camera={n:dict(origin=list(v["origin"]),forward=list(v["forward"]),source=v["source"]) for n,v in views.items()}, sample_pitch_mm=pitch*1000, before=compact(base), after=compact(result), aperture_gate_passed=safe(result), source_topology={n:sig[0] for n,sig in protected.items()}, evaluated_body_triangles=sum(len(p)-2 for p in faces), preserved_mesh_inventory=inventory, optic_mesh_count=len(optics), protected_shift_mm=outside*1000, scalp_segment_crossings=crossed, ray_support_samples=len(hits), masks=[form.name,orbit.name], unchanged=["optics and UVs","left orbital cutline","dorsal nose","ears","hair","brows","neck","body and costume"], pending=["matched profile/clay review","rendered pupil and rollover review","independent acceptance"]))
print(body["P2_FacialValidation"])