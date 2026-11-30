from collections import defaultdict
from hashlib import sha256
from mathutils.bvhtree import BVHTree
import numpy as np

frontier = [
[10342,11291,628,11987,[11855]],[10388,11258,669,11964,[11522,11526]],[10299,11250,682,11969,[9936]],[10299,10300,713,11971,[9939]],[11076,11078,714,11976,[11836,11839]],
[11076,11077,714,11977,[11839]],[10300,10537,717,11973,[11833]],[10537,11078,717,11975,[11836]],[11077,11095,719,11978,[11839,11550]],[10318,11095,719,11980,[10824]],
[10409,10774,850,12005,[10007,8776]],[10362,10409,913,12007,[11618,11623]],[10329,10384,1039,12012,[9459,10919]],[10384,10385,1039,12013,[10919]],[10329,10748,1040,12010,[11637]],
[10362,10748,1041,12008,[11623,10029]],[10382,10410,1077,12002,[11891]],[10382,10774,1077,12003,[11891,11603]],[10359,10410,1139,11999,[9406,11885]],[10363,10776,1140,11994,[9399]],
[10359,10363,1140,11998,[9406]],[10342,10461,1143,11984,[11848,11558]],[10316,10386,5391,12018,[11657,11660]],[10776,11291,5441,11990,[11571,11575]],[10461,10521,5458,11983,[11848]],
[10318,10521,5458,11981,[10824,9952]],[10385,10386,5475,12016,[9469]],[10316,10389,5590,12021,[11669]],[10389,10518,5591,11960,[8881,11511]],[10388,10518,5635,11962,[11514,11518]],
[10472,11258,5678,11965,[11526,11530]],[10472,11250,5731,11967,[11534]],[10159,10170,5934,7276,[11624,11619]],[10148,10159,5953,7278,[11624]],[10138,10139,5961,7349,[8808]],
[10137,10148,5963,7329,[11638,11631]],[10137,10138,5963,7347,[8808]],[10128,10139,5969,7357,[11649,8808]],[10117,10128,5979,7364,[9470]],[10109,10117,5989,6723,[11508,8874]],
[10098,10109,6000,6728,[11817,11813]],[10097,10098,6012,6767,[11825]],[10085,10096,6014,6777,[11828]],[10096,10097,6014,6776,[11828,11825]],[10084,10085,6027,6794,[11541]],
[10073,10084,6027,6797,[9942,11541]],[10062,10073,6037,6798,[11546,9942]],[10051,10052,6047,6800,[10822,9947]],[10051,10062,6047,6799,[9947,11546]],[10041,10052,6055,6801,[10822]],
[10030,10031,6065,6854,[9954,11846]],[10030,10041,6065,6805,[11552]],[10022,10023,6081,6904,[11568,11564]],[10021,10022,6082,6865,[11564]],[10020,10021,6084,6864,[11564]],
[10020,10031,6084,6856,[9954]],[10012,10023,6088,6906,[11568]],[10001,10011,6097,6984,[11874]],[10011,10012,6097,6983,[11874]],[9990,10000,6106,7247,[11889,11595]],
[10000,10001,6106,7245,[11595]],[9979,9989,6116,7257,[11895]],[9989,9990,6116,7255,[11895,8765]],[9978,9979,6125,7265,[11609]],[9968,9978,6125,7267,[11612,11609]],
[9968,10170,6133,7274,[11619,11612]],[8987,9938,6181,6568,[11699,11706]],[9033,9905,6222,6661,[11491]],[8944,9897,6235,6655,[11483]],[8944,8945,6266,6652,[11771]],
[9721,9723,6267,6618,[11760,11764]],[9721,9722,6267,6608,[11760]],[9182,9723,6270,6634,[11764,11768]],[8945,9182,6270,6635,[11768]],[8963,9740,6272,6595,[11744,11752]],
[9722,9740,6272,6596,[11752]],[9054,9419,6403,6511,[11263]],[8961,9034,6862,6470,[11798,10125]],[9007,9054,6472,6508,[10233,10238]],[8961,9031,6729,6478,[8901]],
[9030,9031,6813,6486,[8911,9574]],[9029,9030,6598,6488,[9579]],[8974,9029,6598,6491,[11071]],[8974,9393,6599,6492,[11071,8687]],[9007,9393,6600,6500,[10228]],
[9027,9419,6636,6514,[10538,10253]],[9027,9055,6636,6528,[10261,10267]],[9004,9055,6698,6529,[10267]],[9004,9008,6699,6532,[9718]],[9008,9421,6699,6533,[9718,11672]],
[9421,9938,6779,6563,[11688]],[8987,9106,6702,6586,[11719]],[9106,9166,6796,6592,[11730]],[8963,9166,6796,6593,[11730,11736]],[9117,9897,7003,6657,[11776]],
[9117,9905,6950,6659,[11488]],[9033,9163,6907,6696,[11494,11788]],[9034,9163,6863,6720,[11791,11504]],[8809,8820,7206,12133,[10229]],[8798,8809,7225,12135,[10223]],
[8788,8789,7233,12139,[8933,9580]],[8787,8798,7235,12137,[11072,8933]],[8787,8788,7235,12138,[8933]],[8778,8789,7241,12142,[9568]],[8767,8778,7251,12148,[8882,11795]],
[8756,8767,7261,12087,[11782,11779]],[8745,8756,7272,12090,[10754,11480]],[8744,8745,7284,12091,[11480]],[8743,8744,7286,12092,[11480]],[8732,8743,7286,12094,[10749,11474]],
[8731,8732,7299,12095,[11474]],[8720,8731,7299,12096,[11474,11470]],[8709,8720,7309,12097,[11470,11753]],[8698,8709,7319,12098,[11753,11745]],[8698,8699,7319,12099,[11745]],
[8688,8699,7327,12101,[11737]],[8677,8688,7337,12103,[9185,11726]],[8677,8678,7337,12104,[11726]],[8668,8669,7354,12110,[11409]],[8667,8678,7356,12108,[11707]],
[8667,8668,7356,12109,[11707,11409]],[8658,8669,7361,12116,[11390]],[8648,8658,7369,12121,[10268]],[8647,8648,7378,12122,[10268]],[8637,8647,7378,12125,[10254,10248]],
[8636,8637,7388,12126,[10248]],[8626,8636,7388,12128,[10244]],[8625,8626,7397,12129,[10244,10529]],[8615,8625,7397,12130,[10529,11253]],[8615,8820,7405,12131,[11253]]]
obj = bpy.data.objects["SM_BaseBody"]
mesh, keys = obj.data, obj.data.shape_keys
assert len(mesh.vertices) == 11896 and len(mesh.polygons) == 12149
assert keys and keys.use_relative and not obj.show_only_shape_key and obj.vertex_groups.get("ANAT_Head")
faces = [tuple(p.vertices) for p in mesh.polygons]
uses, graph, dual = defaultdict(list), defaultdict(set), defaultdict(set)

def edge(a, b):
    return (min(a,b), max(a,b))

for fi, f in enumerate(faces):
    for a,b in zip(f,f[1:]+f[:1]):
        uses[edge(a=a,b=b)].append((fi,a,b))
        graph[a].add(b)
        graph[b].add(a)
rows = {edge(a=a,b=b): dict(kept=k, joined=j, new=q) for a,b,k,j,q in frontier}
assert len(rows) == len(frontier) == 130
for e,u in uses.items():
    assert len(u)==2 and u[0][1:]==u[1][1:][::-1]
    if e not in rows:
        a,b = u[0][0],u[1][0]
        dual[a].add(b)
        dual[b].add(a)
seam = defaultdict(set)
for e,r in rows.items():
    assert {t[0] for t in uses[e]} == {r["kept"],r["joined"]}
    assert set(r["new"]) <= set(faces[r["joined"]])-set(e)
    a,b=e
    seam[a].add(b)
    seam[b].add(a)
assert all(len(n)==2 for n in seam.values())

def connected(start, links):
    seen, queue = {start}, [start]
    for i in queue:
        for j in links[i]-seen:
            seen.add(j)
            queue.append(j)
    return seen

assert len(connected(start=0, links=graph)) == len(mesh.vertices)
patch, pieces = set(), []
for r in rows.values():
    if r["joined"] not in patch:
        part = connected(start=r["joined"], links=dual)
        patch.update(part)
        pieces.append(part)
assert len(pieces)==2 and all(r["kept"] not in patch for r in rows.values())
locked = {i for k,f in enumerate(faces) if k not in patch for i in f}
first = {i for r in rows.values() for i in r["new"]}
assert not first & locked and set(seam)<=locked

def snapshot(check=False):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        assert (len(me.vertices),len(me.polygons)) == (len(mesh.vertices),len(faces))
        if check:
            assert all(tuple(p.vertices)==faces[p.index] for p in me.polygons)
        w = ev.matrix_world
        nt = w.to_3x3().inverted().transposed()
        return (np.array([tuple(w @ v.co) for v in me.vertices]),
                np.array([tuple((nt @ p.normal).normalized()) for p in me.polygons]),
                np.array([p.area for p in me.polygons]))
    finally:
        ev.to_mesh_clear()

p0,n0,area0 = snapshot(check=True)
assert area0.min()>1e-12
loops, unseen = [], set(seam)
while unseen:
    start = min(unseen)
    ring, prev, i = [start], start, min(seam[start])
    while i != start:
        ring.append(i)
        prev,i = i,next(iter(seam[i]-{prev}))
    unseen.difference_update(ring)
    xz = p0[ring][:,[0,2]]
    area = abs(np.sum(xz[:,0]*np.roll(xz[:,1],1)-xz[:,1]*np.roll(xz[:,0],1)))
    loops.append(dict(ring=ring, area=area, side="L" if xz[:,0].mean()>0 else "R"))
assert len(loops)==4
groups, centers = {}, {}
for side in ("L","R"):
    outer,inner = sorted((l for l in loops if l["side"]==side),key=lambda l:-l["area"])
    cr = p0[inner["ring"]]
    centers[side] = Vector(tuple((cr.min(0)+cr.max(0))*.5))
    for tag,loop in (("outer",outer),("inner",inner)):
        label = f"{side}_{tag}"
        ring=loop["ring"]
        groups[label]=[edge(a=a,b=b) for a,b in zip(ring,ring[1:]+ring[:1])]
        for e in groups[label]:
            rows[e]["tag"]=tag
assert set().union(*map(set,groups.values()))==set(rows)

def seam_angles(p,n):
    result={}
    for e,r in rows.items():
        _,a,b = next(u for u in uses[e] if u[0]==r["kept"])
        tangent=p[b]-p[a]
        m,k=n[r["kept"]],n[r["joined"]]
        result[e]=math.degrees(math.atan2(np.dot(tangent,np.cross(m,k))/np.linalg.norm(tangent),np.dot(m,k)))
    return result

base_angles=seam_angles(p=p0,n=n0)
level={i:1 for i in first}
band=set(first)
for depth in (2,3):
    band={j for i in band for j in graph[i]}-locked-set(level)
    level.update(dict.fromkeys(band,depth))
ids=sorted(level)
index={i:k for k,i in enumerate(ids)}
fixed=sorted(set(range(len(p0)))-set(ids))
local_faces=sorted({k for e,u in uses.items() if any(i in level for i in e) for k,_,_ in u} & patch)
internal=np.array([(u[0][0],u[1][0]) for e,u in uses.items() if e not in rows and any(i in level for i in e)])

def inside_angles(n):
    return np.degrees(np.arccos(np.clip(np.sum(n[internal[:,0]]*n[internal[:,1]],axis=1),-1,1)))

base_inside=inside_angles(n=n0)
old_fold={int(f) for pair,d in zip(internal,base_inside) if d>86 for f in pair}
old_fold.update(rows[e]["joined"] for e,d in base_angles.items() if abs(d)>86)
protected=[i for i in local_faces if i not in old_fold]
identity=np.eye(3)
terms=defaultdict(list)
for e,r in rows.items():
    a,b=e
    t=p0[b]-p0[a]
    t/=np.linalg.norm(t)
    n=n0[r["kept"]]
    u=np.cross(n,t)
    u/=np.linalg.norm(u)
    if u @ (p0[list(faces[r["kept"]])].mean(0)-p0[a])>0:
        u=-u
    severity=min(1.,max(0.,(abs(base_angles[e])-10.)/83.))
    for i in r["new"]:
        offset=p0[i]-p0[a]
        r0=float(u @ offset)
        support=[float(u @ (p0[j]-p0[a])) for j in graph[i] if level.get(j,0)==2]
        positive=[h for h in support if h>.00065]
        cap=min(.0035,max(.00055,.78*min(positive))) if positive else .0035
        floor=min(cap,.0004+.00048*severity)
        push=float(np.clip(r0,floor,cap))-r0
        terms[i].append(dict(n=n,u=u,t=t,dn=-float(n @ offset),dr=push,gain=.24+.76*severity,tag=r["tag"]))
links=np.full((len(ids),max(len(graph[i]) for i in ids)),len(ids),dtype=int)
weights=np.zeros_like(links,dtype=float)
radius=np.zeros(len(ids))
for k,i in enumerate(ids):
    neighbors=sorted(graph[i])
    lengths=np.linalg.norm(p0[neighbors]-p0[i],axis=1)
    w=1./np.maximum(lengths,.00045)
    links[k,:len(neighbors)]=[index.get(j,len(ids)) for j in neighbors]
    weights[k,:len(neighbors)]=w/w.sum()*{1:.25,2:1.,3:.66}[level[i]]
    need=max((math.hypot(t["dn"],t["dr"]) for t in terms[i]),default=0.)
    radius[k]=min(.0058,max(.0015,1.20*np.median(lengths),1.10*need))

def solve(outer,inner):
    h,rhs=[],np.zeros((len(ids),3))
    for k,i in enumerate(ids):
        m=(weights[k].sum()+{1:.034,2:.36,3:.67}[level[i]])*identity
        for item in terms[i]:
            n,u,t = item["n"],item["u"],item["t"]
            strength=outer if item["tag"]=="outer" else inner
            gain=item["gain"]*strength
            w=(.35+.65*item["gain"])/len(terms[i])
            m=m+w*(1.9*np.outer(n,n)+1.55*np.outer(u,u)+.10*np.outer(t,t))
            rhs[k]+=w*gain*(1.9*item["dn"]*n+1.55*item["dr"]*u)
        h.append(m)
    inv=np.linalg.inv(h)
    d=np.zeros((len(ids)+1,3))
    for _ in range(52):
        b=rhs+np.sum(weights[:,:,None]*d[links],axis=1)
        q=np.einsum("nij,nj->ni",inv,b)
        d[:-1]=q*np.minimum(1.,radius/np.maximum(np.linalg.norm(q,axis=1),1e-12))[:,None]
    return d[:-1]

opt_v,opt_f,pigment=[],[],[]
for eye in scene.objects:
    low=eye.name.lower()
    if eye.type!="MESH" or eye.hide_render or not low.startswith("sm_eye") or any(s in low for s in ("lid","lash","socket","crease")):
        continue
    ev=eye.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me=ev.to_mesh()
    try:
        start=len(opt_v)
        opt_v.extend(tuple(ev.matrix_world @ v.co) for v in me.vertices)
        for f in me.polygons:
            mat=me.materials[f.material_index] if f.material_index<len(me.materials) else None
            pigment.append(any(s in low+(mat.name.lower() if mat else "") for s in ("iris","pupil")))
            opt_f.append(tuple(start+i for i in f.vertices))
    finally:
        ev.to_mesh_clear()
assert opt_f,"No original optics found"
optic=BVHTree.FromPolygons(opt_v,opt_f)
target=Vector((.00001372396946,.008266426623,1.640435379744))
offsets={"front":(0,-.906681132317,.004317529202),"qL":(.598409547329,-.670944037914,.008635058403),"qR":(-.598409547329,-.670944037914,.008635058403),"sL":(.906681132317,0,.004317529202),"sR":(-.906681132317,0,.004317529202)}
pitch=.00020
cache={}

def adjacent(ij):
    a,b=ij
    return ((a-1,b),(a+1,b),(a,b-1),(a,b+1))

for view,offset in offsets.items():
    origin=target+Vector(offset)
    for side,c in centers.items():
        aim=(c-origin).normalized()
        right=aim.cross(Vector((0,0,1))).normalized()
        up=right.cross(aim).normalized()
        rays,hits={},{}
        for x in range(-106,107):
            for z in range(-67,68):
                v=(c-origin+pitch*(x*right+z*up)).normalized()
                _,_,fi,d=optic.ray_cast(origin,v,1.3)
                if fi is not None:
                    hits[x,z]=(d,pigment[fi] or (abs(x)<=17 and abs(z)<=12))
        for x,z in set(hits).union(j for i in hits for j in adjacent(ij=i)):
            rays[x,z]=(c-origin+pitch*(x*right+z*up)).normalized()
        cache[view,side]=dict(origin=origin,hits=hits,rays=rays)

def exposure(p):
    tree=BVHTree.FromPolygons(p.tolist(),faces)
    result={}
    for key,v in cache.items():
        origin,hits,rays=v["origin"],v["hits"],v["rays"]
        depth={ij:tree.ray_cast(origin,ray,1.3)[3] for ij,ray in rays.items()}
        visible={ij for ij,(d,_) in hits.items() if depth[ij] is None or d+.000015<depth[ij]}
        step=max((hits[i][0]-depth[j] for i in visible for j in adjacent(ij=i) if j not in visible and depth[j] is not None),default=0.)
        result[key]=np.array((.04*len(visible),.04*sum(hits[i][1] for i in visible),1000*max(0.,step)))
    return result

def summary(angles):
    out={}
    for label,edges in groups.items():
        v=np.array([angles[e] for e in edges])
        limit=30 if label.endswith("outer") else 70
        out[label]=dict(p90=float(np.percentile(abs(v),90)),peak=float(max(abs(v))),over=int(sum(abs(v)>limit)),over100=int(sum(abs(v)>100)),signed=v.round(2).tolist())
    return out

base=exposure(p=p0)
assert min(base["front",s][0] for s in centers)>45,"Original eye aperture not resolved"
s0=summary(angles=base_angles)
original=list(keys.key_blocks)

def coords(block):
    a=np.empty(3*len(p0),dtype=np.float32)
    block.data.foreach_get("co",a)
    return a

def key_state():
    return [(k.name,k.relative_key.name,k.value,sha256(coords(block=k).tobytes()).hexdigest()) for k in original]

history=key_state()
old_index=obj.active_shape_key_index
name="P2_NativeOrbitalTangentFair"
assert keys.key_blocks.get(name) is None
key=obj.shape_key_add(name=name,from_mix=False)
key.relative_key=keys.reference_key
ref=coords(block=key.relative_key).reshape(-1,3)
inv_world=np.array(obj.matrix_world.to_3x3().inverted())

def apply(d):
    a=ref.copy()
    a[ids]=ref[ids]+d @ inv_world.T
    key.data.foreach_set("co",a.ravel())
    key.value=1.
    mesh.update()
    obj.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()

def optics_ok(x):
    for (view,side),(a,c,s) in base.items():
        b,d,t=x[view,side]
        near=view=="front" or view=="q"+side
        if near and (abs(b-a)>max(5.,a*(.135 if view=="front" else .17)) or d<c*.87):
            return False
        if view.startswith("q") and not near and (t>max(s+.65,min(9.65,s+1.25)) or b<a*.76-2. or d<c*.76-1.):
            return False
    return abs((x["front","L"][0]-x["front","R"][0])-(base["front","L"][0]-base["front","R"][0]))<16.

best=None
trials=[]
try:
    for outer,inner in ((.50,.42),(.71,.60),(.88,.79),(1.,.94),(1.10,1.08),(.94,.53),(.71,.91),(.35,.30)):
        d=solve(outer=outer,inner=inner)
        apply(d=d)
        p,n,area=snapshot()
        lock_error=float(np.linalg.norm(p[fixed]-p0[fixed],axis=1).max())
        assert lock_error<1e-6,"Locked surface moved"
        ang=seam_angles(p=p,n=n)
        stats=summary(angles=ang)
        deep=inside_angles(n=n)
        reversals=sum(abs(ang[e])>94 and abs(base_angles[e])<86 for e in rows)
        reversals+=int(sum(np.sum(n[protected]*n0[protected],axis=1)<0))
        valid=not reversals and np.isfinite(p).all() and area[local_faces].min()>1e-12
        valid=valid and all(stats[k]["p90"]<=s0[k]["p90"]+3 for k in groups)
        valid=valid and np.percentile(deep,90)<np.percentile(base_inside,90)+5 and sum(deep>100)<=sum(base_inside>100)+4
        x=exposure(p=p) if valid else None
        accepted=bool(x is not None and optics_ok(x=x))
        trials.append(dict(outer=outer,inner=inner,p90={k:v["p90"] for k,v in stats.items()},inside_p90=float(np.percentile(deep,90)),reversals=int(reversals),accepted=accepted))
        if not accepted:
            continue
        loss=sum(v["p90"]+.16*v["peak"]+.65*v["over"]+2*v["over100"] for v in stats.values())
        loss+=.55*np.percentile(deep,90)+.30*sum(deep>100)+.24*sum(abs(x[k][0]-base[k][0]) for k in x if k[0]=="front" or k[0]=="q"+k[1])
        if best is None or loss<best["loss"]:
            best=dict(loss=loss,delta=d,angles=stats,optics=x,trial=trials[-1])
    print("P2_ORBITAL_TRIALS",json.dumps(trials))
    assert best is not None,"No trial preserved the locked anatomy and eye exposure"
    assert sum(v["p90"] for v in best["angles"].values())<sum(v["p90"] for v in s0.values())
    apply(d=best["delta"])
    p,n,area=snapshot()
    move=np.linalg.norm(p-p0,axis=1)
    assert move[ids].max()>.00015 and move[fixed].max()<1e-6 and key_state()==history
    assert optics_ok(x=exposure(p=p))
except Exception:
    obj.shape_key_remove(key)
    bpy.context.view_layer.update()
    raise
finally:
    obj.active_shape_key_index=old_index
LANDMARKS={f"socket_center_{s}":tuple(c) for s,c in centers.items()}
print("P2_ORBITAL_HANDOFF",json.dumps(dict(vertices=len(p),faces=len(faces),frontier_edges=len(rows),retained_faces=len(faces)-len(patch),preserved_keys=len(history),edited_vertices=int(sum(move>1e-7)),max_edit_mm=float(move.max()*1000),locked_error_m=float(move[fixed].max()),before=s0,after=summary(angles=seam_angles(p=p,n=n)),selected=best["trial"],ray_fields=["aperture_mm2","central_or_pigment_mm2","adjacent_skin_step_mm"],rays_before={"/".join(k):v.round(3).tolist() for k,v in base.items()},rays_after={"/".join(k):v.round(3).tolist() for k,v in best["optics"].items()})))