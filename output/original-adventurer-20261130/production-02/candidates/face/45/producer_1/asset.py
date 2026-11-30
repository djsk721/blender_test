from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
eyes = {side: bpy.data.objects[f"SM_Eye_Seated_{side}"] for side in ("L", "R")}
inventory = sorted(o.name for o in col_export.all_objects if o.type == "MESH")
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()

def snapshot(obj):
    ev = obj.evaluated_get(dg)
    me = ev.to_mesh()
    try:
        vertices = [ev.matrix_world @ v.co for v in me.vertices]
        faces = [tuple(p.vertices) for p in me.polygons]
        return {"vertices": vertices, "faces": faces, "tree": BVHTree.FromPolygons(vertices, faces),
                "degenerate": sum(p.area < 1e-12 for p in me.polygons)}
    finally:
        ev.to_mesh_clear()

front = Vector((0, 1, 0))
axes = {"front": front, "right": Vector((1, 0, 0)), "left": Vector((-1, 0, 0)),
        "right_3q": Vector((.65, .76, 0)).normalized(), "left_3q": Vector((-.65, .76, 0)).normalized()}
locked = dict(axes)
for cam in scene.objects:
    if cam.type == "CAMERA" and cam.data.type == "ORTHO" and "face" in cam.name.lower():
        d = cam.matrix_world.to_quaternion() @ Vector((0, 0, -1))
        view = max(axes, key=lambda k: axes[k].dot(d))
        if d.dot(axes[view]) > .95:
            locked[view] = d

def ray(tree, org, axis):
    _, _, _, t = tree.ray_cast(org, axis, 1.2)
    return math.inf if t is None else t

def depth(tree, x, z):
    return ray(tree, Vector((x, -.5, z)), front) - .5

def clamp(value, lo, hi):
    return min(hi, max(lo, value))

def ramp(lo, hi, value):
    t = clamp((value-lo)/(hi-lo), 0., 1.)
    return t*t*t*(10+t*(-15+6*t))

def audit(skin, eye, axis, step=.0005):
    h = Vector((axis.y, -axis.x, 0)).normalized()
    up = h.cross(axis).normalized()
    points = eye["vertices"]
    us, vs = [v.dot(h) for v in points], [v.dot(up) for v in points]
    u0, v0 = min(us)-2*step, min(vs)-2*step
    nu, nv = math.ceil((max(us)-u0)/step)+3, math.ceil((max(vs)-v0)/step)+3
    depths, lit = {}, set()
    for i in range(nu):
        for j in range(nv):
            org = h*(u0+i*step) + up*(v0+j*step) - axis*.5
            a, b = ray(skin, org, axis), ray(eye["tree"], org, axis)
            depths[i,j] = {"skin": a, "globe": b}
            if b < a:
                lit.add((i,j))
    def neighbors(p):
        i,j = p
        return ((i-1,j),(i+1,j),(i,j-1),(i,j+1))
    remaining, main = set(lit), set()
    while remaining:
        start = remaining.pop()
        patch, todo = {start}, [start]
        while todo:
            for p in neighbors(todo.pop()):
                if p in remaining:
                    remaining.remove(p)
                    patch.add(p)
                    todo.append(p)
        if len(patch) > len(main):
            main = patch
    columns, jumps, missing = {}, [], 0
    for p in main:
        i,j = p
        columns.setdefault(i, []).append(j)
        for q in neighbors(p):
            if q not in lit and q in depths:
                a, b = depths[q]["skin"], depths[p]["globe"]
                if math.isfinite(a):
                    jumps.append(1000*abs(a-b))
                else:
                    missing += 1
    jumps.sort()
    arc = [{"x": u0+i*step, "lo": v0+(min(js)-.5)*step, "hi": v0+(max(js)+.5)*step} for i,js in sorted(columns.items())]
    return {"arc": arc, "area_mm2": len(lit)*(1000*step)**2, "satellites_mm2": (len(lit)-len(main))*(1000*step)**2,
            "width_mm": len(arc)*1000*step, "height_mm": 1000*(max(r["hi"] for r in arc)-min(r["lo"] for r in arc)) if arc else 0.,
            "edge_mm": {k: round(jumps[int(q*(len(jumps)-1))], 3) if jumps else None for k,q in {"median": .5, "p90": .9, "max": 1.}.items()},
            "unbacked_edges": missing}

src = snapshot(body)
globes = {side: snapshot(obj=eye) for side,eye in eyes.items()}
orig = {side: audit(skin=src["tree"], eye=e, axis=front) for side,e in globes.items()}

def fit(arc):
    if len(arc) < 10:
        return None
    cx = .5*(arc[0]["x"]+arc[-1]["x"])
    rx = .5*clamp(arc[-1]["x"]-arc[0]["x"]+.0005, .022, .026)
    core = [r for r in arc if abs(r["x"]-cx) < .78*rx]
    cz = sum(.5*(r["lo"]+r["hi"]) for r in core)/len(core)
    tilt = clamp(sum((r["x"]-cx)*(.5*(r["hi"]+r["lo"])-cz) for r in core)/max(1e-10,sum((r["x"]-cx)**2 for r in core)), -.20, .20)
    band = [r for r in core if abs(r["x"]-cx) < .36*rx]
    height = clamp(sum(r["hi"]-r["lo"] for r in band)/len(band)+.0003, .009, .011)
    def row(x):
        u = clamp((x-cx)/rx, -1., 1.)
        bell = max(0., 1-u*u)**.78*(1-.08*u)
        mid = cz+tilt*(x-cx)
        return {"x": x, "lo": mid-height*.47*bell, "hi": mid+height*.53*bell}
    rows = [row(cx+rx*math.cos(i*math.pi/40)) for i in range(41)]
    rim = []
    for label in ("hi", "lo"):
        nodes = [Vector((r["x"], r[label])) for r in rows]
        rim.extend({"a": a, "v": b-a, "inv": 1/(b-a).length_squared, "upper": label == "hi"} for a,b in zip(nodes,nodes[1:]))
    return {"x": cx, "z": cz, "r": rx, "row": row, "rim": rim}

fits = {side: fit(arc=m["arc"]) for side,m in orig.items()}
assert all(fits.values()), "Cannot resolve both source eyelid openings"

def orbital(x, y, z, skin_y):
    for side,f in fits.items():
        if abs(x-f["x"]) > f["r"]+.007 or abs(z-f["z"]) > .014:
            continue
        p = Vector((x,z))
        dist, upper = min((((p-s["a"]-s["v"]*clamp((p-s["a"]).dot(s["v"])*s["inv"],0.,1.)).length, s["upper"]) for s in f["rim"]), key=lambda d: d[0])
        r = f["row"](x)
        inside = abs(x-f["x"]) < f["r"] and r["lo"] < z < r["hi"]
        span = .007 if upper else .008
        if dist >= span:
            continue
        g = depth(tree=globes[side]["tree"], x=x, z=z)
        if not math.isfinite(g):
            continue
        if inside:
            target = g+.0016*math.tanh(dist/.0018)
            if dist > .0012:
                target = max(target, skin_y)
        else:
            turn = math.tanh(dist/(.0015 if upper else .0020))
            fullness = (.00165 if upper else .00235)*turn
            crease = .00042*ramp(.0028,.0043,dist)*(1-ramp(.0043,.0068,dist)) if upper else 0.
            target = g-fullness+crease
        weight = 1-ramp(.0008, .0048 if inside else span, dist)
        return clamp(target-skin_y, -.0038, .0038)*weight*(1-ramp(.005,.019,y-skin_y))
    return 0.

def trace_seam(x):
    samples = [(1.5805+i*.00035) for i in range(15)]
    return max(samples, key=lambda z: depth(tree=src["tree"], x=x, z=z)-230*(z-1.583)**2)

seam = [trace_seam(x=(i-26)*.001) for i in range(53)]

def midface(x, y, z, skin_y):
    a = abs(x)
    nose = (1-ramp(.005,.015,a))*(.0037*ramp(1.607,1.616,z)*(1-ramp(1.622,1.634,z))
            + .00065*ramp(1.626,1.637,z)*(1-ramp(1.641,1.649,z))
            - .00065*ramp(1.636,1.644,z)*(1-ramp(1.646,1.655,z)))
    lip, chin = 0., 0.
    if a < .026 and 1.571 < z < 1.597:
        t = clamp(26+1000*x,0.,51.999)
        i = int(t)
        dz = z-(seam[i]+(seam[i+1]-seam[i])*(t-i))
        band = ramp(.002,.007,a)*(1-ramp(.016,.025,a))
        bow = .00136+.00024*(1-ramp(.001,.006,abs(a-.008)))
        lip = -band*(bow*ramp(.00065,.0028,dz)*(1-ramp(.0045,.010,dz))
                    + .00148*ramp(.0008,.0032,-dz)*(1-ramp(.005,.010,-dz)))
    chin = -.0027*ramp(.004,.016,a)*(1-ramp(.022,.033,a))*ramp(1.545,1.554,z)*(1-ramp(1.563,1.573,z))
    return (nose+lip+chin)*(1-ramp(.004,.022,y-skin_y))

keys = body.data.shape_keys
if keys is None:
    body.shape_key_add(name="Basis", from_mix=False)
    keys = body.data.shape_keys
raw = [d.co.copy() for d in keys.reference_key.data]
for k in keys.key_blocks:
    if k == keys.reference_key or k.mute or not k.value:
        continue
    group = body.vertex_groups.get(k.vertex_group) if k.vertex_group else None
    for i,v in enumerate(body.data.vertices):
        weight = next((g.weight for g in v.groups if g.group == group.index),0.) if group else 1.
        raw[i] += (k.data[i].co-k.relative_key.data[i].co)*(weight*k.value)
pose = src["vertices"] if len(src["vertices"]) == len(raw) else [body.matrix_world @ v for v in raw]
edits = {}
for i,(x,y,z) in enumerate(pose):
    if abs(x) < .067 and y < -.025 and 1.545 < z < 1.684:
        sy = depth(tree=src["tree"], x=x, z=z)
        if math.isfinite(sy) and y-sy < .022:
            a,b = midface(x=x,y=y,z=z,skin_y=sy), orbital(x=x,y=y,z=z,skin_y=sy)
            if abs(a)+abs(b) > 1e-8:
                edits[i] = {"face": a, "rim": b}

key = body.shape_key_add(name="Tarin | Fitted orbital sections and facial planes", from_mix=False)
key.relative_key = keys.reference_key
axis_local = body.matrix_world.inverted_safe().to_3x3() @ front
for i,d in enumerate(key.data):
    d.co = key.relative_key.data[i].co

def apply(strength):
    for i,e in edits.items():
        key.data[i].co = key.relative_key.data[i].co+axis_local*(e["face"]+strength*e["rim"])
    key.value = 1.
    body.data.update()
    bpy.context.view_layer.update()
    return snapshot(obj=body)

def score(result):
    return (abs(result["area_mm2"]-169)*.035 + abs(result["width_mm"]-24)*.32
            + abs(result["height_mm"]-10)*.4 + result["satellites_mm2"]*.65
            + (result["edge_mm"]["p90"] if result["edge_mm"]["p90"] is not None else 18.)*.72)

trials = []
for strength in (.50,.75,1.,1.18):
    candidate = apply(strength=strength)
    quality = sum(score(result=audit(skin=candidate["tree"], eye=e, axis=front)) for e in globes.values())
    trials.append({"strength": strength, "score": quality})
chosen = min(trials,key=lambda r:r["score"]-.45*r["strength"])
end = apply(strength=chosen["strength"])
assert src["faces"] == end["faces"] and inventory == sorted(o.name for o in col_export.all_objects if o.type == "MESH")
outside = max(((a-b).length for a,b in zip(src["vertices"],end["vertices"]) if a.z < 1.525 or a.z > 1.700 or a.y > .005 or abs(a.x) > .078), default=0.)
assert outside < 1e-6
def views(skin):
    return {s:{n:{k:v for k,v in audit(skin=skin,eye=e,axis=d).items() if k != "arc"} for n,d in locked.items()} for s,e in globes.items()}
def manifold(obj):
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        return sum(not e.is_manifold for e in bm.edges)
    finally:
        bm.free()
sections = [{"x_mm": x,"z_mm": z,"before_y_mm": round(1000*depth(tree=src["tree"],x=x*.001,z=z*.001),3),
             "after_y_mm": round(1000*depth(tree=end["tree"],x=x*.001,z=z*.001),3)} for x,z in
            [(0,1615),(0,1619),(0,1624),(0,1636),(0,1642),(0,1648),(19,1619),(-19,1619),(0,1583),(12,1587),(12,1579),(22,1555),(22,1560),(22,1564),(0,1560)]]
LANDMARKS = {f"eye_{s}_opening": (f["x"],depth(tree=globes[s]["tree"],x=f["x"],z=f["z"]),f["z"]) for s,f in fits.items()}
print(json.dumps({"checkpoint": "ckpt_056", "fallback": "ckpt_043", "chosen": chosen, "trials": trials, "sections": sections,
                  "before": views(skin=src["tree"]), "after": views(skin=end["tree"]), "protected_max_mm": outside*1000,
                  "degenerate_before_after": [src["degenerate"],end["degenerate"]], "nonmanifold_edges": {o.name: manifold(obj=o) for o in [body,*eyes.values()]}}))