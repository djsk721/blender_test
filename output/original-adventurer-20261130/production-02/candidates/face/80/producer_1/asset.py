from array import array
from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
eyes = {s: bpy.data.objects[f"SM_Eye_Seated_{s}"] for s in ("L", "R")}
objects = [body, *eyes.values()]
inventory = set(scene.objects.keys())
active = {o.name: o.active_shape_key_index for o in objects}
target = Vector((.00001372396946, .008266426623, 1.640435379744))
offsets = {"front": (0,-.906681132317,.004317529202),
           "near_L": (.598409547329,-.670944037914,.008635058403),
           "near_R": (-.598409547329,-.670944037914,.008635058403),
           "side_L": (.906681132317,0,.004317529202), "side_R": (-.906681132317,0,.004317529202)}
pitch = .00016
tau = 2 * math.pi
hinges = [(10461,10521), (9106,9166), (8788,8789)]
repaired = {8787,8933,9575,9580,11558,11561,11725,11730,11848}

def ease(a, b, x):
    t = min(1., max(0., (x-a)/(b-a)))
    return t*t*t*(10+t*(-15+6*t))

def snapshot(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        verts = [evaluated.matrix_world @ v.co for v in mesh.vertices]
        faces = [tuple(p.vertices) for p in mesh.polygons]
    finally:
        evaluated.to_mesh_clear()
    return dict(points=verts, tree=BVHTree.FromPolygons(verts, faces),
                source_tris=sum(len(p.vertices)-2 for p in obj.data.polygons),
                evaluated_tris=sum(len(p)-2 for p in faces))

def camera(mode, side):
    origin = target + Vector(offsets[mode])
    normal = (origin-target).normalized()
    right = Vector((0,0,1)).cross(normal).normalized()
    anchor = Vector((.032 if side == "L" else -.032, -.057, 1.656))
    return dict(origin=origin, anchor=anchor, right=right, up=normal.cross(right),
                normal=normal, depth=(origin-anchor).dot(normal))

def uv(view, point):
    d = point-view["origin"]
    hit = view["origin"] + d * (-view["depth"]/d.dot(view["normal"])) - view["anchor"]
    return hit.dot(view["right"]), hit.dot(view["up"])

def hits(view, skin, eye, u, v, full=False):
    origin = view["origin"]
    direction = (view["anchor"] + view["right"]*u + view["up"]*v - origin).normalized()
    e, _, _, ed = eye["tree"].ray_cast(origin, direction, 1.2)
    if e is None:
        return (None, None, None) if full else False
    f, _, _, fd = skin["tree"].ray_cast(origin, direction, 1.2 if full else ed + .000001)
    return (e, f, None if fd is None else fd-ed) if full else f is None

def scan(view, skin, eye):
    limits = list(zip(*(uv(view, point) for point in eye["points"])))
    imin, jmin = (math.floor(min(axis)/pitch)-1 for axis in limits)
    imax, jmax = (math.ceil(max(axis)/pitch)+1 for axis in limits)
    occupied = {(i,j) for j in range(jmin,jmax+1) for i in range(imin,imax+1)
                if hits(view=view, skin=skin, eye=eye, u=i*pitch, v=j*pitch)}
    rest, main, significant = occupied.copy(), [], 0
    while rest:
        queue = [rest.pop()]
        for i,j in queue:
            for p in ((i+1,j),(i-1,j),(i,j+1),(i,j-1)):
                if p in rest:
                    rest.remove(p)
                    queue.append(p)
        significant += len(queue) >= 4
        if len(queue) > len(main):
            main = queue
    n = len(main)
    unit = pitch*pitch*1e6
    if not n:
        return dict(area=0., islands=0., components=0, center=None, extent_mm=[0.,0.], outside_step_mm=0.)
    ci, cj = sum(i for i,j in main)/n, sum(j for i,j in main)/n
    seed = min(main, key=lambda p: (p[0]-ci)**2+(p[1]-cj)**2)
    rim = sorted({q for i,j in main for q in ((i+1,j),(i-1,j),(i,j+1),(i,j-1)) if q not in occupied})
    steps = []
    for i,j in rim[::max(1,len(rim)//96)]:
        _, _, gap = hits(view=view, skin=skin, eye=eye, u=i*pitch, v=j*pitch, full=True)
        if gap is not None:
            steps.append(max(0., -gap*1000.))
    steps.sort()
    return dict(area=n*unit, islands=(len(occupied)-n)*unit, components=significant,
                center=(ci*pitch,cj*pitch), seed=(seed[0]*pitch,seed[1]*pitch),
                extent_mm=[(max(a)-min(a)+1)*pitch*1000 for a in zip(*main)],
                outside_step_mm=steps[int(.90*(len(steps)-1))] if steps else 0.)

def contour(view, skin, eye, measurement):
    u,v = measurement["seed"]
    n = 144
    radii, depth = [], []
    for i in range(n):
        a = tau*i/n
        c,s = math.cos(a),math.sin(a)
        hi = pitch
        while hi < .041 and hits(view=view, skin=skin, eye=eye, u=u+c*hi, v=v+s*hi):
            hi += .00022
        lo = max(0.,hi-.00022)
        for _ in range(7):
            mid = (hi+lo)*.5
            if hits(view=view, skin=skin, eye=eye, u=u+c*mid, v=v+s*mid):
                lo = mid
            else:
                hi = mid
        r = (lo+hi)*.5
        radii.append(r)
        e, _, _ = hits(view=view, skin=skin, eye=eye, u=u+c*max(0.,r-.00032),
                       v=v+s*max(0.,r-.00032), full=True)
        depth.append(e.y if e is not None else -.058)
    def smooth(values, i, cap):
        delta = (values[(i-2)%n]+4*values[(i-1)%n]-10*values[i]+
                 4*values[(i+1)%n]+values[(i+2)%n])/16
        return values[i]+max(-cap,min(cap,delta))
    radii = [smooth(radii,i,.00016) for i in range(n)]
    return dict(center=(u,v), radii=radii, rim=[dict(u=u+r*math.cos(tau*i/n),
                v=v+r*math.sin(tau*i/n), y=smooth(depth,i,.001)) for i,r in enumerate(radii)])

def field(view, boundary, point):
    u,v = uv(view=view, point=point)
    cu,cv = boundary["center"]
    angle = math.atan2(v-cv,u-cu) % tau
    rim, radii = boundary["rim"], boundary["radii"]
    k = angle*len(rim)/tau
    i = int(k)%len(rim)
    inside = math.hypot(u-cu,v-cv) < radii[i]+(k-int(k))*(radii[(i+1)%len(rim)]-radii[i])
    best, nearest = float("inf"), None
    for j,a in enumerate(rim):
        b = rim[(j+1)%len(rim)]
        du,dv = b["u"]-a["u"], b["v"]-a["v"]
        t = min(1.,max(0.,((u-a["u"])*du+(v-a["v"])*dv)/(du*du+dv*dv)))
        x,z = a["u"]+t*du, a["v"]+t*dv
        d = (u-x)**2+(v-z)**2
        if d < best:
            best,nearest = d,(x,z,a["y"]+t*(b["y"]-a["y"]))
    x,z,y = nearest
    crown = (z-cv)/max(.0001,math.hypot((x-cu)*.39,z-cv))
    return dict(d=math.sqrt(best)*(-1 if inside else 1), crown=crown,
                depth=1-ease(.015,.040,point.y-y))

def coordinates(obj):
    obj.shape_key_add(name="Basis", from_mix=False) if obj.data.shape_keys is None else None
    assert obj.data.shape_keys.use_relative
    temporary = obj.shape_key_add(name="P2 Sample Mix", from_mix=True)
    world = [obj.matrix_world @ v.co for v in temporary.data]
    obj.shape_key_remove(temporary)
    return world

def layer(obj, name):
    key = obj.shape_key_add(name=name, from_mix=False)
    key.relative_key = obj.data.shape_keys.reference_key
    raw = array("f",[0.]) * (3*len(key.data))
    key.relative_key.data.foreach_get("co",raw)
    key.value = 1.
    return dict(key=key, raw=raw, axis=obj.matrix_world.to_3x3().inverted() @ Vector((0,1,0)))

def write(entry, deltas):
    raw, axis = entry["raw"],entry["axis"]
    result = array("f",raw)
    for i,d in enumerate(deltas):
        if d:
            j = 3*i
            result[j],result[j+1],result[j+2] = raw[j]+axis.x*d,raw[j+1]+axis.y*d,raw[j+2]+axis.z*d
    entry["key"].data.foreach_set("co",result)
    entry["key"].id_data.update_tag()

views = {(mode,s): camera(mode=mode,side=s) for mode in offsets for s in eyes}
def survey(skin, optics, modes):
    return {f"{m}:{s}":scan(view=views[m,s],skin=skin,eye=optics[s]) for m in modes for s in eyes}

base = snapshot(obj=body)
optics = {s:snapshot(obj=o) for s,o in eyes.items()}
original = survey(skin=base,optics=optics,modes=offsets)
assert all(original[f"front:{s}"]["area"] > 40 for s in eyes), "Expected seated-eye checkpoint not found"
borders = {s:contour(view=views["front",s],skin=base,eye=optics[s],measurement=original[f"front:{s}"]) for s in eyes}
pts = coordinates(obj=body)
fields, dorsal = {}, [0.]*len(pts)
for i,p in enumerate(pts):
    x,y,z = abs(p.x),p.y,p.z
    if y < -.016 and x < .075 and 1.636 < z < 1.679:
        side = "L" if p.x > 0 else "R"
        fields[i] = field(view=views["front",side],boundary=borders[side],point=p)
    if y < -.049 and x < .019 and 1.643 < z < 1.660:
        dorsal[i] = -.00127*(1-ease(.0045,.018,x))*ease(1.643,1.6524,z)*(1-ease(1.6524,1.660,z))

faces = [tuple(p.vertices) for p in body.data.polygons]
edges = {}
for j,f in enumerate(faces):
    for a,b in zip(f,f[1:]+f[:1]):
        edges.setdefault(tuple(sorted((a,b))),[]).append(j)
known = {e:edges[e] for e in hinges if len(edges.get(e,[])) == 2}
audit = {e:fs for e,fs in edges.items() if len(fs)==2 and
         (e in known or bool(repaired.intersection(e)) or any(v in fields and abs(fields[v]["d"])<.008 for v in e))}
def normal(face, delta):
    ring = [pts[i]+Vector((0,delta[i],0)) for i in face] if delta is not None else [pts[i] for i in face]
    return sum(((a-ring[0]).cross(b-ring[0]) for a,b in zip(ring[1:-1],ring[2:])),Vector((0,0,0)))

def angles(delta):
    normals = {j:normal(face=faces[j],delta=delta) for j in {k for fs in audit.values() for k in fs}}
    return {e:math.degrees(normals[a].angle(normals[b],0.)) for e,(a,b) in audit.items()}

old_angles = angles(delta=None)
seat = layer(obj=body,name="P2 Contact and Socket Depth")
roll = layer(obj=body,name="P2 Palpebral Planes")
nose = layer(obj=body,name="P2 Dorsal Break")
eye_keys = {s:layer(obj=o,name="P2 Matched Ocular Seating") for s,o in eyes.items()}
write(entry=nose,deltas=dorsal)
trial_modes = ("front","near_L","near_R")
def apply(amount, bias):
    seating, sculpt = [0.]*len(pts),[0.]*len(pts)
    for i,f in fields.items():
        d,c,w = f["d"],f["crown"],f["depth"]
        top,low = ease(.18,.82,c),ease(.18,.82,-c)
        band = 1-ease(.00135,.0079+.0014*top-.0017*low,d)
        cheek = ease(1.6466,1.6500,pts[i].z)
        carry = 1-ease(.00135,.0046,d)
        seating[i] = w*(amount*band*(carry+(1-carry)*cheek)+bias["L" if pts[i].x>0 else "R"]*carry)
        sculpt[i] = w*cheek*(-.00093*top+.00050*low)*ease(.00105,.0032,d)*(1-ease(.0035,.008,d))
    total = [a+b+c for a,b,c in zip(seating,sculpt,dorsal)]
    for e,fs in known.items():
        a,b = (normal(face=faces[j],delta=total) for j in fs)
        if math.degrees(a.angle(b,0.)) > old_angles[e]+2.:
            ids = {v for j in fs for v in faces[j]}
            mean = sum(total[v] for v in ids)/len(ids)
            for v in ids:
                seating[v] += mean-total[v]
                total[v] = mean
    write(entry=seat,deltas=seating)
    write(entry=roll,deltas=sculpt)
    for s,k in eye_keys.items():
        write(entry=k,deltas=[amount]*len(eyes[s].data.vertices))
    bpy.context.view_layer.update()
    return total

def assess(measured, delta, amount):
    score = .8*abs(amount-.00212)*1000
    for name,q in measured.items():
        prev = original[name]
        mode,s = name.split(":")
        a,b = q["area"],prev["area"]
        score += .12*abs(a-b) + 1.4*q["islands"] + 3*max(0,q["components"]-1)
        if mode == "front":
            score += .38*(max(0.,168.-a)+max(0.,a-176.))
        elif mode == "near_"+s:
            score += .60*max(0.,min(122.,b)-a)
        else:
            score += .18*max(0.,abs(a-b)-4.)+.55*max(0.,q["outside_step_mm"]-prev["outside_step_mm"]-.4)
    after = angles(delta=delta)
    score += 1.5*sum(max(0.,after[e]-old_angles[e]-2.5) for e in known)
    score += 6*sum(after[e]>100. and after[e]>old_angles[e]+5. for e in audit)
    score += .4*abs(measured["front:L"]["area"]-measured["front:R"]["area"])
    return score

def evaluate(amount, bias):
    delta = apply(amount=amount,bias=bias)
    measurements = survey(skin=snapshot(obj=body),optics={s:snapshot(obj=o) for s,o in eyes.items()},modes=trial_modes)
    return dict(amount=amount,bias=bias,measurements=measurements,score=assess(measured=measurements,delta=delta,amount=amount))

trials = [evaluate(amount=a,bias=dict(L=0.,R=0.)) for a in (.00170,.00210,.00245)]
best = min(trials,key=lambda t:t["score"])
bias = {s:max(-.00034,min(.00034,(original[f"front:{s}"]["area"]-best["measurements"][f"front:{s}"]["area"])*.000026))
        for s in eyes}
if max(map(abs,bias.values())) > .00010:
    trials.append(evaluate(amount=best["amount"],bias=bias))
best = min(trials,key=lambda t:t["score"])
delta = apply(amount=best["amount"],bias=best["bias"])
final = snapshot(obj=body)
final_eyes = {s:snapshot(obj=o) for s,o in eyes.items()}
measurements = survey(skin=final,optics=final_eyes,modes=offsets)
assert inventory == set(scene.objects.keys()) and len(base["points"]) == len(final["points"])
outside = max(((a-b).length for a,b in zip(base["points"],final["points"]) if a.z < 1.54),default=0.)
assert outside < .000002, "Out-of-region body movement"
eye_error = {s:max(((b-a-Vector((0,best["amount"],0))).length for a,b in
                    zip(optics[s]["points"],final_eyes[s]["points"])),default=0.) for s in eyes}
for obj in objects:
    obj.active_shape_key_index = active[obj.name]
new_angles = angles(delta=delta)
LANDMARKS = {}
for s in eyes:
    view = views["front",s]
    aim = uv(view=view,point=Vector((.032 if s=="L" else -.032,-.057,1.656)))
    pole, _, _ = hits(view=view,skin=final,eye=final_eyes[s],u=aim[0],v=aim[1],full=True)
    if pole is not None:
        LANDMARKS[f"EyePole_{s}"] = tuple(pole)
print(json.dumps(dict(stage="P2 facial structure",pitch_mm=pitch*1000,seating_mm=best["amount"]*1000,
    trials=[dict(seating_mm=t["amount"]*1000,score=t["score"],aperture=t["measurements"]) for t in trials],
    before=original,after=measurements,outside_body_delta_m=outside,rigid_eye_error_m=eye_error,
    hinge_normal_angles_deg={str(e):[old_angles[e],new_angles[e]] for e in known},
    new_large_folds=[list(e) for e in audit if new_angles[e]>100 and new_angles[e]>old_angles[e]+5],
    triangles={body.name:{k:final[k] for k in ("source_tris","evaluated_tris")},
               **{eyes[s].name:{k:d[k] for k in ("source_tris","evaluated_tris")} for s,d in final_eyes.items()}},
    render_and_independent_review="pending harness")))