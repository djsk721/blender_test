from collections import Counter
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt, closest_point_on_tri

body = bpy.data.objects["SM_BaseBody"]
old = body.data
im = body.matrix_world.inverted()
raw = [v.co.copy() for v in old.vertices]
fit = [v * 1000 for v in bt.evaluated_world_vertices(obj=body)]
assert len(raw) == len(fit) == 12502 and len(old.polygons) == 12500
cut = set()
for token in "10,12,103,204-347,349-431,433,435-446,448-451,457-463,469-470,475-487,501,503-506,508,510,521,527-590,592-605,607-676,679-701,706,708,710-711,714,716-717,734-738,740-743,747-750,914-915,917-921,923-924,927-928,930-931,936-965,1033,1043,1046-1049,1271-1966,6260,6262,6353,6454-6597,6599-6681,6683,6685-6696,6698-6701,6707-6713,6719-6720,6725-6737,6751,6753-6756,6758,6760,6771,6777-6840,6842-6855,6857-6926,6929-6951,6956,6958,6960-6961,6964,6966-6967,6984-6988,6990-6993,6997-7000,7164-7165,7167-7171,7173-7174,7177-7178,7180-7181,7186-7215,7283,7293,7296-7299,7521-8216".split(","):
    ends = list(map(int, token.split("-"))); cut.update(range(ends[0], ends[-1]+1))
weld = [21,22,113,1117,1116,204,7380,7381,6468,6377,6376,6422,7287,7277,7283,7098,6968,6857,6870,6869,6872,6825,6824,6843,6831,6830,6833,6834,6726,6718,7104,6727,6711,7040,7041,6743,6896,6899,6893,6895,6898,6971,6892,6897,6894,6772,6948,6947,794,618,619,443,565,568,563,642,569,566,564,570,567,414,712,711,382,398,813,389,397,505,504,501,502,514,495,496,543,540,541,528,639,770,1008,1002,1013,67]
def edges(p): return zip(p, p[1:]+p[:1])
def edge(a,b): return (min(a,b),max(a,b))
def plane(v): return Vector((v.x,v.z))
def cross(a,b): return a.x*b.y-a.y*b.x
def area(p): return sum(cross(a-p[0],b-p[0]) for a,b in edges(p))
def mix(a,b,t): return a+(b-a)*t
def sat(t): return max(0.,min(1.,t))
def ease(t): t=sat(t); return t*t*(3-2*t)
def g(t): return math.exp(-t*t)
def gap(p,a,b):
    d=b-a; t=sat((p-a).dot(d)/max(1e-20,d.length_squared)); return (p-a-d*t).length_squared,t
def inside(p,poly):
    return sum((a.y>p.y)!=(b.y>p.y) and p.x<a.x+(b.x-a.x)*(p.y-a.y)/(b.y-a.y) for a,b in edges(poly))%2

faces = [tuple(p.vertices) for p in old.polygons]
loops = [tuple(p.loop_indices) for p in old.polygons]
direct = Counter(e for i in cut for e in edges(faces[i]))
inc = Counter(edge(*e) for e,n in direct.items() for _ in range(n))
used = {v for i in cut for v in faces[i]}
rim = {e for e,n in inc.items() if n==1}
assert len(cut)==2426 and len(weld)==86 and rim=={edge(*e) for e in edges(weld)}
assert len(used)-len(inc)+len(cut)==1 and max(inc.values())==2
adj = {v:set() for v in used}
for a,b in inc: adj[a].add(b); adj[b].add(a)
seen=set(); todo=[weld[0]]
while todo:
    v=todo.pop()
    if v not in seen: seen.add(v); todo.extend(adj[v]-seen)
assert seen==used
outline = [plane(fit[i]) for i in weld]
assert abs(area(outline))>100 and all(not (cross(b-a,c-a)*cross(b-a,d-a)<0 and cross(d-c,a-c)*cross(d-c,b-c)<0) for a,b in edges(outline) for c,d in edges(outline))
kept = [i for i in range(len(raw)) if i not in used or i in set(weld)]
keepfaces = [i for i in range(len(faces)) if i not in cut]
outside = Counter((b,a) for i in keepfaces for a,b in edges(faces[i]) if edge(a,b) in rim)
assert len(outside)==len(rim) and all(n==1 for n in outside.values())
forward = (weld[0],weld[1]) in outside
assert all((a,b) in outside if forward else (b,a) in outside for a,b in edges(weld))
sign = (1 if area(outline)>0 else -1)*(1 if forward else -1)
groups = [{"name":v.name,"lock":v.lock_weight} for v in body.vertex_groups]
weights = [{w.group:w.weight for w in v.groups} for v in old.vertices]
keys = old.shape_keys
props = ("value","slider_min","slider_max","mute","interpolation","vertex_group")
ks = [dict(name=k.name, relative=k.relative_key.name, values={p:getattr(k,p) for p in props}, coords=[v.co.copy() for v in k.data]) for k in keys.key_blocks] if keys else []
uvs = [{"name":u.name,"render":u.active_render,"coords":[d.vector.copy() for d in u.uv]} for u in old.uv_layers]
mats = list(old.materials)
pm = [(p.material_index,p.use_smooth) for p in old.polygons]
boundary_uv = {}
for i in cut:
    p=faces[i]
    for j,(a,b) in enumerate(edges(p)):
        if edge(a,b) in rim:
            for v,l in ((a,loops[i][j]),(b,loops[i][(j+1)%len(p)])): boundary_uv[edge(a,b),v]=l
old.calc_loop_triangles()
tris = []
for t in old.loop_triangles:
    if t.polygon_index not in cut: continue
    a,b,c = (fit[i] for i in t.vertices); n=(b-a).cross(c-a)
    if n.y*sign < -.06*n.length: tris.append({"ids":tuple(t.vertices),"uv":tuple(t.loops),"face":t.polygon_index})
assert tris
skin = BVHTree.FromPolygons(fit,[t["ids"] for t in tris],all_triangles=True)
flat = [Vector((v.x,0,v.z)) for v in fit]
def sample(p):
    _,_,idx,_=skin.ray_cast(Vector((p.x,-250,p.y)),Vector((0,1,0)),500)
    q=Vector((p.x,0,p.y))
    if idx is None:
        best=float("inf")
        for j,t in enumerate(tris):
            r=closest_point_on_tri(q,*(flat[i] for i in t["ids"])); d=(q-r).length_squared
            if d<best: best,idx=d,j
        q=closest_point_on_tri(q,*(flat[i] for i in tris[idx]["ids"]))
    t=tris[idx]; a,b,c=(plane(fit[i]) for i in t["ids"]); d=plane(q)-a
    den=cross(b-a,c-a); u=cross(d,c-a)/den; v=cross(b-a,d)/den
    return t,(1-u-v,u,v)

profile = {1540:-75,1554:-84.2,1563:-82.5,1573:-81,1586:-82.1,1600:-80.7,1616:-78.8,1635:-75.9,1655:-74.,1673:-77.8,1694:-76}
pz=list(profile)
def base(p):
    x,z=p; a=abs(x)
    j=next((i for i in range(len(pz)-1) if z<=pz[i+1]),len(pz)-2); l,h=pz[j:j+2]
    y=mix(profile[l],profile[h],ease((z-l)/(h-l)))+15*(a/58)**2
    y+=3.6*g((a-32)/15)*g((z-1656)/9)-4.9*g((a-38)/16)*g((z-1639)/12)-2.3*g((a-31)/20)*g((z-1669)/6)
    y-=2.6*g((a-32)/17)*g((z-1590)/23)
    y-=8.3*g(x/10.7)*g((z-1638)/23)+13.4*g(x/10.6)*g((z-1616.4)/8.3)
    y-=8.7*g((a-14.6)/5.9)*g((z-1614.2)/5.7)-3.4*g(x/4.4)*g((z-1609.2)/5)
    return y+1.1*g(x/2.8)*g((z-1598.2)/6)-1.35*g((a-3.9)/2.4)*g((z-1598.2)/7)+1.0*g(x/17)*g((z-1573.8)/3.6)
res=[fit[i].y-base(p) for i,p in zip(weld,outline)]
def field(p):
    near=sorted((d,i,t) for i,(a,b) in enumerate(edges(outline)) for d,t in (gap(p,a,b),))[:5]
    w=[1/(d+.025)**1.7 for d,i,t in near]
    dy=sum(k*mix(res[i],res[(i+1)%len(weld)],t) for k,(_,i,t) in zip(w,near))/sum(w)
    y=base(p)+dy*(1-ease(math.sqrt(near[0][0])/14))
    if p.y>1671:
        t,b=sample(p); y=mix(y,sum(fit[i].y*k for i,k in zip(t["ids"],b)),.88*ease((p.y-1671)/8))
    return y
def capture(ob):
    ev=ob.evaluated_get(bpy.context.evaluated_depsgraph_get()); me=ev.to_mesh()
    verts=[(ev.matrix_world@v.co)*1000 for v in me.vertices]; poly=[tuple(f.vertices) for f in me.polygons]
    ev.to_mesh_clear()
    return {"verts":verts,"faces":poly}
def ray(tree,p):
    hit,_,_,_=tree.ray_cast(Vector((p.x,-200,p.y)),Vector((0,1,0)),250)
    return hit
def optic(s):
    ob=bpy.data.objects["SM_Eye_Seated_"+("L" if s==1 else "R")]
    mesh=capture(ob); verts=mesh["verts"]
    low=[min(v[i] for v in verts) for i in range(3)]; high=[max(v[i] for v in verts) for i in range(3)]
    cy=mix(-75.7,max(-78.,min(-73.,low[1])),.4)+12.8
    def mapped(v):
        q=[2*(v[i]-low[i])/max(.01,high[i]-low[i])-1 for i in range(3)]
        return Vector((s*32+16.6*q[0],cy+12.8*q[1]+s*3.45*q[0],1656+13.2*q[2]))
    tree=BVHTree.FromPolygons([mapped(v) for v in verts],mesh["faces"])
    def surface(p):
        hit=ray(tree,p); u=(p.x-s*32)/16.6; v=(p.y-1656)/13.2
        return hit.y if hit is not None else cy+s*3.45*u-12.8*math.sqrt(max(.04,1-u*u-v*v))
    return {"object":ob,"map":mapped,"surface":surface,"cy":cy,"corners":{}}
optics={s:optic(s) for s in (-1,1)}
features=[]; LANDMARKS={}
def mark(name,p,y): LANDMARKS[name]=(p.x/1000,y/1000,p.y/1000)
def section(rx,h,upper=0.,lower=0.,weight=1.):
    return {"rx":rx,"h":h,"upper":upper,"lower":lower,"weight":weight}
angles=[math.tau*i/36 for i in range(36)]
for s,op in optics.items():
    rings=[]; depths=[]
    eye=[section(rx=19,h=2.26),section(rx=16.15,h=1.68,upper=-.77,lower=-.79,weight=.53),section(rx=14.45,h=1.27,upper=-1.65,lower=-1.42),section(rx=13.35,h=1,upper=-.26,lower=-.26),section(rx=12.94,h=.92,upper=.98,lower=.98),section(rx=11.45,h=.72)]
    for j,d in enumerate(eye):
        r=[]; ys=[]
        for a in angles:
            u,v=math.cos(a),math.sin(a); x=d["rx"]*u
            p=Vector((s*32+x,1655.8+s*.92*x/19+d["h"]*(6.15 if v>=0 else 4.6)*math.copysign(abs(v)**.91,v)))
            offset=(d["upper"] if v>=0 else d["lower"])*(.72+.28*abs(v)) if j in (1,2) else d["upper"]
            r.append(p); ys.append(field(p) if j==0 else op["cy"]+3.5 if j==5 else mix(field(p),op["surface"](p)+offset,d["weight"]))
        rings.append(r); depths.append(ys)
    features.append({"rings":rings,"depths":depths,"side":s})
mr=[]; md=[]
mouth=[section(rx=30,h=11,weight=0),section(rx=28.15,h=7.15,upper=-84.8,lower=-84.0,weight=.62),section(rx=27.35,h=4.9,upper=-86.1,lower=-87.9),section(rx=26.55,h=2.42,upper=-87.15,lower=-88.9),section(rx=26,h=.78,upper=-86.55,lower=-86.75),section(rx=25.35,h=.49,upper=-84.45,lower=-84.45),section(rx=23.4,h=.27,upper=-80.6,lower=-80.6)]
for d in mouth:
    ps=[]; ys=[]
    for a in angles:
        u,v=math.cos(a),math.sin(a); x=d["rx"]*u; q=x/30
        seam=1583.1+.70*g((abs(q)-.30)/.19)-.37*g(q/.19)-.48*q*q
        p=Vector((x,seam+d["h"]*v*(1+.19*g((abs(q)-.33)/.25) if v>=0 else 1.13)))
        ps.append(p); ys.append(mix(field(p),(d["upper"] if v>=0 else d["lower"])+6.0*u*u,d["weight"]*max(0,1-u*u)**.64))
    mr.append(ps); md.append(ys)
features.append({"rings":mr,"depths":md,"side":0})
mark("mouth_seam",mr[4][9],md[4][9]); mark("chin_pad",Vector((0,1554)),field(Vector((0,1554))))
mark("nose_tip",Vector((0,1616.4)),field(Vector((0,1616.4))))
for s in (-1,1):
    ns=[section(rx=5,h=2.8),section(rx=3.6,h=1.35,upper=.45),section(rx=2.65,h=.91,upper=2.35),section(rx=1.6,h=.57,upper=3.1)]
    rr=[[Vector((s*12.8+d["rx"]*math.cos(a),1611.7+s*.21*d["rx"]*math.cos(a)+d["h"]*math.sin(a))) for a in angles[::3]] for d in ns]
    features.append({"rings":rr,"depths":[[field(p)+d["upper"] for p in r] for r,d in zip(rr,ns)],"side":0})

points=list(outline); contours=[list(range(len(weld)))]; fixed={}
for f in features:
    r=f["rings"][0]; assert all(inside(p,outline) for p in r)
    ids=list(range(len(points),len(points)+len(r))); contours.append(ids); points.extend(r); fixed.update(zip(ids,f["depths"][0]))
borders=[outline]+[f["rings"][0] for f in features]
constraints=[e for r in contours for e in edges(r)]; segs=[(points[a],points[b]) for a,b in constraints]
for j in range(54):
    for i in range(43):
        p=Vector((-62+2.93*(i+.5*(j%2)),1539+2.93*j))
        if inside(p,outline) and not any(inside(p,r) for r in borders[1:]) and all(gap(p,a,b)[0]>1.35**2 for a,b in segs): points.append(p)
cv,_,cf,orig,_,_=delaunay_2d_cdt(points,constraints,[],0,1e-6,True)
assert len(cv)==len(points) and all(len(t)==1 for t in orig)
lookup={i:j for j,i in enumerate(kept)}; geo=[fit[i] for i in kept]; donors=[None]*len(kept)
def add(p,y):
    geo.append(Vector((p.x,y,p.y))); donors.append(sample(p)); return len(geo)-1
layout=[lookup[weld[i]] if i<len(weld) else add(p,fixed[i] if i in fixed else field(p)) for i,p in enumerate(points)]
patch=[]
def cell(ids,strip=False):
    a=area([plane(geo[i]) for i in ids]); assert (a if strip else abs(a))>1e-5,(ids,a)
    patch.append(tuple(ids if (a>0)==(sign>0) else ids[::-1]))
for t in cf:
    p=sum((cv[i] for i in t),Vector((0,0)))/len(t)
    if inside(p,outline) and not any(inside(p,r) for r in borders[1:]): cell([layout[orig[i][0]] for i in t])
for f,r in zip(features,contours[1:]):
    prev=[layout[i] for i in r]
    for k,(ring,ys) in enumerate(zip(f["rings"][1:],f["depths"][1:]),1):
        curr=[add(p,y) for p,y in zip(ring,ys)]
        for i,j in edges(list(range(len(prev)))): cell([prev[i],prev[j],curr[j],curr[i]],strip=True)
        prev=curr
        if f["side"] and k==3:
            s=f["side"]; optics[s]["corners"]={"inner":curr[18 if s==1 else 0],"outer":curr[0 if s==1 else 18]}
    for i in range(len(prev)//2): cell(list(dict.fromkeys([prev[i],prev[i+1],prev[-i-1],prev[-i]])),strip=True)
patch_edges=Counter(e for p in patch for e in edges(p))
perimeter={(lookup[a],lookup[b]) for a,b in outside}
assert all(n==1 for n in patch_edges.values()) and {e for e in patch_edges if e[::-1] not in patch_edges}==perimeter
new=bpy.data.meshes.new(name="Tarin_WeldedAnterior")
def blend(seq,t,w): return sum((seq[i]*k for i,k in zip(t["ids"],w)),Vector((0,0,0)))
delta=[None if d is None else im@(v/1000)-im@(blend(fit,*d)/1000) for v,d in zip(geo,donors)]
def coords(src): return [src[i] for i in kept]+[blend(src,*donors[i])+delta[i] for i in range(len(kept),len(geo))]
new.from_pydata(vertices=coords(raw),edges=[],faces=[tuple(lookup[j] for j in faces[i]) for i in keepfaces]+patch)
for m in mats: new.materials.append(m)
rev={lookup[i]:i for i in weld}; reg=[]
for p in patch:
    c=sum((plane(geo[i]) for i in p),Vector((0,0)))/len(p); st,_=sample(c); row=[]
    for j,i in enumerate(p):
        src=next((boundary_uv[edge(rev[i],rev[k]),rev[i]] for k in (p[j-1],p[(j+1)%len(p)]) if i in rev and k in rev and (edge(rev[i],rev[k]),rev[i]) in boundary_uv),None)
        row.append(src if src is not None else sample(plane(geo[i]).lerp(c,.002)))
    reg.append({"face":st["face"],"uv":row})
for p,i in zip(new.polygons,keepfaces+[d["face"] for d in reg]): p.material_index=pm[i][0]; p.use_smooth=p.index>=len(keepfaces) or pm[i][1]
for u in uvs:
    layer=new.uv_layers.new(name=u["name"],do_init=False); data=u["coords"]
    values=[data[l] for i in keepfaces for l in loops[i]]+[data[q] if isinstance(q,int) else sum((data[l]*k for l,k in zip(q[0]["uv"],q[1])),Vector((0,0))) for f in reg for q in f["uv"]]
    layer.uv.foreach_set("vector",[x for v in values for x in v]); layer.active_render=u["render"]
if uvs: new.uv_layers.active_index=old.uv_layers.active_index
body.data=new
if [v.name for v in body.vertex_groups]!=[v["name"] for v in groups]:
    body.vertex_groups.clear()
    for d in groups: body.vertex_groups.new(name=d["name"])
for i,d in enumerate(donors):
    w=weights[kept[i]] if d is None else {k:sum(weights[j].get(k,0)*b for j,b in zip(d[0]["ids"],d[1])) for k in set().union(*(weights[j] for j in d[0]["ids"]))}
    for k,v in w.items():
        if v>1e-8: body.vertex_groups[k].add([i],min(1.,v),"REPLACE")
for v,d in zip(body.vertex_groups,groups): v.lock_weight=d["lock"]
for d in ks:
    k=body.shape_key_add(name=d["name"],from_mix=False); k.data.foreach_set("co",[x for v in coords(d["coords"]) for x in v])
if ks:
    key=new.shape_keys; key.use_relative=keys.use_relative; key.eval_time=keys.eval_time
    for d in ks:
        k=key.key_blocks[d["name"]]; k.relative_key=key.key_blocks[d["relative"]]
        for p,v in d["values"].items(): setattr(k,p,v)
new.update(); bpy.context.view_layer.update()
actual=[v*1000 for v in bt.evaluated_world_vertices(obj=body)]
error=max((actual[j]-fit[i]).length for j,i in enumerate(kept))
assert len(actual)==len(geo) and error<.002 and max((a-b).length for a,b in zip(actual[len(kept):],geo[len(kept):]))<.08
assert all(p.area>1e-12 for p in list(new.polygons)[len(keepfaces):])
for d in optics.values():
    ob=d["object"]; m=ob.matrix_world.copy(); inv=m.inverted()
    if ob.data.users>1: ob.data=ob.data.copy()
    for block in [ob.data.vertices]+([k.data for k in ob.data.shape_keys.key_blocks] if ob.data.shape_keys else []):
        for v in block: v.co=inv@(d["map"]((m@v.co)*1000)/1000)
    ob.data.update()
bpy.context.view_layer.update()
contact={}
for s,d in optics.items():
    mesh=capture(d["object"]); tree=BVHTree.FromPolygons(mesh["verts"],mesh["faces"])
    for k,i in d["corners"].items():
        p=actual[i]; hit=ray(tree,plane(p)); name="canthus_"+("L" if s==1 else "R")+"_"+k
        assert hit is not None and abs(hit.y-p.y)<.8,name
        mark(name,plane(p),p.y); contact[name]=(hit.y-p.y)/1000
new.calc_loop_triangles()
bounds=[min(v.z for v in actual)/1000,max(v.z for v in actual)/1000]
assert max(abs(a-b) for a,b in zip(bounds,[min(v.z for v in fit)/1000,max(v.z for v in fit)/1000]))<.00001
print(json.dumps({"phase":PHASE,"cut_faces":len(cut),"weld_edges":len(rim),"new_faces":len(patch),"body_source_tris":len(new.loop_triangles),"outside_error_m":error/1000,"envelope_m":bounds,"landmarks":LANDMARKS,"canthus_contact_m":contact,"review":"Fixed-view clay and material review pending; ears and hair unchanged."}))