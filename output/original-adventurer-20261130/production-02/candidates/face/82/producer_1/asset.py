from bisect import bisect_left
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

body = bpy.data.objects["SM_BaseBody"]
assert body.type == "MESH" and body.vertex_groups.get("ANAT_Head") is not None
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
front = Vector((0, 1, 0))
up = Vector((0, 0, 1))

def snapshot(obj, topology=False):
    ev = obj.evaluated_get(dg)
    mesh = ev.to_mesh()
    try:
        points = [ev.matrix_world @ v.co for v in mesh.vertices]
        if not topology:
            return points
        mesh.calc_loop_triangles()
        return points, [tuple(t.vertices) for t in mesh.loop_triangles]
    finally:
        ev.to_mesh_clear()

def tree(points, tris):
    return BVHTree.FromPolygons(points, tris, all_triangles=True)

def ramp(lo, hi, x):
    t = min(1.0, max(0.0, (x-lo)/(hi-lo)))
    return t*t*t*(10.0+t*(-15.0+6.0*t))

def lobe(x, center, radius):
    return max(0.0, 1.0-((x-center)/radius)**2)**2

def depth(surface, x, z):
    hit = surface.ray_cast(Vector((x, -.48, z)), front, .55)[0]
    return hit.y if hit is not None else None

def interpolate(xs, ys, x):
    j = bisect_left(xs, x)
    if j == 0 or j == len(xs):
        return ys[0 if j == 0 else -1]
    t = (x-xs[j-1])/(xs[j]-xs[j-1])
    return ys[j-1]*(1-t)+ys[j]*t

before, eval_tris = snapshot(obj=body, topology=True)
initial = tree(points=before, tris=eval_tris)
source_count = len(body.data.vertices)
world = body.matrix_world.copy()
inverse_linear = world.to_3x3().inverted()
if len(before) == source_count:
    source = before
else:
    probe = body.shape_key_add(name="TV82_MixProbe", from_mix=True)
    source = [world @ p.co for p in probe.data]
    body.shape_key_remove(probe)
    bpy.context.view_layer.update()

eyes = {s: {"points": [], "tris": []} for s in (-1, 1)}
registration = []
for obj in scene.objects:
    if obj == body or obj.type != "MESH":
        continue
    name = obj.name.lower()
    if any(token in name for token in ("brow", "scar", "lash")):
        registration.extend(Vector((p.x, 0, p.z)) for p in snapshot(obj=obj))
    elif any(token in name for token in ("sm_eye", "sclera", "eyeball", "iris", "pupil", "cornea")) and "lid" not in name:
        points, tris = snapshot(obj=obj, topology=True)
        for side, rec in eyes.items():
            part = [t for t in tris if side*sum(points[i].x for i in t) > 0]
            if part:
                offset = len(rec["points"])
                rec["points"].extend(points)
                rec["tris"].extend(tuple(offset+i for i in t) for t in part)
assert all(rec["tris"] for rec in eyes.values()), "Expected both seated companion eyes"
globes = {s: tree(points=r["points"], tris=r["tris"]) for s, r in eyes.items()}
anchors = KDTree(len(registration)) if registration else None
if anchors is not None:
    for i, p in enumerate(registration):
        anchors.insert(p, i)
    anchors.balance()

def exposed(surface, side, x, z):
    origin = Vector((x, -.48, z))
    hit, _, _, distance = globes[side].ray_cast(origin, front, .55)
    return hit is not None and surface.ray_cast(origin, front, max(0., distance-.000015))[0] is None

def trace(surface, side):
    rows = []
    for i in range(73):
        x = side*.032+(i-36)*.00065
        zs = [1.634+j*.00065 for j in range(62)]
        runs = []
        for j, z in enumerate(zs):
            if exposed(surface=surface, side=side, x=x, z=z):
                if not runs or j-runs[-1][-1] > 1:
                    runs.append([])
                runs[-1].append(j)
        if not runs:
            continue
        run = max(runs, key=len)
        limits = []
        for j, sign in ((run[0], -1), (run[-1], 1)):
            inside, outside = zs[j], zs[j]+sign*.00065
            for _ in range(5):
                mid = (inside+outside)*.5
                if exposed(surface=surface, side=side, x=x, z=mid):
                    inside = mid
                else:
                    outside = mid
            limits.append(inside)
        rows.append({"x": x, "lower": limits[0], "upper": limits[1]})
    return rows

rims = {}
for side in eyes:
    rows = trace(surface=initial, side=side)
    assert len(rows) >= 10, "Could not trace the seated eyelid aperture"
    rims[side] = {field: [r[field] for r in rows] for field in ("x", "lower", "upper")}

def seam(x, hint, span):
    def prominence(z):
        ys = [depth(surface=initial, x=x, z=z+d) for d in (-.0027, 0., .0027)]
        return ys[1]-(ys[0]+ys[2])*.5-.09*abs(z-hint) if None not in ys else -1.
    return max((hint+i*span/10 for i in range(-10, 11)), key=prominence)

tip_z = min((1.603+i*.0004 for i in range(86)),
            key=lambda z: depth(surface=initial, x=0., z=z) or .2)
mouth_z = seam(x=0., hint=1.583, span=.012)
lip_x = [i*.0045 for i in range(-6, 7)]
lip_z = [seam(x=x, hint=mouth_z, span=.0035) if abs(x)<.025 else mouth_z for x in lip_x]
lip_z = [sum(lip_z[max(0,i-1):i+2])/len(lip_z[max(0,i-1):i+2]) for i in range(len(lip_z))]
adj = [[] for _ in source]
for edge in body.data.edges:
    a, b = edge.vertices
    adj[a].append(b)
    adj[b].append(a)
edge_lock = {10461,10521,9106,9166,8788,8789}.intersection(range(source_count))
fixed = edge_lock | {j for i in edge_lock for j in adj[i]}
fixed.update({8787,8933,9575,9580,11558,11561,11725,11730,11848})

def fields(i, p):
    x, y, z = p
    a = abs(x)
    if i in fixed or not (a < .072 and y < .002 and 1.552 < z < 1.704):
        return (0., 0., 0., 0.)
    skin = depth(surface=initial, x=x, z=z)
    if skin is None:
        return (0., 0., 0., 0.)
    exterior = (1-ramp(.0018,.009,y-skin))*(1-ramp(-.036,.002,y))
    r = rims[1 if x >= 0 else -1]
    xs = r["x"]
    du = z-interpolate(xs=xs, ys=r["upper"], x=x)
    dl = interpolate(xs=xs, ys=r["lower"], x=x)-z
    beyond = max(xs[0]-x, x-xs[-1], 0.)
    contact = ramp(.0008,.0052,math.hypot(max(du,dl,0.),beyond))
    scar = (1-ramp(.0010,.0038,abs(x+.039-.33*(z-1.678))))*lobe(z,1.678,.009) if x < 0 else 0.
    registered = 1-scar
    if anchors is not None:
        registered = min(registered,ramp(.0013,.0048,anchors.find(Vector((x,0,z)))[2]))
    samples = [depth(surface=initial,x=x,z=z+d) for d in (-.004,.004)]
    proud = (sum(samples)*.5-skin) if None not in samples else 0.
    contour = .95+.14*ramp(-.001,.0024,proud)
    brow = .00285*lobe(a,.036,.025)*lobe(z,1.680+.17*(a-.036),.018)*contour
    pad = .00250*lobe(a,.032,.019)*lobe(z,1.643+.12*(a-.032),.014)*contour
    crest = .00232*lobe(a,.053,.024)*lobe(z,1.634+.40*(a-.053),.024)
    cheek = .00052*lobe(a,.043,.025)*lobe(z,1.615+.56*(a-.043),.025)
    primary = (brow+pad-crest-cheek)*contact*registered
    middle = ramp(0.,.008,min(x-xs[0],xs[-1]-x))
    upper = lobe(du,.00315,.00310)
    lower = lobe(dl,.00255,.00250)
    globe = depth(surface=globes[1 if x >= 0 else -1],x=x,z=z)
    fit = max(-.00075,min(.00075,globe-.00125-y)) if globe is not None else 0.
    lid = registered*middle*((-.00145+.50*fit)*upper-.00060*lower
                             +.00050*lobe(du,.0076,.0033))
    nose = .00322*lobe(a,.005,.027)*lobe(z,tip_z-.0008,.020)*(1-ramp(1.643,1.65058,z))
    lip = z-interpolate(xs=lip_x,ys=lip_z,x=x)
    bow = .00065*lobe(a,.0080,.0075)
    lip_volume = -.00125*lobe(lip,.0036+bow,.0040)-.00149*lobe(lip,-.0048,.0058)
    lips = lip_volume*lobe(a,0.,.027)*ramp(.00022,.0023,abs(lip))
    if a < .014 and 1.65058 <= z <= 1.65790:
        return (0., 0., 0., 0.)
    return tuple(exterior*v for v in (primary,lid,nose,lips))

raw = [fields(i=i,p=p) for i,p in enumerate(source)]
specs = [
    {"name":"TV82_OrbitalAndMalarPlanes","axis":1,"smooth":.18},
    {"name":"TV82_PalpebralWrap","axis":1,"smooth":.05},
    {"name":"TV82_TipAndAlarLift","axis":2,"smooth":.10},
    {"name":"TV82_ClosedLipVolume","axis":1,"smooth":.08}]
if body.data.shape_keys is None:
    body.shape_key_add(name="Basis",from_mix=False)
assert body.data.shape_keys.use_relative
base = body.data.shape_keys.reference_key
keys, counts = [], {}
for k, spec in enumerate(specs):
    key = body.shape_key_add(name=spec["name"],from_mix=False)
    key.relative_key = base
    key.slider_max = 1.25
    direction = inverse_linear @ (front if spec["axis"] == 1 else up)
    count = 0
    for i, values in enumerate(raw):
        amount = values[k]
        if amount and adj[i]:
            weights = [1/max(.001,(source[i]-source[j]).length)**2 for j in adj[i]]
            avg = sum(w*raw[j][k] for w,j in zip(weights,adj[i]))/sum(weights)
            amount += spec["smooth"]*(avg-amount)
        key.data[i].co = key.relative_key.data[i].co + direction*amount
        count += abs(amount)>1e-8
    key.value = 0.
    keys.append(key)
    counts[key.name] = count

target = Vector((.00001372396946,.008266426623,1.640435379744))
views = [{"name":"front","side":0,"offset":(0,-.906681132317,.004317529202)}]
for s in (-1,1):
    views.extend([{"name":f"quarter_{s:+}","side":s,"offset":(s*.598409547329,-.670944037914,.008635058403)},
                  {"name":f"profile_{s:+}","side":s,"offset":(s*.906681132317,0,.004317529202)}])
step = .00060
bundles = {}
for view in views:
    offset = Vector(view["offset"])
    origin = target+offset
    right = (-offset).cross(up).normalized()
    vertical = right.cross(-offset).normalized()
    for s,r in rims.items():
        j = len(r["x"])//2
        x,z = r["x"][j],(r["upper"][j]+r["lower"][j])*.5
        y = depth(surface=globes[s],x=x,z=z)
        center = Vector((x,y if y is not None else -.065,z))
        rays = []
        for u in range(-40,41):
            for v in range(-27,28):
                ray = (center+step*(u*right+v*vertical)-origin).normalized()
                hit,_,_,dist = globes[s].ray_cast(origin,ray,1.3)
                if hit is not None and globes[-s].ray_cast(origin,ray,max(0.,dist-.000015))[0] is None:
                    rays.append(((u,v),ray,max(0.,dist-.000015)))
        bundles[(view["name"],s)] = {"origin":origin,"rays":rays,"view_side":view["side"]}

def metrics(surface):
    report = {}
    for tag,bundle in bundles.items():
        visible = {uv for uv,ray,dist in bundle["rays"] if surface.ray_cast(bundle["origin"],ray,dist)[0] is None}
        area = len(visible)*(step*1000.)**2
        components = []
        while visible:
            queue = [visible.pop()]
            for u,v in queue:
                for du,dv in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
                    q = (u+du,v+dv)
                    if q in visible:
                        visible.remove(q)
                        queue.append(q)
            components.append(len(queue))
        report[tag] = {"area_mm2":round(area,2),"island_samples":sum(components)-max(components,default=0)}
    return report

baseline = metrics(surface=initial)
region_tris = []
for a,b,c in eval_tris:
    if any(abs(before[i].x)<.076 and 1.548<before[i].z<1.711 and before[i].y<.012 for i in (a,b,c)):
        normal = (before[b]-before[a]).cross(before[c]-before[a])
        if normal.length_squared>1e-18:
            region_tris.append((a,b,c,normal))

def geometry_cost(points):
    folds, compression = 0, 0
    for a,b,c,n in region_tris:
        m = (points[b]-points[a]).cross(points[c]-points[a])
        folds += m.dot(n)<=0.
        compression += m.length_squared < .09*n.length_squared
    return folds, compression

def rank(report):
    cost = 0.
    for tag,m in report.items():
        name,s = tag
        if name.startswith("profile"):
            continue
        side = bundles[tag]["view_side"]
        lo,hi = (168,174) if side == 0 else ((126,132) if side == s else (90,1e4))
        area = m["area_mm2"]
        loss = baseline[tag]["area_mm2"]-area
        cost += .018*max(lo-area,area-hi,0.)**2+.24*max(loss-3.,0.)**2
        cost += 6.*m["island_samples"]+14.*max(0,m["island_samples"]-baseline[tag]["island_samples"])
    return cost

trials = {}
for k,key in enumerate(keys):
    results = []
    for gain in ((1.,.88,1.10,.74,.60) if k<2 else (1.,.88,.74,.60)):
        key.value = gain
        bpy.context.view_layer.update()
        points = snapshot(obj=body)
        folds, compression = geometry_cost(points=points)
        readings = metrics(surface=tree(points=points,tris=eval_tris))
        score = rank(report=readings)+32.*abs(1.-gain)+.28*compression
        results.append({"gain":gain,"folds":folds,"score":score})
    winner = min(results,key=lambda r:(r["folds"],r["score"]))
    key.value = winner["gain"]
    trials[key.name] = {"selected":winner,"tested":results}
    bpy.context.view_layer.update()

after = snapshot(obj=body)
final_surface = tree(points=after,tris=eval_tris)
outside = max(((a-b).length for a,b in zip(before,after)
               if a.z<1.547 or a.z>1.710 or abs(a.x)>.077 or a.y>.012),default=0.)
assert outside < .000005, "Unexpected displacement outside the portrait"
LANDMARKS = {}
sections = {}
for name,x,z in (("BrowR",-.034,1.679),("BrowL",.034,1.679),
                 ("PadR",-.032,1.643),("PadL",.032,1.643),
                 ("MalarR",-.053,1.634),("MalarL",.053,1.634),
                 ("UpperLip",0.,mouth_z+.004),("LowerLip",0.,mouth_z-.005)):
    y0,y1 = (depth(surface=t,x=x,z=z) for t in (initial,final_surface))
    if y0 is not None and y1 is not None:
        LANDMARKS[name] = (x,y1,z)
        sections[name] = {"before_m":(x,y0,z),"after_m":(x,y1,z),"delta_y_mm":round(1000*(y1-y0),3)}
new_tip = min((tip_z+i*.00025 for i in range(-36,37)),key=lambda z:depth(surface=final_surface,x=0.,z=z) or .2)
LANDMARKS["NasalTip"] = (0.,depth(surface=final_surface,x=0.,z=new_tip),new_tip)
print(json.dumps({"source_vertices":source_count,"source_triangles":sum(len(p.vertices)-2 for p in body.data.polygons),
                  "evaluated_triangles":len(eval_tris),"key_vertices":counts,"gains":trials,
                  "outside_max_m":outside,"local_folds_and_compressed":geometry_cost(points=after),
                  "sections":sections,"nasal_apex_delta_z_mm":round(1000*(new_tip-tip_z),2),
                  "eye_projection_before":{str(k):v for k,v in baseline.items()},
                  "eye_projection_after":{str(k):v for k,v in metrics(surface=final_surface).items()}}))