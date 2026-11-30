from array import array
from hashlib import sha256
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

body = bpy.data.objects["SM_BaseBody"]
keys = body.data.shape_keys
prior = keys.key_blocks["P02_PairedPalpebralSections_065"]
value = prior.value
assert not prior.mute and value != 0 and len(body.data.vertices) == 11904
assert keys.use_relative
inv = body.matrix_world.to_3x3().inverted()
inventory = sorted(o.name for o in scene.objects if o.type == 'MESH')

def snapshot(obj, faces=False, normals=False):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m, w = ev.data, ev.matrix_world.copy()
    p = [w @ v.co for v in m.vertices]
    f = [tuple(face.vertices) for face in m.polygons] if faces else []
    nm = w.to_3x3().inverted().transposed()
    n = [(nm @ v.normal).normalized() for v in m.vertices] if normals else []
    return p, f, n

def digest():
    h = sha256()
    for items, attr, arity in ((body.data.edges, 'vertices', 2), (body.data.loops, 'vertex_index', 1),
                               (body.data.polygons, 'loop_total', 1)):
        data = array('i', [0]) * (len(items) * arity)
        items.foreach_get(attr, data)
        h.update(data.tobytes())
    return h.hexdigest()

def normal_digest(normals):
    return sha256(array('f', (c for n in normals for c in n)).tobytes()).hexdigest()

def smooth(lo, hi, x):
    t = min(1., max(0., (x-lo)/(hi-lo)))
    return t*t*(3.-2.*t)

def bell(x):
    return math.exp(-x*x)

bpy.context.view_layer.update()
before_hash = digest()
before, faces, before_normals = snapshot(obj=body, faces=True, normals=True)
try:
    prior.value = 0
    bpy.context.view_layer.update()
    neutral, _, rest_normals = snapshot(obj=body, normals=True)
finally:
    prior.value = value
    bpy.context.view_layer.update()
assert len(neutral) == len(before) == len(body.data.vertices)
increments = [a-b for a,b in zip(before, neutral)]
face_polys = [f for f in faces if any(before[i].z > 1.590 for i in f)]

def skin_tree(points):
    return BVHTree.FromPolygons(points, face_polys)

def side_depth(tree, x, z):
    p = tree.ray_cast(Vector((x,-.24,z)), Vector((0,1,0)), .35)[0]
    return round(1000*p.y, 4) if p is not None else None

base = skin_tree(points=before)
roll_z = (1.6494, 1.6486, 1.6470, 1.6446)
roll_before = [side_depth(tree=base, x=.032, z=z) for z in roll_z]
optic_names, optics = [], {}
for s in (-1,1):
    pts, polys = [], []
    for o in scene.objects:
        name = o.name.lower()
        if (o.type != 'MESH' or o.hide_render or
            not name.startswith(('sm_eye','sm_iris','sm_pupil','sm_sclera','sm_cornea')) or
            any(t in name for t in ('lid','lash','socket','crease','rim','brow','fold','tear'))):
            continue
        p, f, _ = snapshot(obj=o, faces=True)
        use = [a for a in f if all(s*p[i].x > .004 and 1.611 < p[i].z < 1.701 for i in a)]
        if use:
            optic_names.append(o.name)
            polys.extend(tuple(i+len(pts) for i in a) for a in use)
            pts.extend(p)
    assert polys, f"No visible optic geometry on side {s}"
    optics[s] = BVHTree.FromPolygons(pts, polys)

target = Vector((.00001372396946,.008266426623,1.640435379744))
offsets = {"front":(0,-.906681132317,.004317529202), "quarter_L":(.598409547329,-.670944037914,.008635058403),
           "quarter_R":(-.598409547329,-.670944037914,.008635058403),
           "side_L":(.906681132317,0,.004317529202), "side_R":(-.906681132317,0,.004317529202)}
step = .00020

def bundle(view, s):
    offset = Vector(offsets[view])
    cam, forward = target+offset, -offset.normalized()
    q = forward.to_track_quat('-Z','Y')
    stride = Vector((s*.032,-.057,1.656))-cam
    center = cam+stride*(stride.length/stride.dot(forward))
    u, v = q @ Vector((step,0,0)), q @ Vector((0,step,0))
    rays = []
    for i in range(-112,113):
        pivot = center+u*i-cam
        for j in range(-67,68):
            d = (pivot+v*j).normalized()
            t = optics[s].ray_cast(cam,d,1.25)[3]
            if t is not None and (not view.startswith('side') or optics[-s].ray_cast(cam,d,max(0,t-.00001))[3] is None):
                rays.append((i,j,d,t))
    return {"cam":cam, "rays":rays}

bundles = {(v,s):bundle(view=v,s=s) for v in offsets for s in (-1,1)}

def measure(tree, b, detail=False):
    cam, visible, blocked = b["cam"], set(), {}
    for i,j,d,t in b["rays"]:
        hit, _, _, h = tree.ray_cast(cam,d,1.25)
        if h is None or t <= h:
            visible.add((i,j))
        elif detail:
            blocked[i,j] = (1000*(t-h),hit)
    cols, rows = {}, {}
    for i,j in visible:
        cols.setdefault(i,[]).append(j)
        rows.setdefault(j,[]).append(i)
    span = lambda a: round((max(a)-min(a)+1)*step*1000,3) if a else 0.
    out = {"area_mm2":round(len(visible)*(step*1000)**2,3), "width_mm":span(cols), "height_mm":span(rows)}
    guide = []
    if detail:
        boundaries = {"upper":[(i,max(js)+1) for i,js in cols.items()],
                      "lower":[(i,min(js)-1) for i,js in cols.items()],
                      "image_left":[(min(ii)-1,j) for j,ii in rows.items()],
                      "image_right":[(max(ii)+1,j) for j,ii in rows.items()]}
        out["first_blocked_skin_lead_mm"] = {}
        for name, pixels in boundaries.items():
            samples = [blocked[p] for p in pixels if p in blocked]
            depths = sorted(a for a,_ in samples)
            out["first_blocked_skin_lead_mm"][name] = {"paired":len(samples), "samples":len(pixels),
                "median":round(depths[len(depths)//2],4) if depths else None}
            if name == "upper":
                guide = [p for _,p in samples]
    return out, guide

def review(tree):
    return {f"{v}_{'L' if s == 1 else 'R'}":measure(tree=tree,b=b,detail=True)[0] for (v,s),b in bundles.items()}

report_before = review(tree=base)
_, guide = measure(tree=base,b=bundles["front",1],detail=True)
right = [i for i,p in enumerate(neutral) if -.064 < p.x < -.009 and p.y < -.023 and 1.625 < p.z < 1.685]
assert len(right) >= 12
kd = KDTree(len(right))
for i in right:
    p = neutral[i]
    kd.insert(Vector((-p.x,.83*p.y,1.55*p.z)),i)
kd.balance()
left, ridge = {}, {}
for i,p in enumerate(neutral):
    x,y,z = p
    f = (1-smooth(.0035,.016,abs(x)))*(1-smooth(-.052,-.035,y))*smooth(1.630,1.639,z)*(1-smooth(1.691,1.701,z))
    if f:
        dy = -.00269*bell((z-1.660)/.0115)-.00115*bell((z-1.647)/.0067)+.00098*bell((z-1.680)/.007)
        ridge[i] = inv @ Vector((0,f*dy,0))
    a = math.hypot((x-.032)/.026,(z-1.655)/.023)
    m = (1-smooth(.69,1.07,a))*smooth(.012,.016,x)*(1-smooth(-.043,-.026,y))
    if not m:
        continue
    n = rest_normals[i].copy()
    n.x = -n.x
    hits = kd.find_n(Vector((x,.83*y,1.55*z)),12)
    rank = sorted((dist+.0036*(1-n.dot(rest_normals[j])),j) for _,j,dist in hits)[:5]
    weights = [1/(.0011+d)**2 for d,_ in rank]
    d = sum((increments[j]*w for w,(_,j) in zip(weights,rank)),Vector())/sum(weights)
    d.x = -d.x
    d -= increments[i]
    roll = bell((x-.032)/.011)*bell((z-1.6475)/.0046)
    d.y *= 1-.86*roll
    d.z *= 1-.67*roll
    g = [(p0,bell((p0.x-x)/.0031)) for p0 in guide if abs(p0.x-x)<.009]
    w = sum(w0 for _,w0 in g)
    edge = sum((p0*w0 for p0,w0 in g),Vector())/w if w>.08 else Vector((x,y,1.661))
    lift = m*bell((x-.032)/.012)*bell((z-edge.z)/.0048)*bell((y-edge.y)/.008)*smooth(1.650,1.656,z)
    left[i] = {"transfer":inv @ (d*m), "lift":inv @ Vector((0,.12*lift,lift))}
assert left and ridge

def new_key(name):
    k = body.shape_key_add(name=name, from_mix=False)
    r = k.relative_key
    for i,v in enumerate(k.data):
        v.co = r.data[i].co
    k.value = 1
    return k

bridge = new_key(name="P02_CentralRidgeProfile_066")
for i,d in ridge.items():
    bridge.data[i].co = bridge.relative_key.data[i].co+d
lid = new_key(name="P02_RestMatchedLidIncrement_066")

def apply_transfer(amount, lift):
    for i,d in left.items():
        lid.data[i].co = lid.relative_key.data[i].co+d["transfer"]*amount+d["lift"]*lift
    bpy.context.view_layer.update()

trials = []
def assess(amount, lift):
    apply_transfer(amount=amount,lift=lift)
    pts, _, _ = snapshot(obj=body)
    tree = skin_tree(points=pts)
    front = measure(tree=tree,b=bundles["front",1])[0]
    quarter = measure(tree=tree,b=bundles["quarter_L",1])[0]
    roll = [side_depth(tree=tree,x=.032,z=z) for z in roll_z]
    drift = sum(min(5.,abs(a-b))**2 for a,b in zip(roll,roll_before) if a is not None and b is not None)
    reversals = sum(max(0.,b-a-.07)**2 for a,b in zip(roll,roll[1:]) if a is not None and b is not None)
    score = ((front["area_mm2"]-179)/8)**2+((quarter["area_mm2"]-143)/8)**2+1.4*drift+7*reversals
    score += .13*(lift/.001)**2+.18*((amount-1)/.3)**2
    trials.append({"score":score,"transfer":amount,"lift_m":lift,"front":front,"quarter":quarter,"roll_y_mm":roll})

for amount in (.67,1.,1.24):
    for lift in (0.,.00075,.0015,.00225):
        assess(amount=amount,lift=lift)
pick = min(trials,key=lambda t:t["score"])
for delta in (-.00034,.00034):
    assess(amount=pick["transfer"],lift=max(0.,min(.0024,pick["lift_m"]+delta)))
pick = min(trials,key=lambda t:t["score"])
apply_transfer(amount=pick["transfer"],lift=pick["lift_m"])
after, _, normals = snapshot(obj=body,normals=True)
tree = skin_tree(points=after)
mask = left.keys() | ridge.keys()
outside = max((p-q).length for i,(p,q) in enumerate(zip(before,after)) if i not in mask)
changed = sum((p-q).length>1e-7 for p,q in zip(before,after))
assert changed and digest()==before_hash and prior.value==value
assert inventory==sorted(o.name for o in scene.objects if o.type=='MESH')
stations = (1.622,1.640,1.647,1.653,1.660,1.667,1.677,1.682)
report = {"phase":PHASE,"prior_key":{"name":prior.name,"value":value},"new_keys":[bridge.name,lid.name],
          "topology_sha256":{"before":before_hash,"after":digest()},"native_vertices":len(body.data.vertices),
          "native_quads":sum(len(p.vertices)==4 for p in body.data.polygons),"uv_layers":list(body.data.uv_layers.keys()),
          "normals_sha256":{"before":normal_digest(normals=before_normals),"after":normal_digest(normals=normals)},
          "outside_mask_max_mm":1000*outside,"evaluated_vertices_changed":changed,"optics":sorted(set(optic_names)),
          "original_scar_retained":"SM_Brow_HealedCut_R" in bpy.data.objects,
          "apertures_before":report_before,"apertures_after":review(tree=tree),
          "lower_roll":{"x_m":.032,"z_m":roll_z,"before_y_mm":roll_before,"after_y_mm":pick["roll_y_mm"]},
          "central_profile":{"z_m":stations,"before_y_mm":[side_depth(tree=base,x=0,z=z) for z in stations],
                             "after_y_mm":[side_depth(tree=tree,x=0,z=z) for z in stations]},
          "projection_step_mm":step*1000,"trial_count":len(trials),"selected":pick}
print(json.dumps(report,sort_keys=True))