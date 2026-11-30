from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
eyes = {s: bpy.data.objects[n] for s, n in [(-1, "SM_Eye_Seated_R"), (1, "SM_Eye_Seated_L")]}
inventory = set(scene.objects.keys())
focus = Vector((.00001372396946, .008266426623, 1.640435379744))
views = {"front": (0,-.906681132317,.004317529202)}
for s in eyes:
    views[f"quarter_{s}"] = (s*.598409547329,-.670944037914,.008635058403)
    views[f"profile_{s}"] = (s*.906681132317,0,.004317529202)
forward = Vector((0,1,0))
zero = Vector((0,0,0))

def snapshot(*, obj, detailed=False):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        m = ev.matrix_world.copy()
        p = [m @ v.co for v in me.vertices]
        polys = [tuple(f.vertices) for f in me.polygons]
        data = {"p": p, "tree": BVHTree.FromPolygons(p, polys), "polys": polys}
        if detailed:
            me.calc_loop_triangles()
            nm = m.to_3x3().inverted_safe().transposed()
            data.update(tris=[tuple(t.vertices) for t in me.loop_triangles],
                        normals=[(nm @ v.normal).normalized() for v in me.vertices])
        return data
    finally:
        ev.to_mesh_clear()

def clamp(*, x, lo=0., hi=1.):
    return max(lo, min(hi, x))

def ease(*, x):
    t = clamp(x=x)
    return t*t*(3.-2.*t)

def bell(*, x, core, end):
    return 1.-ease(x=(abs(x)-core)/(end-core))

def key(*, obj, name):
    prior = obj.active_shape_key_index
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    k = obj.shape_key_add(name=name, from_mix=False)
    k.relative_key = obj.data.shape_keys.reference_key
    obj.active_shape_key_index = prior
    return k

def write(*, obj, k, delta):
    inv = obj.matrix_world.to_3x3().inverted_safe()
    for i, dst in enumerate(k.data):
        dst.co = k.relative_key.data[i].co + inv @ delta[i]
    k.value = 1.

bpy.context.view_layer.update()
old = snapshot(obj=body, detailed=True)
globes = {s: snapshot(obj=o) for s,o in eyes.items()}
centers = {s: Vector(tuple((min(p[i] for p in g["p"])+max(p[i] for p in g["p"]))/2
                           for i in range(3))) for s,g in globes.items()}
src_polys = [tuple(f.vertices) for f in body.data.polygons]
if len(old["p"]) == len(body.data.vertices) and src_polys == old["polys"]:
    native = list(zip(old["p"], old["normals"]))
else:
    prior = body.active_shape_key_index
    if body.data.shape_keys:
        mix = body.shape_key_add(name="Tarin_EvaluatedSourceSample", from_mix=True)
        points = [body.matrix_world @ v.co for v in mix.data]
        body.shape_key_remove(mix)
        body.active_shape_key_index = prior
    else:
        points = [body.matrix_world @ v.co for v in body.data.vertices]
    native = []
    for p in points:
        q,n,_,d = old["tree"].find_nearest(p, .012) if p.z > 1.535 else (None,None,None,None)
        native.append((q if q is not None else p, n if n is not None else zero))

def cast(*, tree, x, z, offset=0.):
    return tree.ray_cast(Vector((x,-.29-offset,z)), forward, .48)

def trace(*, globe, depth):
    p = globe["p"]
    x0,x1 = min(v.x for v in p),max(v.x for v in p)
    z0,z1 = min(v.z for v in p),max(v.z for v in p)
    def visible(*, x, z):
        e = cast(tree=globe["tree"], x=x, z=z, offset=depth)[0]
        return e is not None and cast(tree=old["tree"], x=x, z=z)[3] > e.y+.29+depth
    nx,nz = max(2,math.ceil((x1-x0)/.00065)),max(2,math.ceil((z1-z0)/.00046))
    dz = (z1-z0)/nz
    rows = []
    for i in range(1,nx):
        x = x0+(x1-x0)*i/nx
        runs = []
        for j in range(1,nz):
            if visible(x=x,z=z0+j*dz):
                if runs and runs[-1][-1] == j-1:
                    runs[-1].append(j)
                else:
                    runs.append([j])
        if not runs:
            continue
        run = max(runs,key=len)
        ends = []
        for j,sg in [(run[0],-1),(run[-1],1)]:
            a,b = z0+j*dz,z0+(j+sg)*dz
            for _ in range(6):
                mid = (a+b)/2
                if visible(x=x,z=mid):
                    a = mid
                else:
                    b = mid
            ends.append((a+b)/2)
        rows.append({"x":x,"lo":ends[0],"hi":ends[1]})
    if len(rows)<8:
        raise RuntimeError("Could not trace the native eye aperture")
    return rows

def depth_y(*, x, z, fallback):
    q = cast(tree=old["tree"],x=x,z=z)[0]
    return q.y if q is not None else fallback

def atlas(*, rows, prior, center):
    edge = [(r["x"],r["lo"]) for r in rows]+[(r["x"],r["hi"]) for r in reversed(rows)]
    xmin,xmax = rows[0]["x"],rows[-1]["x"]
    segs = []
    for i,(x,z) in enumerate(edge):
        b,c = edge[(i+1)%len(edge)],edge[(i-1)%len(edge)]
        a = edge[(i+2)%len(edge)]
        dx,dz = b[0]-x,b[1]-z
        tx,tz = b[0]-c[0]+a[0]-x,b[1]-c[1]+a[1]-z
        mag = math.hypot(tx,tz) or math.hypot(dx,dz)
        nx,nz = tz/mag,-tx/mag
        mx,mz = x+dx*.5,z+dz*.5
        r = min(prior,key=lambda r:abs(r["x"]-mx))
        old_y = depth_y(x=r["x"],z=r["hi"]+.00055 if nz>0 else r["lo"]-.00055,fallback=center.y-.011)
        depths = [depth_y(x=mx+nx*d,z=mz+nz*d,fallback=old_y) for d in (.00050,.0065,.0078)]
        t = (mx-xmin)/(xmax-xmin)
        segs.append({"x":x,"z":z,"dx":dx,"dz":dz,"len2":dx*dx+dz*dz,"nx":nx,"nz":nz,
                     "mid":ease(x=min(t,1-t)/.22),"y":depths[0],"far":depths[1],"out":depths[2]})
    return {"segments":segs,"bounds":(xmin,xmax,min(z for x,z in edge),max(z for x,z in edge))}

def orbit(*, p, n, field):
    x0,x1,z0,z1 = field["bounds"]
    if not (x0-.009<p.x<x1+.009 and z0-.009<p.z<z1+.008) or p.y>centers[1 if p.x>0 else -1].y+.004:
        return zero,zero
    best,j,h = 1.,None,0.
    for a in field["segments"]:
        if a["len2"]<1e-12:
            continue
        x,z = p.x-a["x"],p.z-a["z"]
        t = clamp(x=(x*a["dx"]+z*a["dz"])/a["len2"])
        x,z = x-t*a["dx"],z-t*a["dz"]
        sq = x*x+z*z
        if sq<best:
            best,j,h = sq,a,x*a["nx"]+z*a["nz"]
    if j is None or best>.009**2:
        return zero,zero
    d = math.copysign(math.sqrt(best),h)
    if d<-.0032 or abs(p.y-j["y"])>.0055+max(0.,d)*1.1:
        return zero,zero
    fy = depth_y(x=p.x,z=p.z,fallback=j["y"])
    wall = (1.-ease(x=(p.y-fy-.0015)/.0045))*(.55+.45*ease(x=(-n.y+.08)/.67))
    if d<0:
        wall *= bell(x=p.y-j["y"],core=.0025,end=.007)
    upper = ease(x=(j["nz"]+.40)/.80)
    mid = j["mid"]
    rise = ease(x=(d+.00065)/(.00255+.00035*upper))
    crest = rise*(1.-ease(x=(d-.00175)/(.0030+.0012*upper)))
    turn = bell(x=d+.00050,core=.00024,end=.00215)
    dy = mid*(-(.00066+.00083*upper)*crest+(.00024+.00015*upper)*turn)
    dy += (1.-mid)*.00112*bell(x=d-.00015,core=.00038,end=.00365)
    slide = -mid*(.00028+.00015*upper)*crest
    u = clamp(x=(d-.00050)/.006)
    far_tangent = clamp(x=(j["out"]-j["far"])*(.006/.0013),lo=-.006,hi=.008)
    y = j["y"]+(j["far"]-j["y"])*(u+u*u-u*u*u)+far_tangent*(u*u*u-u*u)
    relax = clamp(x=y-p.y,lo=-.00068,hi=.00104)
    blend = ease(x=d/.0015)*(1.-ease(x=(d-.0034)/.0043))
    dy_support = mid*blend*((1.-upper)*relax-.00026*upper*bell(x=d-.004,core=.0008,end=.0036))
    return Vector((slide*j["nx"],dy,slide*j["nz"]))*wall,Vector((0,dy_support,0))*wall

jaw, ear = {}, {}
for s in eyes:
    outer = sorted((p for p in old["p"] if 1.609<p.z<1.649 and -.018<p.y<.084 and s*p.x>.055),
                   key=lambda p:s*p.x,reverse=True)[:16]
    ear[s] = sum(p.y for p in outer)/len(outer) if outer else .035
    yc = ear[s]-.019
    hits = []
    for i in range(-8,9):
        q,n,_,_ = old["tree"].ray_cast(Vector((s*.16,yc+i*.0022,1.572)),Vector((-s,0,0)),.13)
        if q is not None and .039<s*q.x<.069 and s*n.x>.35:
            hits.append((q.x*s-.52*abs(q.y-yc),q))
    jaw[s] = max(hits,key=lambda a:a[0])[1] if hits else Vector((s*.051,yc,1.572))

def mandibular(*, p, n):
    s = 1 if p.x>0 else -1
    a = jaw[s]
    lateral = ease(x=(s*n.x-.08)/.58)*bell(x=p.x-a.x,core=.006,end=.021)
    rear = bell(x=p.y-a.y,core=.004,end=.027)
    angle = bell(x=p.z-a.z,core=.004,end=.021)
    cheek = bell(x=p.z-1.593,core=.003,end=.017)*bell(x=p.y-a.y+.010,core=.004,end=.022)
    cheek *= 1.-ease(x=(p.y-ear[s]+.013)/.012)
    return Vector((s*.00238*lateral*rear*angle,.00110*lateral*cheek,0))

def area(*, skin, globe, depth, vector, step=.00049):
    w = Vector(vector).normalized()
    right = Vector((0,0,1)).cross(w).normalized()
    up = w.cross(right)
    shift = forward*depth
    p = [v+shift-focus for v in globe["p"]]
    u,v = [q.dot(right) for q in p],[q.dot(up) for q in p]
    origin = focus+w*.907
    mask = set()
    for i in range(math.floor(min(u)/step),math.ceil(max(u)/step)+1):
        a = origin+right*(i*step)
        for j in range(math.floor(min(v)/step),math.ceil(max(v)/step)+1):
            q = a+up*(j*step)
            e = globe["tree"].ray_cast(q-shift,-w,1.12)[3]
            if e is not None:
                b = skin.ray_cast(q,-w,1.12)[3]
                if b is None or e<b-.000005:
                    mask.add((i,j))
    parts = []
    seen = set()
    for root in mask:
        if root in seen:
            continue
        queue = [root]
        seen.add(root)
        for i,j in queue:
            for di,dj in [(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]:
                t = i+di,j+dj
                if t in mask and t not in seen:
                    queue.append(t)
                    seen.add(t)
        parts.append(len(queue))
    parts.sort(reverse=True)
    return {"area_mm2":max(parts,default=0)*(step*1000)**2,"island_px":max(parts[1:],default=0)}

def measure(*, skin, depth):
    return {v:{s:area(skin=skin,globe=g,depth=depth,vector=d) for s,g in globes.items()} for v,d in views.items()}

def quality(*, mesh):
    bad, folded = 0,0
    for a,b,c in old["tris"]:
        p,q,r = (old["p"][i] for i in (a,b,c))
        if not 1.537<max(p.z,q.z,r.z)<1.693 or p.y>.094:
            continue
        P,Q,R = (mesh["p"][i] for i in (a,b,c))
        u,v = (q-p).cross(r-p),(Q-P).cross(R-P)
        bad += u.length>1e-10 and v.length<u.length*.12
        folded += u.length>1e-10 and u.dot(v)<0
    return {"collapsed":bad,"reversed":folded}

base = measure(skin=old["tree"],depth=0.)
reference = measure(skin=old["tree"],depth=.00130)
before = {s:trace(globe=g,depth=0.) for s,g in globes.items()}
jk = key(obj=body,name="F090_RearMandibularTurn")
rk = key(obj=body,name="F090_SeatedGlobe_ContinuousTarsalRoll")
sk = key(obj=body,name="F090_OrbitalSupport_IntoMalarPlane")
write(obj=body,k=jk,delta=[mandibular(p=p,n=n) for p,n in native])
trials, candidates = [],[]
for depth in (.00130,.00095):
    rows = {s:trace(globe=g,depth=depth) for s,g in globes.items()}
    fields = {s:atlas(rows=rows[s],prior=before[s],center=centers[s]) for s in eyes}
    pair = [orbit(p=p,n=n,field=fields[1 if p.x>0 else -1]) for p,n in native]
    write(obj=body,k=rk,delta=[a for a,b in pair])
    write(obj=body,k=sk,delta=[b for a,b in pair])
    for gain in (1.,.86,1.12):
        rk.value,sk.value = gain,min(1.,gain+.06)
        bpy.context.view_layer.update()
        m = snapshot(obj=body)
        q = quality(mesh=m)
        vis = measure(skin=m["tree"],depth=depth)
        f = min(x["area_mm2"] for x in vis["front"].values())
        n = min(vis[f"quarter_{s}"][s]["area_mm2"] for s in eyes)
        a = min(vis[f"quarter_{s}"][-s]["area_mm2"] for s in eyes)
        p = min(vis[f"profile_{s}"][s]["area_mm2"] for s in eyes)
        safe = not any(q.values()) and all(vis[v][s]["island_px"]<=max(3,base[v][s]["island_px"]) for v in views for s in eyes)
        rec = {"seat_mm":depth*1000,"gain":gain,"front":f,"near":n,"far":a,"profile":p,"triangles":q,"safe":safe}
        trials.append(rec)
        penalty = .30*max(0,165-f)+.65*max(0,130-n)+max(0,90-a)+1.5*max(0,20-p)
        if safe:
            candidates.append((penalty+abs(gain-1)*4+(depth<.001)*1.5,rec,pair,rows))
    if any(r["safe"] and r["front"]>=165 and r["near"]>=130 and r["far"]>=90 and r["profile"]>=20 for r in trials):
        break
if not candidates:
    for k in (sk,rk,jk):
        body.shape_key_remove(k)
    raise RuntimeError(json.dumps({"Tarin_F090_rejected_trials":trials}))
_,chosen,pair,rows = min(candidates,key=lambda c:c[0])
depth,gain = chosen["seat_mm"]/1000,chosen["gain"]
write(obj=body,k=rk,delta=[a for a,b in pair])
write(obj=body,k=sk,delta=[b for a,b in pair])
rk.value,sk.value = gain,min(1.,gain+.06)
actual, final_globes = {}, {}
for s,o in eyes.items():
    shift = forward*depth
    k = key(obj=o,name="F090_SymmetricGlobeSeating")
    write(obj=o,k=k,delta=[shift]*len(k.data))
    bpy.context.view_layer.update()
    g = snapshot(obj=o)
    if max((q-p-shift).length for p,q in zip(globes[s]["p"],g["p"]))>1e-6:
        o.shape_key_remove(k)
        m = o.matrix_world.copy()
        m.translation += shift
        o.matrix_world = m
        bpy.context.view_layer.update()
        g = snapshot(obj=o)
    assert len(g["p"])==len(globes[s]["p"]) and max((q-p-shift).length for p,q in zip(globes[s]["p"],g["p"]))<2e-6
    actual[s] = tuple(sum((q-p)[i] for p,q in zip(globes[s]["p"],g["p"]))/len(g["p"]) for i in range(3))
    final_globes[s] = g
final = snapshot(obj=body)
protected = max((q-p).length for p,q in zip(old["p"],final["p"]) if p.z<1.537 or p.z>1.696 or p.y>.098)
assert protected<2e-6 and final["polys"]==old["polys"] and set(scene.objects.keys())==inventory
LANDMARKS = {}
for s in eyes:
    LANDMARKS[f"globe_center_{s}"] = tuple(centers[s]+Vector(actual[s]))
    a = jaw[s]
    q = final["tree"].ray_cast(Vector((s*.16,a.y,a.z)),Vector((-s,0,0)),.13)[0]
    LANDMARKS[f"jaw_turn_{s}"] = tuple(q if q is not None else a)
    r = rows[s][len(rows[s])//2]
    for label,z in [("upper",r["hi"]+.0017),("lower",r["lo"]-.0017)]:
        q = cast(tree=final["tree"],x=r["x"],z=z)[0]
        if q is not None:
            LANDMARKS[f"{label}_lid_crest_sample_{s}"] = tuple(q)
visible = {v:{s:area(skin=final["tree"],globe=g,depth=0.,vector=d) for s,g in final_globes.items()} for v,d in views.items()}
print(json.dumps({"Tarin_F090":{"chosen":chosen,"trials":trials,"original":base,"seat_only_1p30mm":reference,
                  "final":visible,"globe_world_delta_m":actual,"protected_max_drift_m":protected,
                  "topology":quality(mesh=final),"landmarks":LANDMARKS,"ear_and_hair":"retained per measured scope"}}))