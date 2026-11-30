from mathutils.bvhtree import BVHTree
from heapq import heappush, heappop
from collections import Counter

body = bpy.data.objects["SM_BaseBody"]
labels = {-1: "R", 1: "L"}
eyes = {s: bpy.data.objects[f"SM_Eye_Seated_{label}"] for s, label in labels.items()}
matrices = {s: ob.matrix_world.copy() for s, ob in eyes.items()}
target = Vector((.00001372396946, .008266426623, 1.640435379744))
front = Vector((0, 1, 0))

def smooth(t):
    t = min(1., max(0., t))
    return t*t*(3.-2.*t)

def snapshot(*, obj):
    eo = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = eo.to_mesh()
    try:
        return {"verts": [eo.matrix_world @ v.co for v in me.vertices], "faces": [tuple(p.vertices) for p in me.polygons]}
    finally:
        eo.to_mesh_clear()

bpy.context.view_layer.update()
base = snapshot(obj=body)
face_ids = [i for i, f in enumerate(base["faces"]) if max(base["verts"][j].z for j in f) > 1.515]

def tree(*, data, skin=False):
    return BVHTree.FromPolygons(data["verts"], [data["faces"][i] for i in face_ids] if skin else data["faces"])

skin0 = tree(data=base, skin=True)
opt0 = {s: snapshot(obj=o) for s, o in eyes.items()}
optic = {s: tree(data=a) for s, a in opt0.items()}

def grid(*, side, offset):
    c = target+offset
    f = -offset.normalized()
    q = f.to_track_quat('-Z', 'Y')
    v = Vector((side*.032, -.057, 1.656))-c
    p, r, u = v*(v.length/v.dot(f)), q@Vector((1,0,0)), q@Vector((0,1,0))
    return {"cam":c, "p":p, "r":r, "u":u, "rays":{(i,j):(p+.0002*(i*r+j*u)).normalized() for i in range(-88,89) for j in range(-50,51)}}

def measure(*, skin, eye, pack, seat=0., collect=False):
    c, rays, ec = pack["cam"], pack["rays"], pack["cam"]-seat*front
    hits, visible, edge, medial, anchors = {}, set(), [], [], {}
    for ij, d in rays.items():
        e = eye.ray_cast(ec,d,2.)[3]
        if e is not None:
            h = skin.ray_cast(c,d,2.)[3]
            hits[ij] = e, h
            if h is None or h-e>.00006:
                visible.add(ij)
    for i,j in visible:
        e = hits[i,j][0]
        for ij in ((i-1,j),(i+1,j),(i,j-1),(i,j+1)):
            if ij in visible or ij not in rays:
                continue
            ee, h = hits[ij] if ij in hits else (None,skin.ray_cast(c,rays[ij],2.)[3])
            if h is None:
                continue
            step = max(0.,(e if ee is None else ee)-h)*1000.
            edge.append(step)
            if abs((c+e*rays[i,j]).x)<.032:
                medial.append(step)
            if collect and ee is not None and step<7.:
                p = c+h*rays[ij]
                anchors[tuple(round(v/.0014) for v in p)] = p
    edge.sort()
    return {"area":.04*len(visible),"step":max(edge,default=0.),"p95":edge[int(.95*(len(edge)-1))] if edge else 0.,
            "medial":max(medial,default=0.),"visible":visible,"anchors":list(anchors.values())}

packs, baseline = {}, {}
for s in eyes:
    for view, off in {"front":(0,-.906681132317,.004317529202),"near":(s*.598409547329,-.670944037914,.008635058403),
                      "far":(-s*.598409547329,-.670944037914,.008635058403),"side":(s*.906681132317,0,.004317529202),
                      "opposite_side":(-s*.906681132317,0,.004317529202)}.items():
        packs[s,view] = grid(side=s,offset=Vector(off))
        baseline[s,view] = measure(skin=skin0,eye=optic[s],pack=packs[s,view],collect=view in {"front","near","far"})

def trace(*, skin, side, visible, seat=0.):
    if len(visible)<1600:
        raise RuntimeError(f"Missing paired aperture on {labels[side]}")
    pack = packs[side,"front"]
    c,r,u = pack["cam"],pack["r"],pack["u"]
    p = pack["p"]+.0002*(r*sum(i for i,j in visible)+u*sum(j for i,j in visible))/len(visible)
    ring = []
    for j in range(64):
        a = math.tau*j/64
        span = .014*math.cos(a)*r+.0055*math.sin(a)*u
        lo,hi = 0.,2.65
        for _ in range(16):
            m = (lo+hi)*.5
            d = (p+m*span).normalized()
            e = optic[side].ray_cast(c-seat*front,d,2.)[3]
            h = skin.ray_cast(c,d,2.)[3]
            if e is not None and (h is None or h-e>.00006):
                lo = m
            else:
                hi = m
        v,n,idx,_ = skin.ray_cast(c,(p+(hi+.004)*span).normalized(),2.)
        if v is None or not .02<hi<2.64:
            raise RuntimeError(f"Open orbital station {j} on {labels[side]}")
        q = v+.0032*front
        rear = [h for h in skin.find_nearest_range(q,.0055) if .0012<h[0].y-v.y<.0075 and abs(h[0].x-v.x)<.0032 and abs(h[0].z-v.z)<.0032]
        b = min(rear,key=lambda h:(h[0]-q).length_squared,default=None)
        ring.append({"p":v,"n":n,"poly":face_ids[idx],"back":b[0] if b else None,"back_poly":face_ids[b[2]] if b else None,"arch":math.sin(a)})
    return ring

rims = {s:trace(skin=skin0,side=s,visible=baseline[s,"front"]["visible"]) for s in eyes}
if body.data.shape_keys is None:
    body.shape_key_add(name="Basis",from_mix=False)
if not body.data.shape_keys.use_relative:
    raise RuntimeError("Socket reconstruction requires relative keys")
mix = body.shape_key_add(name="P2_061_CageSample",from_mix=True)
cage = [body.matrix_world@v.co for v in mix.data]
body.shape_key_remove(mix)
if len(cage)==len(base["verts"]) and base["faces"]==[tuple(p.vertices) for p in body.data.polygons]:
    cage = base["verts"]
head = body.vertex_groups["ANAT_Head"].index
ids = [v.index for v in body.data.vertices if 1.630<cage[v.index].z<1.689 and cage[v.index].y<-.020 and any(g.group==head for g in v.groups)]
links = [[] for _ in cage]
for edge in body.data.edges:
    i,j = edge.vertices
    links[i].append(j)
    links[j].append(i)

def walk(*, seeds, weights, goal=None):
    dist, parent = {i:0. for i in seeds}, {}
    heap = [(0.,i) for i in sorted(seeds)]
    while heap:
        d,i = heappop(heap)
        if d!=dist[i]:
            continue
        if i==goal:
            path = [i]
            while i in parent:
                i = parent[i]
                path.append(i)
            return path
        for j in links[i]:
            if j in weights and (nd:=d+(cage[i]-cage[j]).length*weights[j])<dist.get(j,math.inf):
                dist[j],parent[j] = nd,i
                heappush(heap,(nd,j))
    return dist if goal is None else []

fields = {k:[0.]*len(cage) for k in ("seat","collar","fold","bridge")}
masks = {}
for s,ring in rims.items():
    candidate = [i for i in ids if .008<s*cage[i].x<.064 and 1.634<cage[i].z<1.682]
    cost = {i:min((cage[i]-a["p"]).length for a in ring) for i in candidate}
    anchors = [min(candidate,key=lambda i:(cage[i]-a["p"]).length_squared) for a in ring[::4]]
    weights = {i:1.+(d/.0028)**2 for i,d in cost.items()}
    paths = [walk(seeds=[i],weights=weights,goal=j) for i,j in zip(anchors,anchors[1:]+anchors[:1])]
    if not all(paths):
        raise RuntimeError(f"Disconnected native orbital rim on {labels[s]}")
    loop = set().union(*paths)
    geo = walk(seeds=loop,weights=dict.fromkeys(candidate,1.))
    stops = [p for view in ("front","near","far") for p in baseline[s,view]["anchors"]]
    pairs = list(zip(ring,ring[1:]+ring[:1]))
    inner, support, fixed, seat, collar = [], [], set(), {}, {}
    for i in candidate:
        v = cage[i]
        a,b = min(pairs,key=lambda ab:(v.x-.5*(ab[0]["p"].x+ab[1]["p"].x))**2+(v.z-.5*(ab[0]["p"].z+ab[1]["p"].z))**2)
        t = b["p"]-a["p"]
        t.y = 0.
        if t.length_squared<1.e-12:
            continue
        w = min(1.,max(0.,(v-a["p"]).dot(t)/t.length_squared))
        p,n = a["p"].lerp(b["p"],w),a["n"].lerp(b["n"],w)
        d, depth = (v-p).dot(Vector((t.z,0,-t.x)).normalized()),v.y-p.y
        rear = min(((v-h).length for h in (a["back"],b["back"]) if h is not None),default=1.)
        g = geo.get(i,1.)
        wall = g<.011 and -.0013<depth<.008 and d<.0022 and (rear<.0033 or optic[s].find_nearest(v)[3]<.003)
        pinned = wall or i in loop
        if wall:
            inner.append(i)
        if pinned:
            fixed.add(i)
        seat[i] = 1. if pinned else smooth((.012-g)/.008)*smooth((.011-cost[i])/.007)
        occluder = min(((v-h).length_squared for h in stops),default=1.)**.5
        collar[i] = max(seat[i],smooth((.017-g)/.009)*smooth((.009-occluder)/.006))
        arch = a["arch"]*(1.-w)+b["arch"]*w
        roll = smooth((d-.0006)/.0013)*math.exp(-((d-.0030)/.0025)**2)
        crease = smooth((d-.0035)/.002)*math.exp(-((d-.0060)/.0024)**2)
        gain = smooth((.016-g)/.010)*smooth((.010-abs(depth))/.006)*(.70+.30*abs(n.y))
        f = 0. if wall else gain*arch**2*((-.00108*roll+.00035*crease) if arch>0. else .00128*roll)
        fields["fold"][i] += f
        if abs(f)>.00008:
            support.append(i)
    for _ in range(2):
        seat = {i:v if i in fixed else .72*v+.28*sum(seat.get(j,0.) for j in links[i])/max(1,len(links[i])) for i,v in seat.items()}
    for i,v in seat.items():
        fields["seat"][i] = .001*v
        fields["collar"][i] = .001*max(0.,collar[i]-v)
    if not inner or not support:
        raise RuntimeError(f"Missing interior or supporting orbital row on {labels[s]}")
    masks[labels[s]] = {"rim":sorted(loop),"interior":inner,"support":support,"front_polys":[a["poly"] for a in ring],"back_polys":[a["back_poly"] for a in ring]}

for i in ids:
    x,y,z = cage[i]
    fields["bridge"][i] = smooth((.016-abs(x))/.011)*smooth((-.045-y)/.020)*(-.00220*smooth((z-1.650)/.007)*smooth((1.675-z)/.009)+.00110*smooth((z-1.671)/.005)*smooth((1.686-z)/.005))
inv = body.matrix_world.to_3x3().inverted()
keys = {}
for field, values in fields.items():
    k = body.shape_key_add(name=f"P2_061_Socket_{field.title()}",from_mix=False)
    k.slider_max = 2.
    for i,v in enumerate(k.data):
        v.co = k.relative_key.data[i].co+inv@(values[i]*front)
    keys[field] = k

def pose(*, mm, collar, relief, bridge):
    keys["seat"].value,keys["collar"].value,keys["fold"].value,keys["bridge"].value = mm,mm*collar,relief,bridge
    for s,ob in eyes.items():
        m = matrices[s].copy()
        m.translation += .001*mm*front
        ob.matrix_world = m
    bpy.context.view_layer.update()

def report(*, row):
    return {k:round(row[k],3) for k in ("area","step","p95","medial")}

bands = {"front":{"lo":165.,"hi":195.},"near":{"lo":135.,"hi":155.},"far":{"lo":88.,"hi":119.}}
trials = []

def test(*, mm, collar, relief, bridge):
    settings = {"mm":mm,"collar":collar,"relief":relief,"bridge":bridge}
    pose(**settings)
    sk = tree(data=snapshot(obj=body),skin=True)
    row = {"settings":settings,"views":{},"faults":[],"rank":-.20*mm-.23*relief-.15*bridge}
    for (s,view),pack in packs.items():
        new = measure(skin=sk,eye=optic[s],pack=pack,seat=.001*mm)
        old = baseline[s,view]
        tag = f"{labels[s]}:{view}"
        row["views"][tag] = report(row=new)
        a,b = new["area"],old["area"]
        if view in bands:
            band = bands[view]
            cap = max(1.,old["step"]+.12) if view=="front" else old["step"]+.35
            fail = not min(band["lo"],b*.95)<=a<=max(band["hi"],b*1.055) or new["step"]>cap or new["medial"]>old["medial"]+.28 or new["p95"]>old["p95"]+.25
            row["rank"] += .42*abs(a-b)/max(b,1.)+.09*max(0.,new["p95"]-old["p95"])
        else:
            fail = not max(0.,b-9.)<=a<=max(b+8.,b*1.16)
        if fail:
            row["faults"].append(tag)
    trials.append(row)
    return None if row["faults"] else row

accepted = [r for mm in (1.20,.88,.62) for collar in (1.,.25) if (r:=test(mm=mm,collar=collar,relief=1.,bridge=1.))]
if not accepted:
    for mm in (.85,.60,.40,.24,.12,.06):
        accepted = [r for case in ({"collar":1.,"relief":.70,"bridge":.80},{"collar":.30,"relief":.50,"bridge":1.},{"collar":.75,"relief":.37,"bridge":.54}) if (r:=test(mm=mm,**case))]
        if accepted:
            break
if not accepted:
    raise RuntimeError("Measured socket fit rejected all nonzero depth/relief combinations: "+json.dumps(trials[-3:]))
best = min(accepted,key=lambda row:row["rank"])
pose(**best["settings"])
after = snapshot(obj=body)
protected = max(((a-b).length for a,b in zip(base["verts"],after["verts"]) if a.z<1.618 or a.y>-.014 or abs(a.x)>.068),default=0.)
if protected>1.e-6 or base["faces"]!=after["faces"] or len(base["verts"])!=len(after["verts"]):
    raise RuntimeError("Socket reconstruction altered protected skin or topology")
seat_m = .001*best["settings"]["mm"]
sk = tree(data=after,skin=True)
LANDMARKS = {}
for s,ob in eyes.items():
    ev,old = snapshot(obj=ob),opt0[s]
    if ev["faces"]!=old["faces"] or len(ev["verts"])!=len(old["verts"]) or max((a-b-seat_m*front).length for a,b in zip(ev["verts"],old["verts"]))>1.e-6:
        raise RuntimeError(f"Optical geometry changed beyond posterior seat: {labels[s]}")
    measured = measure(skin=sk,eye=optic[s],pack=packs[s,"front"],seat=seat_m)
    ring = trace(skin=sk,side=s,visible=measured["visible"],seat=seat_m)
    for name,pick in {"inner_canthus":min,"outer_canthus":max}.items():
        LANDMARKS[f"{labels[s]}_{name}"] = tuple(pick(ring,key=lambda a:abs(a["p"].x))["p"])

def profile(*, skin):
    zz = (1.637,1.645,1.657,1.661,1.666,1.676,1.681,1.686)
    rows = {}
    for x in (0.,-.012,.012):
        yy = [skin.ray_cast(Vector((x,-.22,z)),front,.4)[0] for z in zz]
        rows[str(x)] = {"z_m":zz,"y_m":[round(v.y,6) if v is not None else None for v in yy],"dy_dz":[round((b.y-a.y)/(z1-z0),3) if a is not None and b is not None else None for a,b,z0,z1 in zip(yy,yy[1:],zz,zz[1:])]}
    return rows

body["P2_061_OrbitalEvidence"] = json.dumps({"selected":best,"trials":trials,"baseline":{f"{labels[s]}:{v}":report(row=m) for (s,v),m in baseline.items()},"rows":masks,"protected_max_m":protected,"profile_before":profile(skin=skin0),"profile_after":profile(skin=sk),"evaluated_face_sizes":dict(Counter(map(len,after["faces"]))),"unchanged_scope":["jaw","mouth","ears","hair","brow scar","paint","optic mesh and UV"]})