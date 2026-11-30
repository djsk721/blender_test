from mathutils.bvhtree import BVHTree
from collections import Counter
from hashlib import sha256
from struct import pack

def ramp(x, a, b):
    t = min(1., max(0., (x-a)/(b-a)))
    return t*t*t*(10+t*(-15+6*t))

def bump(x, c, r):
    return 1-ramp(abs(x-c), 0, r)

def tree(points, faces):
    return BVHTree.FromPolygons(points, faces, all_triangles=False)

def sample(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        m = ev.matrix_world.copy()
        n = m.to_3x3().inverted_safe().transposed()
        return dict(p=[1000*(m@v.co) for v in me.vertices], n=[(n@v.normal).normalized() for v in me.vertices], f=[tuple(p.vertices) for p in me.polygons])
    finally:
        ev.to_mesh_clear()

def cage(obj, evaluated):
    if len(evaluated["p"]) == len(obj.data.vertices):
        return evaluated
    mods = [m for m in obj.modifiers if m.show_viewport]
    try:
        for m in mods: m.show_viewport = False
        bpy.context.view_layer.update()
        return sample(obj=obj)
    finally:
        for m in mods: m.show_viewport = True
        bpy.context.view_layer.update()

def topo(obj):
    e = Counter(k for p in obj.data.polygons for k in p.edge_keys)
    return dict(vertices=len(obj.data.vertices), polygons=len(obj.data.polygons), connectivity=sha256(repr([tuple(p.vertices) for p in obj.data.polygons]).encode()).hexdigest(), irregular_edges=sum(e.get(tuple(sorted(ed.vertices)),0)!=2 for ed in obj.data.edges))

def keys_digest(obj, names):
    h = sha256()
    for name in names:
        k = obj.data.shape_keys.key_blocks[name]
        h.update(repr((name,k.relative_key.name,k.value,k.mute,k.vertex_group)).encode())
        for p in k.data: h.update(pack("3f",*p.co))
    return h.hexdigest()

def author(obj, label, offsets):
    old = obj.data.shape_keys
    names = [k.name for k in old.key_blocks] if old else []
    if old: assert old.use_relative
    digest = keys_digest(obj=obj,names=names)
    if not old: obj.shape_key_add(name="Basis",from_mix=False)
    k = obj.shape_key_add(name=label,from_mix=False)
    inv = obj.matrix_world.to_3x3().inverted_safe()
    for i,d in enumerate(offsets): k.data[i].co = k.relative_key.data[i].co + inv@(d*.001)
    k.value = 1.
    assert digest == keys_digest(obj=obj,names=names)
    return k

def adjacency(obj):
    rows = [[] for v in obj.data.vertices]
    for ed in obj.data.edges:
        i,j = ed.vertices
        rows[i].append(j); rows[j].append(i)
    return rows

def relax(values, rows, weights, passes, amount):
    for _ in range(passes):
        values = [v+(sum((values[j]-v for j in rows[i]),Vector())*(amount*weights[i]/len(rows[i])) if rows[i] and weights[i] else Vector()) for i,v in enumerate(values)]
    return values

def front(t, x, z):
    return t.ray_cast(Vector((x,-170,z)),Vector((0,1,0)),310)[0]

def lateral(t, side, y, z):
    return t.ray_cast(Vector((side*130,y,z)),Vector((-side,0,0)),135)[0]

def mask(offsets):
    spans = []
    for i,d in enumerate(offsets):
        if d.length_squared < 1e-12: continue
        if spans and spans[-1]["end"] == i-1: spans[-1]["end"] = i
        else: spans.append(dict(start=i,end=i))
    return spans

body = bpy.data.objects["SM_BaseBody"]
cap = bpy.data.objects["SM_Hair_CroppedScalp"]
ears = {s:bpy.data.objects["SM_Ear_ConchaHelix_"+tag] for s,tag in ((-1,"R"),(1,"L"))}
edited = [body,cap,*ears.values()]
inventory = sorted(o.name for o in scene.objects if o.type=="MESH")
top = {o.name:topo(obj=o) for o in edited}
src = {o.name:sample(obj=o) for o in edited}
ctrl = {o.name:cage(obj=o,evaluated=src[o.name]) for o in edited}
skin0 = tree(points=src[body.name]["p"],faces=src[body.name]["f"])
optics, brow = {},[]
for o in scene.objects:
    if o.type!="MESH" or not o.name.startswith(("SM_Eye","SM_Brow")): continue
    g = sample(obj=o)
    if not g["p"] or not g["f"]: continue
    t = tree(points=g["p"],faces=g["f"])
    x = sum(v.x for v in g["p"])/len(g["p"])
    z = sum(v.z for v in g["p"])/len(g["p"])
    if o.name.startswith("SM_Brow"): brow.append(t)
    elif 20<abs(x)<46 and 1641<z<1667 and not any(w in o.name.lower() for w in ("lid","lash","socket")):
        optics.setdefault(-1 if x<0 else 1,[]).append(t)
assert set(optics)=={-1,1}
land = [20,22,24,26,29,32,35,38,40,42,44,46,48]
lo = [1653.1,1651.68,1650.96,1650.48,1650,1649.52,1649.52,1650,1650.48,1650.96,1652.16,1653.6,1654.6]
hi = [1653.1,1655.04,1656.24,1657.44,1658.4,1658.64,1658.64,1658.4,1657.92,1657.44,1656.72,1655.52,1654.6]

def section(x, values):
    j = next((i for i in range(1,len(land)-1) if x<=land[i]),len(land)-1)
    i = j-1
    w = land[j]-land[i]
    t = max(0.,min(1.,(x-land[i])/w))
    l,r = max(0,i-1),min(len(land)-1,j+1)
    return (1+2*t)*(1-t)**2*values[i]+t*t*(3-2*t)*values[j]+w*t*(1-t)*((1-t)*(values[j]-values[l])/(land[j]-land[l])-t*(values[r]-values[i])/(land[r]-land[i]))

profile = {z:front(t=skin0,x=0,z=z) for z in range(1570,1600)}
mouth = max((z for z in range(1578,1592) if all(profile[j] is not None for j in (z,z-3,z+3))),key=lambda z:profile[z].y-.5*(profile[z-3].y+profile[z+3].y)-.026*abs(z-1583),default=1583)
co,orb,active = [],[],[]
for p,n in zip(ctrl[body.name]["p"],ctrl[body.name]["n"]):
    x,y,z = p; a,s = abs(x),(-1 if x<0 else 1)
    cheek = bump(a,43,19)*bump(z,1635,17)*bump(y,-52,32)
    hollow = bump(a,49,17)*bump(z,1605+.20*(a-45),23)*bump(y,-37,29)
    jaw = ramp(a,34,46)*(1-ramp(a,61,69))*bump(z,1559+.29*(a-49)+.12*(y+25),18)*bump(y,-23,48)
    bridge = bump(a,0,14)*bump(y,-69,28)*(1.55*bump(z,1636,9)-.53*bump(z,1646,9)-.30*bump(z,1626,6))
    lip = bump(y,-66,33)*(bump(a,7,14)*bump(z,mouth+3.1+.06*a,3.0)*-.90+bump(a,0,24)*bump(z,mouth-10.8,4.9)*1.03)
    co.append(Vector((s*(3.15*jaw-.48*hollow),-2.65*cheek+1.55*hollow-.90*jaw-bridge+lip,.43*jaw*bump(y,-8,30))))
    d = Vector(); weight = 0.
    if 16<a<57 and 1643<z<1677 and -79<y<-35:
        f = front(t=skin0,x=x,z=z)
        gap = min((h[3] for t in optics[s] if (h:=t.find_nearest(p,9))[0] is not None),default=9.)
        exterior = (1-ramp(y-f.y,.55,2.2)) if f is not None else 0.
        exterior *= ramp(-n.y,.04,.48)
        lower = section(x=a,values=lo)+(.18*bump(a,42,3) if s<0 else 0.)
        upper = section(x=a,values=hi)
        lane = ramp(a,19.5,25)*(1-ramp(a,43,48.5))*exterior*(1-ramp(gap,5.8,9))
        dl,du = lower-z,z-upper
        low = 1.53*bump(dl,1.85,1.85)+.47*bump(dl,3.30,2.35)*ramp(dl,.15,.95)
        up = 1.74*bump(du,1.52,1.52)+.52*bump(du,3.15,2.1)-.48*bump(du,5.4,1.8)
        temporal = bump(a,46.6,6.3)*bump(z,1655.1,4.6)*bump(y,-50,7.5)*ramp(gap,1.65,3.4)
        nasal = bump(a,22.8,3.5)*bump(z,1652,3.15)*bump(y,-54.8,4.4)*ramp(gap,1.4,3.3)*exterior
        protected = min((h[3] for t in brow if (h:=t.find_nearest(p,7))[0] is not None),default=7.)
        shelf = 1.38*bump(a,33,23)*bump(z,1668.5,6.9)*exterior*ramp(protected,.65,4.3)
        d = Vector((s*(-(2.65 if s<0 else 1.95)*temporal+.74*nasal),shelf-lane*(up+low)-1.61*temporal-.47*nasal,lane*(.12*up-.12*low)))
        weight = .56*ramp(max(dl,du),.32,2.3)*exterior if d.length_squared>1e-10 else 0.
    orb.append(d); active.append(weight)
orb = relax(values=orb,rows=adjacency(obj=body),weights=active,passes=1,amount=.28)
kc = author(obj=body,label="P2_52 Malar and mandibular planes",offsets=co)
ko = author(obj=body,label="P2_52 Globe-guided orbital lanes",offsets=orb)

def exposure(skin, angle):
    a = math.radians(angle); ray = Vector((-math.sin(a),math.cos(a),0)); across = Vector((ray.y,-ray.x,0))
    v,depth = {},{}
    for i in range(-112,113):
        for j in range(-23,24):
            p = Vector((0,-52,1654+j*.5))+across*(i*.5)-ray*180
            _,_,_,d = skin.ray_cast(p,ray,340)
            depth[i,j] = d
            hits = [(h[3],s,h[0]) for s,ts in optics.items() for t in ts if (h:=t.ray_cast(p,ray,340))[0] is not None and (d is None or h[3]<d)]
            if hits: v[i,j] = min(hits,key=lambda h:h[0])
    result = {}
    for s in optics:
        pts = [(ij,h) for ij,h in v.items() if h[1]==s]
        hits = sorted(abs(depth[k]-h[0]) for (i,j),h in pts for k in ((i+1,j),(i-1,j),(i,j+1),(i,j-1)) if k not in v and depth.get(k) is not None and 37<abs(h[2].x)<49)
        result[str(s)] = dict(area_mm2=.25*len(pts),temporal_step_p90_mm=round(hits[int(.9*(len(hits)-1))],3) if hits else None,temporal_step_max_mm=round(max(hits),3) if hits else None)
    return result

def evaluated_tree(obj):
    g=sample(obj=obj)
    return tree(points=g["p"],faces=g["f"])

baseline = exposure(skin=skin0,angle=0)
for gain in (1.,.78,.58,.36):
    ko.value=gain; bpy.context.view_layer.update()
    skin1=evaluated_tree(obj=body); after=exposure(skin=skin1,angle=0)
    if all(155<=r["area_mm2"]<=196 and abs(r["area_mm2"]-baseline[s]["area_mm2"])<=15 for s,r in after.items()): break

ear_shapes, sources = {},{body.name:dict(planes=mask(offsets=co),orbital=mask(offsets=orb))}
for s,o in ears.items():
    ps=ctrl[o.name]["p"]; rows=adjacency(obj=o)
    ymin,ymax=min(p.y for p in ps),max(p.y for p in ps)
    zmin,zmax=min(p.z for p in ps),max(p.z for p in ps)
    yc,zc=(ymin+ymax)*.5,(zmin+zmax)*.5
    ry,rz=max(3,(ymax-ymin)*.5),max(8,(zmax-zmin)*.5)
    uv=[Vector(((p.y-yc)/ry,(p.z-zc)/rz)) for p in ps]
    filt=relax(values=ps,rows=rows,weights=[.26+.74*ramp(u.length,.49,.96) for u in uv],passes=4,amount=.44)
    filt=relax(values=filt,rows=rows,weights=[.26+.74*ramp(u.length,.49,.96) for u in uv],passes=3,amount=-.42)
    out=[]
    for p,q,u in zip(ps,filt,uv):
        host=lateral(t=skin1,side=s,y=p.y,z=p.z)
        delta=q-p; root=1-ramp(s*(p.x-host.x),.2,3.5) if host is not None else 0.
        lobe=bump(p.z,zmin+.16*(zmax-zmin),.17*(zmax-zmin))*bump(p.y,yc-.20*ry,.8*ry)
        delta.x=delta.x*.56+s*(.88*lobe*(1-root)-.39*root*ramp(s*(p.x-host.x),.15,1.7) if host is not None else .72*lobe)
        out.append(delta if delta.length<2.4 else delta.normalized()*2.4)
    author(obj=o,label="P2_52 Rounded helix and lobe",offsets=out)
    sources[o.name]=dict(shell=mask(offsets=out)); ear_shapes[s]=dict(y=yc,z=zmax,ry=ry)

ps=ctrl[cap.name]["p"]
weights=[ramp(abs(p.x),54,68)*ramp(p.z,1646,1660)*(1-ramp(p.z,1685,1698))*ramp(p.y,-48,-27)*(1-ramp(p.y,48,66)) for p in ps]
fit=relax(values=ps,rows=adjacency(obj=cap),weights=weights,passes=5,amount=.49)
out=[]
for p,q,w in zip(ps,fit,weights):
    s=-1 if p.x<0 else 1; ear=ear_shapes[s]
    host=lateral(t=skin1,side=s,y=p.y,z=p.z) if w else None
    lift=w*bump(p.z,ear["z"]+1,12)*bump(p.y,ear["y"]+3,ear["ry"]+13)
    d=q-p+Vector((-s*1.32*lift,.94*lift,2.8*lift))
    if host is not None:
        next_host=lateral(t=skin1,side=s,y=p.y+d.y,z=p.z+d.z)
        if next_host is not None: d.x=s*max(s*d.x,s*(next_host.x-p.x)+min(.78,s*(p.x-host.x)))
    if not w: d=Vector()
    out.append(d)
kh=author(obj=cap,label="P2_52 Tucked temple perimeter",offsets=out)
sources[cap.name]=dict(temple=mask(offsets=out))

def crown_cover(hair):
    hits=set(); center=Vector((0,10,1662))
    for el in (23,30,38,47,56,65,74,83,89):
        b=math.radians(el)
        for az in range(0,360,6):
            a=math.radians(az); d=Vector((math.cos(b)*math.cos(a),math.cos(b)*math.sin(a),math.sin(b)))
            p=center+160*d
            skin=skin1.ray_cast(p,-d,160)[0]; h=hair.ray_cast(p,-d,160)[0]
            if skin is not None and skin.z>=1694 and h is not None and (h-skin).dot(d)>=0: hits.add((el,az))
    return hits

h0=crown_cover(hair=tree(points=src[cap.name]["p"],faces=src[cap.name]["f"]))
for gain in (1.,.7,.4,0.):
    kh.value=gain; bpy.context.view_layer.update(); h1=crown_cover(hair=evaluated_tree(obj=cap))
    if not h0-h1: break
assert inventory==sorted(o.name for o in scene.objects if o.type=="MESH") and all(topo(obj=o)==top[o.name] for o in edited)
old=src[body.name]["p"]; new=sample(obj=body)["p"]; assert len(old)==len(new)
outside=max(((a-b).length for a,b in zip(old,new) if a.z<1537 or a.z>1680),default=0.)
assert outside<.001 and body.vertex_groups.get("ANAT_Head") is not None
meshes=[sample(obj=o)["p"] for o in col_export.all_objects if o.type=="MESH" and o.name.startswith(("SM_Boot","SM_Hair"))]
report=dict(checkpoint="ckpt_063",topology=top,masks=sources,orbital_gain=ko.value,cap_gain=kh.value,outside_delta_mm=outside,crown_rays_before=len(h0),crown_rays_after=len(h1),lost_crown_rays=len(h0-h1),front_before=baseline,front_after=after,section_diagnostics={str(a):dict(before=exposure(skin=skin0,angle=a),after=exposure(skin=skin1,angle=a)) for a in (-90,-42,42,90)},extrema_m=dict(ground=min((p.z for ps in meshes for p in ps),default=0)*.001,crown=max((p.z for ps in meshes for p in ps),default=0)*.001),review="Fixed-view clay and material render verdict pending independent review")
scene["Tarin_Phase2_Remodel52"]=json.dumps(report,separators=(",",":"))
print(json.dumps({k:v for k,v in report.items() if k!="masks"}))