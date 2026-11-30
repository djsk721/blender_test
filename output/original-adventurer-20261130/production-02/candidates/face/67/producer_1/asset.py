from hashlib import sha256
from mathutils.bvhtree import BVHTree

def span(*, a, b, x):
    t = max(0.0, min(1.0, (x-a)/(b-a)))
    return t*t*(3-2*t)

def bell(*, x, c, w):
    return math.exp(-((x-c)/w)**2)

def capture(*, obj):
    ev = obj.evaluated_get(depsgraph=bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    try:
        pts = [ev.matrix_world @ v.co for v in mesh.vertices]
        faces = [tuple(p.vertices) for p in mesh.polygons]
        return {"pts": pts, "tree": BVHTree.FromPolygons(pts, faces), "tris": sum(len(f)-2 for f in faces)}
    finally:
        ev.to_mesh_clear()

def front(*, tree, x, z):
    return tree.ray_cast(Vector((x,-.22,z)), Vector((0,1,0)), .4)[0]

def signature(*, obj):
    m = obj.data
    bm = bmesh.new()
    try:
        bm.from_mesh(m)
        topology = {"verts": len(bm.verts), "faces": len(bm.faces), "quads": sum(len(f.verts)==4 for f in bm.faces),
                    "boundary": sum(e.is_boundary for e in bm.edges), "nonmanifold": sum(not e.is_manifold for e in bm.edges)}
    finally:
        bm.free()
    uv = [(l.name, [tuple(u.uv) for u in l.data]) for l in m.uv_layers]
    pigment = ([m.name if m else "" for m in obj.data.materials], [p.material_index for p in m.polygons])
    topology["uv_material_sha256"] = sha256(repr((uv,pigment)).encode()).hexdigest()
    return topology

def layer(*, obj, title, deltas):
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis", from_mix=False)
    k = obj.shape_key_add(name=title, from_mix=False)
    k.relative_key = obj.data.shape_keys.reference_key
    inv = obj.matrix_world.to_3x3().inverted()
    for i, delta in enumerate(deltas):
        k.data[i].co = k.relative_key.data[i].co + inv @ delta
    k.value = 1.0
    return k

def source_points(*, obj, snap):
    if len(snap["pts"]) == len(obj.data.vertices):
        return snap["pts"]
    mix = obj.shape_key_add(name="Temporary fitted coordinates", from_mix=True)
    pts = [obj.matrix_world @ v.co for v in mix.data]
    obj.shape_key_remove(key=mix)
    return pts

def ocular_return(*, p, eye):
    c, lo, hi = eye["axis"], eye["lo"], eye["hi"]
    r = math.hypot(p.x-c.x,p.z-c.z)
    anterior = span(a=.42,b=.83,x=(hi.y-p.y)/(hi.y-lo.y))
    return anterior*(.00038+.00150*span(a=.0062,b=.0140,x=r))

def trace_margin(*, skin, eye):
    et = eye["snap"]["tree"]
    lo, hi = eye["lo"], eye["hi"]
    nz = math.ceil((hi.z-lo.z+.001)/.0004)
    nx = math.ceil((hi.x-lo.x)/.00043)
    zs = [lo.z-.0005+(hi.z-lo.z+.001)*j/nz for j in range(nz+1)]
    def visible(*, x, z):
        g = front(tree=et,x=x,z=z)
        if g is None:
            return False
        s = front(tree=skin,x=x,z=z)
        return s is None or g.y < s.y
    def cross(*, x, outside, inside):
        for _ in range(8):
            z = (outside+inside)*.5
            if visible(x=x,z=z):
                inside = z
            else:
                outside = z
        return inside
    rows = []
    for i in range(1,nx):
        x = lo.x+(hi.x-lo.x)*i/nx
        hits = [j for j in range(1,nz) if visible(x=x,z=zs[j])]
        if hits:
            a,b = hits[0],hits[-1]
            rows.append({"x": x, "low": cross(x=x,outside=zs[a-1],inside=zs[a]),
                         "high": cross(x=x,outside=zs[b+1],inside=zs[b])})
    if len(rows)<8:
        raise RuntimeError("Could not trace the seated globe aperture: "+eye["name"])
    def rail(*, field):
        out = []
        for i,row in enumerate(rows):
            z = .70*row[field]+.15*(rows[max(0,i-1)][field]+rows[min(i+1,len(rows)-1)][field])
            p = front(tree=et,x=row["x"],z=z)
            out.append(Vector((row["x"],p.y if p is not None else eye["axis"].y-.007,z)))
        return out
    low,high = rail(field="low"),rail(field="high")
    a,b = (low[0]+high[0])*.5,(low[-1]+high[-1])*.5
    a.x -= .00018
    b.x += .00018
    ring = [a]+low+[b]+high[::-1]
    return [{"p": p,"vx": q.x-p.x,"vz": q.z-p.z,"vy": q.y-p.y,"upper": i>len(low)}
            for i,(p,q) in enumerate(zip(ring,ring[1:]+ring[:1]))]

def wrap(*, p, eye):
    if not eye["lo"].x-.013 < p.x < eye["hi"].x+.013 or not 1.633<p.z<1.685 or p.y>-.026:
        return 0.0
    best, edge, t = 1.0,None,0.0
    for row in eye["rim"]:
        a,vx,vz = row["p"],row["vx"],row["vz"]
        f = max(0.,min(1.,((p.x-a.x)*vx+(p.z-a.z)*vz)/max(1e-12,vx*vx+vz*vz)))
        dd = (p.x-a.x-f*vx)**2+(p.z-a.z-f*vz)**2
        if dd<best:
            best,edge,t = dd,row,f
    a = edge["p"]
    d = math.copysign(math.sqrt(best),(p.x-a.x)*edge["vz"]-(p.z-a.z)*edge["vx"])
    q = Vector((a.x+t*edge["vx"],a.y+t*edge["vy"],a.z+t*edge["vz"]))
    depth = p.y-q.y
    gate = span(a=-.026,b=-.009,x=depth)*(1-span(a=.005,b=.016,x=depth))
    gate *= (1-span(a=.009,b=.013,x=d))*span(a=-.009,b=-.005,x=d)
    if gate<=0.0:
        return 0.0
    g = front(tree=eye["snap"]["tree"],x=p.x,z=p.z) if abs(d)<.003 else None
    contact = 0.0 if g is None else .43*max(-.0012,min(.0007,g.y-p.y-.00032))*bell(x=d,c=0,w=.00135)
    fit = ocular_return(p=q,eye=eye)*(.89*bell(x=d,c=-.0006,w=.0031)+.10*bell(x=d,c=-.004,w=.0026))
    corner = 1-.39*span(a=.010,b=.016,x=abs(q.x-eye["axis"].x))
    crest = (.00142 if edge["upper"] else .00091)*corner*bell(x=d,c=.00139,w=.00137)
    support = 1.0 if edge["upper"] else 1-.78*bell(x=p.x,c=eye["axis"].x,w=.008)*bell(x=p.z,c=1.647,w=.005)
    seat = (.00265 if edge["upper"] else .00210)*support*bell(x=d,c=.00485,w=.00254)*span(a=.0016,b=.0033,x=d)
    return gate*(fit+contact+seat-crest)

def bridge(*, p):
    x,z = abs(p.x),p.z
    w = (1-span(a=.017,b=.026,x=x))*(1-span(a=-.069,b=-.057,x=p.y))
    w *= span(a=1.635,b=1.643,x=z)*(1-span(a=1.675,b=1.683,x=z))
    return w*(-.00308*bell(x=x,c=0,w=.0085)*bell(x=z,c=1.660,w=.0082)
              +.00123*bell(x=x,c=.012,w=.0058)*bell(x=z,c=1.672,w=.0048)
              -.00048*bell(x=x,c=0,w=.0064)*bell(x=z,c=1.646,w=.004))

target = Vector((.00001372396946,.008266426623,1.640435379744))
views = {"front":(0,-.906681132317,.004317529202),"quarter_L":(.598409547329,-.670944037914,.008635058403),
         "quarter_R":(-.598409547329,-.670944037914,.008635058403),"side_L":(.906681132317,0,.004317529202),
         "side_R":(-.906681132317,0,.004317529202)}
def gauge(*, skin, optics, profiles):
    result = {}
    for name,off in views.items():
        if name.startswith("side") and not profiles:
            continue
        off = Vector(off)
        cam,fwd = target+off,-off.normalized()
        q = fwd.to_track_quat('-Z','Y')
        u,v = q@Vector((.0002,0,0)),q@Vector((0,.0002,0))
        result[name] = {}
        for side,entry in optics.items():
            axis,tree = entry["axis"],entry["snap"]["tree"]
            stride = Vector((axis.x,-.057,axis.z))-cam
            base = stride*stride.length/stride.dot(fwd)
            seen,hidden,iris = {},{},[]
            for i in range(-90,91):
                row = base+u*i
                for j in range(-56,57):
                    ray = (row+v*j).normalized()
                    g,_,_,gd = tree.ray_cast(cam,ray,1.3)
                    if g is None:
                        continue
                    s,_,_,sd = skin.ray_cast(cam,ray,1.3)
                    if s is None or gd<sd:
                        seen[i,j] = gd
                        if math.hypot(g.x-axis.x,g.z-axis.z)<=.0062:
                            iris.append((i,j))
                    else:
                        hidden[i,j] = sd
            steps = sorted((gd-hidden[a,b])*1000 for (i,j),gd in seen.items()
                           for a,b in ((i-1,j),(i+1,j),(i,j-1),(i,j+1)) if (a,b) in hidden)
            result[name][side] = {"area_mm2": round(.04*len(seen),2),"iris_zone_mm2": round(.04*len(iris),2),
                "iris_centroid_projected_mm": [round(.2*sum(t[k] for t in iris)/len(iris),3) for k in (0,1)] if iris else None,
                "join_p90_mm": round(steps[int(.90*(len(steps)-1))],3) if steps else None,
                "join_max_mm": round(steps[-1],3) if steps else None,"join_samples": len(steps)}
    return result

def penalty(*, report, prior):
    front_stats = report["front"]
    areas = [f["area_mm2"] for f in front_stats.values()]
    cost = .12*abs(areas[0]-areas[1])+sum(.24*max(165-a,0,a-190) for a in areas)
    for view,data in report.items():
        for side,f in data.items():
            old = prior[view][side]
            cost += .035*abs(f["area_mm2"]-old["area_mm2"])+.11*max(0,old["iris_zone_mm2"]-f["iris_zone_mm2"]-2.0)
            if f["join_p90_mm"] is not None and old["join_p90_mm"] is not None:
                change = f["join_p90_mm"]-old["join_p90_mm"]
                cost += .62*max(0,change)+.38*max(0,f["join_p90_mm"])-.15*max(0,-change)
    return cost

body = bpy.data.objects["SM_BaseBody"]
bpy.context.view_layer.update()
before = capture(obj=body)
body_topology = signature(obj=body)
eyes = {}
for side in ("L","R"):
    name = "SM_Eye_Seated_"+side
    obj = bpy.data.objects[name]
    snap = capture(obj=obj)
    lo = Vector([min(v[i] for v in snap["pts"]) for i in range(3)])
    hi = Vector([max(v[i] for v in snap["pts"]) for i in range(3)])
    eye = {"name":name,"obj":obj,"snap":snap,"lo":lo,"hi":hi,"axis":(lo+hi)*.5,"signature":signature(obj=obj)}
    eye["rim"] = trace_margin(skin=before["tree"],eye=eye)
    eyes[side] = eye
baseline = gauge(skin=before["tree"],optics=eyes,profiles=True)
for eye in eyes.values():
    old = eye["obj"]
    pts = source_points(obj=old,snap=eye["snap"])
    replacement = old.copy()
    replacement.data = old.data.copy()
    bt.remove_object_if_exists(name=eye["name"])
    replacement.name = eye["name"]
    bt.link_to_collection(obj=replacement,col=col_export)
    eye["obj"] = replacement
    eye["key"] = layer(obj=replacement,title="Seated globe | sculpted scleral return",
                       deltas=[Vector((0,ocular_return(p=p,eye=eye),0)) for p in pts])
    assert signature(obj=replacement)==eye["signature"]

pts = source_points(obj=body,snap=before)
root = [bridge(p=p) for p in pts]
lids = [sum(wrap(p=p,eye=e) for e in eyes.values()) for p in pts]
layer(obj=body,title="Face | glabella to shallow dorsal break",deltas=[Vector((0,d,0)) for d in root])
rim_key = layer(obj=body,title="Orbit | traced lid margin, canthi and socket",deltas=[Vector((0,d,0)) for d in lids])
def sample(*, lid, globe, profiles):
    rim_key.value = lid
    for e in eyes.values():
        e["key"].value = globe
    bpy.context.view_layer.update()
    skin = capture(obj=body)
    optics = {s: {"axis":e["axis"],"snap":capture(obj=e["obj"])} for s,e in eyes.items()}
    return skin,optics,gauge(skin=skin["tree"],optics=optics,profiles=profiles)

trials = []
for lid,globe in ((1.,1.),(.85,1.),(1.,.82)):
    _,_,stats = sample(lid=lid,globe=globe,profiles=False)
    trials.append({"lid":lid,"globe":globe,"loss":penalty(report=stats,prior=baseline)})
best = min(trials,key=lambda t:t["loss"])
after,optics,final = sample(lid=best["lid"],globe=best["globe"],profiles=True)
outside = [i for i,(r,l) in enumerate(zip(root,lids)) if r==0 and l==0] if len(pts)==len(before["pts"]) else []
drift = max(((after["pts"][i]-before["pts"][i]).length for i in outside),default=None)
assert body.vertex_groups.get("ANAT_Head") is not None and signature(obj=body)==body_topology
assert drift is None or drift<.000001
LANDMARKS = {f"eye_axis_{s}": tuple(front(tree=o["snap"]["tree"],x=o["axis"].x,z=o["axis"].z)) for s,o in optics.items()}
LANDMARKS["nasal_root"] = tuple(front(tree=after["tree"],x=0,z=1.660))
print(json.dumps({"phase":PHASE,"baseline":baseline,"final":final,"trials":trials,"chosen":best,"landmarks":LANDMARKS,
    "root_forward_mm":1000*(front(tree=before["tree"],x=0,z=1.660).y-LANDMARKS["nasal_root"][1]),
    "unchanged_vertices_checked":len(outside),"outside_max_drift_m":drift,"body_source":body_topology,
    "body_evaluated_tris":after["tris"],"eye_source":{s:e["signature"] for s,e in eyes.items()}}))