from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

names = {"body":"SM_BaseBody","crop":"SM_Hair_CroppedScalp","scar":"SM_Brow_HealedCut_R",
         "ears":["SM_Ear_ConchaHelix_L","SM_Ear_ConchaHelix_R"],"eyes":["SM_Eye_Seated_L","SM_Eye_Seated_R"]}
body, crop, scar = (scene.objects[names[k]] for k in ("body","crop","scar"))
ears, eyes = ([scene.objects[n] for n in names[k]] for k in ("ears","eyes"))
inventory = sorted(o.name for o in scene.objects if o.type == 'MESH')
O, F, Z, X = (Vector(v) for v in ((0,.028,1.678),(0,-1,0),(0,0,1),(1,0,0)))
def clamp(x, lo=0., hi=1.):
    return min(hi,max(lo,x))
def S(a,b,x):
    t=clamp((x-a)/(b-a)); return t*t*(3-2*t)
def G(x,r):
    return math.exp(-(x/r)**2)
def snap(o):
    e=o.evaluated_get(depsgraph=bpy.context.evaluated_depsgraph_get()); m=e.to_mesh()
    try:
        m.calc_loop_triangles()
        v=[e.matrix_world @ p.co for p in m.vertices]; t=[tuple(f.vertices) for f in m.loop_triangles]
        return {"v":v,"t":t,"tree":BVHTree.FromPolygons(v,t,all_triangles=True)}
    finally:
        e.to_mesh_clear()
def cage(o,s):
    if len(s["v"])==len(o.data.vertices): return s["v"]
    if not o.data.shape_keys: return [o.matrix_world @ v.co for v in o.data.vertices]
    k=o.shape_key_add(name="Temporary mix sample",from_mix=True)
    v=[o.matrix_world @ p.co for p in k.data]; o.shape_key_remove(shape_key=k); return v
def hit(a,p,d):
    return a["tree"].ray_cast(p,d,.65)[0]
def bounds(v):
    return [Vector([fn(p[i] for p in v) for i in range(3)]) for fn in (min,max)]
def local_key(o,label,d,key=None):
    if key is None:
        if not o.data.shape_keys: o.shape_key_add(name="Basis",from_mix=False)
        key=o.shape_key_add(name=label,from_mix=False)
    inv=o.matrix_world.inverted().to_3x3()
    key.slider_min=0.; key.slider_max=1.; key.value=1.
    for i,p in enumerate(key.relative_key.data): key.data[i].co=p.co+inv @ d[i]
    return key
def adjacency(o):
    a=[[] for v in o.data.vertices]
    for e in o.data.edges:
        i,j=e.vertices; a[i].append(j); a[j].append(i)
    return a
def avg(v,ids):
    return sum((v[i] for i in ids),Vector())/len(ids)
def side_ray(a,p,s):
    return hit(a,Vector((s*.22,p.y,p.z)),-s*X)

bpy.context.view_layer.update()
B0,C0=snap(body),snap(crop)
BV,CV=cage(body,B0),cage(crop,C0)
E0=[snap(o) for o in eyes]; A0=[snap(o) for o in ears]
ear_boxes=[bounds(a["v"]) for a in A0]
crop_delta=[]
for p in CV:
    j=int(p.x<0); lo,hi=ear_boxes[j]; s=1 if j==0 else -1
    w=S(.048,.067,abs(p.x))*S(lo.y-.010,lo.y+.003,p.y)*(1-S(hi.y-.002,hi.y+.014,p.y))
    w*=G(p.z-hi.z-.001,.012)
    q=side_ray(B0,p,s) if w>.002 else None
    gap=abs(p.x)-abs(q.x) if q is not None else 0.
    crop_delta.append(w*(-s*.00145*S(.0014,.005,gap)*X+.00125*Z))
local_key(crop,"P2 · Seated temporal crop",crop_delta)
bpy.context.view_layer.update()
C1=snap(crop)
def radial(p,cap):
    u=p-O; r=u.length
    if r<.025 or p.z<=1.676: return None
    u/=r
    gate=S(1.676,1.681,p.z-.024*S(.50,.89,-u.y))
    if not gate: return None
    q=hit(cap,O+.28*u,-u)
    if q is None or (q-O).dot(u)<.034: return None
    return {"dir":u,"gap":r-(q-O).dot(u),"gate":gate}
def clearance(b,cap):
    vs=[h["gap"] for p in b["v"] if (h:=radial(p,cap)) and h["gate"]>.5]
    fs=[]
    for ids in b["t"]:
        a,c,d=(b["v"][i] for i in ids)
        if max(a.z,c.z,d.z)<=1.676: continue
        for p in ((a+c)*.5,(c+d)*.5,(d+a)*.5,(a+c+d)/3):
            h=radial(p,cap)
            if h and h["gate"]>.5: fs.append(h["gap"])
    return {"vertices_over_025mm":sum(g>.00025 for g in vs),"triangle_samples_over_025mm":sum(g>.00025 for g in fs),
            "vertex_max_mm":1000*max(vs,default=0),"triangle_sample_max_mm":1000*max(fs,default=0)}
def retract(g):
    return max(0.,g+.00090) if g>=.0002 else max(0.,g+.0020)**2/.0044
H=[radial(p,C1) for p in BV]
R=[h["gate"]*retract(h["gap"]) if h else 0. for h in H]
adj=adjacency(body)
R=[max(r,min(.0012,.24*sum(R[j] for j in adj[i])/max(1,len(adj[i])))*H[i]["gate"]*S(-.0036,-.0011,H[i]["gap"])) if H[i] else 0. for i,r in enumerate(R)]
def camera_dir(tokens,fallback):
    cams=[o for o in scene.objects if o.type=='CAMERA' and o.data.type=='ORTHO' and
          'face' in o.name.lower() and any(t in o.name.lower() for t in tokens)]
    return (cams[0].matrix_world.to_quaternion() @ Z).normalized() if cams else Vector(fallback).normalized()
front=camera_dir(("front",),(0,-1,0))
ob=camera_dir(("quarter","3q","oblique"),(.68,-.73,.04))
profile=camera_dir(("side","profile"),(-1,0,0))
views={"front":front,"quarter":ob,"opposite_quarter":Vector((-ob.x,ob.y,ob.z)),"profile":profile}
N,hstep=85,.00061
def exposure(s,eye,c,d):
    u=Z.cross(d).normalized(); v=d.cross(u)
    def coord(i): return (i-(N-1)*.5)*hstep
    grid={}
    for i in range(N):
        for j in range(N):
            p=c+coord(i)*u+coord(j)*v+.27*d
            a=hit(eye,p,-d)
            if a is None: continue
            b=hit(s,p,-d)
            if b is None or (a-b).dot(d)>.000015: grid[i,j]=a
    rim=[]; steps=[]; holes=0; open_edges=0
    for (i,j),a in grid.items():
        for ii,jj in ((i-1,j),(i+1,j),(i,j-1),(i,j+1)):
            if (ii,jj) in grid: continue
            x,y=coord(ii),coord(jj)
            b=hit(s,c+x*u+y*v+.27*d,-d)
            g=(a-b).dot(d) if b is not None else 0.
            rim.append((Vector(((coord(i)+x)*.5,(coord(j)+y)*.5,0)),g))
            if b is not None: steps.append(abs(g))
            else: holes+=1
            open_edges+=1
    kd=KDTree(max(1,len(rim)))
    if not rim: kd.insert(Vector((1,1,0)),0)
    for i,(p,g) in enumerate(rim): kd.insert(p,i)
    kd.balance(); steps.sort()
    return {"c":c,"d":d,"u":u,"v":v,"grid":grid,"rim":rim,"kd":kd,
            "stats":{"area_mm2":len(grid)*(hstep*1000)**2,"p95_step_mm":steps[int(.95*(len(steps)-1))]*1000 if steps else None,
                     "max_step_mm":1000*max(steps) if steps else None,"open_boundary_samples":holes,"boundary_samples":open_edges}}
centers=[]
for a in E0:
    lo,hi=bounds(a["v"]); c=(lo+hi)*.5
    centers.append(Vector((math.copysign(.032,c.x),c.y,1.656)))
def fields(b):
    return [{k:exposure(b,a,c,d) for k,d in views.items()} for a,c in zip(E0,centers)]
before=fields(B0)
def lid_sample(p,f):
    a=p-f["c"]; x,y=a.dot(f["u"]),a.dot(f["v"])
    ij=(round(x/hstep+(N-1)*.5),round(y/hstep+(N-1)*.5))
    q,i,r=f["kd"].find(Vector((x,y,0)))
    return y,q,r,i,ij in f["grid"]
D=[]
for i,p in enumerate(BV):
    x,y,z=abs(p.x),p.y,p.z
    d=-R[i]*H[i]["dir"] if H[i] else Vector()
    if 1.546<z<1.708 and x<.085:
        b=hit(B0,p+.20*F,-F)
        visible=1-S(.0015,.010,(b-p).length) if b is not None else 0.
        if visible>.001:
            brow=.00215*G(x-.034,.021)*G(z-1.677,.009)*S(1.659,1.670,z)
            root=.00085*G(x,.014)*G(z-1.665,.009)
            nose=.00168*G(x,.012)*G(z-1.639,.010)*S(1.621,1.633,z)
            cheek=.0017*G(x-.053,.014)*G(z-1.607,.015)*S(.027,.042,x)
            jaw=.00110*G(x-.057,.014)*G(z-1.567,.012)*S(.033,.048,x)
            d+=visible*((nose-brow-root-cheek+.46*jaw)*F+math.copysign(jaw-.54*cheek,p.x)*X)
        f=before[min(range(2),key=lambda j:abs(p.x-centers[j].x))]
        z0,q,r,k,hidden=lid_sample(p,f["front"])
        if not hidden and r<.012 and visible>.05:
            upper=S(-.003,.003,q.y); corner=S(.011,.015,abs(q.x))
            roll=(.00092+.00038*upper+.00017*corner)*G(r-.0024,.0035)*S(.0001,.00095,r)
            fold=.00042*upper*(1-corner)*G(r-.0075,.0027)
            d+=(roll-fold)*F*visible
            for name in ("quarter","opposite_quarter"):
                field=f[name]; _,rim,r2,k2,inside=lid_sample(p,field)
                if not inside and r2<.008 and field["rim"]:
                    gap=field["rim"][k2][1]
                    d+=field["d"]*(.00072*S(.001,.005,gap)*G(r2-.0025,.0034)*S(.0002,.0014,r2)*visible)
    D.append(d)
key=local_key(body,"P2 · Scalp contact and facial planes",D)
for repeat in range(2):
    bpy.context.view_layer.update(); b=snap(body)
    if len(b["v"])!=len(BV): break
    extra=[0.]*len(BV)
    for ids in b["t"]:
        if not any(H[i] for i in ids): continue
        for subset in (ids,ids[:2],ids[1:],ids[::2]):
            f=radial(avg(b["v"],subset),C1)
            if f and f["gate"]>.6 and f["gap"]>-.00035:
                for i in subset:
                    if H[i]: extra[i]=max(extra[i],clamp(f["gap"]+.00065,0.,.0019)*H[i]["gate"])
    if not any(extra): break
    D=[d-extra[i]*H[i]["dir"] if H[i] else d for i,d in enumerate(D)]
    local_key(body,key.name,D,key=key)
bpy.context.view_layer.update(); B1=snap(body)
for j,(o,a) in enumerate(zip(ears,A0)):
    v=cage(o,a); lo,hi=ear_boxes[j]; s=1 if j==0 else -1; ae=adjacency(o); de=[]
    for i,p in enumerate(v):
        k=(p.z-lo.z)/max(.001,hi.z-lo.z)
        q=side_ray(B1,p,s); g=s*(p.x-q.x) if q is not None else .002
        attach=1-S(.001,.006,g); w=(1-S(.19,.46,k))*(.54+.46*attach)
        lap=avg(v,ae[i])-p if ae[i] else Vector()
        de.append(w*(lap*min(.72,.0016/max(.0001,lap.length))-.00072*attach*S(-.002,.001,g)*s*X))
    local_key(o,"P2 · Rounded inferior helix and attachment",de)
sv=cage(scar,snap(scar)); sd=[]
for p in sv:
    q,n,i,_=B0["tree"].find_nearest(p)
    if q is None or len(B0["v"])!=len(B1["v"]): sd.append(Vector()); continue
    ia,ib,ic=B0["t"][i]; a,b,c=(B0["v"][j] for j in (ia,ib,ic))
    u,v,w=b-a,c-a,q-a; uu,uv,vv=u.dot(u),u.dot(v),v.dot(v)
    den=max(1e-22,uu*vv-uv*uv); m=(w.dot(u)*vv-w.dot(v)*uv)/den; n=(w.dot(v)*uu-w.dot(u)*uv)/den
    sd.append(sum(((B1["v"][j]-B0["v"][j])*k for j,k in zip((ia,ib,ic),(1-m-n,m,n))),Vector()))
local_key(scar,"P2 · Skin-registered scar",sd)
uv_checks=[]
for o,a,c in zip(eyes,E0,centers):
    m=o.data; v=cage(o,a); uv=next((l for l in m.uv_layers if l.active_render),m.uv_layers.active)
    mats=[mat for mat in m.materials if mat and mat.use_nodes]
    nodes=[n for mat in mats for n in mat.node_tree.nodes if n.type=='TEX_IMAGE' and n.image and "Painted_Amber" in n.image.name]
    for n in nodes:
        src=n.inputs["Vector"].links
        if src and src[0].from_node.type=='UVMAP': uv=m.uv_layers.get(src[0].from_node.uv_map) or uv
    count=0; s=math.copysign(1,c.x)
    if uv is not None:
        for f in m.polygons:
            p=avg(v,f.vertices); q=hit(a,p+.11*F,-F)
            if q is None or p.y>c.y+.0008 or p.y-q.y>.0023: continue
            for i in f.loop_indices:
                p=v[m.loops[i].vertex_index]; uv.data[i].uv=(clamp(.5+s*(p.x-c.x)/.036),clamp(.5+(p.z-c.z)/.020)); count+=1
    uv_checks.append({"eye":o.name,"anterior_loops":count,"packed_iris":[n.image.name for n in nodes if n.image.packed_file],
                      "shader_slots":[mat.name for mat in mats]})
bpy.context.view_layer.update()
after=fields(B1); edge_use={}
for p in body.data.polygons:
    for e in p.edge_keys: edge_use[e]=edge_use.get(e,0)+1
LANDMARKS={"eye_"+o.name.rsplit("_",1)[-1]:tuple(c) for o,c in zip(eyes,centers)}
head_group=body.vertex_groups.get("ANAT_Head")
head=[B1["v"][v.index] for v in body.data.vertices if head_group and len(B1["v"])==len(BV) and any(g.group==head_group.index for g in v.groups)]
report={"working_checkpoint":"ckpt_062","retained_fallback":"ckpt_043","crop_before":clearance(B0,C0),"crop_after":clearance(B1,C1),
        "body_vertices":len(BV),"body_polygons":len(body.data.polygons),"body_non_two_face_edges":sum(n!=2 for n in edge_use.values()),
        "body_evaluated_triangles":len(B1["t"]),"outside_face_upper_neck_max_m":max(((p-q).length for p,q in zip(B0["v"],B1["v"]) if p.z<1.546),default=0.),
        "bare_head_width_m":max((p.x for p in head),default=0)-min((p.x for p in head),default=0) if head else None,
        "skin_min_z_m":min(p.z for p in B1["v"]),"hair_max_z_m":max((max(p.z for p in snap(o)["v"]) for o in scene.objects if o.type=='MESH' and o.name.startswith("SM_Hair")),default=None),
        "eyes_before":[{k:f["stats"] for k,f in a.items()} for a in before],"eyes_after":[{k:f["stats"] for k,f in a.items()} for a in after],
        "eye_geometry_drift_m":[max(((p-q).length for p,q in zip(a["v"],snap(o)["v"])),default=0.) for o,a in zip(eyes,E0)],"eye_uv":uv_checks,
        "ear_height_m":[float(hi.z-lo.z) for lo,hi in (bounds(snap(o)["v"]) for o in ears)],
        "ear_lower_attachment_crossing_mm":[[1000*g for g in [min(ds),max(ds)]] if (ds:=[abs(p.x)-abs(q.x) for p in snap(o)["v"] if p.z<ear_boxes[j][0].z+.022 and (q:=side_ray(B1,p,1 if j==0 else -1)) is not None]) else None for j,o in enumerate(ears)],
        "mesh_inventory_unchanged":inventory==sorted(o.name for o in scene.objects if o.type=='MESH')}
print(json.dumps(report,sort_keys=True))