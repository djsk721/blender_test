from array import array
from collections import defaultdict
from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
mesh = body.data
keys = mesh.shape_keys
assert keys and keys.use_relative and body.vertex_groups.get("ANAT_Head")
bpy.context.view_layer.update()
wm = body.matrix_world.copy()
inv = wm.to_3x3().inverted()
zero, front, up = Vector((0, 0, 0)), Vector((0, -1, 0)), Vector((0, 0, 1))
pitch = .0001
basis = keys.reference_key

def coords(*, block):
    a = array("f", [0.0]) * (3 * len(block.data))
    block.data.foreach_get("co", a)
    return a

def inventory():
    return {(o.name, o.as_pointer()) for o in scene.objects if o.type == "MESH"}

def topology():
    return {"vertices": len(mesh.vertices), "edges": len(mesh.edges),
            "faces": [tuple(f.vertices) for f in mesh.polygons],
            "uv_layers": tuple(uv.name for uv in mesh.uv_layers)}

prior = [{"key": k, "relative": k.relative_key.name, "value": k.value, "coords": coords(block=k)}
         for k in keys.key_blocks]
objects, topo = inventory(), topology()
polys = topo["faces"]

def evaluated(*, obj):
    ob = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = ob.to_mesh()
    try:
        w = ob.matrix_world.copy()
        m.calc_loop_triangles()
        return {"points": [w @ p.co for p in m.vertices], "faces": [tuple(p.vertices) for p in m.polygons],
                "triangles": [tuple(t.vertices) for t in m.loop_triangles]}
    finally:
        ob.to_mesh_clear()

def snapshot():
    skin = evaluated(obj=body)
    skin["native"] = skin["faces"] == polys and len(skin["points"]) == topo["vertices"]
    skin["tree"] = BVHTree.FromPolygons(skin["points"], skin["triangles"], all_triangles=True)
    return skin

def in_scope(*, p):
    return 1.557 < p.z < 1.681 and p.y < -.019 and abs(p.x) < .076

base = snapshot()
fit = body.shape_key_add(name="R77 Lid cross sections", from_mix=True)
fit.value = 0.0
P = base["points"] if base["native"] else [wm @ d.co for d in fit.data]
editable = {i for i, p in enumerate(P) if in_scope(p=p)}
N = len(P)
adj = [set() for _ in P]
edges = defaultdict(list)
for i, f in enumerate(polys):
    for a, b in zip(f, f[1:] + f[:1]):
        adj[a].add(b)
        adj[b].add(a)
        edges[tuple(sorted((a, b)))].append(i)

def apply(*, block, delta):
    block.relative_key = basis
    assert not block.mute
    for i, d in enumerate(block.data):
        d.co = basis.data[i].co + inv @ (delta.get(i, zero) if i in editable else zero)
    block.value = 1.0
    body.update_tag()
    bpy.context.view_layer.update()

def ease(t):
    t = max(0.0, min(1.0, t))
    return t*t*(3-2*t)

def win(x, lo, hi, rim):
    return ease((x-lo)/rim)*ease((hi-x)/rim)

def bell(x, center, width):
    return ease(1-abs(x-center)/width)

def depth(x, z):
    h, _, _, _ = base["tree"].ray_cast(Vector((x, -.145, z)), -front, .17)
    return h.y if h is not None else 0.0

centers = {s: Vector((s*.032, -.057, 1.656)) for s in (-1, 1)}
eye = {s: {"points": [], "tris": []} for s in centers}
for ob in scene.objects:
    if ob.type != "MESH" or not ob.name.startswith("SM_Eye") or ob.hide_render:
        continue
    data = evaluated(obj=ob)
    v = data["points"]
    for s, ec in centers.items():
        remap = {}
        for tri in data["triangles"]:
            if not all((v[i]-ec).length < .028 and s*v[i].x > 0 for i in tri):
                continue
            for i in tri:
                if i not in remap:
                    remap[i] = len(eye[s]["points"])
                    eye[s]["points"].append(v[i])
            eye[s]["tris"].append(tuple(remap[i] for i in tri))
for e in eye.values():
    assert e["tris"], "Missing the checkpoint eye surface"
    e["tree"] = BVHTree.FromPolygons(e["points"], e["tris"], all_triangles=True)

target = Vector((.00001372396946,.008266426623,1.640435379744))
offsets = {"front": (0,-.906681132317,.004317529202), "oblique_R": (-.598409547329,-.670944037914,.008635058403),
           "oblique_L": (.598409547329,-.670944037914,.008635058403), "profile_R": (-.906681132317,0,.004317529202),
           "profile_L": (.906681132317,0,.004317529202)}
views = {}

def project(*, v, s, p):
    ray = p-v["origin"]
    q = ray*((centers[s]-v["origin"]).dot(v["f"])/ray.dot(v["f"])) + v["origin"] - centers[s]
    return q.dot(v["u"]), q.dot(v["w"])

for name, off in offsets.items():
    f = -Vector(off).normalized()
    u = f.cross(up).normalized()
    views[name] = {"origin": target+Vector(off), "f": f, "u": u, "w": u.cross(f), "bounds": {}}
    for s, e in eye.items():
        a, b = zip(*(project(v=views[name], s=s, p=p) for p in e["points"]))
        views[name]["bounds"][s] = (math.floor(min(a)/pitch), math.ceil(max(a)/pitch),
                                    math.floor(min(b)/pitch), math.ceil(max(b)/pitch))

def probe(*, skin):
    numbers, islands, lower = {}, {}, {}
    for name, v in views.items():
        origin, u, w = v["origin"], v["u"], v["w"]
        for s, ec in centers.items():
            a,b,c,d = v["bounds"][s]
            hits = {}
            for j in range(c,d+1):
                row = ec + w*(j*pitch) - origin
                for i in range(a,b+1):
                    ray = (row+u*(i*pitch)).normalized()
                    h, n, _, dist = eye[s]["tree"].ray_cast(origin, ray)
                    if h is None or skin["tree"].ray_cast(origin, ray, dist)[0] is not None:
                        continue
                    if name.startswith("profile") and eye[-s]["tree"].ray_cast(origin, ray, dist)[0] is not None:
                        continue
                    hits[(i,j)] = {"origin": origin, "ray": ray, "depth": dist, "normal": n, "point": h}
            todo, parts = set(hits), []
            while todo:
                stack, part = [todo.pop()], []
                while stack:
                    x,y = stack.pop()
                    part.append((x,y))
                    for dx in (-1,0,1):
                        for dy in (-1,0,1):
                            q = (x+dx,y+dy)
                            if q in todo:
                                todo.remove(q)
                                stack.append(q)
                parts.append(part)
            parts.sort(key=len, reverse=True)
            tag = name+("_R" if s < 0 else "_L")
            numbers[tag] = {"main_mm2": round(len(parts[0])*.01,2) if parts else 0.0,
                            "islands_mm2": [round(len(p)*.01,2) for p in parts[1:] if len(p)>=2]}
            for part in parts[1:]:
                for i,j in part:
                    r = hits[(i,j)]
                    if .019 < abs(r["point"].x) < .030 and 1.6594 < r["point"].z < 1.6650:
                        islands[(tag,i,j)] = r
            if name == "front":
                lower[s] = {}
                for i,j in (parts[0] if parts else []):
                    lower[s][i] = min(j, lower[s].get(i,j))
    return {"areas": numbers, "glints": islands, "lower": lower}

before = probe(skin=base)
orb, relief = {}, {}

def add(field, i, d):
    if i in editable:
        field[i] = field.get(i, zero) + d

def seam(x):
    zz = [1.579+k*.00035 for k in range(47)]
    def score(z):
        return sum(depth(x+t,z)-.5*(depth(x+t,z-.002)+depth(x+t,z+.002))
                   for t in (-.0014,0,.0014))/3 - .15*abs(z-1.585)
    return max(zz,key=score)

seams = {s: [seam(s*x) for x in (0,.007,.014,.021)] for s in centers}
bridge = {s: {x: [depth(s*x,z) for z in (1.640,1.660)] for x in (0,.007)} for s in centers}
for i,p in enumerate(P):
    x,y,z = abs(p.x), p.y, p.z
    if not (1.558 < z < 1.680 and y < -.020 and x < .075):
        continue
    s = 1 if p.x > 0 else -1
    exterior = ease((depth(p.x,z)+.003-y)/.0025)
    if not exterior:
        continue
    u,w = project(v=views["front"], s=s, p=p)
    drop = before["lower"][s].get(round(u/pitch),-1000)*pitch-w
    lower_roll = .00048*win(drop,.0012,.0080,.0027)*win(x,.020,.046,.006)
    lateral_turn = .00071*bell(x,.045,.008)*win(z,1.651,1.668,.006)
    add(orb,i,front*(exterior*(lower_roll+lateral_turn)))
    cheek = (.00175*bell(x,.034+.31*(z-1.623),.013)*bell(z,1.623,.019)
             -.00124*bell(x,.049,.014)*bell(z,1.624,.017)
             +.00066*bell(x,.063,.012)*bell(z,1.632,.019))
    cheek *= 1-bell(x,.052,.005)*bell(z,1.634,.006)
    k = min(2,int(x/.007))
    t = max(0.0,min(1.0,x/.007-k))
    dz = z-((1-t)*seams[s][k]+t*seams[s][k+1])
    mouth = (-.00108*bell(dz,.0045,.0042)*(1+.22*bell(x,.006,.005))
             -.00091*bell(dz,-.0047,.0041)+.00122*bell(dz,-.0104,.0050))*win(x,-.009,.024,.011)
    philtrum = (.00048*bell(x,0,.0035)-.00056*bell(x,.0048,.0036))*bell(dz,.0106,.006)
    t = max(0.0,min(1.0,(z-1.640)/.020))
    a,b = bridge[s][.007]
    c,d = bridge[s][0]
    desired = -.0841*(1-t)-.0762*t-.00083*4*t*(1-t)
    desired += min(1.55,(x/.007)**1.6)*((a-c)*(1-t)+(b-d)*t)
    nose = max(-.0012,min(.0012,desired-depth(p.x,z)))*win(x,-.008,.013,.006)*win(z,1.635,1.666,.006)
    add(relief,i,-front*(exterior*(cheek+mouth+philtrum+nose)))

def normal(f, field):
    a = P[f[0]]+field.get(f[0],zero)
    n = Vector((0,0,0))
    for j in range(1,len(f)-1):
        n += (P[f[j]]+field.get(f[j],zero)-a).cross(P[f[j+1]]+field.get(f[j+1],zero)-a)
    return n.normalized()

def angle(edge, field):
    m,n = edges[edge]
    a,b = normal(polys[m],field), normal(polys[n],field)
    return math.degrees(a.angle(b)) if a.length_squared and b.length_squared else 0.0

hinges = {(8788,8789): (8933,9580), (10461,10521): (11848,), (9106,9166): (11730,)}
for edge, controls in hinges.items():
    if len(edges.get(edge,[])) != 2 or any(i >= N for i in controls):
        continue
    ring = set(controls).union(*(adj[i] for i in controls))-set(edge)
    local = [e for e in edges if len(edges[e])==2 and (e[0] in ring or e[1] in ring)]
    old = {e: angle(e,orb) for e in local}
    a,b = (P[i]+orb.get(i,zero) for i in edge)
    tangent = (b-a).normalized()
    corr = {}
    for i in controls:
        other = next((polys[j] for j in edges[edge] if i not in polys[j]),None)
        if not other:
            continue
        r = sum((P[j]+orb.get(j,zero)-a for j in other if j not in edge),zero)
        across = -(r-tangent*r.dot(tangent)).normalized()
        n = tangent.cross(across)
        q = P[i]+orb.get(i,zero)-a
        h = q.dot(n)
        d = across*max(0.0,.00057-q.dot(across))-n*math.copysign(min(abs(h)*.44,.00093),h)
        add(corr,i,d)
        for j in adj[i]-set(edge)-set(controls):
            add(corr,j,d*(.18*ease(1-(P[j]-P[i]).length/.008)))
    best, cost = orb, angle(edge,orb)
    for gain in (.45,.72,1.0,1.18):
        trial = dict(orb)
        for i,d in corr.items():
            add(trial,i,d*gain)
        c = angle(edge,trial)+sum(2.4*max(0.0,angle(e,trial)-max(99.0,old[e]+.4)) for e in local)
        if c < cost:
            best,cost = trial,c
    orb = best

apply(block=fit,delta=orb)
planes = body.shape_key_add(name="R77 Malar labial and dorsal planes",from_mix=False)
apply(block=planes,delta=relief)
cover = body.shape_key_add(name="R77 External medial lid cover",from_mix=False)
pins = (10260,10252,10541,10259,11891,9997,11598,9999,11594,11600,11602,11894,8753,10266)

def envelope(p):
    return win(abs(p.x),.0185,.031,.004)*win(p.z,1.6588,1.667,.003)*ease((-.040-p.y)/.009)

seal = {}
for i in pins:
    if i not in editable or envelope(P[i]) <= 0:
        continue
    p = P[i]
    s = 1 if p.x > 0 else -1
    _, n, _, _ = eye[s]["tree"].find_nearest(p,.009)
    if p.y > depth(p.x,p.z)+.0016:
        continue
    a = .00043*envelope(p)*(1.0 if n is None else .80+.20*max(0,n.dot(front)))
    ring = adj[i].union(*(adj[j] for j in adj[i])) | {i}
    for j in ring:
        w = 1.0 if j == i else .67 if j in adj[i] else .34
        seal[j] = max(seal.get(j,0),a*w*envelope(P[j])*ease(1-(P[j]-p).length/.009))

def set_cover():
    apply(block=cover,delta={i:front*d for i,d in seal.items()})

def close(*, samples):
    for step in range(4):
        skin = snapshot()
        if not skin["native"]:
            break
        increments = {}
        for r in samples.values():
            h,n,f,d = skin["tree"].ray_cast(r["origin"],r["ray"],r["depth"]+.0026)
            if h is None or envelope(h)<.12 or n.y>=-.27:
                continue
            want = min(.00030,max(0.0,(d-r["depth"]+.00023)*abs(n.dot(r["ray"])/n.y)))
            if want > .000018:
                for i in skin["triangles"][f]:
                    increments[i] = max(increments.get(i,0),want*envelope(P[i]))
        if not increments:
            break
        halo = dict(increments)
        for i,d in increments.items():
            for j in adj[i]:
                halo[j] = max(halo.get(j,0),d*.28*envelope(P[j])*ease(1-(P[j]-P[i]).length/.007))
        for i,d in halo.items():
            seal[i] = min(.00071,seal.get(i,0)+d)
        set_cover()

set_cover()
close(samples=before["glints"])
final = snapshot()
after = probe(skin=final)
if after["glints"]:
    close(samples={**before["glints"],**after["glints"]})
    final = snapshot()
    after = probe(skin=final)
assert final["faces"] == base["faces"] and len(final["points"]) == len(base["points"]), "Evaluated polygon connectivity changed"
assert topo == topology() and objects == inventory()
assert all(r["key"].value == r["value"] and r["key"].relative_key.name == r["relative"]
           and coords(block=r["key"]) == r["coords"] for r in prior)
outside = max(((a-b).length for a,b in zip(base["points"],final["points"]) if not in_scope(p=a)),default=0.0)
assert outside < .000005, "Out-of-scope motion"
clear = [1000*(r["depth"]-d) for r in before["glints"].values()
         for h,_,_,d in [final["tree"].ray_cast(r["origin"],r["ray"])] if h is not None]
combined = dict(orb)
for i,d in relief.items(): add(combined,i,d)
for i,d in seal.items(): add(combined,i,front*d)
LANDMARKS = {"eye_R":tuple(centers[-1]),"eye_L":tuple(centers[1]),"malar_R":(-.052,depth(-.052,1.634),1.634),"malar_L":(.052,depth(.052,1.634),1.634)}
print(json.dumps({"R77_aperture_before":before["areas"],"R77_aperture_after":after["areas"],
                  "medial_pixels_remaining":len(after["glints"]),"original_leak_cover_mm":[min(clear),max(clear)] if clear else [],
                  "outside_motion_m":outside,"frontier_deg":{str(e):[round(angle(e,{}),2),round(angle(e,combined),2)] for e in hinges if len(edges.get(e,[]))==2}}))