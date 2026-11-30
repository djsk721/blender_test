from mathutils.bvhtree import BVHTree

body = scene.objects["SM_BaseBody"]
bpy.context.view_layer.update()

def snapshot(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        mw = ev.matrix_world.copy()
        me.calc_loop_triangles()
        return {"v": [mw @ v.co for v in me.vertices],
                "t": [tuple(t.vertices) for t in me.loop_triangles],
                "m": [me.materials[t.material_index].name.lower() if t.material_index < len(me.materials)
                      and me.materials[t.material_index] else "" for t in me.loop_triangles]}
    finally:
        ev.to_mesh_clear()

def tree(data):
    return BVHTree.FromPolygons(data["v"], data["t"], all_triangles=True)

def append(dst, src, keep):
    n = len(dst["v"])
    dst["v"].extend(src["v"])
    dst["t"].extend(tuple(n+i for i in src["t"][j]) for j in keep)
    dst["m"].extend(src["m"][j] for j in keep)

def empty():
    return {"v": [], "t": [], "m": []}

base = snapshot(obj=body)
saved_inventory = set(scene.objects.keys())
saved_keys = list(body.data.shape_keys.key_blocks.keys()) if body.data.shape_keys else []
inv = body.matrix_world.inverted().to_3x3()
cage = base["v"]
if len(cage) != len(body.data.vertices):
    mix = body.shape_key_add(name="Orbit_Cage_Sample", from_mix=True)
    cage = [body.matrix_world @ p.co for p in mix.data]
    body.shape_key_remove(mix)
eye, blockers, alternate = empty(), empty(), empty()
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
    facial = not any(w in nm for w in ("brow", "lash", "lid", "scar", "duct"))
    ocular = facial and any(w in nm for w in ("eye", "globe", "sclera", "iris", "pupil"))
    compact = all(abs(v.x) < .052 and -.111 < v.y < -.011 and 1.624 < v.z < 1.687 for v in d["v"])
    if ocular and compact:
        if "iris" in nm or "pupil" in nm:
            d["m"] = ["iris"] * len(d["t"])
        append(dst=eye, src=d, keep=list(range(len(d["t"]))))
    elif compact and facial and max(zz)-min(zz) > .012:
        append(dst=alternate, src=d, keep=list(range(len(d["t"]))))
    else:
        ids = [i for i,t in enumerate(d["t"]) if max(d["v"][j].z for j in t) >= 1.628
               and min(d["v"][j].z for j in t) <= 1.682]
        append(dst=blockers, src=d, keep=ids)
if not eye["t"]:
    eye = alternate
assert eye["t"], "No saved companion eye shells found"
eye_bvh = tree(data=eye)
static_bvh = tree(data=blockers) if blockers["t"] else None
eye_pts = [eye["v"][i] for i in {i for t in eye["t"] for i in t}]
pitch = .00038
down = Vector((0,-1,0))

def prepare(angle):
    a = math.radians(angle)
    out, u = Vector((math.sin(a),-math.cos(a),0)), Vector((math.cos(a),math.sin(a),0))
    xx = [u.dot(p) for p in eye_pts]
    zz = [p.z for p in eye_pts]
    rays = {}
    for j in range(math.floor(min(zz)/pitch), math.ceil(max(zz)/pitch)+1):
        for i in range(math.floor(min(xx)/pitch), math.ceil(max(xx)/pitch)+1):
            origin = out*.24 + u*(i*pitch) + Vector((0,0,j*pitch))
            p, _, idx, dist = eye_bvh.ray_cast(origin, -out, .44)
            if p is None:
                continue
            if static_bvh and static_bvh.ray_cast(origin, -out, dist-.00002)[0] is not None:
                continue
            rays[(i,j)] = {"origin":origin, "limit":dist-.00002, "side":1 if p.x>0 else -1,
                           "iris":any(w in eye["m"][idx] for w in ("iris","pupil"))}
    return {"direction":-out, "rays":rays}

def largest(pixels):
    left = set(pixels)
    best = set()
    while left:
        todo = [left.pop()]
        island = set(todo)
        while todo:
            i,j = todo.pop()
            for di in (-1,0,1):
                for dj in (-1,0,1):
                    k = (i+di,j+dj)
                    if k in left:
                        left.remove(k)
                        island.add(k)
                        todo.append(k)
        if len(island) > len(best):
            best = island
    return best

def sample(surf, view):
    hits = {-1:set(), 1:set()}
    for ij,r in view["rays"].items():
        if surf.ray_cast(r["origin"], view["direction"], r["limit"])[0] is None:
            hits[r["side"]].add(ij)
    return {s:{"main":largest(pixels), "all":pixels} for s,pixels in hits.items()}

def outcome(data):
    it = {s:[i for i,j in r["main"]] for s,r in data.items()}
    return {s:{"span_mm":round((max(it[s])-min(it[s])+1)*pitch*1000,3) if it[s] else 0,
               "connected_mm2":round(len(r["main"])*(pitch*1000)**2,3),
               "stray_pixels":len(r["all"])-len(r["main"])} for s,r in data.items()}

def gap(mask):
    r,l = mask[-1]["main"], mask[1]["main"]
    return (min(i for i,j in l)-max(i for i,j in r)-1)*pitch*1000 if r and l else 999

angles = (0, 35, -35, 90, -90)
views = {a:prepare(angle=a) for a in angles}
before = {a:sample(surf=tree(data=base), view=views[a]) for a in angles}
pairs = [(9,0),(15,-1.55),(21.5,-5.05),(25,-3.35),(32,0),(38,1.13),(46.2,2.03),(50,1.48),(64,0)]

def smooth(a,b,x):
    t = min(1.,max(0.,(x-a)/(b-a)))
    return t*t*(3-2*t)

def band(x,a,b,c,d):
    return smooth(a,b,x)*(1-smooth(c,d,x))

def width_delta(p):
    x,y,z = abs(p.x)*1000,p.y*1000,p.z*1000
    for (a,u),(b,v) in zip(pairs,pairs[1:]):
        if a <= x <= b:
            g = band(z,1635,1646,1662,1678)*band(y,-86,-67,-35,-22)
            if y < -67:
                g *= smooth(9,17,x)
            return math.copysign(.001,p.x)*(u+(v-u)*(x-a)/(b-a))*g
    return 0.

wide = [width_delta(p=p) for p in cage]
if body.data.shape_keys is None:
    body.shape_key_add(name="Basis", from_mix=False)
key = body.shape_key_add(name="Tarin_Orbital_CageFit_94", from_mix=False)
ref = [v.co.copy() for v in key.relative_key.data]
zero = Vector((0,0,0))

def evaluate(field):
    for i,d in enumerate(field):
        key.data[i].co = ref[i] + inv @ d
    key.value = 1.
    body.data.update()
    body.update_tag()
    bpy.context.view_layer.update()
    return snapshot(obj=body)

anchor = evaluate(field=[Vector((.60*d,0,0)) for d in wide])
anchor_bvh = tree(data=anchor)
front = sample(surf=anchor_bvh, view=views[0])
curves = {}
for s,r in front.items():
    cols = {}
    for i,j in r["main"]:
        cols.setdefault(s*i,[]).append(j)
    xx = sorted(cols)
    assert len(xx)>8, "Saved eye opening is not traceable"
    curves[s] = [(i*pitch, sum((max(cols.get(i+k,cols[i]))+.5)*w for k,w in ((-1,.2),(0,.6),(1,.2)))*pitch,
                  sum((min(cols.get(i+k,cols[i]))-.5)*w for k,w in ((-1,.2),(0,.6),(1,.2)))*pitch) for i in xx]

neighbors = [[] for p in cage]
for e in body.data.edges:
    i,j = e.vertices
    neighbors[i].append(j)
    neighbors[j].append(i)

def field(span, forms):
    raw, fair = [], []
    for i,p in enumerate(cage):
        x,y,z = p
        s = 1 if x>0 else -1
        dx, dy, f = span*wide[i], 0., 0.
        if forms and 1.634 < z < 1.678 and y < -.023 and abs(x) < .063:
            rows = curves[s]
            u = s*(x+.60*wide[i])
            a,hi,lo = min(rows, key=lambda row:abs(row[0]-u))
            first,last = rows[0],rows[-1]
            end = min((first,last), key=lambda row:abs(row[0]-u))
            end_dist = math.hypot(u-end[0], z-(end[1]+end[2])*.5)
            f = 1-smooth(.001,.0068,end_dist)
            top = z >= (hi+lo)*.5
            d = z-hi if top else lo-z
            hor = max(first[0]-u,u-last[0],0.)
            d = math.hypot(hor,max(d,0.)) if hor else d
            org = Vector((s*u,-.23,z))
            skin = anchor_bvh.ray_cast(org,-down,.28)[0]
            globe = eye_bvh.ray_cast(org,-down,.28)[0]
            seat = (1-smooth(.0018,.0075,abs(skin.y-y))) if skin is not None else 0.
            if top:
                roll = -.00122*band(d,-.001,.00115,.00185,.004)
                hollow = .00265*band(d,.0022,.0051,.0072,.012)
            else:
                roll = -.00072*band(d,-.0007,.0008,.00125,.003)
                hollow = .00042*band(d,.0018,.0033,.0044,.0065)
            zone = smooth(.011,.0175,u)*(1-smooth(.054,.063,u))*band(z,1.634,1.643,1.669,1.677)
            dy = forms*seat*zone*((roll+hollow)*(1-.72*f)+.00086*f)
            if dy>0 and globe is not None:
                clear = globe.y-y
                dy = min(dy,max(.00008,clear-.00016))*smooth(-.0025,.0003,clear)
            if skin is not None:
                dy -= forms*.00195*seat*(1-smooth(.002,.0125,abs(x)))*band(z,1.644,1.657,1.663,1.675)
            f *= seat*zone
        raw.append(Vector((dx,dy,0)))
        fair.append(f)
    final = list(raw)
    for i,w in enumerate(fair):
        if w and neighbors[i]:
            avg = sum((raw[j] for j in neighbors[i]),zero)/len(neighbors[i])
            delta = avg-raw[i]
            if delta.length>.0008:
                delta = delta.normalized()*.0008
            final[i] = raw[i]+.34*w*delta
    return final

def in_patch(p):
    return 1.632 < p.z < 1.680 and abs(p.x)<.066 and -.119<p.y<-.019

def native_crossings(data):
    vv = data["v"]
    tt = [t for t in data["t"] if any(in_patch(p=vv[i]) for i in t)]
    bvh = BVHTree.FromPolygons(vv,tt,all_triangles=True)
    return {tuple(sorted((tuple(sorted(tt[i])),tuple(sorted(tt[j]))))) for i,j in bvh.overlap(bvh)
            if i<j and set(tt[i]).isdisjoint(tt[j])}

def normal(v,t):
    a,b,c = (v[i] for i in t)
    return (b-a).cross(c-a)

old_cross = native_crossings(data=base)
rings = [(t,normal(v=base["v"],t=t)) for t in base["t"] if any(in_patch(p=base["v"][i]) for i in t)]
rings = [(t,n) for t,n in rings if n.length>1e-10]
core = {}
for a,view in views.items():
    core[a] = {s:{ij for ij in before[a][s]["main"] if view["rays"][ij]["iris"]} for s in (-1,1)}
for s in (-1,1):
    if not core[0][s]:
        core[0][s] = {ij for ij in before[0][s]["main"] if abs(s*ij[0]*pitch-.032)<.0045}

def assess(data, span, forms):
    vv = data["v"]
    assert len(vv)==len(base["v"]), "Evaluated vertex count changed"
    outside = max(((p-q).length for p,q in zip(vv,base["v"]) if not in_patch(p=q)),default=0.)
    nn = [(normal(v=vv,t=t),n) for t,n in rings]
    ratio = min((u.length/v.length for u,v in nn),default=1.)
    alignment = min((u.normalized().dot(v.normalized()) for u,v in nn),default=1.)
    cross = len(native_crossings(data=data)-old_cross)
    if outside>2e-7 or ratio<.51 or alignment<.24 or cross:
        return None
    surf = tree(data=data)
    masks = {a:sample(surf=surf,view=views[a]) for a in angles[:3]}
    for a in masks:
        for s,r in masks[a].items():
            old = before[a][s]
            if len(r["all"]-r["main"])>len(old["all"]-old["main"])+2:
                return None
            keep = core[a][s]
            if keep and len(keep & r["main"]) < .93*len(keep):
                return None
    widths = [r["span_mm"] for r in outcome(data=masks[0]).values()]
    inner = gap(mask=masks[0])
    far = min(len(masks[35][-1]["main"]),len(masks[-35][1]["main"]))*(pitch*1000)**2
    score = (far>=90, 35<=inner<=38 and all(28<=w<=30 for w in widths),
             1.7*forms-.17*abs(inner-36.5)-.22*sum(abs(w-28.8) for w in widths))
    return {"score":score,"span_strength":span,"profile_strength":forms,"ratio":ratio,
            "alignment":alignment,"outside_m":outside,"new_crossings":cross}

best = None
for span,forms in ((.60,0),(.60,.56),(.60,.86),(.60,1),(.65,.72),(.66,1),(.57,.70),(.60,.32),(.55,0)):
    result = assess(data=evaluate(field=field(span=span,forms=forms)),span=span,forms=forms)
    if result and (best is None or result["score"]>best["score"]):
        best = result
if best is None:
    body.shape_key_remove(key)
    raise RuntimeError("Orbital candidates did not pass native geometry and visibility checks")

final_bvh = tree(data=evaluate(field=field(span=best["span_strength"],forms=best["profile_strength"])))
if not body.show_only_shape_key:
    body.active_shape_key_index = len(body.data.shape_keys.key_blocks)-1
assert saved_inventory==set(scene.objects.keys())
assert all(n in body.data.shape_keys.key_blocks for n in saved_keys)
after = {a:sample(surf=final_bvh,view=views[a]) for a in angles}
LANDMARKS = {}
for s,label in ((-1,"R"),(1,"L")):
    pixels = after[0][s]["main"]
    for mode,jj in (("inner",min),("outer",max)):
        i = s*jj(s*k for k,j in pixels)
        js = [j for k,j in pixels if k==i]
        o = Vector((i*pitch,-.23,sum(js)/len(js)*pitch))
        p = eye_bvh.ray_cast(o,-down,.44)[0]
        if p is not None:
            LANDMARKS[f"visible_canthus_{mode}_{label}"] = tuple(p)
print(json.dumps({"phase":PHASE,"scope":"SM_BaseBody: orbital cage and upper nasal approach",
                  "sample_pitch_mm":pitch*1000,"angles_deg":angles,"validation":best,
                  "gap_mm":{"before":gap(mask=before[0]),"after":gap(mask=after[0])},
                  "before":{a:outcome(data=before[a]) for a in angles},
                  "after":{a:outcome(data=after[a]) for a in angles}}))