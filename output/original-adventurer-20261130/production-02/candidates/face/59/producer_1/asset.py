from mathutils.bvhtree import BVHTree
from bisect import bisect_right

body = bpy.data.objects["SM_BaseBody"]
scar = bpy.data.objects.get("SM_Brow_HealedCut_R")
inventory = sorted(o.name for o in scene.objects if o.type == "MESH")

def snapshot(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    try:
        return [ev.matrix_world @ v.co for v in mesh.vertices], [tuple(p.vertices) for p in mesh.polygons]
    finally:
        ev.to_mesh_clear()

def tree(points, faces):
    return BVHTree.FromPolygons(points, faces, all_triangles=False)

def depth(bvh, x, z):
    hit = bvh.ray_cast(Vector((x*.001, -.25, z*.001)), Vector((0, 1, 0)), .38)[0]
    return hit.y*1000 if hit is not None else None

def clamp(x, lo=0., hi=1.):
    return max(lo, min(hi, x))

def ramp(x, lo, hi):
    t = clamp((x-lo)/(hi-lo))
    return t*t*(3-2*t)

def counts(points, faces):
    return len(points), len(faces), sum(len(f)-2 for f in faces), sum(len(f)==4 for f in faces)

def cage(obj, points, faces):
    if len(points)==len(obj.data.vertices) and faces==[tuple(p.vertices) for p in obj.data.polygons]:
        return points
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    sample = obj.shape_key_add(name="TemporaryCageSample", from_mix=True)
    result = [obj.matrix_world @ v.co for v in sample.data]
    obj.shape_key_remove(sample)
    return result

def corrective(obj, name, deltas):
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    keys = obj.data.shape_keys
    assert keys.use_relative and keys.key_blocks.get(name) is None
    key = obj.shape_key_add(name=name, from_mix=False)
    key.relative_key = keys.reference_key
    inverse = obj.matrix_world.to_3x3().inverted()
    for i, ref in enumerate(key.relative_key.data):
        key.data[i].co = ref.co + inverse @ Vector((0, .001*deltas.get(i, 0.), 0))
    return key

bpy.context.view_layer.update()
before, faces = snapshot(body)
old = tree(before, faces)
optics = [o for o in scene.objects if o.type=="MESH" and not o.hide_render
          and any(w in o.name.lower() for w in ("_eye", "eyeball", "globe", "optic", "_iris", "_sclera", "_cornea", "_pupil"))
          and not any(w in o.name.lower() for w in ("lid", "lash", "brow", "orbital", "socket", "waterline", "occluder"))]
ov, of = [], []
for obj in optics:
    pts, polys = snapshot(obj)
    of.extend(tuple(i+len(ov) for i in p) for p in polys)
    ov.extend(pts)
assert of, "No preserved eye geometry found"
eye = tree(ov, of)

def exposed(x, z):
    optic = depth(eye, x, z)
    if optic is None:
        return False
    skin = depth(old, x, z)
    return skin is None or optic < skin-.015

def cut(x, outside, inside):
    for _ in range(8):
        mid = (outside+inside)*.5
        if exposed(x, mid):
            inside = mid
        else:
            outside = mid
    return (inside+outside)*.5

atlas = {}
for side in (-1, 1):
    rows = []
    for i in range(87):
        a = 10+.5*i
        x = side*a
        zs = [1641+.25*j for j in range(109)]
        visible = [j for j in range(1,108) if exposed(x, zs[j])]
        runs = []
        for j in visible:
            if not runs or j>runs[-1][-1]+1:
                runs.append([])
            runs[-1].append(j)
        if not runs:
            continue
        run = max(runs, key=lambda r: len(r)-.10*abs(zs[r[len(r)//2]]-1655))
        lo, hi = cut(x, zs[run[0]-1], zs[run[0]]), cut(x, zs[run[-1]+1], zs[run[-1]])
        if hi-lo > .30:
            rows.append(dict(a=a, lower=lo, upper=hi))
    assert len(rows)>20, ("Insufficient live aperture samples", side, len(rows))
    atlas[side] = dict(rows=rows, xs=[r["a"] for r in rows])

def section(x):
    a = abs(x)
    data = atlas[1 if x>0 else -1]
    xs, rows = data["xs"], data["rows"]
    if not xs[0]<a<xs[-1]:
        return None
    i = bisect_right(xs,a)-1
    t = (a-xs[i])/(xs[i+1]-xs[i])
    lo, hi = [rows[i][k]*(1-t)+rows[i+1][k]*t for k in ("lower","upper")]
    weight = ramp(min(a-xs[0],xs[-1]-a),.3,5.2)*ramp(hi-lo,.45,4.4)
    return dict(lower=lo, upper=hi, weight=weight)

def spline(x, xs, ys):
    j = min(len(xs)-2, max(0,bisect_right(xs,x)-1))
    def slope(i):
        if i==0 or i==len(xs)-1:
            a = min(i,len(xs)-2)
            return (ys[a+1]-ys[a])/(xs[a+1]-xs[a])
        l, r = xs[i]-xs[i-1], xs[i+1]-xs[i]
        p, q = (ys[i]-ys[i-1])/l, (ys[i+1]-ys[i])/r
        return 0. if p*q<=0 else 3*(l+r)/((2*r+l)/p+(r+2*l)/q)
    h = xs[j+1]-xs[j]
    t = clamp((x-xs[j])/h)
    return (1+2*t)*(1-t)**2*ys[j]+(3-2*t)*t*t*ys[j+1]+h*t*(1-t)*((1-t)*slope(j)-t*slope(j+1))

def plane(x,z):
    a = abs(x)
    brow = 2.92*ramp(a,10,21)*(1-ramp(a,43,54))*ramp(z,1669,1674.8)*(1-ramp(z,1679.1,1684.2))
    bridge = -1.48*(1-ramp(a,4.5,15.7))*ramp(z,1634.7,1640.9)*(1-ramp(z,1644,1651.2))
    return brow+bridge

def wrap(x, z, sect):
    upper = z>=sect["upper"]
    edge = sect["upper"] if upper else sect["lower"]
    d = z-edge if upper else edge-z
    end = 13.7 if upper else 10.2
    if not .12<d<end:
        return None
    g = depth(eye, x, edge+(-.08 if upper else .08))
    ze = edge+end if upper else edge-end
    anchor = depth(old,x,ze)
    if g is None or anchor is None:
        return None
    rel = anchor+plane(x,ze)-g
    if upper:
        xs, ys = [0,.7,1.45,2.2,3.5,5.5,8.5,end], [0,-.65,-1.55,-2.,-1.25,.05,clamp(.27*rel,-3.7,-1.0),rel]
    else:
        xs, ys = [0,.7,1.5,2.6,4.,6.,end], [0,-.35,-1.,-2.1,-3.6,max(-5.4,min(-3.6,rel)),rel]
    weight = sect["weight"]*ramp(d,.22,1.04)*(1-ramp(d,8.2 if upper else 6.5,end))
    return dict(y=g+spline(d,xs,ys), weight=weight)

source = cage(body,before,faces)
front_rows = {}
for i,p in enumerate(source):
    x,y,z = (1000*c for c in p)
    if abs(x)<55 and -108<y<-39 and 1634<z<1684.3:
        fy = depth(old,x,z)
        if fy is not None and abs(y-fy)<2.0:
            front_rows[i] = dict(x=x,y=y,z=z,gap=abs(y-fy))
support = {i:0 for i in front_rows}
for e in body.data.edges:
    i,j = e.vertices
    if i in support and j in support:
        support[i] += 1
        support[j] += 1
deltas = {}
for i,r in front_rows.items():
    x,y,z = r["x"],r["y"],r["z"]
    dy = plane(x,z)
    sect = section(x)
    fit = wrap(x,z,sect) if sect else None
    if fit is not None and support[i]>=2:
        dy += clamp(fit["y"]-y-dy,-4.3,4.3)*fit["weight"]
    dy *= (1-ramp(r["gap"],.65,2.0))*ramp(support[i],0,2)
    if abs(dy)>.002:
        deltas[i] = dy
assert deltas, "No connected facial rows reconstructed"
key = corrective(body,"OrbitalSectionRemodel",deltas)

center = Vector((.00001372396946,.008266426623,1.640435379744))
views = dict(front=(0,-.906681132317,.004317529202),quarter_R=(-.598409547329,-.670944037914,.008635058403),quarter_L=(.598409547329,-.670944037914,.008635058403))
rays = {}
for mode, offset in views.items():
    off = Vector(offset)
    cam, aim = center+off, -off.normalized()
    right = aim.cross(Vector((0,0,1))).normalized()
    up = right.cross(aim).normalized()
    for s in (-1,1):
        stride = Vector((s*.032,-.057,1.656))-cam
        origin = cam+stride*(stride.length/stride.dot(aim))
        batch = []
        for i in range(-108,109):
            base = origin-cam+right*(i*.0002)
            for j in range(-58,59):
                direction = (base+up*(j*.0002)).normalized()
                hit, _, _, length = eye.ray_cast(cam,direction,1.15)
                if hit is not None and s*hit.x>0:
                    batch.append((direction,length-.000015))
        rays[(mode,s)] = (cam,batch)

def areas(bvh):
    return {k:.04*sum(bvh.ray_cast(cam,d,limit)[0] is None for d,limit in batch) for k,(cam,batch) in rays.items()}

probes = []
for s in (-1,1):
    for a in (23,27,32,38,43):
        x = s*a
        sec = section(x)
        if sec:
            for lid,sign in (("lower",-1),("upper",1)):
                for d in (.8,1.45,2.2,3.5,5.5,7.5):
                    z = sec[lid]+sign*d
                    f, y = wrap(x,z,sec), depth(old,x,z)
                    if f is not None and y is not None:
                        probes.append(dict(x=x,z=z,lid=lid,d=d,old=y,goal=f["y"],w=f["weight"]))
assert probes
baseline = areas(old)

def evaluate(strength):
    key.value = strength
    bpy.context.view_layer.update()
    pts, fs = snapshot(body)
    bvh = tree(pts,fs)
    area = areas(bvh)
    ys = [depth(bvh,p["x"],p["z"]) for p in probes]
    form = sum(p["w"]*((y-p["goal"])**2 if y is not None else 25) for p,y in zip(probes,ys))/sum(p["w"] for p in probes)
    exposure = 0.
    for (mode,s),a in area.items():
        lo,hi = (160,200) if mode=="front" else ((135,155) if mode.endswith("L" if s==1 else "R") else (.93*baseline[(mode,s)],1e6))
        exposure += ((a-clamp(a,lo,hi))/32)**2
    return dict(strength=strength,score=form+.55*exposure,form=form,area=area,ys=ys)

trials = [evaluate(v) for v in (.74,.88,1.)]
best = min(trials,key=lambda t:t["score"])
key.value = best["strength"]
bpy.context.view_layer.update()
after, af = snapshot(body)
new = tree(after,af)
assert faces==af and counts(before,faces)==counts(after,af)
assert max(((b-a).length for a,b in zip(before,after) if a.z<1.629 or a.z>1.689 or abs(a.x)>.059 or a.y>-.033),default=0)<.00001
assert max((abs(y-p["old"]) for p,y in zip(probes,best["ys"]) if y is not None and p["d"]<=5.5),default=0)>.60
if scar is not None and scar.type=="MESH":
    sp,sf = snapshot(scar)
    sd = {}
    for i,p in enumerate(cage(scar,sp,sf)):
        x,y,z = (c*1000 for c in p)
        a,b = depth(old,x,z),depth(new,x,z)
        if a is not None and b is not None and abs(y-a)<5 and abs(b-a)>.003:
            sd[i] = b-a
    if sd:
        corrective(scar,"HealedCutSkinSeat",sd).value = 1.
assert inventory==sorted(o.name for o in scene.objects if o.type=="MESH")
def report_area(a):
    return {f"{mode}_{'L' if s==1 else 'R'}":round(v,2) for (mode,s),v in a.items()}

print(json.dumps(dict(stage="Phase 2 facial structure", optics=[o.name for o in optics], source_counts=counts(source,[tuple(p.vertices) for p in body.data.polygons]), evaluated_counts=counts(after,af), changed_cage_vertices=len(deltas), original_mm2=report_area(baseline), selected=best["strength"], trials=[dict(strength=t["strength"],section_error=t["form"],eye_mm2=report_area(t["area"])) for t in trials], sections_mm=[dict(**p,after=y) for p,y in zip(probes,best["ys"])])))