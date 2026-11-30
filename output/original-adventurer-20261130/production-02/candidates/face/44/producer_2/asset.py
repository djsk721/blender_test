from collections import Counter
from mathutils.bvhtree import BVHTree
from mathutils.geometry import closest_point_on_tri, delaunay_2d_cdt

o = bpy.data.objects["SM_BaseBody"]
m, mw = o.data, o.matrix_world.copy()
inv, Z = mw.inverted(), 1583.0
cut = set()
for part in "204-206,208,214-218,220-231,233-240,246-254,259,272-280,289-293,296-297,302-303,389,392-393,397,399,401,407,416-421,470,479,481,646,688-701,734,736,738,1484-1690,1702-1717,1728-1822,6454-6456,6458,6464-6468,6470-6481,6483-6490,6496-6504,6509,6522-6530,6539-6543,6546-6547,6552-6553,6639,6642-6643,6647,6649,6651,6657,6666-6671,6720,6729,6731,6896,6938-6951,6984,6986,6988,7734-7940,7952-7967,7978-8072".split(","):
    r = list(map(int, part.split("-"))); cut.update(range(r[0], r[-1]+1))
B = [226,455,457,449,451,447,454,798,6783,6776,6780,6778,6786,6784,6555,6794,6788,6587,6588,6642,6882,6879,6876,6561,6624,6797,6791,799,462,468,295,232,547,550,553,313,259,258,459,465]
def edges(f):
    return zip(f, f[1:]+f[:1])
def pair(a,b):
    return (min(a,b),max(a,b))
def eval_mm():
    bpy.context.view_layer.update()
    return [v*1000 for v in bt.evaluated_world_vertices(obj=o)]
def cross(a,b):
    return a.x*b.y-a.y*b.x
def area(f,p):
    return sum(cross(a=p[b]-p[a],b=p[c]-p[a]) for a,b,c in ((f[0],f[i],f[i+1]) for i in range(1,len(f)-1)))
def inside(p,f):
    return sum((a.y>p.y)!=(b.y>p.y) and p.x<a.x+(p.y-a.y)*(b.x-a.x)/(b.y-a.y) for a,b in edges(f=f))%2
def step(a,b,x):
    t=max(0.,min(1.,(x-a)/(b-a))); return t**3*(10+t*(-15+6*t))
def g(x,c,w):
    return math.exp(-((x-c)/w)**2)
def mix(values,ids,w):
    return sum((values[i]*t for i,t in zip(ids,w)), values[ids[0]]*0)
def normal(v):
    return (v[1]-v[0]).cross(v[2]-v[0]).normalized()
W=eval_mm()
assert len(W)==len(m.vertices) and len(cut)==818 and max(cut)<len(m.polygons)
untouched={a.name:dict(obj=a.as_pointer(),mesh=a.data.as_pointer(),matrix=a.matrix_world.copy()) for a in scene.objects if a.type=="MESH" and a!=o}
P=[Vector((W[i].x,W[i].z-Z)) for i in B]; outline=P[:]
assert abs(max(abs(p.x) for p in P)-37.544)<.05 and abs(min(p.y for p in P)+39.840)<.05 and abs(max(p.y for p in P)-14.344)<.05
rim_edges={pair(a=a,b=b) for a,b in edges(f=B)}
edge_use=Counter(pair(a=a,b=b) for i in cut for a,b in edges(f=tuple(m.polygons[i].vertices)))
assert {e for e,n in edge_use.items() if n==1}==rim_edges and max(edge_use.values())==2
assert len({v for e in edge_use for v in e})-len(edge_use)+len(cut)==1
outside={pair(a=a,b=b):(a,b) for f in m.polygons if f.index not in cut for a,b in edges(f=tuple(f.vertices)) if pair(a=a,b=b) in rim_edges}
assert len(outside)==40
reverse=outside[pair(a=B[0],b=B[1])]==(B[0],B[1])
assert all(outside[pair(a=a,b=b)]==((a,b) if reverse else (b,a)) for a,b in edges(f=B))
spin=math.copysign(1,area(f=list(range(40)),p=P))*(-1 if reverse else 1)
m.calc_loop_triangles()
T=[dict(ids=tuple(t.vertices),loops=tuple(t.loops),face=t.polygon_index) for t in m.loop_triangles if all(abs(W[i].x)<85 and 1515<W[i].z<1615 for i in t.vertices)]
for t in T:
    t["xyz"]=[W[i] for i in t["ids"]]; t["n"]=normal(v=t["xyz"])
    t["uvp"]=[Vector((v.x,v.z-Z)) for v in t["xyz"]]
front=[t for t in T if t["n"].y<-.001]
back=[t for t in T if t["face"] not in cut]
def tree(ts):
    return BVHTree.FromPolygons(W,[t["ids"] for t in ts],all_triangles=True)
skin, retained = tree(ts=front),tree(ts=back)
def cast(p,bvh=skin):
    return bvh.ray_cast(Vector((p.x,-300,p.y+Z)),Vector((0,1,0)),420)
visible=[]
for i,t in enumerate(front):
    if t["face"] in cut and cast(p=sum(t["uvp"],Vector((0,0)))/3)[2]==i:
        visible.append(t)
assert visible
def donor(p):
    hit,_,i,_=cast(p=p)
    if i is not None and front[i]["face"] in cut:
        t=front[i]
    else:
        q=p.to_3d()
        _,_,t,p=min(((q-s).length_squared,j,t,s.to_2d()) for j,t in enumerate(visible) for s in [closest_point_on_tri(q,*(v.to_3d() for v in t["uvp"]))])
        hit=None
    a,b,c=t["uvp"]; d=cross(a=b-a,b=c-a)
    u,v=cross(a=p-a,b=c-a)/d,cross(a=b-a,b=p-a)/d
    w=[max(0.,q) for q in (1-u-v,u,v)]; total=sum(w); w=[q/total for q in w]
    return dict(triangle=t,weights=w,depth=hit.y if hit is not None else mix(values=W,ids=t["ids"],w=w).y)
def line(x):
    return .56*(g(x=abs(x),c=7.2,w=4.8)-g(x=0,c=7.2,w=4.8))-.26*(x/27)**2
def ring(w,h):
    return [Vector((x,line(x=x)+h*s*(1.12 if s<0 else 1+.11*g(x=abs(x),c=7,w=4)))) for i in range(36) for a in [i*math.tau/36] for x,s in [(-w*math.cos(a),math.sin(a))]]
spec=[dict(w=28.5,h=8.5,up=0,low=0),dict(w=26.5,h=5.8,up=-.42,low=-.46),
      dict(w=24.8,h=3.2,up=-1.30,low=-1.65),dict(w=24,h=1.55,up=-1.50,low=-1.68),
      dict(w=23.6,h=.70,up=-.75,low=-.81),dict(w=22.8,h=.45,up=.10,low=.10),
      dict(w=21.1,h=.25,up=.60,low=.60)]
rings=[ring(w=s["w"],h=s["h"]) for s in spec]
def strict(a,b,c,d):
    return cross(a=b-a,b=c-a)*cross(a=b-a,b=d-a)<-1e-10 and cross(a=d-c,b=a-c)*cross(a=d-c,b=b-c)<-1e-10
for a,b in zip([outline]+rings,rings+[[]]):
    assert not any(strict(a=p,b=q,c=r,d=s) for p,q in edges(f=a) for r,s in edges(f=a))
    assert all(inside(p=p,f=a) for p in b) and not any(strict(a=p,b=q,c=r,d=s) for p,q in edges(f=a) for r,s in edges(f=b))
assert all((i:=cast(p=p)[2]) is not None and front[i]["face"] in cut for r in rings[:2] for p in r)
def nearest(p,f):
    return min(((p-q).length,i,q,t) for i,(a,b) in enumerate(edges(f=f)) for d in [b-a] for t in [max(0.,min(1.,(p-a).dot(d)/d.length_squared))] for q in [a+t*d])
R=[list(range(40,76))]; P+=rings[0]
constraints=list(edges(f=list(range(40))))+list(edges(f=R[0]))
def site(p,sep):
    if inside(p=p,f=outline) and not inside(p=p,f=rings[0]) and min(nearest(p=p,f=outline)[0],nearest(p=p,f=rings[0])[0])>sep and all((p-q).length>sep for q in P):
        P.append(p)
for a,b in edges(f=outline):
    d=(b-a).normalized(); n=Vector((-d.y,d.x))*spin*(-1 if reverse else 1)
    site(p=(a+b)*.5+n*.60,sep=.18)
for j in range(-16,6):
    for i in range(-15,16):
        site(p=Vector((2.55*(i+.5*(j%2)),2.55*j)),sep=.63)
dv,_,df,orig,_,_=delaunay_2d_cdt(P,constraints,[],0,1e-6)
assert len(dv)==len(P) and all(len(q)==1 for q in orig)
F=[]
for face in df:
    f=[orig[i][0] for i in face]; p=sum((P[i] for i in f),Vector((0,0)))/3
    if inside(p=p,f=outline) and not inside(p=p,f=rings[0]):
        F.append(f if area(f=f,p=P)*spin>0 else f[::-1])
annulus=len(F)
roles={}
for j,row in enumerate(rings):
    if j:
        R.append(list(range(len(P),len(P)+36))); P+=row
    roles.update({i:dict(ring=j,site=k) for k,i in enumerate(R[j])})
oral=[]
for a,b in zip(R,R[1:]):
    oral.extend([a[i],a[(i+1)%36],b[(i+1)%36],b[i]] for i in range(36))
r=R[-1]
oral.extend(list(dict.fromkeys([r[i],r[i+1],r[-i-1],r[-i]])) for i in range(18))
assert all(area(f=f,p=P)<-1e-8 for f in oral)
F.extend(f if spin<0 else f[::-1] for f in oral)
directed=Counter(e for f in F for e in edges(f=f))
assert max(directed.values())==1 and {e for e in directed if e[::-1] not in directed}=={(B.index(b),B.index(a)) for a,b in outside.values()}
assert set(i for f in F for i in f)==set(range(len(P))) and len(P)-len({pair(a=a,b=b) for a,b in directed})+len(F)==1
assert len({(round(p.x,6),round(p.y,6)) for p in P})==len(P)

seam={pair(a=a,b=b):i for i,(a,b) in enumerate(edges(f=B))}
outer_n={seam[e]:t["n"] for t in back for e in (pair(a=a,b=b) for a,b in edges(f=t["ids"])) if e in seam}
def skin_y(p):
    h=cast(p=p)[0]; return h.y if h is not None else donor(p=p)["depth"]
def muzzle(p):
    x,z=p; c=line(x=x); t=max(0.,min(1.,(z-c+10)/20))
    a,b,l,h=[skin_y(p=Vector((x,c+k))) for k in (-10,10,-13,13)]
    s0,s1=[max(-.55,min(.55,q/3))*20 for q in (a-l,h-b)]
    return a+(b-a)*t*t*(3-2*t)+t*(1-t)*(s0*(1-t)-s1*t)
chin=max(0.,min(2.5,skin_y(p=Vector((0,-28)))-muzzle(p=Vector((0,-2)))-3.1))
Q=[W[i].copy() for i in B]; delta=[Vector((0,0)) for i in B]; donors={}
for i,p in enumerate(P[40:],40):
    sample=donors[i]=donor(p=p); y=sample["depth"]
    x,z=p; d,k,q,u=nearest(p=p,f=outline); gate=step(a=3.8,b=9.0,x=d)
    n=outer_n.get(k); wa,wb=W[B[k]],W[B[(k+1)%40]]
    if n is not None and n.y<-.12:
        tangent=wa.y*(1-u)+wb.y*u-(n.x*(x-q.x)+n.z*(z-q.y))/n.y
        y+=(1-step(a=0,b=1.65,x=d))*max(-1.1,min(1.1,tangent-y))
    c=line(x=x); fall=step(a=1.44,b=.89,x=math.hypot(x/28.5,(z-c)/9.3))
    target=muzzle(p=p)
    if i in roles:
        j=roles[i]["ring"]; s=math.sin(roles[i]["site"]*math.tau/36)
        target+=spec[j]["up" if s>=0 else "low"]*abs(s)**.72
        if j: fall=1.
    y+=gate*((target-y)*fall+.58*(g(x=x,c=0,w=2.9)-.47*g(x=abs(x),c=5.1,w=2.2))*g(x=z,c=10,w=3.5)+.82*g(x=x,c=0,w=16)*g(x=z,c=-7.4,w=2.3)-chin*g(x=x,c=0,w=14)*g(x=z,c=-28,w=6.3)+2.55*g(x=x,c=0,w=19)*g(x=z,c=-36,w=5.9)+.70*g(x=abs(x),c=24,w=8)*g(x=z,c=-20,w=10))
    free=0. if i in roles else step(a=.6,b=6,x=nearest(p=p,f=rings[0])[0])*gate
    delta.append(Vector((-math.copysign(3.65,x)*g(x=abs(x),c=24,w=9)*g(x=z,c=-24,w=10),2.45*g(x=x,c=0,w=19)*g(x=z,c=-35,w=6)))*free)
    Q.append(Vector((x,y,Z+z)))
for warp_scale in (1.,.75,.50,.25,0.):
    S=[p+warp_scale*d for p,d in zip(P,delta)]
    if all(spin*area(f=f,p=S)>1e-8 for f in F[:annulus]): break
for i,p in enumerate(S[40:],40):
    Q[i].x=p.x; Q[i].z=p.y+Z
    h=cast(p=p,bvh=retained)[0]
    if h is not None: Q[i].y=min(Q[i].y,h.y-.035)
def split(f):
    if len(f)==3: return [f]
    for r in (f,f[1:]+f[:1]):
        ts=[r[:3],[r[0],r[2],r[3]]]
        if all(area(f=t,p=S)*spin>1e-8 for t in ts): return ts
    raise AssertionError("Folded oral quad")
tri=[t for f in F for t in split(f=f)]
assert all(area(f=t,p=S)*spin>1e-8 and (Q[t[1]]-Q[t[0]]).cross(Q[t[2]]-Q[t[0]]).length>1e-8 for t in tri)
patch=BVHTree.FromPolygons(Q,tri,all_triangles=True)
assert not [(i,j) for i,j in patch.overlap(retained) if not any(k<40 and B[k] in back[j]["ids"] for k in tri[i])]
normals={pair(a=a,b=b):normal(v=[Q[i] for i in t]) for t in tri for a,b in edges(f=t) if a<40 and b<40}
prior={seam[e]:t["n"] for t in front if t["face"] in cut for e in (pair(a=a,b=b) for a,b in edges(f=t["ids"])) if e in seam}
breaks=[math.degrees(normals[pair(a=i,b=(i+1)%40)].angle(n)) for i,n in outer_n.items() if i not in prior or prior[i].angle(n)<math.radians(25)]

base=[v.co.copy() for v in m.vertices]; keys=m.shape_keys
kb=list(keys.key_blocks) if keys else []
shape={k.name:[p.co.copy() for p in k.data] for k in kb}
groups=[{s.group:s.weight for s in v.groups} for v in m.vertices]
uv={l.name:[tuple(u.uv) for u in l.data] for l in m.uv_layers}
old_uv={}; material={f.index:f.material_index for f in m.polygons}
for f in (m.polygons[i] for i in cut):
    cs=dict(zip(f.vertices,f.loop_indices))
    for a,b in edges(f=tuple(f.vertices)):
        if pair(a=a,b=b) in rim_edges: old_uv[pair(a=a,b=b)]=cs
bm=bmesh.new(); bm.from_mesh(m); bv=list(bm.verts); bf=list(bm.faces)
victims=[bf[i] for i in cut]; dead_e={e for f in victims for e in f.edges}; dead_v={v for f in victims for v in f.verts}
bmesh.ops.delete(bm,geom=victims,context='FACES_ONLY')
for e in dead_e:
    if e.is_valid and not e.link_faces: bm.edges.remove(e)
for v in dead_v:
    if v.is_valid and not v.link_edges: bm.verts.remove(v)
nv=[bv[i] for i in B]; offsets={}
deform=bm.verts.layers.deform.verify(); ul={n:bm.loops.layers.uv[n] for n in uv}
for i in range(40,len(P)):
    sample=donors[i]; ids=sample["triangle"]["ids"]; w=sample["weights"]
    d=inv@(Q[i]*.001)-inv@(mix(values=W,ids=ids,w=w)*.001); offsets[i]=d
    v=bm.verts.new(mix(values=base,ids=ids,w=w)+d); nv.append(v)
    for n,layer in bm.verts.layers.shape.items():
        if n in shape: v[layer]=mix(values=shape[n],ids=ids,w=w)+d
    for j in {j for k in ids for j in groups[k]}:
        weight=sum(groups[k].get(j,0.)*a for k,a in zip(ids,w))
        if weight>0: v[deform][j]=weight
made=[]
for f in F:
    p=sum((P[i] for i in f),Vector((0,0)))/len(f); sample=donor(p=p)
    face=bm.faces.new([nv[i] for i in f]); made.append(face); face.smooth=True; face.material_index=material[sample["triangle"]["face"]]
    boundary=[old_uv[pair(a=B[a],b=B[b])] for a,b in edges(f=f) if a<40 and b<40 and pair(a=B[a],b=B[b]) in old_uv]
    for i,loop in zip(f,face.loops):
        sample=donors[i] if i>=40 else donor(p=P[i].lerp(p,.015))
        td,wd=sample["triangle"],sample["weights"]
        exact=next((cs[B[i]] for cs in boundary if i<40 and B[i] in cs),None)
        for n,layer in ul.items():
            loop[layer].uv=uv[n][exact] if exact is not None else tuple(sum(uv[n][k][j]*a for k,a in zip(td["loops"],wd)) for j in (0,1))
assert all(e.is_manifold and e.is_contiguous for f in made for e in f.edges)
bm.verts.index_update()
kept={i:v.index for i,v in enumerate(bv) if v.is_valid}; new={i:nv[i].index for i in offsets}
bm.to_mesh(m); bm.free()
for name,data in [("",base)]+list(shape.items()):
    dest=keys.key_blocks[name].data if name else m.vertices
    assert len(dest)==len(m.vertices)
    for i,j in kept.items(): dest[j].co=data[i]
    for i,j in new.items():
        sample=donors[i]; dest[j].co=mix(values=data,ids=sample["triangle"]["ids"],w=sample["weights"])+offsets[i]
m.update()
if keys: keys.update_tag()
actual=eval_mm()
assert len(actual)==len(m.vertices) and max((actual[j]-W[i]).length for i,j in kept.items())<.003
err=max((actual[j]-Q[i]).length for i,j in new.items())
assert err<.025 and all((a:=scene.objects[n]).as_pointer()==s["obj"] and a.data.as_pointer()==s["mesh"] and a.matrix_world==s["matrix"] for n,s in untouched.items())
def profile(x,z):
    h=cast(p=Vector((x,z)),bvh=patch)[0]; return round(h.y,3) if h is not None else None
mouth_y=profile(x=0,z=0)
rolls=dict(upper=round(mouth_y-Q[R[2][9]].y,3),lower=round(mouth_y-Q[R[2][27]].y,3))
print(json.dumps(dict(scope="lower_anterior_weld",removed=len(cut),added=len(F),weld_edges=40,projected_crossings=0,source_triangles=sum(len(f.vertices)-2 for f in m.polygons),outer_contour_mm=[[round(p.x,3),round(p.y+Z,3)] for p in rings[0][::3]],profile_mm=[dict(z=Z+z,y=profile(x=0,z=z)) for z in (-37,-32,-28,-25,-18,-10,-7,-3,-1,0,1,3,7,10)],lip_roll_advance_mm=rolls,max_weld_tangent_deg=round(max(breaks,default=0),2),chin_roll_advance_mm=round(chin,3),jaw_warp_scale=warp_scale,position_error_mm=err,eyes_preserved=[n for n in untouched if "eye" in n.lower()],visual_approval="pending")))
LANDMARKS={"mouth_center":(0,mouth_y*.001,Z*.001)}