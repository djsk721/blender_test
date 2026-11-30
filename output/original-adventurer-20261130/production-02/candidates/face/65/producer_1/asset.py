from array import array
from hashlib import sha256
from heapq import heappop, heappush
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

body = bpy.data.objects["SM_BaseBody"]
inventory = sorted(o.name for o in scene.objects)
active = body.active_shape_key_index
bpy.context.view_layer.update()
world = body.matrix_world.copy()
inverse = world.inverted_safe().to_3x3()
sides = (-1, 1)
front = Vector((0, 1, 0))

def snapshot(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    try:
        return [ev.matrix_world @ v.co for v in mesh.vertices], [tuple(p.vertices) for p in mesh.polygons]
    finally:
        ev.to_mesh_clear()

def tree(vertices, faces):
    return BVHTree.FromPolygons(vertices, faces, all_triangles=False)

def signature():
    result = {}
    for k in body.data.shape_keys.key_blocks:
        buf = array('f', [0]) * (3 * len(k.data))
        k.data.foreach_get("co", buf)
        result[k.name] = (k.relative_key.name, k.value, k.mute, sha256(buf.tobytes()).hexdigest())
    return result

def topology():
    return tuple(tuple(e.vertices) for e in body.data.edges), tuple(tuple(p.vertices) for p in body.data.polygons)

def unit(t):
    return min(1.0, max(0.0, t))

def ease(t):
    t = unit(t)
    return t*t*(3-2*t)

def cubic(profile, x):
    xs, ys = list(profile), list(profile.values())
    sec = [(b-a)/(v-u) for a,b,u,v in zip(ys,ys[1:],xs,xs[1:])]
    m = [sec[0]] + [2*a*b/(a+b) if a*b > 0 else 0 for a,b in zip(sec,sec[1:])] + [sec[-1]]
    i = next((i for i in range(len(sec)) if x <= xs[i+1]), len(sec)-1)
    h = xs[i+1]-xs[i]
    t = unit((x-xs[i])/h)
    return ys[i]*(1-ease(t))+ys[i+1]*ease(t)+h*t*(1-t)*(m[i]*(1-t)-m[i+1]*t)

keys, topo = signature(), topology()
before, faces = snapshot(obj=body)
skin = tree(vertices=before, faces=faces)
direct = len(before) == len(body.data.vertices) and tuple(faces) == topo[1] and not any(m.show_viewport for m in body.modifiers)
cage = before
if not direct:
    mix = body.shape_key_add(name="TEMP_P02_MixedCage", from_mix=True)
    cage = [world @ v.co for v in mix.data]
    body.shape_key_remove(key=mix)
    body.active_shape_key_index = active
    bpy.context.view_layer.update()

optics, globe = {}, {}
eye_meshes = [snapshot(obj=o) for o in scene.objects if o.type == 'MESH' and o.name.lower().startswith(("sm_eye", "sm_head_eye"))]
for s in sides:
    vv, ff, choices = [], [], []
    for v,f in eye_meshes:
        keep = [p for p in f if all(s*v[i].x > 0 and 1.619 < v[i].z < 1.694 for i in p)]
        if not keep:
            continue
        used = {i for p in keep for i in p}
        span = [max(v[i][j] for i in used)-min(v[i][j] for i in used) for j in range(3)]
        choices.append((span[0]*span[1]*span[2], v, keep))
        ff.extend(tuple(i+len(vv) for i in p) for p in keep)
        vv.extend(v)
    assert ff, f"Missing original ocular surface on {s:+d}"
    _, gv, gf = max(choices, key=lambda row: row[0])
    optics[s], globe[s] = tree(vertices=vv, faces=ff), tree(vertices=gv, faces=gf)

def axial(bvh, p):
    return bvh.ray_cast(Vector((p.x,-.35,p.y)), front, .53)

def depth(s, p):
    hit = axial(bvh=globe[s], p=p)[0]
    return hit.y if hit is not None else None

def exposed(surface, s, origin, direction):
    eye = optics[s].ray_cast(origin, direction, 1.3)[3]
    if eye is None:
        return False
    cover = surface.ray_cast(origin, direction, eye)[3]
    return cover is None or cover > eye+.000001

def visible(surface, s, p):
    return exposed(surface=surface, s=s, origin=Vector((p.x,-.35,p.y)), direction=front)

pitch, count = .00020, 96
centers, rings, normals, guides, links = {}, {}, {}, {}, [[] for p in cage]
for a,b in topo[0]:
    length = (cage[a]-cage[b]).length
    links[a].append((b,length)); links[b].append((a,length))
facial = [i for i,p in enumerate(cage) if .009 < abs(p.x) < .069 and 1.633 < p.z < 1.679 and p.y < -.020]
assert facial
kd = KDTree(len(facial))
for i in facial:
    kd.insert(cage[i], i)
kd.balance()

for s in sides:
    pixels = [Vector((s*(.013+i*pitch),1.641+j*pitch)) for i in range(206) for j in range(125)
              if visible(surface=skin, s=s, p=Vector((s*(.013+i*pitch),1.641+j*pitch)))]
    assert len(pixels) > 300, f"No measured palpebral aperture on {s:+d}"
    center = sum(pixels, Vector((0,0)))/len(pixels)
    centers[s], ring = center, []
    for i in range(count):
        t = math.tau*i/count
        axis = Vector((math.cos(t),math.sin(t)))
        lo, hi = 0., .00045
        while hi < .027 and visible(surface=skin, s=s, p=center+hi*axis):
            lo, hi = hi, hi+.00045
        for j in range(7):
            mid = (lo+hi)*.5
            if visible(surface=skin, s=s, p=center+mid*axis):
                lo = mid
            else:
                hi = mid
        ring.append(center+(lo+hi)*.5*axis)
    ring = [(ring[i-2]+4*ring[i-1]+10*ring[i]+4*ring[(i+1)%count]+ring[(i+2)%count])/20 for i in range(count)]
    rings[s] = ring
    tangents = [(ring[(i+1)%count]-ring[i-1]).normalized() for i in range(count)]
    normals[s] = [Vector((t.y,-t.x)) for t in tangents]
    dist, queue = {}, []
    for p,n in zip(ring,normals[s]):
        for offset in (.00035,.00105,-.00065):
            q = p+n*offset
            hit,_,face,_ = axial(bvh=skin, p=q)
            g = depth(s=s, p=q)
            if hit is None or (offset < 0 and (g is None or abs(hit.y-g) > .0015)):
                continue
            seeds = faces[face] if direct else [i for _,i,_ in kd.find_n(hit, 3)]
            for i in seeds:
                d = (cage[i]-hit).length
                if d < dist.get(i,.015):
                    dist[i] = d
                    heappush(queue,(d,i))
    while queue:
        d,i = heappop(queue)
        if d != dist[i]:
            continue
        for j,length in links[i]:
            nxt = d+length
            if s*cage[j].x > .009 and nxt < dist.get(j,.015):
                dist[j] = nxt
                heappush(queue,(nxt,j))
    guides[s] = dist

lower = {0.:0., .0011:-.0005, .0024:-.00105, .0042:-.00150, .0061:-.00195, .0108:-.00220}
upper = {0.:0., .0017:-.00165, .0040:-.00040, .0062:-.00074, .0090:-.00108}
inside = {-.0045:.0021, -.002:.00104, -.0009:.00038, 0.:-.00020}

def section(s, p):
    r, ns = rings[s], normals[s]
    best = None
    for j,a in enumerate(r):
        k = (j+1)%count
        ab = r[k]-a
        f = unit((p-a).dot(ab)/max(ab.length_squared,1e-16))
        q = a+ab*f
        error = (p-q).length_squared
        if best is None or error < best["error"]:
            best = {"error":error,"foot":q,"normal":ns[j].lerp(ns[k],f).normalized()}
    return best["foot"],best["normal"]

fields = {}
for i in facial:
    p = cage[i]
    s = 1 if p.x > 0 else -1
    path = guides[s].get(i,.016)
    if path >= .0145:
        continue
    uv = Vector((p.x,p.z))
    q,n = section(s=s, p=uv)
    d = (uv-q).dot(n)
    if not -.0045 < d < .0108:
        continue
    hit = axial(bvh=skin, p=uv)[0]
    edge = depth(s=s, p=q)
    if hit is None or edge is None:
        continue
    g = depth(s=s, p=uv)
    f = ease(.5+n.y/.76)
    outer = 1-ease((abs(p.y-hit.y)-.00045)/(.00135 if direct else .0020))
    inner = 1-ease((p.y-(g if g is not None else edge)-.0010)/.0032)
    gate = (inner+(outer-inner)*ease((d+.00065)/.00130))*(1-ease((path-max(d,0)-.0035)/.0038))
    fade = ease((d+.0045)/.0034) if d < 0 else 1-ease((d-(.0061-.0021*f))/(.0047-.0005*f))
    if gate*fade > .0001:
        fields[i] = {"side":s,"uv":uv,"foot":q,"distance":d,"upper":f,"weight":gate*fade,"edge":edge}

name = "P02_PairedPalpebralSections_065"
assert fields and name not in keys and body.data.shape_keys.use_relative
key = body.shape_key_add(name=name, from_mix=False)
key.relative_key = body.data.shape_keys.reference_key
key.value = 1.
base = key.relative_key.data

def apply(gains):
    for i,k in enumerate(key.data):
        delta = Vector((0,0,0))
        if i in fields:
            a = fields[i]; s,d,f,w = a["side"],a["distance"],a["upper"],a["weight"]
            q,p = a["foot"],a["uv"]
            dz = max(-.00090,min(.00090,gains[s]*(q.y-centers[s].y)))*w
            shift = Vector((0,dz))
            g, rim = depth(s=s,p=p+shift), depth(s=s,p=q+shift)
            rim = a["edge"] if rim is None else rim
            if d < 0:
                t = ease(-d/.0016)
                target = rim+(0 if g is None else (g-rim)*t)+cubic(profile=inside,x=d)
            else:
                target = rim-.00020+(1-f)*cubic(profile=lower,x=d)+f*cubic(profile=upper,x=d)
                if g is not None:
                    target = min(target,g-.00017)
            dy = max(-.0033,min(.0033,target-cage[i].y))*w
            delta = inverse @ Vector((0,dy,dz))
        k.co = base[i].co + delta
    bpy.context.view_layer.update()
    v,p = snapshot(obj=body)
    return v,tree(vertices=v,faces=p)

target = Vector((.00001372396946,.008266426623,1.640435379744))
views = {"front":(0,-.906681132317,.004317529202),"quarter_R":(-.598409547329,-.670944037914,.008635058403),"quarter_L":(.598409547329,-.670944037914,.008635058403),"side_R":(-.906681132317,0,.004317529202),"side_L":(.906681132317,0,.004317529202)}
def project(surface, mode):
    off = Vector(views[mode]); cam = target+off; ray = -off.normalized()
    quat = ray.to_track_quat('-Z','Y')
    u,v = quat @ Vector((pitch,0,0)), quat @ Vector((0,pitch,0))
    out = {}
    for s in sides:
        stride = Vector((s*.032,-.057,1.656))-cam
        c = cam+stride*stride.length/stride.dot(ray)
        cols = [sum(exposed(surface=surface,s=s,origin=c+i*u+j*v,direction=ray) for j in range(-70,71)) for i in range(-119,120)]
        out[s] = {"area_mm2":round(sum(cols)*.04,2),"max_open_column_mm":round(max(cols)*.2,2)}
    return out

old_front = project(surface=skin,mode="front")
goal = {s:max(175,min(190,1.11*old_front[s]["area_mm2"])) for s in sides}
gain = {s:.12 for s in sides}
after, fitted = apply(gains=gain)
trial = project(surface=fitted,mode="front")
tuned = {s:max(-.05,min(.23,gain[s]+(goal[s]-trial[s]["area_mm2"])*.005)) for s in sides}
after,fitted = apply(gains=tuned)
new_front = project(surface=fitted,mode="front")
best = {s:min((gain[s],tuned[s]),key=lambda g:abs(goal[s]-(trial if g==gain[s] else new_front)[s]["area_mm2"])) for s in sides}
if best != tuned:
    after,fitted = apply(gains=best)

def contact(surface,s):
    rows = []
    for idx in (0,12,24,36,48,60,72,84):
        q,n = rings[s][idx],normals[s][idx]
        samples = {}
        for mm in (-2.,-.8,.3,1.1,1.75,2.4,4.2,6.1,8.5,10.5):
            p = q+n*(mm*.001); hit = axial(bvh=surface,p=p)[0]; g = depth(s=s,p=p)
            if hit is not None:
                samples[str(mm)] = {"skin_y_mm":round(hit.y*1000,3),"skin_minus_globe_mm":None if g is None else round((hit.y-g)*1000,3)}
        y = lambda d:samples.get(str(d),{}).get("skin_y_mm")
        peak = min((y(d) for d in (1.1,1.75,2.4) if y(d) is not None),default=None)
        rows.append({"sector_deg":idx*360/count,"peak_to_shoulder_mm":None if peak is None or y(4.2) is None else round(y(4.2)-peak,3),"sections":samples})
    return rows

body.active_shape_key_index = active
assert len(after) == len(before) and topology() == topo and sorted(o.name for o in scene.objects) == inventory
assert {n:v for n,v in signature().items() if n != name} == keys
outside = max(((a-b).length for a,b in zip(after,before) if a.z < 1.629 or a.z > 1.683 or abs(a.x) > .073 or a.y > -.016),default=0.)
assert outside < .000015
LANDMARKS = {f"lid_center_{s:+d}":(p.x,depth(s=s,p=p) or -.058,p.y) for s,p in centers.items()}
print(json.dumps({"stage":"P02","edited_controls":len(fields),"existing_keys_preserved":len(keys),"topology_preserved":True,"outside_motion_m":outside,"fixed_optics":{m:{"before":project(surface=skin,mode=m),"after":project(surface=fitted,mode=m)} for m in views},"rim_sections":{str(s):{"before":contact(surface=skin,s=s),"after":contact(surface=fitted,s=s)} for s in sides}}))