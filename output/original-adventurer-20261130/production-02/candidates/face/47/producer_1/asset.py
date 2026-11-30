from mathutils.bvhtree import BVHTree

def sat(t):
    return min(1., max(0., t))

def ramp(x, lo, hi):
    t = sat((x-lo)/(hi-lo))
    return t**3*(10+t*(-15+6*t))

def band(x, lo, a, b, hi):
    return ramp(x, lo, a)*(1-ramp(x, b, hi))

def snap(obj):
    e = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = e.to_mesh()
    try:
        return [(e.matrix_world @ v.co)*1000 for v in m.vertices], [tuple(p.vertices) for p in m.polygons]
    finally:
        e.to_mesh_clear()

def tree(v, f):
    return BVHTree.FromPolygons(v, f, all_triangles=False)

def network(v, f):
    adj, edges = [set() for p in v], {}
    for k, face in enumerate(f):
        for i,j in zip(face, face[1:]+face[:1]):
            adj[i].add(j)
            adj[j].add(i)
            edges.setdefault((min(i,j),max(i,j)), []).append(k)
    return adj, edges

def normals(v, f):
    return [sum(((v[g[j]]-v[g[0]]).cross(v[g[j+1]]-v[g[0]]) for j in range(1,len(g)-1)), Vector()) for g in f]

def fair(v, f, adj, mask, steps, cap, tangent):
    fn, n, cur = normals(v, f), [Vector() for p in v], v[:]
    for g, q in zip(f, fn):
        for i in g:
            n[i] += q
    active = {}
    for i, w in mask.items():
        weights = {j:1/max(1.2,(v[j]-v[i]).length) for j in adj[i]}
        if weights:
            total = sum(weights.values())
            active[i] = (w, [(j,k/total) for j,k in weights.items()], n[i].normalized())
    for k in range(steps):
        nxt = cur[:]
        for i,(w,neighbors,normal) in active.items():
            lap = sum(((cur[j]-cur[i])*a for j,a in neighbors),Vector())
            d = cur[i]-v[i]+.58*w*(tangent*lap+(1-tangent)*normal*lap.dot(normal))
            nxt[i] = v[i]+d*min(1,cap/max(1e-8,d.length))
        cur = nxt
    return cur

def write(obj, before, after, label, field=None):
    raw = obj.data.vertices
    inv = obj.matrix_world.to_3x3().inverted()
    if len(raw)==len(before):
        delta = [q-p for p,q in zip(before,after)]
    else:
        assert field is not None, (obj.name,len(raw),len(before))
        delta = [field((obj.matrix_world @ v.co)*1000) for v in raw]
    if obj.data.shape_keys or field is None:
        if obj.data.shape_keys is None:
            obj.shape_key_add(name="Basis", from_mix=False)
        assert obj.data.shape_keys.use_relative
        key = obj.shape_key_add(name=label, from_mix=False)
        ref = key.relative_key
        for i,d in enumerate(delta):
            key.data[i].co = ref.data[i].co + (inv @ d)*.001
        key.value = 1.
        obj.data.shape_keys.update_tag()
    else:
        for v,d in zip(raw,delta):
            if d.length_squared:
                v.co = v.co+(inv @ d)*.001
    obj.data.update()
    obj.update_tag()

def profile(z):
    zz = (1542,1546,1552,1556,1560,1564,1568,1572,1575,1578)
    yy = (-81.5,-81.9,-82.9,-83.6,-83.2,-82.1,-81.1,-80.8,-82.2,-87.)
    sec = [(b-a)/(d-c) for a,b,c,d in zip(yy,yy[1:],zz,zz[1:])]
    m = [0.]+[math.copysign(min(abs(2*a*b/(a+b)),1.24*min(abs(a),abs(b))),a) if a*b>0 else 0. for a,b in zip(sec,sec[1:])]+[0.]
    i = min(len(sec)-1,sum(z>=k for k in zz[1:]))
    h = zz[i+1]-zz[i]
    t = sat((z-zz[i])/h)
    s = ramp(t,0,1)
    return (1-s)*yy[i]+s*yy[i+1]+h*(m[i]*t*(1-t)**3*(1+3*t)-m[i+1]*t**3*(1-t)*(4-3*t))

def lower(p):
    x,y,z = p
    a = abs(x)
    if a>36 or y>-57 or not 1539<z<1594:
        return p.copy()
    d = min(8.,max(0.,profile(z)+2.65*ramp(a,1,19)-y))
    d *= band(z,1539,1544,1575.8,1579.2)*(1-ramp(a,19,35))
    roll = ramp(a,7,20)*(1-ramp(a,22,31))*band(z,1576.7,1580,1586,1593)
    return p+Vector((0,(d+roll*(2.65+.45*ramp(z,1582,1586)))*(1-ramp(y,-74,-57)),0))

inventory = set(scene.objects.keys())
body = bpy.data.objects["SM_BaseBody"]
crop = bpy.data.objects["SM_Hair_CroppedScalp"]
ears = {s:bpy.data.objects["SM_Ear_ConchaHelix_"+tag] for s,tag in ((1,"L"),(-1,"R"))}
base, faces = snap(obj=body)
adj, edges = network(base,faces)
mid = {e:(base[e[0]]+base[e[1]])*.5 for e in edges if abs(base[e[0]].x)<65 and 1538<base[e[0]].z<1674}
targets = {}
for s in (-1,1):
    for x,y,z in ((51.10,-49.14,1664.98),(52.47,-46.42,1649.64),(53.24,-43.39,1651.43),(26.53,-74.17,1545.98)):
        p = Vector((s*x,y,z))
        e = min(mid,key=lambda e:(mid[e]-p).length_squared if len(edges[e])==2 else 1e9)
        targets[e] = {"site_error_mm":round((mid[e]-p).length,2)}
def angles(v):
    n = normals(v,faces)
    return {e:round(math.degrees(n[edges[e][0]].angle(n[edges[e][1]],0.)),2) for e in targets}

orb = [Vector((s*x,y,z)) for s in (-1,1) for x,y,z in ((51.1,-49.1,1665),(52.5,-46.4,1649.6),(53.2,-43.4,1651.4),(51.5,-46.8,1656.2))]
om, jm = {}, {}
for i,p in enumerate(base):
    x,y,z = p
    if 41<abs(x)<63 and -61<y<-31 and 1640<z<1673:
        d = min(Vector(((x-c.x)*1.18,(y-c.y)*.82,(z-c.z)*.94)).length for c in orb)
        om[i] = (1-ramp(d,2.1,8.7))*ramp(abs(x),41,48)*(1-ramp(z,1667,1673))
    if 15<abs(x)<38 and -87<y<-62 and 1540<z<1563:
        d = Vector((abs(x)-26.53,(y+74.17)*.82,(z-1545.98)*.85)).length
        jm[i] = (1-ramp(d,2.4,11.6))*ramp(z,1540,1544)
orbital = fair(base,faces,adj,om,8,2.8,.36)
mouth = fair([lower(p) for p in base],faces,adj,jm,6,1.65,.37)
eye_meshes = [snap(obj=o) for o in scene.objects if o.type=="MESH" and o.name.startswith("SM_Eye")]
globes = {}
for s in (-1,1):
    globes[s] = [tree(v,g) for v,f in eye_meshes if (g:=[p for p in f if all(s*v[i].x>0 for i in p)])]

def probe(skin, side, az):
    out = Vector((math.sin(az),-math.cos(az),0))
    h = Vector((-out.y,out.x,0))
    start = Vector((side*32,-62,1656))+out*240
    grid, lit, jumps = {}, set(), []
    for i in range(-36,37):
        for j in range(-24,25):
            p = start+h*(i*.6)+Vector((0,0,j*.6))
            b = skin.ray_cast(p,-out,400)[3]
            g = min((t for q in globes[side] if (t:=q.ray_cast(p,-out,400)[3]) is not None),default=1e6)
            if b is None and g==1e6:
                continue
            seen = g<(b if b is not None else 1e6)
            grid[i,j] = (seen,g if seen else b)
            if seen:
                lit.add((i,j))
    area, components = len(lit)*.36, 0
    for (i,j),(seen,d) in grid.items():
        for k in ((i+1,j),(i,j+1)):
            if k in grid and grid[k][0]!=seen:
                jumps.append(abs(d-grid[k][1]))
    while lit:
        todo, n = [lit.pop()], 1
        for i,j in todo:
            for k in ((i+1,j),(i-1,j),(i,j+1),(i,j-1)):
                if k in lit:
                    lit.remove(k)
                    todo.append(k)
                    n += 1
        components += int(n>=2)
    jumps.sort()
    return {"area_mm2":round(area,2),"components":components,"p90_mm":round(jumps[int(.9*(len(jumps)-1))],2) if jumps else 0,"max_mm":round(max(jumps,default=0.),2)}

views = {"front":0.,"quarter":-.67,"profile":-math.pi/2}
def probes(skin, modes):
    return {f"{k}:{s}":probe(skin,s,views[k]) for k in modes for s in (-1,1) if globes[s]}

skin0 = tree(base,faces)
p0 = probes(skin0,("front","quarter","profile"))
a0 = angles(base)
ranking = []
for scale in (1.,.8,.6,.42,.26,.12,0.):
    v = [m+(q-p)*scale for p,q,m in zip(base,orbital,mouth)]
    r = probes(tree(v,faces),("front","quarter"))
    aa = angles(v)
    ok = all(r[k]["components"]<=p0[k]["components"] and abs(r[k]["area_mm2"]-p0[k]["area_mm2"])<=max(2.,.055*p0[k]["area_mm2"]) for k in r if k.startswith("front"))
    score = sum(aa.values())*.072+sum(d["p90_mm"]+.23*d["max_mm"] for k,d in r.items() if k.startswith("quarter"))
    if ok:
        ranking.append((score,-scale,v))
_, neg_scale, body_new = min(ranking,key=lambda item:item[:2])
write(obj=body,before=base,after=body_new,label="P2_TemporalAndLabialContinuity")

def hair_field(p):
    x,y,z = p
    w = ramp(abs(x),72,80)*band(y,10,23,30,45)*band(z,1664,1674,1679,1691)
    if not w:
        return Vector()
    q = skin0.find_nearest(p)[0]
    return Vector((-math.copysign(5.1,x),max(-1.8,min(1.8,.26*(q.y-y))),0))*w

def ear_field(v, s):
    y0,y1 = min(p.y for p in v),max(p.y for p in v)
    z0,z1 = min(p.z for p in v),max(p.z for p in v)
    def field(p):
        y,z = (p.y-y0)/max(1,y1-y0),(p.z-z0)/max(1,z1-z0)
        w = ramp(y,.26,.56)*(1-ramp(z,.16,.39))
        if not w:
            return Vector()
        q = skin0.find_nearest(p)[0]
        return Vector((-3.55*s,-min(1.45,max(0.,(p.y-q.y)*.23)),.65))*w
    return field

hv,hf = snap(obj=crop)
ear_before = {s:snap(obj=o) for s,o in ears.items()}
parts = [(crop,hv,hf,hair_field)]+[(ears[s],v,f,ear_field(v,s)) for s,(v,f) in ear_before.items()]
bpy.context.view_layer.update()
ev, ef = snap(obj=body)
assert faces==ef and inventory==set(scene.objects.keys())
print("TARIN_P2",json.dumps({"scale":-neg_scale,"folds":[dict(targets[e],before=a0[e],after=a) for e,a in angles(ev).items()],"aperture_before":p0,"aperture_after":probes(tree(ev,ef),views),"unaffected_mm":max((p-q).length for p,q in zip(base,ev) if abs(p.x)>65 or not 1538<p.z<1674)}))
for obj,v,f,field in parts:
    expected = [p+field(p) for p in v]
    write(obj=obj,before=v,after=expected,label="P2_AttachmentContinuity",field=field)
bpy.context.view_layer.update()
actual_skin = tree(ev,ef)
LANDMARKS = {}
for z in (1546,1556,1568,1572,1580,1585):
    loc = actual_skin.ray_cast(Vector((0,-200,z)),Vector((0,1,0)),220)[0]
    if loc is not None:
        LANDMARKS[f"profile_Z{z}"] = tuple(loc*.001)
for obj,v,f,field in parts:
    q,g = snap(obj=obj)
    assert f==g and len(v)==len(q) and inventory==set(scene.objects.keys())
    links, incidences = network(q,g)
    unseen, islands = set(range(len(q))), 0
    while unseen:
        queue = [unseen.pop()]
        for i in queue:
            found = links[i]&unseen
            unseen.difference_update(found)
            queue.extend(found)
        islands += 1
    print("TARIN_P2_PART",obj.name,json.dumps({"islands":islands,"non_manifold_edges":sum(len(e)!=2 for e in incidences.values()),"max_delta_mm":max((a-b).length for a,b in zip(v,q)),"outside_mm":max(((a-b).length for a,b in zip(v,q) if field(a).length_squared==0),default=0.)}))