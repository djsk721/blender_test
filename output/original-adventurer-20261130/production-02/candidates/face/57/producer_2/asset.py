from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
bpy.context.view_layer.update()
pitch = .0002

def snapshot(obj, topology=False):
    obj_eval = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = obj_eval.to_mesh()
    try:
        result = dict(points=[obj_eval.matrix_world @ v.co for v in mesh.vertices])
        if topology:
            mesh.calc_loop_triangles()
            result.update(faces=[tuple(f.vertices) for f in mesh.polygons],
                          tris=[tuple(t.vertices) for t in mesh.loop_triangles],
                          owners=[t.polygon_index for t in mesh.loop_triangles],
                          edges=[tuple(e.vertices) for e in mesh.edges])
        return result
    finally:
        obj_eval.to_mesh_clear()

src = snapshot(obj=body, topology=True)
p, faces, tris, owners = (src[k] for k in ("points", "faces", "tris", "owners"))
assert (len(p), len(faces), len(body.data.vertices)) == (11478, 11630, 11478), "Unexpected body topology"
assert all(tuple(f.vertices) == faces[f.index] for f in body.data.polygons), "Evaluated face indices differ"
adj, inc = [set() for _ in p], [set() for _ in p]
for a, b in src["edges"]:
    adj[a].add(b)
    adj[b].add(a)
for f, ids in enumerate(faces):
    for i in ids:
        inc[i].add(f)

def inventory():
    return {o.name: dict(mesh=o.data.name, vertices=len(o.data.vertices), faces=len(o.data.polygons),
                         uv=list(o.data.uv_layers.keys()), materials=[s.name for s in o.material_slots])
            for o in scene.objects if o.type == "MESH"}

fixed = inventory()
sides = {
    "R": dict(sign=-1, ids=[6731,6533,6798,6239,6282,6224,6280,6225], support=[8,6,5,4,3,2,2,2],
              globe=(-.040481,-.055520,1.655049), wall=(-.046615,-.049969,1.655105), seeds=17, ring=19),
    "L": dict(sign=1, ids=[5393,974,5460,729,686,671,672,606], support=[9,5,5,4,4,2,2,2],
              globe=(.040454,-.055546,1.655049), wall=(.046638,-.049947,1.655105), seeds=19, ring=21)}
for s in sides.values():
    seed = set().union(*(set(faces[f]) for f in s["ids"]))
    assert len(seed) == s["seeds"] and min((p[i]-Vector(s["wall"])).length for i in seed) < .008
    assert all(p[i].x*s["sign"] > .010 and 1.630 < p[i].z < 1.680 for i in seed)
    rim = set().union(*(adj[i] for i in seed))-seed
    s.update(seed=seed, first_ring=rim, direction=(Vector(s["globe"])-Vector(s["wall"])).normalized())

def tree(points, triangles):
    return BVHTree.FromPolygons(points, triangles, all_triangles=True)

opt = [o for o in scene.objects if o.type == "MESH" and not o.hide_render
       and o.name.lower().startswith(("sm_eye", "sm_iris", "sm_pupil", "sm_cornea", "sm_sclera"))
       and not any(k in o.name.lower() for k in ("lash","lid","rim","brow"))]
op, ot = [], []
for obj in opt:
    mesh = snapshot(obj=obj, topology=True)
    ot.extend(tuple(len(op)+i for i in t) for t in mesh["tris"])
    op.extend(mesh["points"])
assert ot, "Retained optic geometry not found"
optic, base = tree(points=op, triangles=ot), tree(points=p, triangles=tris)
offsets = ((1,0),(-1,0),(0,1),(0,-1))

def project(origin, direction, sign):
    u = direction.cross(Vector((0,0,1))).normalized()
    v = u.cross(direction).normalized()
    start = origin + direction*.16
    ids = {i for t in ot if any(op[j].x*sign > .009 for j in t) for i in t}
    bounds, depth, rays = {}, {}, {}
    def ray(i, j):
        return start + pitch*(i*u+j*v)
    if ids:
        for name, axis in dict(u=u, v=v).items():
            values = [(op[i]-origin).dot(axis)/pitch for i in ids]
            bounds[name] = dict(lo=math.floor(min(values))-2, hi=math.ceil(max(values))+2)
        for i in range(bounds["u"]["lo"], bounds["u"]["hi"]+1):
            for j in range(bounds["v"]["lo"], bounds["v"]["hi"]+1):
                hit = optic.ray_cast(ray(i=i,j=j),-direction,.26)
                if hit[0] is not None and hit[0].x*sign > .009:
                    depth[i,j] = hit[3]
                    for di,dj in ((0,0),)+offsets:
                        if (i+di,j+dj) not in rays:
                            rays[i+di,j+dj] = ray(i=i+di,j=j+dj)
    return dict(d=-direction, rays=rays, depth=depth, bounds=bounds,
                plane=list(origin), toward_camera=list(direction))

views = {}
for side,s in sides.items():
    origin = Vector((s["sign"]*.032,-.055,1.655049))
    directions = dict(front=Vector((0,-1,0)), far=s["direction"], near=sides["L" if side=="R" else "R"]["direction"])
    for tag,d in directions.items():
        views[side+"/"+tag] = project(origin=origin,direction=d,sign=s["sign"])

def scan(skin, name, record=False):
    w = views[name]
    hits = {ij:skin.ray_cast(ro,w["d"],.26) for ij,ro in w["rays"].items()}
    live = {ij for ij,de in w["depth"].items() if hits[ij][3] is None or de < hits[ij][3]-1e-6}
    wall = {}
    for i,j in live:
        for di,dj in offsets:
            k = (i+di,j+dj)
            if k not in live and hits[k][2] is not None:
                wall[k] = max(wall.get(k,-1.),hits[k][3]-w["depth"][i,j])
    metric = dict(area=round(.04*len(live),3), peak=round(1000*max(0.,max(wall.values(),default=0.)),4),
                  steps=sum(v>.002 for v in wall.values()))
    return (metric,[(hits[k][0],hits[k][2],v) for k,v in wall.items()]) if record else metric

def weights(hit, tid):
    i,j,k = tris[tid]
    a,b,c = p[i],p[j]-p[i],p[k]-p[i]
    n = b.cross(c)
    if n.length_squared < 1e-20:
        return {}
    v = (hit-a).cross(c).dot(n)/n.length_squared
    w = b.cross(hit-a).dot(n)/n.length_squared
    return {i:max(0.,1-v-w),j:max(0.,v),k:max(0.,w)}

before, samples = {}, {}
for name in views:
    before[name],samples[name] = scan(skin=base,name=name,record=True)

def support(side, rings, protect, focus, spread):
    s = sides[side]
    domain = set(s["seed"])
    for _ in range(rings):
        domain |= set().union(*(adj[i] for i in domain))
    domain = {i for i in domain if p[i].x*s["sign"] > .010 and 1.620 < p[i].z < 1.687}
    guard, data, priors = {}, {}, {}
    for name in ("front","near"):
        for loc,t,gap in samples[side+"/"+name]:
            if abs(gap) < .0022 and (name=="front" or s["sign"]*loc.x < .029):
                for i,b in weights(hit=loc,tid=t).items():
                    guard[i] = max(guard.get(i,0.),min(1.,b*1.65)*(1. if name=="front" else .58))
    for f,count in zip(s["ids"],s["support"]):
        for i in faces[f]:
            priors[i] = max(priors.get(i,0.),math.sqrt(count/max(s["support"])))
    hit_domain = s["seed"] | (s["first_ring"] if spread else set())
    for loc,t,gap in samples[side+"/far"]:
        if gap > .0018 and (owners[t] in s["ids"] or hit_domain.intersection(tris[t])):
            for i,b in weights(hit=loc,tid=t).items():
                if i in domain:
                    data[i] = data.get(i,0.)+b*(gap/.008)**(2.3 if spread else 1.4)
    high = max(data.values(),default=0.)
    mix = focus if high > 0. else 0.
    drive = {i:((1-mix)*priors.get(i,0.)+mix*(data.get(i,0.)/(high or 1.))**.58)*
             (1-protect*guard.get(i,0.)) for i in domain}
    field = drive.copy()
    for _ in range(rings+1):
        field = {i:max(drive[i],(.84 if spread else .78)*(1-protect*.70*guard.get(i,0.))*
                       sum(field.get(j,0.) for j in adj[i])/max(1,len(adj[i]))) for i in domain}
    top = max(field.values(),default=0.) or 1.
    return {i:s["direction"]*(a/top) for i,a in field.items() if a/top>.009}

def safe(side, metrics):
    for tag in ("front","near"):
        key = side+"/"+tag
        b,m = before[key],metrics[key]
        floor = min(170.,b["area"]) if tag=="front" else (min(137.,b["area"]) if side=="L" else b["area"]-7.)
        limit = max(1.,b["peak"]+.12) if tag=="front" else max(2.5,b["peak"]+.20)
        if m["area"] < floor or m["peak"] > limit:
            return False
    return metrics[side+"/far"]["peak"] <= before[side+"/far"]["peak"]+.10

def gain(side, metrics):
    b,m = before[side+"/far"],metrics[side+"/far"]
    return b["peak"]-m["peak"]+.035*(b["steps"]-m["steps"])

trials = []
def probe(delta, label):
    moved = sorted(delta)
    changed = sorted(set().union(*(inc[i] for i in moved)))
    row = dict(candidate=label, vertices=moved, faces=changed)
    trials.append(row)
    q = [v+delta[i] if i in delta else v for i,v in enumerate(p)]
    mask = set(changed)
    for t,f in zip(tris,owners):
        if f in mask:
            i,j,k = t
            a,b = (p[j]-p[i]).cross(p[k]-p[i]),(q[j]-q[i]).cross(q[k]-q[i])
            if a.length>1e-8 and (a.dot(b)<.12*a.length*b.length or not .18*a.length<b.length<3.8*a.length):
                row.update(rejected="triangle quality",triangle=list(t))
                return None
    skin = tree(points=q,triangles=tris)
    row["metrics"] = {key:scan(skin=skin,name=key) for key in views}
    return row["metrics"]

def consider(delta, metrics, best, label):
    if metrics is not None and all(safe(side=s,metrics=metrics) for s in sides):
        g = [gain(side=s,metrics=metrics) for s in sides]
        score = sum(g)+.65*min(g)
        if min(g)>.02 and score>best["score"]:
            return dict(score=score,delta=delta,label=label)
    return best

ranked = {s:[] for s in sides}
best = dict(score=0.,delta={})
ready = all(w["depth"] for w in views.values()) and all(before[s+"/front"]["area"]>0 for s in sides)
if ready:
    for mode in (dict(rings=3,protect=.94,focus=.65,spread=False),dict(rings=2,protect=.82,focus=.86,spread=False),
                 dict(rings=3,protect=.62,focus=.55,spread=False),dict(rings=1,protect=.95,focus=.92,spread=False),
                 dict(rings=3,protect=.98,focus=.88,spread=True),dict(rings=2,protect=.66,focus=.95,spread=True)):
        fields = {s:support(side=s,**mode) for s in sides}
        for mm in (.7,1.4,2.7,4.1,5.5):
            parts = {s:{i:a*(mm*.001) for i,a in fields[s].items()} for s in sides}
            d,label = parts["R"]|parts["L"],dict(mode=mode,mm=mm)
            m = probe(delta=d,label=label)
            best = consider(delta=d,metrics=m,best=best,label=label)
            for s in sides:
                if m is not None and safe(side=s,metrics=m):
                    ranked[s].append(dict(gain=gain(side=s,metrics=m),delta=parts[s],label=label))
    for r in sorted(ranked["R"],key=lambda t:t["gain"],reverse=True)[:3]:
        for l in sorted(ranked["L"],key=lambda t:t["gain"],reverse=True)[:3]:
            d,label = r["delta"]|l["delta"],dict(right=r["label"],left=l["label"])
            best = consider(delta=d,metrics=probe(delta=d,label=label),best=best,label=label)

review = dict(phase=PHASE, source="ckpt_065 topology checked; file hash not verified",
              projection="0.20 mm orthographic proxy from landmark ray pairs; camera JSON unavailable",
              views={k:{j:v[j] for j in ("plane","toward_camera","bounds")} for k,v in views.items()},
              seeds={s:dict(vertices=sorted(v["seed"]),first_ring=sorted(v["first_ring"]),
                            expected_ring=v["ring"],source_faces=v["ids"]) for s,v in sides.items()},
              baseline=before,trials=trials,retained_inventory=fixed,optics=[o.name for o in opt])
delta,keys = best["delta"],body.data.shape_keys
if delta and keys is not None and keys.use_relative:
    key = body.shape_key_add(name="Phase2_BilateralOrbitalReturn",from_mix=False)
    inv,zero = body.matrix_world.to_3x3().inverted(),Vector((0.,0.,0.))
    for i,v in enumerate(key.data):
        v.co = key.relative_key.data[i].co + inv @ delta.get(i,zero)
    key.value = 1.
    bpy.context.view_layer.update()
    actual = snapshot(obj=body)["points"]
    error = max((v-p[i]-delta.get(i,zero)).length for i,v in enumerate(actual))
    metrics = {k:scan(skin=tree(points=actual,triangles=tris),name=k) for k in ()}
    final = tree(points=actual,triangles=tris)
    metrics = {k:scan(skin=final,name=k) for k in views}
    if error>1.5e-6 or not all(safe(side=s,metrics=metrics) and gain(side=s,metrics=metrics)>.02 for s in sides):
        body.shape_key_remove(key)
        bpy.context.view_layer.update()
        review.update(status="reverted: evaluated gate",rejected_eval=metrics,transfer_error_m=error)
    else:
        review.update(status="applied",after=metrics,selected=best["label"],vertices=sorted(delta),
                      transfer_error_m=error,faces=sorted(set().union(*(inc[i] for i in delta))))
else:
    review["status"] = ("relative pose keys unavailable" if delta else "no bilateral candidate passed"
                        if ready else "incomplete optic samples; retained geometry unchanged")
assert fixed == inventory()
report = bpy.data.texts.get("Tarin_Phase2_Orbital_Review") or bpy.data.texts.new(name="Tarin_Phase2_Orbital_Review")
report.clear()
report.write(json.dumps(review,indent=2))
print("Tarin orbital review:",review["status"],review.get("after",before))