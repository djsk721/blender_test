from bisect import bisect_right
from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
if body.type != "MESH" or body.mode != "OBJECT":
    raise RuntimeError("Phase 2 requires the welded body in Object Mode")
inventory = sorted(o.name for o in scene.objects if o.type == "MESH")
focus = Vector((0.00001372396946, 0.008266426623, 1.640435379744))
forward_y = Vector((0, 1, 0))
up = Vector((0, 0, 1))

def snapshot(*, obj):
    eo = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = eo.to_mesh()
    try:
        w = eo.matrix_world.copy()
        n = w.to_3x3().inverted().transposed()
        return {"p": [w @ v.co for v in m.vertices], "n": [(n @ v.normal).normalized() for v in m.vertices],
                "f": [tuple(f.vertices) for f in m.polygons]}
    finally:
        eo.to_mesh_clear()

def tree(*, data):
    return BVHTree.FromPolygons(data["p"], data["f"], all_triangles=False)

old = snapshot(obj=body)
skin = tree(data=old)
ep, ef = [], []
for obj in scene.objects:
    name = obj.name.lower()
    if obj.type == "MESH" and name.startswith("sm_eye") and not any(t in name for t in ("lid", "lash", "brow", "socket", "tear")):
        geo = snapshot(obj=obj)
        ef.extend(tuple(len(ep) + i for i in f) for f in geo["f"])
        ep.extend(geo["p"])
if not ef:
    raise RuntimeError("No retained optic surfaces found")
optics = tree(data={"p": ep, "f": ef})

def see(*, origin, direction, shell):
    p, _, _, d = optics.ray_cast(origin, direction, 2.0)
    if p is None:
        return None
    q, _, _, t = shell.ray_cast(origin, direction, d)
    return p if q is None or t >= d else None

def front(*, x, z, shell):
    return shell.ray_cast(Vector((x, -.35, z)), forward_y, .7)[0]

def trace(*, side):
    rows = []
    for j in range(85):
        x = .011 + j * .0005
        def visible(z):
            return see(origin=Vector((side*x, -.35, z)), direction=forward_y, shell=skin) is not None
        zs = [1.640 + k*.0005 for k in range(59)]
        runs = [[]]
        for z in zs:
            if visible(z):
                runs[-1].append(z)
            elif runs[-1]:
                runs.append([])
        run = max(runs, key=len)
        if not run:
            continue
        def edge(*, z, sign):
            inside, outside = z, z + sign*.0005
            for _ in range(7):
                mid = (inside + outside)*.5
                if visible(mid):
                    inside = mid
                else:
                    outside = mid
            p = front(x=side*x, z=outside + sign*.00018, shell=skin)
            if p is None:
                return None
            return Vector((side*x, p.y, outside))
        lo, hi = edge(z=run[0], sign=-1), edge(z=run[-1], sign=1)
        if lo is not None and hi is not None:
            rows.append({"x": x, "lower": lo, "upper": hi})
    if len(rows) < 38:
        raise RuntimeError(f"Could not trace the retained {'left' if side > 0 else 'right'} aperture")
    return rows

traces = {s: trace(side=s) for s in (-1, 1)}
stations = {s: [r["x"] for r in rows] for s, rows in traces.items()}

def smooth(t):
    t = max(0., min(1., t))
    return t*t*(3.-2.*t)

def bump(*, x, c, r):
    return smooth(1. - ((x-c)/r)**2)

def mix(*, x, c, r):
    return math.exp(-((x-c)/r)**2)

def in_face(p):
    return 1.538 < p.z < 1.673 and abs(p.x) < .070 and p.y < .018

cams = {"front": (0, -.906681132317, .004317529202), "quarter_L": (.598409547329, -.670944037914, .008635058403),
        "quarter_R": (-.598409547329, -.670944037914, .008635058403), "profile_L": (.906681132317, 0, 0),
        "profile_R": (-.906681132317, 0, 0)}
rims = [r[k] for rows in traces.values() for r in rows for k in ("lower", "upper")]

def exposure(*, shell, offset):
    cam = focus + Vector(offset)
    f = (focus-cam).normalized()
    r = f.cross(up).normalized()
    u = r.cross(f)
    depth = (focus-cam).length
    chart = [((p-cam).dot(r)*depth/(p-cam).dot(f), (p-cam).dot(u)*depth/(p-cam).dot(f)) for p in rims]
    pitch = .00055
    spans = [range(math.floor((min(p[i] for p in chart)-.007)/pitch), math.ceil((max(p[i] for p in chart)+.007)/pitch)) for i in range(2)]
    hits = {"R": 0, "L": 0}
    for j in spans[0]:
        for k in spans[1]:
            ray = (focus + pitch*(j*r+k*u)-cam).normalized()
            p = see(origin=cam, direction=ray, shell=shell)
            if p is not None:
                hits["L" if p.x > 0 else "R"] += 1
    return {s: round(n*pitch**2*1e6, 2) for s, n in hits.items()}

before = {k: exposure(shell=skin, offset=v) for k,v in cams.items()}
if not body.data.shape_keys:
    body.shape_key_add(name="Basis", from_mix=False)
keys = body.data.shape_keys
label = "P02_060_OrbitalCrossSections_MalarPlanes"
if not keys.use_relative or keys.key_blocks.get(label):
    raise RuntimeError("Expected the unmodified relative-key checkpoint")
w = body.matrix_world.copy()
inv = w.to_3x3().inverted()
probe = body.shape_key_add(name="P02_PoseSample", from_mix=True)
p = [w @ v.co for v in probe.data]
body.shape_key_remove(probe)
adj = [set() for v in p]
norm = [Vector((0,0,0)) for v in p]
for e in body.data.edges:
    i,j = e.vertices
    adj[i].add(j)
    adj[j].add(i)
for f in body.data.polygons:
    ids = list(f.vertices)
    n = sum(((p[a]-p[ids[0]]).cross(p[b]-p[ids[0]]) for a,b in zip(ids[1:-1],ids[2:])), Vector((0,0,0)))
    for i in ids:
        norm[i] += n
norm = [n.normalized() for n in norm]
face_ids = [i for i,v in enumerate(p) if in_face(v)]
candidates = [i for i in face_ids if .010 < abs(p[i].x) < .055 and 1.639 < p[i].z < 1.672]
seeds = {min(candidates, key=lambda i: (p[i].x-v.x)**2 + (p[i].z-v.z)**2 + .55*(p[i].y-v.y)**2) for v in rims}
rings = {i: 0 for i in seeds}
band = seeds
for level in range(1, 6):
    band = {j for i in band for j in adj[i] if j not in rings}
    rings.update({i: level for i in band})

bulk = [Vector((0,0,0)) for v in p]
lids = [Vector((0,0,0)) for v in p]
for i in face_ids:
    v, n = p[i], norm[i]
    x,z = abs(v.x), v.z
    s = -1 if v.x < 0 else 1
    g = lambda a,c,r: bump(x=a, c=c, r=r)
    cut = smooth((z-1.538)/.010)*smooth((.018-v.y)/.040)*smooth((.070-x)/.010)
    anterior = .57 + .43*smooth((-n.y+.06)/.80)
    lateral = .64 + .36*smooth((s*n.x+.06)/.62)
    ridge = g(x,.044,.021)*g(z,1.632+.36*(x-.039),.019)*anterior
    hollow = g(x,.048,.017)*g(z,1.605+.31*(x-.042),.022)*lateral
    corner = g(x,.027,.019)*g(z,1.557,.015)*anterior
    center = g(x,0,.022)*g(z,1.556,.012)*anterior
    turn = g(x,.048,.017)*g(z,1.566+.43*(x-.046),.016)*(.50+.50*smooth(-n.z))
    lip = g(x,.025,.007)*g(z,1.582,.007)*smooth((-v.y-.050)/.023)
    bulk[i] = cut*Vector((s*(.00230*corner-.00280*hollow+.00047*turn), -.00288*ridge+.00168*hollow-.00156*corner+.00083*center+.00027*lip, .00145*turn+.00033*lip))
    xs, rows = stations[s], traces[s]
    if not xs[0] < x < xs[-1] or i not in rings:
        continue
    a = bisect_right(xs,x)-1
    t = (x-xs[a])/(xs[a+1]-xs[a])
    lo,hi = [rows[a][k].lerp(rows[a+1][k],t) for k in ("lower","upper")]
    top = z >= (lo.z+hi.z)*.5
    rim = hi if top else lo
    d = (z-rim.z)*(1 if top else -1)
    q = front(x=v.x, z=z, shell=skin)
    if q is None:
        continue
    mask = smooth(min(x-xs[0],xs[-1]-x)/.0048)*smooth((d+.0016)/.0018)*smooth((.010-d)/.0027)
    mask *= smooth((.006-(v.y-q.y))/.004)*smooth((.015-abs(v.y-rim.y))/.008)
    mask *= [1.,1.,1.,.95,.78,.47][rings[i]]
    h = lambda c,r: mix(x=d,c=c,r=r)
    if top:
        lids[i] = mask*Vector((0,-.00129*h(.0019,.0023)+.00048*h(.0065,.0020),-.00022*h(.0001,.0017)))
    else:
        lids[i] = mask*Vector((0,.00097*h(.0027,.0022)*smooth((d+.0002)/.0020)-.00088*h(.0070,.0038),-.00012*h(0,.0018)))

active = {i for i in face_ids if lids[i].length > 1e-8}
if not active or max(v.length for v in bulk) < .001:
    raise RuntimeError("Facial reconstruction did not engage the native surface")
step = max(abs(lids[i].y-lids[j].y) for i in active for j in adj[i])
gain = min(1., .00098/max(step,1e-8))
key = body.shape_key_add(name=label, from_mix=False)
ref = key.relative_key

def apply(*, gain):
    for i, (a,b) in enumerate(zip(bulk,lids)):
        key.data[i].co = ref.data[i].co + inv @ (a+gain*b)
    key.value = 1.0
    bpy.context.view_layer.update()
    data = snapshot(obj=body)
    return data, tree(data=data)

new, rebuilt = apply(gain=gain)
trial = exposure(shell=rebuilt, offset=cams["front"])
if any(trial[s] < min(170.,before["front"][s]) - 3. for s in ("R","L")):
    gain *= .78
    new, rebuilt = apply(gain=gain)
after = {k: exposure(shell=rebuilt, offset=v) for k,v in cams.items()}
if old["f"] != new["f"] or len(old["p"]) != len(new["p"]) or inventory != sorted(o.name for o in scene.objects if o.type == "MESH"):
    raise RuntimeError("The facial pass changed the source inventory or evaluated topology")
moves = [(b-a).length for a,b in zip(old["p"],new["p"])]
outside = max((d for p0,d in zip(old["p"],moves) if p0.z <= 1.538 or p0.z >= 1.676 or abs(p0.x) >= .072 or p0.y >= .022), default=0)
if max(moves) < .001 or outside > .00005 or any(after["front"][s] < .80*before["front"][s] for s in ("R","L")):
    raise RuntimeError(f"Facial validation failed: peak={max(moves):.6f}, leakage={outside:.6f}, apertures={after['front']}")

def jaw(*, shell):
    result = {}
    for z in (1.548,1.552,1.556,1.560,1.568,1.576,1.584):
        lead = [q.y for k in range(-124,125) if (q:=front(x=k*.0005,z=z,shell=shell)) is not None]
        wall = [q.x for k in range(-220,201) if (q:=shell.ray_cast(Vector((.20,k*.0005,z)),Vector((-1,0,0)),.20)[0]) is not None]
        result[str(z)] = {"profile_leading_y_mm": round(min(lead)*1000,2), "front_halfwidth_mm": round(max(wall)*1000,2)}
    return result

LANDMARKS = {f"{side}_{k}": tuple(traces[s][len(traces[s])//2][k]) for s,side in ((-1,"right"),(1,"left")) for k in ("upper","lower")}
def audit(*, test):
    ids = [i for i,v in enumerate(old["p"]) if test(v) and moves[i] > .00005]
    return {"vertices": len(ids), "peak_mm": round(max((moves[i] for i in ids),default=0)*1000,3),
            "peak_normal_deg": round(max((math.degrees(old["n"][i].angle(new["n"][i],0.)) for i in ids),default=0),2)}
print("P02_060 " + json.dumps({"aperture_mm2": {"before":before,"after":after}, "jaw_sections": {"before":jaw(shell=skin),"after":jaw(shell=rebuilt)}, "lid_mask":audit(test=lambda v: .015<abs(v.x)<.051 and 1.645<v.z<1.670), "malar_mask":audit(test=lambda v: .033<abs(v.x)<.059 and 1.586<v.z<1.645), "chin_mask":audit(test=lambda v: abs(v.x)<.041 and 1.543<v.z<1.572), "outside_peak_mm":outside*1000, "lid_neighbor_depth_step_mm":step*gain*1000, "anatomical_group_retained":body.vertex_groups.get("ANAT_Head") is not None}))