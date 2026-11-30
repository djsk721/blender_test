from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

def S(x, a=0.0, b=1.0):
    t = min(1.0, max(0.0, (x-a)/(b-a)))
    return t*t*(3.0-2.0*t)

def bell(x, center, radius):
    t = (x-center)/radius
    return max(0.0, 1.0-t*t)**2

def snapshot(obj):
    bpy.context.view_layer.update()
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        me.calc_loop_triangles()
        return dict(v=[ev.matrix_world @ v.co for v in me.vertices],
                    t=[tuple(t.vertices) for t in me.loop_triangles])
    finally:
        ev.to_mesh_clear()

def bvh(data, tris=None):
    return BVHTree.FromPolygons(data["v"], data["t"] if tris is None else tris, all_triangles=True)

def cage(obj, evaluated):
    if len(evaluated["v"]) == len(obj.data.vertices):
        return evaluated["v"]
    keys = obj.data.shape_keys
    co = [p.co.copy() for p in (keys.reference_key.data if keys else obj.data.vertices)]
    if keys:
        for k in keys.key_blocks:
            if k == keys.reference_key or k.mute or not k.value:
                continue
            vg = obj.vertex_groups.get(k.vertex_group)
            weights = {v.index:g.weight for v in obj.data.vertices for g in v.groups if vg and g.group == vg.index}
            for i, p in enumerate(co):
                p += (k.data[i].co-k.relative_key.data[i].co)*k.value*(weights.get(i, 0.0) if vg else 1.0)
    return [obj.matrix_world @ p for p in co]

def write_key(obj, label, delta):
    if not obj.data.shape_keys:
        obj.shape_key_add(name="Basis", from_mix=False)
    basis = obj.data.shape_keys.reference_key
    key = obj.shape_key_add(name=label, from_mix=False)
    key.relative_key = basis
    inv = obj.matrix_world.to_3x3().inverted()
    zero = Vector((0,0,0))
    for i, p in enumerate(basis.data):
        key.data[i].co = p.co + inv @ delta.get(i, zero)
    obj.active_shape_key_index = len(obj.data.shape_keys.key_blocks)-1
    key.value = 1.0
    return key

def pairs(data, zone):
    ids = {i for i,p in enumerate(data["v"]) if zone(p)}
    tris = [t for t in data["t"] if any(i in ids for i in t)]
    if not tris:
        return set()
    tree = bvh(data=data, tris=tris)
    return {tuple(sorted((tuple(sorted(tris[a])),tuple(sorted(tris[b])))))
            for a,b in tree.overlap(tree) if a<b and not set(tris[a]).intersection(tris[b])}

def bad_turns(before, after, zone):
    def normals(data):
        v = data["v"]
        return {t:(v[t[1]]-v[t[0]]).cross(v[t[2]]-v[t[0]])
                for t in data["t"] if any(zone(v[i]) for i in t)}
    a,b = normals(data=before),normals(data=after)
    return sum(a[t].dot(b[t]) <= 0.0 for t in a.keys() & b.keys() if a[t].length_squared > 1e-19)

body = bpy.data.objects["SM_BaseBody"]
base = snapshot(obj=body)
pv = cage(obj=body, evaluated=base)
closure = {10320:(-110,-230,79),10609:(-110,-230,186),10915:(-44,-92,34),
           10916:(-44,-92,33),10228:(-44,-92,34),10223:(-44,-92,34)}
oral_center = sum((pv[i] for i in closure),Vector((0,0,0)))/len(closure)
oral_zone = lambda p: abs(p.x)<.039 and abs(p.z-oral_center.z)<.013 and p.y<oral_center.y+.016
old_pairs = pairs(data=base, zone=oral_zone)
mouth = write_key(obj=body, label="P2_OralReturn_FinalFit",
                  delta={i:Vector(d)*1e-6 for i,d in closure.items()})
oral = snapshot(obj=body)
new_pairs = pairs(data=oral, zone=oral_zone)
skin = bvh(data=oral)
old_skin = bvh(data=base)
report = dict(keys={body.name:[mouth.name]}, mouth_pairs_removed=len(old_pairs-new_pairs),
              mouth_pairs_added=len(new_pairs-old_pairs), source_body_triangles=sum(len(p.vertices)-2 for p in body.data.polygons))
deep = tested = 0
for aa in (-43,-25,-8,8,25,43):
    for ee in (-13,13):
        a,e = math.radians(aa),math.radians(ee)
        out = Vector((math.sin(a)*math.cos(e),-math.cos(a)*math.cos(e),math.sin(e)))
        u = Vector((math.cos(a),math.sin(a),0))
        v = out.cross(u)
        origin = oral_center+out*.055
        for i in range(-192,193):
            row = origin+u*(i*.000157)
            for j in range(-37,38):
                p = row+v*(j*.000157)
                d = old_skin.ray_cast(p,-out,.072)[3]
                if d is not None and d < .064:
                    tested += 1
                    q = skin.ray_cast(p,-out,.072)[3]
                    deep += q is None or q>d+.002
report.update(mouth_rays_tested=tested, mouth_new_deep_rays=deep)

assets = [o for o in col_export.all_objects if o.type=="MESH"]
eye_data = dict(v=[],t=[])
for obj in assets:
    if not obj.name.startswith("SM_Eye"):
        continue
    ge = snapshot(obj=obj)
    n = len(eye_data["v"])
    eye_data["v"].extend(ge["v"])
    eye_data["t"].extend(tuple(i+n for i in t) for t in ge["t"])
eyes = bvh(data=eye_data) if eye_data["t"] else None
forward = Vector((0,1,0))

def front(tree, x, z):
    return tree.ray_cast(Vector((x,-.24,z)),forward,.34)[0]

def arcs(side, upper):
    result = []
    for i in range(13,54):
        x = side*i*.001
        scan = [1.639+j*.00025 for j in range(133)]
        visible = []
        if eyes:
            for z in scan:
                p = front(tree=eyes, x=x, z=z)
                q = front(tree=skin, x=x, z=z)
                if p is not None and (q is None or p.y<q.y-.00001):
                    visible.append(z)
        if not visible:
            continue
        start = (max(visible)+.00025) if upper else (min(visible)-.00025)
        last = front(tree=skin, x=x, z=start)
        length, path = 0.0, [0.0]
        for j in range(1,65):
            q = front(tree=skin, x=x, z=start+j*(.00025 if upper else -.00025))
            length += max(.00025,min(.0013,(q-last).length)) if q is not None and last is not None else .00025
            path.append(length)
            last = q
        result.append(dict(x=x,z=start,path=path))
    return result

sections = {(s,u):arcs(side=s, upper=u) for s in (-1,1) for u in (False,True)}
def shoulder(p, upper):
    side = 1 if p.x>0 else -1
    rows = sections[side,upper]
    x = abs(p.x)
    if not rows:
        rim = 1.660 if upper else 1.649
        return bell((p.z-rim)*(1 if upper else -1),.004,.0032)*bell(x,.035,.019)
    def sample(row):
        w = (p.z-row["z"])*(1 if upper else -1)*4000
        if not 0 <= w < 64:
            return 0.0
        j = int(w)
        path = row["path"]
        travel = path[j]+(w-j)*(path[j+1]-path[j])
        return bell(travel,.0041 if upper else .0044,.00325 if upper else .00365)
    nearest = sorted(rows,key=lambda r:abs(p.x-r["x"]))[:2]
    weights = [max(0.0,.00165-abs(p.x-r["x"])) for r in nearest]
    if sum(weights)>0:
        return sum(w*sample(r) for w,r in zip(weights,nearest))/sum(weights)
    r = nearest[0]
    return sample(r)*(1-S(abs(p.x-r["x"]),.00165,.0048))

ornaments = [bvh(data=g) for o in assets if o.name.startswith(("SM_Brow","SM_Lash"))
             for g in [snapshot(obj=o)] if g["t"]]
c = cage(obj=body,evaluated=oral)
orbit = {}
orbit_zone = lambda p: p.y<-.025 and abs(p.x)<.065 and 1.637<p.z<1.686
for i,p in enumerate(c):
    if not orbit_zone(p):
        continue
    x,z = abs(p.x),p.z
    hit = front(tree=skin,x=p.x,z=z)
    optic = front(tree=eyes,x=p.x,z=z) if eyes else None
    if hit is None or (optic is not None and optic.y<hit.y-.00002):
        continue
    exterior = 1-S(abs(hit.y-p.y),.0004,.00235)
    up = .00163*shoulder(p=p,upper=True)*bell(x,.034,.023)*S(z,1.660,1.663)*(1-S(z,1.667,1.671))
    low = .00183*shoulder(p=p,upper=False)*(.38+.62*bell(x,.043,.017))*S(z,1.637,1.643)
    root = .00093*bell(z,1.6697,.0064)*bell(x,.027,.025)
    brow = .00156*bell(z,1.6776,.0071)*bell(x,.030,.020)
    protect = 1.0
    for tree in ornaments:
        near = tree.find_nearest(p,.004)[3]
        if near is not None:
            protect = min(protect,S(near,.00125,.004))
    dy = exterior*protect*(brow-root-up-low)
    if abs(dy)>1e-7:
        orbit[i] = Vector((0,dy,0))

pitch = .00050
def optic_rays(angle):
    if eyes is None:
        return []
    a = math.radians(angle)
    out,u = Vector((math.sin(a),-math.cos(a),0)),Vector((math.cos(a),math.sin(a),0))
    samples = []
    for i in range(-208,209):
        p = out*.28+u*(i*pitch)+Vector((0,0,1.630))
        for j in range(94):
            q = p+Vector((0,0,j*pitch))
            hit,_,_,d = eyes.ray_cast(q,-out,.41)
            if hit is not None:
                samples.append(dict(pixel=(i,j),p=q,d=d,direction=-out,side="L" if hit.x>0 else "R"))
    return samples

def optic_area(tree, samples):
    pixels = {"L":set(),"R":set()}
    for r in samples:
        d = tree.ray_cast(r["p"],r["direction"],r["d"]-.000015)[3]
        if d is None:
            pixels[r["side"]].add(r["pixel"])
    result = {}
    for side, active in pixels.items():
        total,best = len(active),0
        while active:
            stack = [active.pop()]
            size = 0
            while stack:
                x,z = stack.pop()
                size += 1
                for q in ((x-1,z),(x+1,z),(x,z-1),(x,z+1)):
                    if q in active:
                        active.remove(q)
                        stack.append(q)
            best = max(best,size)
        result[side] = dict(connected_mm2=best*pitch*pitch*1e6, detached_pixels=total-best)
    return result

views = {a:optic_rays(angle=a) for a in (0,-42,42)}
baseline = {a:optic_area(tree=skin,samples=r) for a,r in views.items()}
orbkey = write_key(obj=body,label="P2_OrbitalCrossSection_Tissue",delta=orbit)
orb_pairs = pairs(data=oral,zone=orbit_zone)
for factor in (1.0,.84,.68,.51,.34,.17,0.0):
    orbkey.value = factor
    final = snapshot(obj=body)
    plates = {a:optic_area(tree=bvh(data=final),samples=r) for a,r in views.items()}
    optical_ok = all(.95*b["connected_mm2"]<=plates[a][s]["connected_mm2"]<=1.05*b["connected_mm2"]
                     and plates[a][s]["detached_pixels"]<=b["detached_pixels"]+2
                     for a,rows in baseline.items() for s,b in rows.items())
    if optical_ok and not (pairs(data=final,zone=orbit_zone)-orb_pairs) and not bad_turns(before=oral,after=final,zone=orbit_zone):
        break
report["keys"][body.name].append(orbkey.name)
report.update(orbital_weight=orbkey.value,optics_before=baseline,optics_after=plates,
              far_connected_target_met=min(plates[-42]["L"]["connected_mm2"],plates[42]["R"]["connected_mm2"])>=90,
              unchanged_below_face_max_m=max((p-q).length for p,q in zip(base["v"],final["v"]) if p.z<1.53),
              evaluated_body_triangles=len(final["t"]))
LANDMARKS = {}
report["sections_mm"] = {}
final_skin = bvh(data=final)
for i,(x,z) in enumerate(((.032,1.664),(.032,1.669),(.032,1.677),(.024,1.675),(.040,1.645),(.046,1.647))):
    label = f"orbital_section_{i}"
    a,b = front(tree=skin,x=x,z=z),front(tree=final_skin,x=x,z=z)
    if a is not None and b is not None:
        LANDMARKS[label] = tuple(b)
        report["sections_mm"][label] = [round(a.y*1000,3),round(b.y*1000,3)]

def limits(points):
    return [min(p.z for p in points),max(p.z for p in points),min(p.y for p in points),max(p.y for p in points)]

ears = {}
for side,tag in ((1,"L"),(-1,"R")):
    obj = bpy.data.objects.get("SM_Ear_ConchaHelix_"+tag)
    if obj is None:
        continue
    ge = snapshot(obj=obj)
    old = bvh(data=ge)
    vs = cage(obj=obj,evaluated=ge)
    lo,hi,yl,yh = limits(points=ge["v"])
    cy,cz = (yl+yh)*.5,lo+(hi-lo)*.42
    xx = [side*p.x for p in vs]
    axis = Vector((-side,0,0))
    n = 96
    angles = [j*math.tau/n for j in range(n)]
    rmax = max(math.hypot(p.y-cy,p.z-cz) for p in ge["v"])+.0004
    radii = []
    for a in angles:
        for j in range(math.ceil(rmax/.00025)+1):
            r = max(0.0,rmax-j*.00025)
            if old.ray_cast(Vector((side*.22,cy+r*math.cos(a),cz+r*math.sin(a))),axis,.25)[0] is not None:
                break
        radii.append(r)
    links = [set() for p in vs]
    for e in obj.data.edges:
        a,b = e.vertices
        links[a].add(b)
        links[b].add(a)
    shifts = {}
    for i,p in enumerate(vs):
        yz = Vector((0,p.y-cy,p.z-cz))
        r = yz.length
        if r<.003 or not links[i]:
            continue
        t = math.atan2(yz.z,yz.y)*n/math.tau
        j,f = math.floor(t),t%1
        raw = radii[j%n]*(1-f)+radii[(j+1)%n]*f
        filtered = sum(radii[(j+k)%n]*(7-abs(k)) for k in range(-6,7))/49
        lobe = 1-S(p.z,lo+.007,lo+.021)
        rim = S(r-raw,-.007,-.001)*S(xx[i],min(xx)+.002,min(xx)+(max(xx)-min(xx))*.53)
        avg = sum((vs[k] for k in links[i]),Vector((0,0,0)))/len(links[i])
        d = rim*(yz.normalized()*(filtered-raw)*(.52+.65*lobe)+(avg-p)*(.15+.36*lobe))
        d.z *= S(p.z,lo-.0006,lo+.003)*(1-.75*S(p.z,hi-.004,hi))
        if d.length>.0024:
            d = d.normalized()*.0024
        if d.length>1e-6:
            shifts[i] = d
    key = write_key(obj=obj,label="P2_Helix_ProfileFairing",delta=shifts)
    zone = lambda p: True
    before = pairs(data=ge,zone=zone)
    for w in (1.0,.76,.5,.24,0.0):
        key.value = w
        post = snapshot(obj=obj)
        if not (pairs(data=post,zone=zone)-before) and not bad_turns(before=ge,after=post,zone=zone):
            break
    ears[side] = post
    report["keys"][obj.name] = [key.name]
    report[obj.name] = dict(before_mm=[v*1000 for v in (lo,hi,yl,yh)],
                            after_mm=[v*1000 for v in limits(points=post["v"])],weight=key.value)
    LANDMARKS["helix_"+tag] = tuple(max(post["v"],key=lambda p:p.z))
    LANDMARKS["lobule_"+tag] = tuple(min(post["v"],key=lambda p:p.z))

for name in ("SM_Hair_BrowRoll","SM_Hair_CroppedScalp","SM_Hair_NapeRoll"):
    obj = bpy.data.objects.get(name)
    if obj is None:
        continue
    ge = snapshot(obj=obj)
    hair = bvh(data=ge)
    contacts = []
    for side,ear in ears.items():
        et = bvh(data=ear)
        lo,hi,yl,yh = limits(points=ear["v"])
        for skew in (0.0,-.52,.32):
            out = Vector((side,skew,0)).normalized()
            for iy in range(35):
                for iz in range(24):
                    p = Vector((side*.075,yl+(yh-yl)*iy/34,hi-.015+iz*.00064))+out*.18
                    a,_,_,ad = et.ray_cast(p,-out,.24)
                    h,_,_,hd = hair.ray_cast(p,-out,.24)
                    hd_body = final_skin.ray_cast(p,-out,.24)[3]
                    if a is not None and h is not None and hd<ad+.00018 and (h-a).length<.011 and (hd_body is None or ad<hd_body+.0004):
                        contacts.append(dict(p=h,rear=S(h.y,(yl+yh)*.5-.005,yh)))
    if not contacts:
        continue
    kd = KDTree(len(contacts))
    for i,r in enumerate(contacts):
        kd.insert(r["p"],i)
    kd.balance()
    delta = {}
    for i,p in enumerate(cage(obj=obj,evaluated=ge)):
        _,j,d = kd.find(p)
        r = contacts[j]["rear"]
        w = (1-S(d,.0007,.0095))*(1-S(p.z,1.697,1.720))
        if w>.001:
            delta[i] = Vector((0,.0006+.00265*r,.0040-.0015*r))*w*(.78 if name.endswith("CroppedScalp") else 1.0)
    if delta:
        key = write_key(obj=obj,label="P2_Helix_HairClearance",delta=delta)
        zone = lambda p: kd.find(p)[2]<.013
        before = pairs(data=ge,zone=zone)
        for w in (1.0,.70,.38,0.0):
            key.value = w
            post = snapshot(obj=obj)
            if not (pairs(data=post,zone=zone)-before) and not bad_turns(before=ge,after=post,zone=zone):
                break
        report["keys"][name] = [key.name]
        report[name] = dict(profile_obstruction_samples=len(contacts),weight=key.value)
print(json.dumps(report,sort_keys=True))