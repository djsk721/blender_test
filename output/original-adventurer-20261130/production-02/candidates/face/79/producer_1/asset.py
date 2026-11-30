from array import array
from collections import defaultdict
from hashlib import sha256
from mathutils.bvhtree import BVHTree

body = scene.objects["SM_BaseBody"]
mesh = body.data
keys = mesh.shape_keys
basis = keys.reference_key
assert keys.use_relative and not body.show_only_shape_key
world = body.matrix_world.copy()
inv = world.to_3x3().inverted()
faces = [tuple(p.vertices) for p in mesh.polygons]
controls = {
    8787: dict(source=(-45.164246,-44.508982,1663.988829), delta=(-.108983,.036135,-.104547)),
    8933: dict(source=(-43.539725,-48.380025,1660.929322), delta=(.038765,-.035033,.085235)),
    9575: dict(source=(-45.066789,-44.603873,1662.198544), delta=(-.111949,.036545,-.106215)),
    9580: dict(source=(-44.998568,-45.930732,1663.101315), delta=(-.527937,.175845,-.508547)),
    11558: dict(source=(17.394211,-57.295874,1646.262884), delta=(-.528138,.208519,.431061)),
    11561: dict(source=(16.519204,-57.275530,1647.458553), delta=(.003627,-.001706,-.007272)),
    11725: dict(source=(-17.771011,-57.470497,1646.524072), delta=(.013905,.004131,.015020)),
    11730: dict(source=(-19.791765,-55.936571,1647.166491), delta=(.789711,.115741,-.185013)),
    11848: dict(source=(19.422354,-55.949584,1647.053719), delta=(-.310428,.171810,.211835)),
}
joints = dict(outer_L=dict(edge=(10461,10521), target=22.49),
              outer_R=dict(edge=(9106,9166), target=20.42),
              inner_R=dict(edge=(8788,8789), target=28.88))
adj = defaultdict(list)
for f, ids in enumerate(faces):
    for i in ids:
        adj[i].append(f)
for j in joints.values():
    a, b = j["edge"]
    j["faces"] = [f for f in adj[a] if any({u,v} == {a,b} for u,v in zip(faces[f],faces[f][1:]+faces[f][:1]))]
    assert len(j["faces"]) == 2
protected = set(controls)
for j in joints.values():
    for f in j["faces"]:
        protected.update(faces[f])

def digest(data, prop, size):
    buf = array("f", [0.0]) * (len(data)*size)
    data.foreach_get(prop, buf)
    return sha256(buf.tobytes()).hexdigest()

def topology():
    return ([tuple(p.vertices) for p in mesh.polygons], [tuple(e.vertices) for e in mesh.edges],
            [(u.name, digest(u.uv,"vector",2)) for u in mesh.uv_layers], sorted(scene.objects.keys()))

def key_state(k):
    return (k.value,k.mute,k.relative_key.name,k.vertex_group,digest(k.data,"co",3))

original = {k.name:key_state(k) for k in keys.key_blocks}
structure = topology()

def sample(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = ev.to_mesh()
    try:
        m.calc_loop_triangles()
        xf = ev.matrix_world.copy()
        return dict(p=[xf @ v.co for v in m.vertices],
                    tris=[tuple(t.vertices) for t in m.loop_triangles],
                    materials=[m.materials[t.material_index].name.lower()
                               if t.material_index < len(m.materials) and m.materials[t.material_index] else ""
                               for t in m.loop_triangles])
    finally:
        ev.to_mesh_clear()

def mixed_cage():
    p = [v.co.copy() for v in basis.data]
    for k in keys.key_blocks:
        if k == basis or k.mute or not k.value:
            continue
        vg = body.vertex_groups.get(k.vertex_group) if k.vertex_group else None
        for i,v in enumerate(mesh.vertices):
            w = next((g.weight for g in v.groups if g.group == vg.index),0.0) if vg else 1.0
            if w:
                p[i] += (k.data[i].co-k.relative_key.data[i].co)*(k.value*w)
    return [world @ v for v in p]

def registration(p):
    return max((p[i]*1000-Vector(c["source"])).length for i,c in controls.items())

def install(name, edits):
    assert keys.key_blocks.get(name) is None
    k = body.shape_key_add(name=name, from_mix=False)
    k.relative_key = basis
    local = {i:inv @ d for i,d in edits.items()}
    zero = Vector((0,0,0))
    for i,v in enumerate(k.data):
        v.co = k.relative_key.data[i].co + local.get(i,zero)
    k.value = 1.0
    mesh.update()
    body.update_tag()
    bpy.context.view_layer.update()
    return k

def area_vector(p,f):
    ids = faces[f]
    a = p[ids[0]]
    return sum(((p[b]-a).cross(p[c]-a) for b,c in zip(ids[1:],ids[2:])),Vector((0,0,0)))

def hinge(p, ref):
    out = {}
    for name,j in joints.items():
        a,b = j["edge"]
        ns, widths = [], []
        for f in j["faces"]:
            ids = faces[f]
            sign = 1 if ids[(ids.index(a)+1)%len(ids)] == b else -1
            axis = (ref[b]-ref[a]).normalized()*sign
            inward = area_vector(ref,f).normalized().cross(axis)
            ns.append(area_vector(p,f).normalized())
            widths.append({str(i):round((p[i]-p[a]).dot(inward)*1000,6) for i in ids if i not in (a,b)})
        out[name] = dict(angle_deg=math.degrees(ns[0].angle(ns[1])), normals=[list(n) for n in ns], signed_width_mm=widths)
    return out

bpy.context.view_layer.update()
s0 = sample(body)
native_eval = len(s0["p"]) == len(mesh.vertices) and registration(s0["p"]) < .025
p0 = s0["p"] if native_eval else mixed_cage()
error = registration(p0)
assert error < .025, f"Checkpoint native control mismatch: {error:.6f} mm"
seam = {i:Vector(c["delta"])*.001 for i,c in controls.items()}
pred = [v+seam[i] if i in seam else v.copy() for i,v in enumerate(p0)]
k1 = install(name="P02_C090_RegisteredOrbitalSeams", edits=seam)
s1 = sample(body)
p1 = s1["p"] if native_eval else mixed_cage()
assert max((p1[i]-pred[i]).length for i in controls) < .000012
assert all((p1[i]-p0[i]).length < .000002 for j in joints.values() for i in j["edge"])
before_h, sim_h, seam_h = [hinge(p,pred) for p in (p0,pred,p1)]
assert all(seam_h[n]["angle_deg"] < before_h[n]["angle_deg"]-25 for n in joints)

def tree(s):
    return BVHTree.FromPolygons(s["p"],s["tris"],all_triangles=True)

def optics():
    vs, fs, labels = [], [], []
    for o in scene.objects:
        n = o.name.lower()
        if o.type != "MESH" or o == body or not any(t in n for t in ("eye","sclera","iris","pupil","sm_lash","sm_brow")):
            continue
        s = sample(o)
        offset = len(vs)
        vs.extend(s["p"])
        for tri,m in zip(s["tris"],s["materials"]):
            if any(t in n+" "+m for t in ("cornea","tearfilm","tear_film","eyegloss")):
                continue
            optical = (not any(t in n+" "+m for t in ("lash","brow","lid","socket","cover","skin","umber","facepigment"))
                       or any(t in m for t in ("sclera","iris","pupil","amber")))
            fs.append(tuple(offset+i for i in tri))
            labels.append(optical)
    return (BVHTree.FromPolygons(vs,fs,all_triangles=True) if fs else None, labels)

eye, tags = optics()
shell = tree(s1)
cage = BVHTree.FromPolygons(p1,faces,all_triangles=False)
front = Vector((0,1,0))

def sclera(origin, direction, skin):
    if eye is not None:
        q,_,f,d = eye.ray_cast(origin,direction,2)
        if q is not None and tags[f] and skin.ray_cast(origin,direction,max(0,d-1e-7))[0] is None:
            return q
    return None

def depth(x,z):
    p,_,_,_ = shell.ray_cast(Vector((x*.001,-.25,z*.001)),front,.38)
    return p.y*1000 if p is not None else None

def clamp(x,lo,hi):
    return max(lo,min(hi,x))

def ease(x,lo,hi):
    t = clamp((x-lo)/(hi-lo),0,1)
    return t*t*t*(10+t*(-15+6*t))

def curve(xs,ys,x):
    if x <= xs[0] or x >= xs[-1]:
        return ys[0] if x <= xs[0] else ys[-1]
    h = [b-a for a,b in zip(xs,xs[1:])]
    m = [(b-a)/d for a,b,d in zip(ys,ys[1:],h)]
    slopes = [m[0]]
    for i,(a,b) in enumerate(zip(m,m[1:])):
        u,v = 2*h[i+1]+h[i],h[i+1]+2*h[i]
        slopes.append((u+v)/(u/a+v/b) if a*b > 0 else 0)
    slopes.append(m[-1])
    i = next(i for i in range(len(h)) if x < xs[i+1])
    t = (x-xs[i])/h[i]
    return ((1+2*t)*(1-t)**2*ys[i]+t*(1-t)**2*h[i]*slopes[i]
            +t*t*(3-2*t)*ys[i+1]+t*t*(t-1)*h[i]*slopes[i+1])

station = (1644.6,1645.4,1646.2,1647.0,1647.8)
sections = {
    29: dict(crest=1648.6, y=(-59.70,-59.57,-59.45,-59.30,-59.15,-58.90)),
    32: dict(crest=1648.6, y=(-59.95,-59.77,-59.61,-59.44,-59.30,-59.18)),
    38: dict(crest=1649.4, y=(-58.80,-58.69,-58.58,-58.47,-58.35,-58.19)),
}
widths = tuple(sections)
grid = tuple(range(23,47))
margins = {}
for side in (-1,1):
    for x in grid:
        runs = []
        for j in range(96):
            z = 1645+j*.20
            if sclera(origin=Vector((side*x*.001,-.25,z*.001)),direction=front,skin=shell) is not None:
                if runs and j == runs[-1][-1]+1:
                    runs[-1].append(j)
                else:
                    runs.append([j])
        crest = curve(widths,[sections[u]["crest"] for u in widths],x)
        run = max(runs,key=len,default=[])
        margins[side,x] = 1645+(run[0]-.5)*.20 if len(run) >= 7 else crest+1.1

def support(side,x,z):
    xc = clamp(x,29,38)
    crest = curve(widths,[sections[u]["crest"] for u in widths],xc)
    limit = curve(grid,[margins[side,u] for u in grid],x)
    cap = crest+1.65
    if z >= min(cap,limit-.28):
        return 0.0
    near = depth(side*x,z)
    base,below,top = [depth(side*x,h) for h in (1642,1640.6,cap)]
    ref = depth(side*xc,1642)
    if any(v is None for v in (near,base,below,top,ref)):
        return 0.0
    offset = clamp(base-ref,-2,2)+clamp((base+60.35)*.18,-.32,.32)
    yy = [curve(widths,[sections[u]["y"][j] for u in widths],xc)+offset for j in range(6)]
    target = curve((1640.6,1642)+station+(crest,cap),[below,base]+yy+[top],z)
    w = ease(x,23,27)*(1-ease(x,42,46))*ease(z,1641.1,1644.4)*ease(limit-z,.28,1.95)
    return clamp(target-near,-1.90,.35)*w

fn = [area_vector(p1,f) for f in range(len(faces))]
cheek = {}
for i,v in enumerate(p1):
    x,y,z = (c*1000 for c in v)
    if i in protected or not (23 < abs(x) < 46 and 1641.1 < z < 1651.2 and y < -47):
        continue
    first,_,fi,_ = cage.ray_cast(Vector((v.x,-.25,v.z)),front,.38)
    if first is None or abs(first.y-v.y) > .000075:
        continue
    visible = fi in adj[i]
    for f in (() if visible else adj[i]):
        if fn[f].normalized().y > -.20:
            continue
        q = v.lerp(sum((p1[j] for j in faces[f]),Vector((0,0,0)))/len(faces[f]),.08)
        if cage.ray_cast(Vector((q.x,-.25,q.z)),front,.38)[2] == f:
            visible = True
            break
    if not visible or sum((fn[f] for f in adj[i]),Vector((0,0,0))).normalized().y > -.22:
        continue
    guard = min(math.hypot(x-p1[j].x*1000,z-p1[j].z*1000) for j in protected)
    d = support(-1 if x<0 else 1,abs(x),z)*ease(guard,.35,1.8)
    if abs(d) > .005:
        cheek[i] = Vector((0,d*.001,0))

affected = {f for i in cheek for f in adj[i]}
for iteration in range(5):
    trial = [p+cheek[i] if i in cheek else p for i,p in enumerate(p1)]
    unsafe = {i for f in affected if fn[f].length > 1e-12
              and area_vector(trial,f).dot(fn[f]) < .48*fn[f].length_squared for i in faces[f] if i in cheek}
    if not unsafe:
        break
    for i in unsafe:
        cheek[i] *= .55 if iteration < 4 else 0.0
assert len(cheek) >= 6 and max(d.length for d in cheek.values()) > .00035
k2 = install(name="P02_C090_LowerLidCheekSections", edits=cheek)
s2 = sample(body)
p2 = s2["p"] if native_eval else mixed_cage()
end_h = hinge(p2,pred)
assert max((p2[i]-p1[i]).length for i in protected) < .000002
assert max(((p2[i]-p1[i])-d).length for i,d in cheek.items()) < .000018
assert topology() == structure and all(key_state(keys.key_blocks[n]) == a for n,a in original.items())
assert len(s0["p"]) == len(s1["p"]) == len(s2["p"])
outside = max(((a-b).length for a,b in zip(s0["p"],s2["p"]) if a.z < 1.60 or a.z > 1.68),default=0)
assert outside < .000002

focus = Vector((.00001372396946,.008266426623,1.640435379744))
views = dict(front=(0,-.906681132317,.004317529202), quarter_L=(.598409547329,-.670944037914,.008635058403),
             quarter_R=(-.598409547329,-.670944037914,.008635058403), side_L=(.906681132317,0,.004317529202),
             side_R=(-.906681132317,0,.004317529202))
step = .00015

def aperture(offset, skin):
    if eye is None or not any(tags):
        return None
    origin = focus+Vector(offset)
    gaze = (focus-origin).normalized()
    rx = gaze.cross(Vector((0,0,1))).normalized()
    rz = rx.cross(gaze).normalized()
    bounds = []
    for x in (-.057,.057):
        for y in (-.080,-.027):
            for z in (1.638,1.674):
                d = Vector((x,y,z))-origin
                q = origin+d*(Vector(offset).length/d.dot(gaze))-focus
                bounds.append((q.dot(rx)/step,q.dot(rz)/step))
    rows = [range(math.floor(min(a[i] for a in bounds)),math.ceil(max(a[i] for a in bounds))+1) for i in (0,1)]
    px = {-1:set(),1:set()}
    for j in rows[1]:
        base = focus-origin+rz*(j*step)
        for i in rows[0]:
            q = sclera(origin=origin,direction=(base+rx*(i*step)).normalized(),skin=skin)
            if q is not None:
                px[1 if q.x>0 else -1].add((i,j))
    report = {}
    for side,s in px.items():
        total,parts = len(s),[]
        while s:
            stack,n = [s.pop()],0
            while stack:
                a,b = stack.pop()
                n += 1
                for u,v in ((a-1,b),(a+1,b),(a,b-1),(a,b+1),(a-1,b-1),(a+1,b+1),(a+1,b-1),(a-1,b+1)):
                    if (u,v) in s:
                        s.remove((u,v))
                        stack.append((u,v))
            parts.append(n)
        report[side] = dict(area_mm2=round(total*.0225,4), main_mm2=round(max(parts,default=0)*.0225,4), islands=max(0,len(parts)-1))
    return report

audit = {stage:{n:aperture(offset=o,skin=t) for n,o in views.items()}
         for stage,t in (("source",tree(s0)),("seam",shell),("final",tree(s2)))}
print(json.dumps(dict(stage="P02",scope=body.name,registration_mm=error,
    source_triangles=sum(len(f)-2 for f in faces),evaluated_triangles=len(s2["tris"]),
    seam_actual_mm={i:list((p1[i]-p0[i])*1000) for i in controls},
    cheek_controls=sum(d.length>0 for d in cheek.values()),cheek_peak_mm=max((p2[i]-p1[i]).length for i in cheek)*1000,
    outside_face_max_mm=outside*1000,hinges=dict(source=before_h,simulation=sim_h,seam=seam_h,final=end_h),aperture=audit)))
LANDMARKS = {
    "lower_margin_R":(-.032,depth(-32,margins[-1,32])*.001,margins[-1,32]*.001),
    "lower_margin_L":(.032,depth(32,margins[1,32])*.001,margins[1,32]*.001),
}