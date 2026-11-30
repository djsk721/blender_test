from array import array
from collections import defaultdict
from itertools import product
from mathutils.bvhtree import BVHTree

body = scene.objects["SM_BaseBody"]
mesh = body.data
keys = mesh.shape_keys
assert keys and keys.use_relative and body.vertex_groups.get("ANAT_Head")
cover = "R77 External medial lid cover"
muted = {"R77 Lid cross sections", "R77 Malar labial and dorsal planes"}
assert keys.key_blocks[cover].value > 0 and all(keys.key_blocks.get(n) for n in muted)
world = body.matrix_world.copy()
inverse = world.to_3x3().inverted()
inventory = {o.name: o.data.as_pointer() for o in scene.objects if o.type == "MESH"}
faces = [tuple(p.vertices) for p in mesh.polygons]

def buffer(collection, attr, width):
    data = array("f", [0.0]) * (width * len(collection))
    collection.foreach_get(attr, data)
    return data.tobytes()

def uv_state():
    return {layer.name: buffer(layer.uv, "vector", 2) for layer in mesh.uv_layers}

uvs = uv_state()
stored = {k.name: {"co": buffer(k.data, "co", 3), "value": k.value, "parent": k.relative_key.name} for k in keys.key_blocks}

def update():
    mesh.update()
    body.update_tag(refresh={"DATA"})
    bpy.context.view_layer.update()

def snapshot(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    native = ev.to_mesh()
    try:
        native.calc_loop_triangles()
        return {"points": [ev.matrix_world @ v.co for v in native.vertices],
                "tris": [tuple(t.vertices) for t in native.loop_triangles],
                "faces": [tuple(p.vertices) for p in native.polygons]}
    finally:
        ev.to_mesh_clear()

def tree(sample):
    return BVHTree.FromPolygons(sample["points"], sample["tris"], all_triangles=True)

before = snapshot(obj=body)
for name in muted:
    keys.key_blocks[name].value = 0.0
update()
base = snapshot(obj=body)
P = base["points"]
assert len(P) == len(mesh.vertices) and base["faces"] == faces
skin = tree(sample=base)
specs = [
    {"name": "outer_L", "edge": (10461,10521), "controls": (11848,), "inward": (-.61568129,.06074712,.78565025), "patch": (.51459855,-.72406727,.45925489)},
    {"name": "outer_R", "edge": (9106,9166), "controls": (11730,), "inward": (.59583199,.06926896,.80011624), "patch": (-.53630722,-.70725864,.46060815)},
    {"name": "internal_R", "edge": (8788,8789), "controls": (8933,9580), "inward": (-.38787067,.35190549,-.8518914), "patch": (.92058605,.19361164,-.3391692)}]
locked = {i for s in specs for i in s["edge"]}
controls = {i for s in specs for i in s["controls"]}
neighbors, incident, edges = defaultdict(set), defaultdict(set), defaultdict(list)
for fi, face in enumerate(faces):
    for a, b in zip(face, face[1:] + face[:1]):
        neighbors[a].add(b)
        neighbors[b].add(a)
        incident[a].add(fi)
        edges[tuple(sorted((a,b)))].append(fi)

def normal(fi, changes):
    p = [changes.get(i, P[i]) for i in faces[fi]]
    return sum(((a-p[0]).cross(b-p[0]) for a,b in zip(p[1:-1],p[2:])), Vector())

def angle(normals, fan):
    a,b = (normals[i] for i in fan)
    return math.degrees(a.angle(b)) if min(a.length,b.length) > 1e-12 else 180.0

normals = [normal(fi=i, changes={}) for i in range(len(faces))]
for s in specs:
    a,b = s["edge"]
    t = (P[b]-P[a]).normalized()
    u = Vector(s["inward"])
    u = (u-t*u.dot(t)).normalized()
    n = t.cross(u).normalized()
    reference = Vector(s["patch"])
    if n.dot(reference) < 0:
        n.negate()
    fan = edges[tuple(sorted((a,b)))]
    assert len(fan) == 2 and all(any(i in faces[f] for f in fan) for i in s["controls"])
    s.update(origin=P[a], tangent=t, across=u, depth=n, fan=fan, target=reference, rings={})
    for i in s["controls"]:
        assert 1.630 < P[i].z < 1.671 and P[i].y < -.026
        ring1 = neighbors[i]
        ring2 = set().union(*(neighbors[j] for j in ring1)) - ring1
        s["rings"][i] = {j: (1 if j in ring1 else 2) for j in ring1 | ring2 if j not in locked | controls}

def smooth(x):
    t = min(1.0,max(0.0,x))
    return t*t*(3.0-2.0*t)

def band(x, lo, a, b, hi):
    return smooth((x-lo)/(a-lo)) * (1-smooth((x-b)/(hi-b)))

def patch(s, width, rotation, support, strength=1.0):
    o,t,u,n = (s[k] for k in ("origin","tangent","across","depth"))
    guide = s["target"]
    drift = defaultdict(Vector)
    for i in s["controls"]:
        q = P[i]-o
        w,d = q.dot(u),q.dot(n)
        target_w = width if len(s["controls"]) == 1 else max(.00021,w*.91)
        target_d = -target_w*guide.dot(u)/max(.2,guide.dot(n))
        shift = strength*(u*(target_w-w) + n*(target_d-d)*rotation)
        drift[i] += shift
        for j,r in s["rings"][i].items():
            h = P[j]-P[i]
            if (P[j]-o).dot(u) < -.00015 or P[j].y > -.025 or abs(h.dot(n)) > .0025:
                continue
            dist = math.sqrt((h.dot(t)/.005)**2+(h.dot(u)/.004)**2+(h.dot(n)/.0025)**2)
            drift[j] += shift*(support*(1-smooth(dist))*(1.0 if r == 1 else .36))
    return {i: P[i]+d for i,d in drift.items() if d.length > 1e-8}

suspects = set().union(*(set(s["controls"]) | set().union(*(set(r) for r in s["rings"].values())) for s in specs))
local = set().union(*(incident[i] for i in suspects))
local_edges = [fan for fan in edges.values() if len(fan)==2 and any(f in local for f in fan)]
old_angles = [angle(normals=normals, fan=f) for f in local_edges]
old_joins = [angle(normals=normals, fan=s["fan"]) for s in specs]

def quality(changes):
    dirty = set().union(*(incident[i] for i in changes)) if changes else set()
    nn = list(normals)
    distortion = 0.0
    for f in dirty:
        a,b = normals[f],normal(fi=f, changes=changes)
        if a.length > 1e-12 and (b.length < .16*a.length or a.dot(b) < .16*a.length*b.length):
            return None
        nn[f] = b
    for fan, old in zip(local_edges, old_angles):
        if any(f in dirty for f in fan):
            new = angle(normals=nn, fan=fan)
            distortion += max(0,new-max(old+.4,100))**2
    joins = [angle(normals=nn, fan=s["fan"]) for s in specs]
    return {"joins": joins, "fold_cost": distortion,
            "score": sum(joins)+.23*sum(max(0,j-95)**2 for j in joins)+.47*distortion}

def merge(parts):
    result = {}
    for part in parts:
        for i,p in part.items():
            result[i] = result.get(i,P[i])+p-P[i]
    return result

def crossings(points):
    ids = sorted(local)
    surf = BVHTree.FromPolygons(points,[faces[i] for i in ids],all_triangles=False)
    return {(ids[a],ids[b]) for a,b in surf.overlap(surf) if a<b and not set(faces[ids[a]]).intersection(faces[ids[b]])}

old_crossings = crossings(points=P)
banks = []
for k,s in enumerate(specs):
    ranked = []
    for width, rot, support in product((.00058,.00070,.00080) if k<2 else (.00060,), (.18,.36,.56,.76,.94), (.30,.61)):
        change = patch(s=s, width=width, rotation=rot, support=support)
        q = quality(changes=change)
        if q and q["joins"][k] < old_joins[k]:
            ranked.append((q["score"],change))
    ranked.sort(key=lambda item:item[0])
    banks.append([p for _,p in ranked[:7]]+[patch(s=s, width=.00060, rotation=.37, support=.52, strength=.48),{}])

optics = {side: {"points": [], "tris": []} for side in (-1,1)}
block = {"points": [], "tris": []}
def append(dst, pts, tris):
    start = len(dst["points"])
    dst["points"].extend(pts)
    dst["tris"].extend(tuple(start+i for i in tr) for tr in tris)

for obj in col_export.all_objects:
    if obj == body or obj.type != "MESH" or obj.hide_render:
        continue
    name = obj.name.lower()
    is_eye = name.startswith("sm_eye")
    if is_eye and any(word in name for word in ("cornea","gloss_shell")):
        continue
    sample = snapshot(obj=obj)
    pts = sample["points"]
    if not pts or max(p.z for p in pts)<1.60 or min(p.z for p in pts)>1.70:
        continue
    if is_eye and not any(word in name for word in ("lid","rim","socket","lash","duct","margin","caruncle","waterline","occlud","tear")):
        for side,dst in optics.items():
            tris = [tr for tr in sample["tris"] if side*sum(pts[i].x for i in tr)>0]
            if tris:
                append(dst=dst,pts=pts,tris=tris)
    else:
        append(dst=block,pts=pts,tris=sample["tris"])
assert all(o["tris"] for o in optics.values())
blocker = tree(sample=block) if block["tris"] else None
focus = Vector((.00001372396946,.008266426623,1.640435379744))
offsets = {"front":(0,-.906681132317,.004317529202), "near_L":(.598409547329,-.670944037914,.008635058403),
           "near_R":(-.598409547329,-.670944037914,.008635058403), "side_L":(.906681132317,0,.004317529202),
           "side_R":(-.906681132317,0,.004317529202)}
pitch = .0001
probes = {}
for name,offset in offsets.items():
    n = Vector(offset).normalized()
    r = Vector((0,0,1)).cross(n).normalized()
    u = n.cross(r)
    origin = focus+Vector(offset)
    for side,o in optics.items():
        if name.startswith("side") and side*n.x < 0:
            continue
        eye = tree(sample=o)
        points = [o["points"][i]-focus for i in {i for tr in o["tris"] for i in tr}]
        lo,hi = ([fn(p.dot(axis) for p in points)/pitch for axis in (r,u)] for fn in (min,max))
        rays = []
        for j in range(math.floor(lo[1]),math.ceil(hi[1])+1):
            row = origin+u*(j*pitch)
            for i in range(math.floor(lo[0]),math.ceil(hi[0])+1):
                start = row+r*(i*pitch)
                hit,_,_,d = eye.ray_cast(start,-n,1.3)
                if hit is not None and (blocker is None or blocker.ray_cast(start,-n,d-.000001)[0] is None):
                    rays.append(((i,j),start,d-.000001))
        probes[f"{name}:{side:+d}"] = {"rays":rays,"direction":-n}

def components(mask):
    pool = set(mask)
    sizes = []
    while pool:
        walk = [pool.pop()]
        for i,j in walk:
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(-1,1),(1,-1),(-1,-1)):
                q = i+dx,j+dy
                if q in pool:
                    pool.remove(q)
                    walk.append(q)
        sizes.append(len(walk))
    return sorted(sizes,reverse=True) or [0]

def exposure(native, reference=None):
    report = {}
    for view,p in probes.items():
        mask = {ij for ij,start,d in p["rays"] if native.ray_cast(start,p["direction"],d)[0] is None}
        sizes = components(mask=mask)
        area = sizes[0]*.01
        report[view] = {"main_mm2":round(area,2),"detached_pixels":sum(sizes[1:]),"components":len(sizes) if sizes[0] else 0}
        if reference:
            b = reference[view]
            ref = b["main_mm2"]
            tol = .55 if view.startswith("side") else .85
            if sum(sizes[1:])>b["detached_pixels"] or abs(area-ref)>tol or (view.startswith("front") and not min(ref,168)-1e-6 <= area <= max(ref,175)+1e-6):
                return None
    return report

aperture0 = exposure(native=skin)
def new_key(name):
    k = body.shape_key_add(name=name,from_mix=False)
    k.relative_key = keys.reference_key
    for i,v in enumerate(k.relative_key.data):
        k.data[i].co = v.co
    k.value = 1.0
    return k

def apply(key, change, previous):
    parent = key.relative_key.data
    for i in previous | change.keys():
        key.data[i].co = parent[i].co + inverse @ (change[i]-P[i]) if i in change else parent[i].co
    update()
    return set(change)

def mouth(chisel):
    d = {}
    for i,p in enumerate(P):
        x,y,z = abs(p.x),p.y,p.z
        lip = .00148*band(x,-.004,0,.004,.016)*band(z,1.5831,1.5865,1.5885,1.596)*smooth((-.066-y)/.013)
        groove = .00024*(1-smooth(x/.019))*band(z,1.565,1.5688,1.570,1.574)*smooth((-.060-y)/.012)
        cheek = .00052*band(x,.023,.031,.039,.055)*band(z,1.594,1.607,1.619,1.635)*smooth((-.031-y)/.023)
        if lip+groove+cheek > 1e-8:
            d[i] = p+Vector((0,chisel*(lip+groove+cheek),0))
    return d

oral = new_key(name="R78 Rounded labial break and malar plane")
oral_used = apply(key=oral,change=mouth(chisel=1),previous=set())
oral_eval = snapshot(obj=body)
if exposure(native=tree(sample=oral_eval),reference=aperture0) is None:
    oral_used = apply(key=oral,change=mouth(chisel=.73),previous=oral_used)
seam = new_key(name="R78 Tangent aligned attached lid rows")
ranked = []
for parts in product(*banks):
    d = merge(parts=parts)
    q = quality(changes=d)
    if q and q["fold_cost"] < 9 and all(a<=b+.12 for a,b in zip(q["joins"],old_joins)):
        ranked.append((q["score"]+9*len(controls-d.keys()),d))
ranked.sort(key=lambda item:item[0])
used, chosen = set(), {}
attempts = 0
for _,d in ranked:
    if not d or attempts >= 24:
        break
    if crossings(points=[d.get(i,p) for i,p in enumerate(P)])-old_crossings:
        continue
    attempts += 1
    used = apply(key=seam,change=d,previous=used)
    sample = snapshot(obj=body)
    actual = {i:sample["points"][i] for i in d}
    q = quality(changes=actual)
    if q and q["fold_cost"]<9 and exposure(native=tree(sample=sample),reference=aperture0) is not None:
        chosen = d
        break
used = apply(key=seam,change=chosen,previous=used)
final = snapshot(obj=body)
if not chosen and exposure(native=tree(sample=final),reference=aperture0) is None:
    oral.value = 0.0
    update()
    final = snapshot(obj=body)
end = final["points"]
assert final["faces"] == faces == [tuple(p.vertices) for p in mesh.polygons] and uv_state() == uvs
assert inventory == {o.name:o.data.as_pointer() for o in scene.objects if o.type=="MESH"}
assert max(((a-b).length for i,(a,b) in enumerate(zip(P,end)) if i not in used | oral_used),default=0)<.000002
for name,d in stored.items():
    k = keys.key_blocks[name]
    assert k.relative_key.name == d["parent"] and k.value == (0 if name in muted else d["value"]) and buffer(k.data,"co",3)==d["co"]

def profile(native):
    report = {}
    for z in (1.569,1.577,1.582,1.5864,1.587,1.588,1.589,1.593):
        p = native.ray_cast(Vector((0,-.4,z)),Vector((0,1,0)),.5)[0]
        if p is not None:
            report[str(z)] = {"midline_y_mm":round(p.y*1000,3),"oblique_y_mm":{},"side_first_y_mm":{}}
            for name,offset in offsets.items():
                n = Vector(offset).normalized()
                if name.startswith("near"):
                    hit = native.ray_cast(p+n*.8,-n,1.1)[0]
                    report[str(z)]["oblique_y_mm"][name] = round(hit.y*1000,3) if hit is not None else None
                if name.startswith("side"):
                    for j in range(85):
                        q = Vector((0,p.y-.004+j*.0001,z))
                        if native.ray_cast(q+n*.8,-n,1.15)[0] is not None:
                            report[str(z)]["side_first_y_mm"][name] = round(q.y*1000,3)
                            break
    return report

end_tree = tree(sample=final)
LANDMARKS = {f"lid_control_{i}":tuple(end[i]) for i in sorted(controls)}
print("TARIN_R78",json.dumps({"aperture_base":aperture0,"aperture_final":exposure(native=end_tree),
    "seams":{s["name"]:{"before_deg":old,"after_deg":angle(normals={f:normal(fi=f,changes={i:end[i] for i in faces[f]}) for f in s["fan"]},fan=s["fan"]),
    "controls":{str(i):{"before_m":tuple(P[i]),"after_m":tuple(end[i]),"width_mm":1000*(end[i]-s["origin"]).dot(s["across"]),
    "depth_mm":1000*(end[i]-s["origin"]).dot(s["depth"])} for i in s["controls"]}} for s,old in zip(specs,old_joins)},
    "profile_base":profile(native=skin),"profile_final":profile(native=end_tree),"native_trials":attempts,
    "outside_face_delta_mm":1000*max(((a-b).length for a,b in zip(before["points"],end) if a.z<1.53 or a.y>-.022),default=0)}))