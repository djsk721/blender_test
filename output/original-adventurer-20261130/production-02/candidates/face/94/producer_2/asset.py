from mathutils.bvhtree import BVHTree

body = scene.objects["SM_BaseBody"]
bpy.context.view_layer.update()
inventory = set(scene.objects.keys())
saved_keys = {k.name: k.value for k in body.data.shape_keys.key_blocks} if body.data.shape_keys else {}
active_index = body.active_shape_key_index

def snapshot(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        mw = ev.matrix_world.copy()
        me.calc_loop_triangles()
        mats = [m.name.lower() if m else "" for m in me.materials]
        return {"v": [mw @ v.co for v in me.vertices], "t": [tuple(t.vertices) for t in me.loop_triangles],
                "face": [t.polygon_index for t in me.loop_triangles], "p": [tuple(p.vertices) for p in me.polygons],
                "m": [mats[t.material_index] if t.material_index < len(mats) else "" for t in me.loop_triangles]}
    finally:
        ev.to_mesh_clear()

def tree(data):
    return BVHTree.FromPolygons(data["v"], data["t"], all_triangles=True)

def empty():
    return {"v": [], "t": [], "m": []}

def append(dst, src, keep):
    n = len(dst["v"])
    dst["v"].extend(src["v"])
    dst["t"].extend(tuple(n+i for i in src["t"][j]) for j in keep)
    dst["m"].extend(src["m"][j] for j in keep)

base = snapshot(obj=body)
base_bvh = tree(data=base)
eye, blockers, alternate = empty(), empty(), empty()
companions, backups = {}, {}
for obj in scene.objects:
    if obj == body or obj.type != "MESH" or obj.hide_render:
        continue
    zz = [(obj.matrix_world @ Vector(c)).z for c in obj.bound_box]
    if max(zz) < 1.628 or min(zz) > 1.682:
        continue
    d = snapshot(obj=obj)
    if not d["v"]:
        continue
    nm = obj.name.lower()
    facial = not any(w in nm for w in ("brow","lash","lid","scar","duct"))
    ocular = facial and any(w in nm for w in ("eye","globe","sclera","iris","pupil"))
    compact = all(abs(v.x)<.052 and -.111<v.y<-.011 and 1.624<v.z<1.687 for v in d["v"])
    if ocular and compact:
        if "iris" in nm or "pupil" in nm:
            d["m"] = ["iris"]*len(d["t"])
        append(dst=eye, src=d, keep=range(len(d["t"])))
        companions[obj.name] = d["v"]
    elif compact and facial and max(zz)-min(zz)>.012:
        append(dst=alternate, src=d, keep=range(len(d["t"])))
        backups[obj.name] = d["v"]
    else:
        ids = [i for i,t in enumerate(d["t"]) if max(d["v"][j].z for j in t)>=1.628
               and min(d["v"][j].z for j in t)<=1.682]
        append(dst=blockers, src=d, keep=ids)
if not eye["t"]:
    eye, companions = alternate, backups
assert eye["t"], "No saved companion eye shells found"
eye_bvh = tree(data=eye)
static_bvh = tree(data=blockers) if blockers["t"] else None
eye_pts = [eye["v"][i] for i in {i for t in eye["t"] for i in t}]
pitch, forward = .00038, Vector((0,1,0))
area = (pitch*1000)**2
angles = (0,35,-35,90,-90)

def prepare(angle):
    a = math.radians(angle)
    out, u = Vector((math.sin(a),-math.cos(a),0)), Vector((math.cos(a),math.sin(a),0))
    xx, zz = [u.dot(p) for p in eye_pts], [p.z for p in eye_pts]
    rays = {}
    for j in range(math.floor(min(zz)/pitch), math.ceil(max(zz)/pitch)+1):
        for i in range(math.floor(min(xx)/pitch), math.ceil(max(xx)/pitch)+1):
            org = out*.24+u*(i*pitch)+Vector((0,0,j*pitch))
            p, _, idx, dist = eye_bvh.ray_cast(org, -out, .44)
            if p is None or (static_bvh and static_bvh.ray_cast(org, -out, dist-.00002)[0] is not None):
                continue
            rays[i,j] = {"origin":org,"limit":dist-.00002,"point":p,"side":1 if p.x>0 else -1,
                         "iris":any(w in eye["m"][idx] for w in ("iris","pupil","amber"))}
    return {"direction":-out,"rays":rays}

def islands(pixels):
    left, parts = set(pixels), []
    while left:
        todo = [min(left)]
        left.remove(todo[0])
        part = set(todo)
        while todo:
            i,j = todo.pop()
            for di in (-1,0,1):
                for dj in (-1,0,1):
                    k = (i+di,j+dj)
                    if k in left:
                        left.remove(k)
                        part.add(k)
                        todo.append(k)
        parts.append(part)
    return sorted(parts, key=len, reverse=True)

def sample(surf, view):
    hits = {-1:set(),1:set()}
    for ij,r in view["rays"].items():
        if surf.ray_cast(r["origin"], view["direction"], r["limit"])[0] is None:
            hits[r["side"]].add(ij)
    result = {}
    for side,pixels in hits.items():
        parts = islands(pixels=pixels)
        result[side] = {"main":parts[0] if parts else set(),"all":pixels,"stray":len(pixels)-len(parts[0]) if parts else 0}
    return result

def outcome(mask, view):
    result = {}
    for s,r in mask.items():
        ii = [i for i,j in r["main"]]
        result[s] = {"span_mm":round((max(ii)-min(ii)+1)*pitch*1000,3) if ii else 0,
                     "connected_mm2":round(len(ii)*area,3),"stray_pixels":r["stray"],
                     "iris_material_pixels":sum(view["rays"][ij]["iris"] for ij in r["main"])}
    return result

def gap(mask):
    r,l = mask[-1]["main"],mask[1]["main"]
    return (min(i for i,j in l)-max(i for i,j in r)-1)*pitch*1000 if r and l else 999.

views = {a:prepare(angle=a) for a in angles}
before = {a:sample(surf=base_bvh, view=views[a]) for a in angles}
core = {}
for a in angles[:3]:
    core[a] = {}
    for s,r in before[a].items():
        tagged = {ij for ij in r["main"] if views[a]["rays"][ij]["iris"]}
        core[a][s] = tagged if 0<len(tagged)<.92*len(r["main"]) else {
            ij for ij in r["main"] if abs(abs(views[a]["rays"][ij]["point"].x)-.032)<.0045}

def smooth(a,b,x):
    t = min(1.,max(0.,(x-a)/(b-a)))
    return t*t*(3-2*t)

def band(x,a,b,c,d):
    return smooth(a=a,b=b,x=x)*(1-smooth(a=c,b=d,x=x))

def patch(p):
    return 1.628<p.z<1.685 and abs(p.x)<.070 and -.124<p.y<-.016

profile = [{"x":x,"dx":dx} for x,dx in ((9,0),(15,-1.55),(21.5,-5.05),(25,-3.35),(32,0),
                                         (38,1.13),(46.2,2.03),(50,1.48),(64,0))]

def width_delta(p):
    x,y,z = abs(p.x)*1000,p.y*1000,p.z*1000
    for a,b in zip(profile,profile[1:]):
        if a["x"]<=x<=b["x"]:
            g = band(x=z,a=1635,b=1646,c=1662,d=1678)*band(x=y,a=-86,b=-67,c=-35,d=-22)
            if y < -67:
                g *= smooth(a=9,b=17,x=x)
            dx = a["dx"]+(b["dx"]-a["dx"])*(x-a["x"])/(b["x"]-a["x"])
            return math.copysign(.001,p.x)*dx*g
    return 0.

cage = base["v"]
if len(cage)!=len(body.data.vertices):
    mix = body.shape_key_add(name="Orbit_Cage_Sample", from_mix=True)
    cage = [body.matrix_world @ p.co for p in mix.data]
    body.shape_key_remove(mix)
wide = [width_delta(p=p) for p in cage]
inv = body.matrix_world.inverted().to_3x3()
key = body.shape_key_add(name="Tarin_Orbital_CageFit_94", from_mix=False)
ref = [v.co.copy() for v in key.relative_key.data]
body.active_shape_key_index = active_index

def evaluate(span, forms, depth):
    for i,dx in enumerate(wide):
        key.data[i].co = ref[i]+inv @ Vector((span*dx,forms*depth[i],0))
    key.value = 1.
    body.data.update()
    body.update_tag()
    bpy.context.view_layer.update()
    return snapshot(obj=body)

def normal(v,t):
    a,b,c = (v[i] for i in t)
    return (b-a).cross(c-a)

local = [patch(p=p) for p in base["v"]]

def crossings(data):
    vv = data["v"]
    ids = [i for i,t in enumerate(data["t"]) if any(local[k] for k in t)]
    tt = [data["t"][i] for i in ids]
    bv = BVHTree.FromPolygons(vv, tt, all_triangles=True)
    faces = [data["face"][i] for i in ids]
    vertices = [set(p) for p in data["p"]]
    def straddles(a,b):
        n = normal(v=vv,t=a).normalized()
        dd = [n.dot(vv[k]-vv[a[0]]) for k in b]
        return min(dd)<-2e-6 and max(dd)>2e-6
    return {tuple(sorted((faces[i],faces[j]))) for i,j in bv.overlap(bv) if i<j and
            vertices[faces[i]].isdisjoint(vertices[faces[j]]) and
            straddles(a=tt[i],b=tt[j]) and straddles(a=tt[j],b=tt[i])}

old_cross = crossings(data=base)
attempts = []

def assess(data, span, forms):
    r = {"span_strength":span,"profile_strength":forms,"rejected":[]}
    attempts.append(r)
    vv = data["v"]
    if len(vv)!=len(base["v"]) or data["p"]!=base["p"]:
        r["rejected"].append("evaluated_topology")
        return r
    r["outside_m"] = max(((p-q).length for p,q,inside in zip(vv,base["v"],local) if not inside),default=0.)
    r["peak_m"] = max(((p-q).length for p,q in zip(vv,base["v"])),default=0.)
    ratio, alignment = 1.,1.
    for t in data["t"]:
        if any(local[i] for i in t):
            n = normal(v=base["v"],t=t)
            if n.length>1e-10:
                u = normal(v=vv,t=t)
                ratio = min(ratio,u.length/n.length)
                alignment = min(alignment,u.normalized().dot(n.normalized()))
    r.update({"min_area_ratio":ratio,"min_normal_dot":alignment,"new_crossings":len(crossings(data=data)-old_cross)})
    if r["outside_m"]>2e-7 or ratio<.51 or alignment<.24 or r["new_crossings"] or r["peak_m"]<.00005:
        r["rejected"].append("geometry")
        return r
    surf = tree(data=data)
    masks = {a:sample(surf=surf,view=views[a]) for a in angles}
    for a in angles:
        for s,m in masks[a].items():
            if m["stray"]>before[a][s]["stray"]+2:
                r["rejected"].append(f"detached:{a}:{s}")
            keep = core.get(a,{}).get(s,set())
            if keep and len(keep & m["main"])<.93*len(keep):
                r["rejected"].append(f"iris:{a}:{s}")
    widths = [q["span_mm"] for q in outcome(mask=masks[0],view=views[0]).values()]
    inner = gap(mask=masks[0])
    far = min(len(masks[35][-1]["main"]),len(masks[-35][1]["main"]))*area
    target = 35<=inner<=38 and all(28<=w<=30 for w in widths)
    if far<90 or min(widths)<24:
        r["rejected"].append("opening")
    r.update({"widths_mm":widths,"gap_mm":inner,"far_mm2":far,"target":target,
              "score":4.4*forms+.5*target-.55*abs(inner-36.5)-.60*sum(abs(w-28.9) for w in widths)})
    return r

neighbors = [[] for p in cage]
for e in body.data.edges:
    i,j = e.vertices
    neighbors[i].append(j)
    neighbors[j].append(i)

def fit_depth(data, span):
    surf = tree(data=data)
    front = sample(surf=surf,view=views[0])
    curves = {}
    for s,r in front.items():
        cols = {}
        for i,j in r["main"]:
            cols.setdefault(s*i,[]).append(j)
        if len(cols)<9:
            return None
        curves[s] = [{"u":i*pitch,"hi":pitch*(.5+.2*max(cols.get(i-1,cols[i]))+.6*max(cols[i])+.2*max(cols.get(i+1,cols[i]))),
                      "lo":pitch*(-.5+.2*min(cols.get(i-1,cols[i]))+.6*min(cols[i])+.2*min(cols.get(i+1,cols[i])))}
                     for i in sorted(cols)]
    raw, weights = [0.]*len(cage),[0.]*len(cage)
    for i,p in enumerate(cage):
        x,y,z = p
        if not (1.634<z<1.678 and -.118<y<-.023 and abs(x)<.063):
            continue
        s = 1 if x>0 else -1
        u, rows = abs(x+span*wide[i]),curves[s]
        k = min(range(len(rows)-1),key=lambda j:abs(rows[j]["u"]-u)+abs(rows[j+1]["u"]-u))
        a,b = rows[k:k+2]
        f = min(1.,max(0.,(u-a["u"])/(b["u"]-a["u"])))
        hi,lo = (a[n]+f*(b[n]-a[n]) for n in ("hi","lo"))
        upper = z>=(hi+lo)*.5
        d = z-hi if upper else lo-z
        org = Vector((s*u,-.23,z))
        skin = surf.ray_cast(org,forward,.28)[0]
        if skin is None:
            continue
        seat = 1-smooth(a=.0015,b=.007,x=abs(skin.y-y))
        zone = band(x=u,a=.011,b=.017,c=.052,d=.062)*band(x=z,a=1.634,b=1.642,c=1.670,d=1.678)
        end = min((rows[0],rows[-1]),key=lambda q:abs(u-q["u"]))
        turn = 1-smooth(a=.0015,b=.0065,x=math.hypot(u-end["u"],z-(end["hi"]+end["lo"])*.5))
        gate = 1-smooth(a=.0008,b=.0048,x=max(rows[0]["u"]-u,u-rows[-1]["u"],0.))
        roll = -.00165*band(x=d,a=-.0012,b=.0009,c=.0019,d=.0044) if upper else -.00080*band(x=d,a=-.0008,b=.0007,c=.0015,d=.0038)
        hollow = .00265*band(x=d,a=.0027,b=.0055,c=.0078,d=.0128) if upper else .00048*band(x=d,a=.0020,b=.004,c=.005,d=.007)
        globe = eye_bvh.ray_cast(org,forward,.28)[0]
        dy = gate*((1-.68*turn)*roll+(1-.45*turn)*hollow)
        if globe is not None and s*globe.x>0:
            clear = globe.y-y
            seat_delta = max(-.0010,min(.0009,.58*(clear-.00030)))
            dy += turn*seat_delta
            if dy>0:
                dy = min(dy,max(0.,clear-.00016))
        bridge = -.0020*(1-smooth(a=.0025,b=.0125,x=abs(x)))*band(x=z,a=1.642,b=1.656,c=1.663,d=1.675)
        raw[i] = seat*(zone*dy+bridge)
        weights[i] = seat*zone*gate
    return [v+.30*w*max(-.0007,min(.0007,sum(raw[j] for j in nn)/len(nn)-v)) if w and nn else v
            for v,w,nn in zip(raw,weights,neighbors)]

zero = [0.]*len(cage)
safe = []
for span in (.60,.63,.57,.52,.46,.38,.27,.16,.08):
    r = assess(data=evaluate(span=span,forms=0.,depth=zero),span=span,forms=0.)
    if not r["rejected"]:
        safe.append(r)
ranked = sorted(safe,key=lambda r:r["score"],reverse=True)
best, best_depth = (ranked[0] if ranked else None),zero
spans = list(dict.fromkeys([.60]+[r["span_strength"] for r in ranked[:3]]+[.46,.27,.08,0.]))[:6]
for span in spans:
    depth = fit_depth(data=evaluate(span=span,forms=0.,depth=zero),span=span)
    if depth is not None:
        for forms in (1.,.80,.61,.42,.24,.12):
            r = assess(data=evaluate(span=span,forms=forms,depth=depth),span=span,forms=forms)
            if not r["rejected"] and (best is None or r["score"]>best["score"]):
                best,best_depth = r,depth

if best is None:
    body.shape_key_remove(key)
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()
    final = snapshot(obj=body)
else:
    final = evaluate(span=best["span_strength"],forms=best["profile_strength"],depth=best_depth)
    if not body.show_only_shape_key:
        body.active_shape_key_index = len(body.data.shape_keys.key_blocks)-1
assert set(scene.objects.keys())==inventory and final["p"]==base["p"]
assert all(body.data.shape_keys.key_blocks[n].value==v for n,v in saved_keys.items())
assert all(snapshot(obj=scene.objects[n])["v"]==vv for n,vv in companions.items())
final_bvh = tree(data=final)
after = {a:sample(surf=final_bvh,view=views[a]) for a in angles}
LANDMARKS = {}
for s,label in ((-1,"R"),(1,"L")):
    pixels = after[0][s]["main"]
    if not pixels:
        continue
    for mode,end in (("inner",min),("outer",max)):
        i = s*end(s*k for k,j in pixels)
        js = [j for k,j in pixels if k==i]
        j = min(js,key=lambda z:abs(z-sum(js)/len(js)))
        LANDMARKS[f"visible_canthus_{mode}_{label}"] = tuple(views[0]["rays"][i,j]["point"])
print(json.dumps({"phase":PHASE,"scope":"SM_BaseBody orbital rims, sockets and upper nasal approach",
                  "status":"edited_pending_render_review" if best else "no_safe_edit",
                  "sample_pitch_mm":pitch*1000,"validation":best,"attempts":attempts,
                  "gap_mm":{"before":gap(mask=before[0]),"after":gap(mask=after[0])},
                  "before":{a:outcome(mask=before[a],view=views[a]) for a in angles},
                  "after":{a:outcome(mask=after[a],view=views[a]) for a in angles}}))