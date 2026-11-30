from bisect import bisect_left
from collections import Counter
from hashlib import sha256
from array import array
from mathutils.bvhtree import BVHTree

def smooth(a, b, x):
    u = min(1.0, max(0.0, (x-a)/(b-a)))
    return u*u*(3-2*u)

def fall(x, c, r):
    return max(0.0, 1-((x-c)/r)**2)**3

def limit(v, n):
    return v if v.length <= n else v*(n/v.length)

def mesh_sample(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        return dict(vertices=[ev.matrix_world @ v.co for v in me.vertices],
                    faces=[tuple(p.vertices) for p in me.polygons])
    finally:
        ev.to_mesh_clear()

def tree(samples):
    vs, fs = [], []
    for sample in samples:
        n = len(vs)
        v, f = sample["vertices"], sample["faces"]
        assert all(0 <= i < len(v) for p in f for i in p), "Invalid local mesh index"
        vs.extend(v)
        fs.extend(tuple(i+n for i in p) for p in f)
    return BVHTree.FromPolygons(vs, fs)

def cast(bvh, p, d):
    return bvh.ray_cast(Vector(p), Vector(d), 0.62)[0]

def front(bvh, x, z):
    return cast(bvh=bvh, p=(x,-0.30,z), d=(0,1,0))

def fingerprint(obj, names):
    me = obj.data
    def digest(data):
        buf = array('f', [0])*(3*len(data))
        data.foreach_get("co", buf)
        return sha256(buf.tobytes()).hexdigest()
    topo = sha256(repr([tuple(p.vertices) for p in me.polygons]).encode()).hexdigest()
    keys = {n:digest(data=me.shape_keys.key_blocks[n].data) for n in names}
    return dict(source=digest(data=me.vertices), topology=topo, keys=keys, uv=list(me.uv_layers.keys()))

def cage(obj):
    if not obj.data.shape_keys:
        obj.shape_key_add(name="Basis", from_mix=False)
    k = obj.shape_key_add(name="R76 sampling", from_mix=True)
    points = [obj.matrix_world @ v.co for v in k.data]
    obj.shape_key_remove(k)
    return points

def layer(obj, name, deltas):
    keys = obj.data.shape_keys.key_blocks
    key = keys.get(name) or obj.shape_key_add(name=name, from_mix=False)
    key.value = 0.0
    inv = obj.matrix_world.to_3x3().inverted()
    for i, delta in enumerate(deltas):
        key.data[i].co = key.relative_key.data[i].co + inv @ delta
    key.value = 1.0
    return key

def neighbors(obj):
    adj = [[] for _ in obj.data.vertices]
    for e in obj.data.edges:
        a,b = e.vertices
        adj[a].append(b)
        adj[b].append(a)
    return adj

def fair(pts, adj, weights, passes):
    cur = pts[:]
    for i in range(passes):
        fac = 0.48 if i%2 == 0 else -0.17
        cur = [p+(sum((cur[j]-p for j in link),Vector((0,0,0)))/len(link))*(fac*w)
               if link and w > 0 else p for p,link,w in zip(cur,adj,weights)]
    return cur

def incidence(faces):
    edges = Counter(tuple(sorted((p[i-1],j))) for p in faces for i,j in enumerate(p))
    return dict(boundary=sum(n==1 for n in edges.values()), nonmanifold=sum(n>2 for n in edges.values()),
                tris=sum(len(p)-2 for p in faces), quads=sum(len(p)==4 for p in faces))

body = bpy.data.objects["SM_BaseBody"]
sides = {-1:"R", 1:"L"}
ears = {s:bpy.data.objects["SM_Ear_ConchaHelix_"+tag] for s,tag in sides.items()}
hair = [bpy.data.objects[n] for n in ("SM_Hair_CroppedScalp","SM_Hair_BrowRoll","SM_Hair_NapeRoll")]
scoped = [body,*ears.values(),*hair]
eye_objs = [o for o in scene.objects if o.type=="MESH" and
            (o.name.startswith("SM_Eye") or "eyeball" in o.name.lower()) and
            not any(t in o.name.lower() for t in ("lid","lash","brow","socket"))]
assert eye_objs and body.vertex_groups.get("ANAT_Head")

def inventory():
    return sorted((o.name,len(o.data.vertices),len(o.data.polygons)) for o in scene.objects if o.type=="MESH")

bpy.context.view_layer.update()
inv0 = inventory()
active = {o.name:o.active_shape_key_index for o in scoped}
old_keys = {o.name:list(o.data.shape_keys.key_blocks.keys()) if o.data.shape_keys else [] for o in scoped+eye_objs}
finger0 = {o.name:fingerprint(obj=o,names=old_keys[o.name]) for o in scoped+eye_objs}
orig = {o.name:mesh_sample(obj=o) for o in scoped}
eye_samples = [mesh_sample(obj=o) for o in eye_objs]
skin0 = tree(samples=[orig[body.name]])
eyes = tree(samples=eye_samples)
step = 0.00030
xs = [0.009+i*step for i in range(183)]
zs = [1.638+i*step for i in range(116)]
front_eye = {(s,i,j):e.y for s in sides for i,x in enumerate(xs) for j,z in enumerate(zs)
             if (e:=front(bvh=eyes,x=s*x,z=z)) is not None}

def aperture(skin):
    cols, areas = {}, {}
    for s in sides:
        slices, pixels = {}, 0
        for i,x in enumerate(xs):
            hits = [j for j,z in enumerate(zs) if (s,i,j) in front_eye and
                    ((h:=front(bvh=skin,x=s*x,z=z)) is None or front_eye[s,i,j]<h.y)]
            pixels += len(hits)
            if hits:
                runs = [[hits[0]]]
                for j in hits[1:]:
                    if j>runs[-1][-1]+1:
                        runs.append([])
                    runs[-1].append(j)
                r = max(runs,key=len)
                slices[x] = (zs[r[0]]-step/2,zs[r[-1]]+step/2)
        cols[s] = sorted(slices.items())
        areas[s] = round(pixels*step*step*1e6,2)
    return cols, areas

def witness(skin):
    vals = {}
    for s in sides:
        d = Vector((s*0.749,0.661,0)).normalized()
        u = Vector((d.y,-d.x,0))
        for i in (-2,-1,0,1,2):
            for j in (-1,0,1):
                p = Vector((s*0.04032,-0.05567,1.65525))+u*(0.00045*i)+Vector((0,0,0.00045*j))-d*0.15
                a,b = cast(bvh=eyes,p=p,d=d),cast(bvh=skin,p=p,d=d)
                if a is not None and b is not None:
                    vals[f"{s}/{i}/{j}"] = round(max(0.0,(b-a).dot(d))*1000,3)
    return vals

def oblique(skin):
    out = {}
    for s in sides:
        d = Vector((-s*0.749,0.661,0)).normalized()
        u = Vector((d.y,-d.x,0))
        n = Counter()
        for i in range(-145,146):
            for z in zs[::2]:
                p = Vector((0,-0.047,z))+u*(0.00048*i)-0.23*d
                a = cast(bvh=eyes,p=p,d=d)
                if a is not None:
                    b = cast(bvh=skin,p=p,d=d)
                    if b is None or (b-a).dot(d)>0:
                        n["L" if a.x>0 else "R"] += 1
        out[sides[s]] = {t:round(n[t]*0.288,2) for t in sides.values()}
    return out

profiles, area0 = aperture(skin=skin0)
w0 = witness(skin=skin0)
rings, abscissae = {}, {}
for s,cols in profiles.items():
    abscissae[s] = [x for x,_ in cols]
    rings[s] = [dict(x=x,z=hi,upper=True) for x,(_,hi) in cols]
    rings[s] += [dict(x=x,z=lo,upper=False) for x,(lo,_) in reversed(cols)]

def lid_station(a,z,ring):
    best = None
    for p,q in zip(ring,ring[1:]+ring[:1]):
        x,y = p["x"],p["z"]
        dx,dz = q["x"]-x,q["z"]-y
        t = min(1.0,max(0.0,((a-x)*dx+(z-y)*dz)/max(dx*dx+dz*dz,1e-12)))
        u,v = x+t*dx,y+t*dz
        rr = (a-u)**2+(z-v)**2
        if best is None or rr<best["distance_sq"]:
            best = dict(distance_sq=rr,x=u,z=v,upper=p["upper"])
    return best

pbody = cage(obj=body)
face, orbit, opening = [], [], []
for p in pbody:
    x,y,z = p
    s = 1 if x>=0 else -1
    a = abs(x)
    gate = 1-smooth(-0.043,-0.013,y)
    malar = gate*fall(a,0.052,0.026)*fall(z,1.635+0.19*(a-0.052),0.020)
    hollow = gate*fall(a,0.052,0.026)*fall(z,1.611+0.21*(a-0.052),0.022)
    verm = 1-smooth(-0.081,-0.072,y)
    bow = fall(x,0.0073 if s>0 else -0.0070,0.008)
    center = fall(a,0,0.009)
    dy = -0.0032*malar+0.00185*hollow-0.00145*fall(a,0.023,0.012)*fall(z,1.585,0.010)*verm
    dy += verm*(0.00135*fall(a,0,0.019)*fall(z,1.576,0.0048)
                -0.00105*fall(a,0.010,0.014)*fall(z,1.5796,0.0033)
                +0.00078*fall(a,0,0.019)*fall(z,1.587,0.0048)
                -0.00118*bow*fall(z,1.5885,0.0055)+0.00092*fall(a,0,0.022)*fall(z,1.568,0.006))
    dy -= 0.00160*fall(a,0,0.014)*fall(z,1.6531,0.0067)*(1-smooth(-0.071,-0.057,y))
    dz = verm*((0.00114*bow-0.00072*center)*fall(z,1.586,0.009)
               -0.00052*fall(a,0.024,0.009)*fall(z,1.582,0.006))
    face.append(Vector((s*0.00075*malar,dy,dz)))
    orbit.append(Vector((0,0,0)))
    opening.append(Vector((0,0,0)))
    ring,cols,xx = rings[s],profiles[s],abscissae[s]
    if len(xx)<2 or not (0.009<a<0.067 and 1.634<z<1.678 and y<-0.033):
        continue
    r = lid_station(a=a,z=z,ring=ring)
    i = min(len(xx)-1,max(1,bisect_left(xx,a)))
    lane = min(1.0,max(0.0,(a-xx[i-1])/(xx[i]-xx[i-1])))
    lo,hi = (v+(w-v)*lane for v,w in zip(cols[i-1][1],cols[i][1]))
    inside = xx[0]<a<xx[-1] and lo<z<hi
    d = math.sqrt(r["distance_sq"])*(-1 if inside else 1)
    skin = front(bvh=skin0,x=x,z=z)
    iso = (1-smooth(0.0035,0.0105,abs(y-skin.y))) if skin is not None else 0.0
    contact = front(bvh=eyes,x=x,z=z)
    tuck = 0.0
    if contact is not None:
        target = contact.y+0.00050-0.00100*smooth(-0.00055,0.00135,d)
        tuck = max(-0.00120,min(0.00225,target-y))*fall(d,0.00035,0.0037)*0.79
        tuck *= 1-smooth(0.004,0.010,abs(tuck)+abs(y-contact.y))
    if not inside or d>-0.0028:
        relief = (0.00142 if r["upper"] else 0.00118)*fall(d,0.0062,0.0078)
        roll = (0.00087 if r["upper"] else 0.00061)*fall(d,0.00155,0.00265)
        orbit[-1].y = iso*(relief-roll)+tuck
    t = min(1.0,max(0.0,(r["x"]-xx[0])/max(xx[-1]-xx[0],0.001)))
    w = iso*fall(d,0.0001,0.0055)*(math.sin(math.pi*t)**0.62)
    if not r["upper"]:
        opening[-1].z = -w*(0.00036+0.00018*smooth(0.30,0.87,t))
        opening[-1].x = -s*0.00016*w*smooth(0.52,0.88,t)

layer(obj=body,name="R76 Malar planes and rounded vermilion",deltas=face)
seat = layer(obj=body,name="R76 Globe fitted orbital section",deltas=orbit)
release = layer(obj=body,name="R76 Lower margin aperture",deltas=opening)
trials = []
for mv,lv in [(1,1),(1,0.55),(0.75,1.25),(0.55,0.85),(0.4,0.35),(0,0)]:
    seat.value,release.value = mv,lv
    bpy.context.view_layer.update()
    b = tree(samples=[mesh_sample(obj=body)])
    pc,ar = aperture(skin=b)
    w = witness(skin=b)
    dif = [ar[s]-area0[s] for s in sides]
    widen = max((max(0.0,(pc[s][-1][0]-pc[s][0][0])-(profiles[s][-1][0]-profiles[s][0][0]))
                 for s in sides if pc[s] and profiles[s]),default=0.0)
    gap = max((w[k]-v for k,v in w0.items() if k in w),default=0.0)
    penalty = sum(abs(d-6.0)+5*max(0.0,-d-1.0,d-9.5) for d in dif)
    trials.append(dict(score=penalty+24*max(0.0,gap-0.35)+14000*max(0.0,widen-0.00030)+3*(1-mv),
                       seat=seat.value,release=release.value,aperture=ar,gap_delta_mm=gap,widening_mm=1000*widen))
best = min(trials,key=lambda t:t["score"])
seat.value,release.value = best["seat"],best["release"]
bpy.context.view_layer.update()
skin1 = tree(samples=[mesh_sample(obj=body)])

bounds = {}
for s,obj in ears.items():
    sample = orig[obj.name]["vertices"]
    z0,z1 = min(p.z for p in sample),max(p.z for p in sample)
    x0,x1 = min(s*p.x for p in sample),max(s*p.x for p in sample)
    y0,y1 = min(p.y for p in sample),max(p.y for p in sample)
    bounds[s] = dict(z0=z0,z1=z1,y0=y0,y1=y1,x0=x0,x1=x1)
    pts = cage(obj=obj)
    def h(p): return (p.z-z0)/max(z1-z0,0.001)
    def free(p): return smooth(0.13,0.60,(s*p.x-x0)/max(x1-x0,0.001))
    mid = sorted(p.y for p in pts if 0.12<h(p)<0.32 and free(p)>0.35)
    cy = mid[len(mid)//2] if mid else (y0+y1)*0.5
    width = min(0.012,max(0.005,0.37*(y1-y0)))
    wt = [free(p)*(1-smooth(0.23,0.42,h(p))) for p in pts]
    rounded = fair(pts=pts,adj=neighbors(obj=obj),weights=wt,passes=10)
    ds = []
    for p,q,w in zip(pts,rounded,wt):
        u = smooth(-0.045,0.26,h(p))
        cap = width*math.sqrt(max(0.08,1-(1-u)**2))
        spill = (p.y-cy)-max(-cap,min(cap,p.y-cy))
        d = limit(v=q-p+Vector((s*0.00075*w*fall(p.y,cy,width),-0.46*w*spill,0)),n=0.0025)
        d.x = s*min(s*d.x,max(0,x1-s*p.x))
        ds.append(d)
    layer(obj=obj,name="R76 Rounded lobule and continuous lower helix",deltas=ds)

for obj in hair:
    pts = cage(obj=obj)
    scalp = obj==hair[0]
    ds,weights = [],[]
    for p in pts:
        s = 1 if p.x>=0 else -1
        r = bounds[s]
        yc = 0.5*(r["y0"]+r["y1"])
        w = smooth(0.053,0.073,abs(p.x))*fall(p.y,yc,0.042)*fall(p.z,r["z1"]+0.006,0.025)
        side = cast(bvh=skin1,p=(s*0.20,p.y,p.z),d=(-s,0,0)) if w>0 else None
        gap = abs(p.x)-s*side.x if side is not None else 0.0
        dx = w*(0.00085*fall(gap,0,0.0025)-0.00070*smooth(0.004,0.011,gap)) if scalp else -w*0.0035*smooth(0.0009,0.008,gap)
        dz = 0 if scalp else 0.0034*w*smooth(-0.001,0.004,gap)
        ds.append(Vector((s*dx,0,dz)))
        weights.append(0.0 if scalp else w*smooth(0.002,0.007,gap))
    fitted = [p+d for p,d in zip(pts,ds)]
    eased = fair(pts=fitted,adj=neighbors(obj=obj),weights=weights,passes=4)
    ds = [d+limit(v=q-p,n=0.00045) for d,p,q in zip(ds,fitted,eased)]
    layer(obj=obj,name="R76 Temple clearance and scalp continuity",deltas=ds)

bpy.context.view_layer.update()
final = {o.name:mesh_sample(obj=o) for o in scoped}
assert inv0==inventory()
assert all(fingerprint(obj=o,names=old_keys[o.name])==finger0[o.name] for o in scoped+eye_objs)
assert all(orig[n]["faces"]==m["faces"] and len(orig[n]["vertices"])==len(m["vertices"]) for n,m in final.items())
assert all(mesh_sample(obj=o)==m for o,m in zip(eye_objs,eye_samples))
body_delta = [(b-a).length for a,b in zip(orig[body.name]["vertices"],final[body.name]["vertices"])
              if a.z<1.548 or a.z>1.685 or a.y>0.005]
assert max(body_delta,default=0)<0.00001
hair_fixed = [mesh_sample(obj=o) for o in scene.objects
              if o.type=="MESH" and o.name.startswith("SM_Hair") and o not in hair]

def ear_views(samples):
    occluder = tree(samples=[samples[body.name],*[samples[o.name] for o in hair],*hair_fixed])
    views = {}
    for s,obj in ears.items():
        r,ear = bounds[s],tree(samples=[samples[obj.name]])
        for angle,d in [("side",Vector((-s,0,0))),("oblique",Vector((-s*0.749,0.661,0)).normalized())]:
            u,n = Vector((d.y,-d.x,0)),Counter()
            for i in range(-36,37):
                for j in range(75):
                    z = r["z0"]+j*0.00085
                    p = Vector((s*r["x1"],(r["y0"]+r["y1"])/2,z))+u*(i*0.00085)-0.2*d
                    a = cast(bvh=ear,p=p,d=d)
                    if a is not None:
                        b = cast(bvh=occluder,p=p,d=d)
                        if b is None or (b-a).dot(d)>0:
                            n["upper" if z>r["z1"]-0.013 else "lobe" if z<r["z0"]+0.014 else "mid"]+=1
            views[sides[s]+"/"+angle] = {k:round(n[k]*0.85**2,2) for k in ("upper","mid","lobe")}
    return views

LANDMARKS = {}
final_profiles,area1 = aperture(skin=skin1)
for s,cols in final_profiles.items():
    if cols:
        for label,(x,(lo,hi)) in [("medial",cols[0]),("lateral",cols[-1])]:
            p = front(bvh=skin1,x=s*x,z=(lo+hi)/2)
            if p is not None: LANDMARKS[sides[s]+"_"+label+"_lid"] = tuple(p)
sections = dict(bridge=dict(x=0,z=1.6531), upper_lip=dict(x=0.0073,z=1.5885),
                lower_lip=dict(x=0,z=1.576), chin=dict(x=0,z=1.547),
                malar_L=dict(x=0.052,z=1.635), lower_cheek_L=dict(x=0.052,z=1.611),
                malar_R=dict(x=-0.052,z=1.635), lower_cheek_R=dict(x=-0.052,z=1.611))
coordinate_checks = {}
for n,q in sections.items():
    a,b = front(bvh=skin0,**q),front(bvh=skin1,**q)
    if b is not None:
        LANDMARKS[n] = tuple(b)
        if a is not None: coordinate_checks[n] = dict(before=tuple(a),after=tuple(b),dy_mm=round((b.y-a.y)*1000,3))
for o in scoped:
    o.active_shape_key_index = active[o.name]
print("TARIN_R76 "+json.dumps(dict(front_before_mm2=area0,front_after_mm2=area1,selected=best,
    oblique_before_mm2=oblique(skin=skin0),oblique_after_mm2=oblique(skin=skin1),
    witness_before_mm=w0,witness_after_mm=witness(skin=skin1),ear_before_mm2=ear_views(samples=orig),
    ear_after_mm2=ear_views(samples=final),protected_max_m=max(body_delta,default=0),
    evaluated_topology={n:incidence(faces=m["faces"]) for n,m in final.items()},landmarks=LANDMARKS,
    section_coordinates=coordinate_checks,source_fingerprints=finger0,
    repair_fingerprints={o.name:fingerprint(obj=o,names=list(o.data.shape_keys.key_blocks.keys())) for o in scoped})))