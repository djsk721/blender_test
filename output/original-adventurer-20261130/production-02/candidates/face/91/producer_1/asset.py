from collections import defaultdict
from heapq import heappop, heappush
from statistics import median
from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
assert body.vertex_groups.get("ANAT_Head") and body.data.shape_keys
bpy.context.view_layer.update()

def snapshot(*, obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    try:
        mesh.calc_loop_triangles()
        return {"v": [ev.matrix_world @ v.co for v in mesh.vertices],
                "f": [tuple(p.vertices) for p in mesh.polygons],
                "t": [tuple(t.vertices) for t in mesh.loop_triangles]}
    finally:
        ev.to_mesh_clear()

def bvh(*, vertices, faces, triangles=False):
    return BVHTree.FromPolygons(vertices, faces, all_triangles=triangles)

def clamp(*, x, lo=0., hi=1.):
    return min(hi, max(lo, x))

def med_mm(*, data):
    return round(1000 * median(data), 3) if data else None

base = snapshot(obj=body)
V, F, T = base["v"], base["f"], base["t"]
assert len(V) == len(body.data.vertices) and len(F) == len(body.data.polygons)
assert all(f == tuple(p.vertices) for f, p in zip(F, body.data.polygons))
skin0 = bvh(vertices=V, faces=F)
adj = [set() for _ in V]
for e in body.data.edges:
    i, j = e.vertices
    adj[i].add(j)
    adj[j].add(i)

optics = {}
for obj in scene.objects:
    n = obj.name.lower()
    if obj.type == "MESH" and not obj.hide_render and not any(t in n for t in ("lash", "brow", "eyelid", "socket")):
        if n.startswith(("sm_eye", "eye_")) or any(t in n for t in ("sclera", "eyeball", "globe")):
            optics[obj.name] = snapshot(obj=obj)

native = {
    1: {"rim": {973,928,1004,919,972,1038,5385,1098,1034,5386,1097,726,5584,5387,614,970,725,1032},
        "turn": {601,602,603}},
    -1: {"rim": {6532,6487,6478,6278,6531,6597,6724,6281,6593,6725,6656,6279,6856,6167,6529,6591},
         "turn": {6154,6155,6156}}}
eyes = {}
for s in (1, -1):
    shells, ov, of = [], [], []
    for name, m in optics.items():
        ix = {i for i, p in enumerate(m["v"]) if .004 < s*p.x < .090 and 1.615 < p.z < 1.700}
        faces = [f for f in m["f"] if all(i in ix for i in f)]
        if not faces:
            continue
        ids = sorted({i for f in faces for i in f})
        pts = [m["v"][i] for i in ids]
        remap = {i: j for j, i in enumerate(ids)}
        fp = [tuple(remap[i] for i in f) for f in faces]
        of.extend(tuple(len(ov)+i for i in f) for f in fp)
        ov.extend(pts)
        lo = Vector([min(p[k] for p in pts) for k in range(3)])
        hi = Vector([max(p[k] for p in pts) for k in range(3)])
        d = hi-lo
        if d.x > .016 and d.y > .013 and d.z > .013:
            bias = 0.48 if any(t in name.lower() for t in ("cornea", "iris", "pupil")) else 1.
            shells.append({"score": bias*d.x*d.y*d.z, "c": (lo+hi)*.5, "r": d*.5,
                           "p": pts, "f": fp, "name": name})
    assert shells, "Could not identify the paired seated globes"
    e = max(shells, key=lambda q: q["score"])
    e.update({"shell": bvh(vertices=e["p"], faces=e["f"]), "visible": bvh(vertices=ov, faces=of),
              "optics": ov, "side": s})
    eyes[s] = e

def nearest(*, eye, p):
    q, n, _, d = eye["shell"].find_nearest(p)
    if n.dot(q-eye["c"]) < 0.:
        n = -n
    return q, d if (p-q).dot(n) >= 0. else -d

pitch = .00016
views = {"front": 0., "Q+": 38., "Q-": -38., "P+": 90., "P-": -90.}
grids = {}
for s, e in eyes.items():
    for label, degrees in views.items():
        if label.startswith("P") and degrees*s < 0.:
            continue
        a = math.radians(degrees)
        out = Vector((math.sin(a), -math.cos(a), 0.))
        horiz = Vector((-out.y, out.x, 0.))
        origin = e["c"]+out*.35
        nx = math.ceil(max(abs((p-e["c"]).dot(horiz)) for p in e["optics"])/pitch)+2
        nz = math.ceil(max(abs(p.z-e["c"].z) for p in e["optics"])/pitch)+2
        rays = {}
        for i in range(-nx, nx+1):
            o = origin+horiz*(pitch*i)
            for j in range(-nz, nz+1):
                p = o+Vector((0., 0., pitch*j))
                _, _, f, depth = e["visible"].ray_cast(p, -out, .5)
                if f is not None:
                    rays[i,j] = (p, depth)
        grids[s,label] = {"rays": rays, "dir": -out, "origin": origin, "h": horiz}

def measure(*, tree, controls=False):
    result, samples = {}, defaultdict(list)
    for (s, label), grid in grids.items():
        e, rays, direction = eyes[s], grid["rays"], grid["dir"]
        lit, occult, columns = set(), {}, defaultdict(list)
        for ij, (o, depth) in rays.items():
            p, _, f, _ = tree.ray_cast(o, direction, depth-.000006)
            if f is None:
                lit.add(ij)
                columns[ij[0]].append(ij[1])
            else:
                occult[ij] = (p, f)
        near = label == ("Q+" if s == 1 else "Q-")
        name = "near" if near else "far" if label.startswith("Q") else "profile" if label.startswith("P") else label
        dist, roll = defaultdict(list), defaultdict(list)
        unvisited, largest = lit.copy(), 0
        while unvisited:
            todo, count = [unvisited.pop()], 0
            while todo:
                i, j = todo.pop()
                count += 1
                for di, dj in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
                    ij = (i+di,j+dj)
                    if ij in unvisited:
                        unvisited.remove(ij)
                        todo.append(ij)
            largest = max(largest, count)
        for (i,j), (p,f) in occult.items():
            if not any(ij in lit for ij in ((i,j-1),(i,j+1),(i-1,j),(i+1,j))):
                continue
            q, d = nearest(eye=e, p=p)
            x = (p.x-e["c"].x)/e["r"].x
            if abs(d) > .0054 or s*p.x < .008 or abs(p.z-e["c"].z) > .016:
                continue
            col = columns.get(i)
            zmid = .5*(min(col)+max(col)) if col else 0.
            lid = "upper" if j >= zmid else "lower"
            zone = "central" if abs(x) < .52 else "outer" if x*s > 0. else "medial"
            dist[zone+"_"+lid].append(d)
            if controls and (label == "front" or near) and d > .00037:
                samples[s].append({"p": p, "q": q, "d": d, "f": f, "zone": zone, "near": near})
        if label == "front":
            for i,col in columns.items():
                if abs(i*pitch) > .49*e["r"].x or len(col) < 7:
                    continue
                for lid, end, sign in (("upper",max(col),1),("lower",min(col),-1)):
                    hits = [tree.ray_cast(grid["origin"]+grid["h"]*(i*pitch)+Vector((0.,0.,(end+sign*k)*pitch)),
                                          direction,.5)[0] for k in (2,8,21)]
                    if all(p is not None for p in hits):
                        a,b,c = hits
                        roll[lid].append(a.y+(c.y-a.y)*(6/19)-b.y)
        result[f"{'L' if s==1 else 'R'}_{name}"] = {
            "area_mm2": round(len(lit)*(pitch*1000)**2, 3), "island_pixels": len(lit)-largest,
            "gap_mm": {k: med_mm(data=v) for k,v in dist.items()},
            "crest_relief_mm": {k: med_mm(data=v) for k,v in roll.items()}}
    return result, samples

before, samples = measure(tree=skin0, controls=True)
moves, control_report = {}, {}
for s,e in eyes.items():
    c,r = e["c"], e["r"]
    corridor = {i for i,p in enumerate(V) if s*p.x > .008 and abs(p.x-c.x) < r.x+.008
                and abs(p.z-c.z) < .019 and c.y-r.y-.008 < p.y < c.y+.003}
    near = {i: nearest(eye=e, p=V[i]) for i in corridor}
    anchors = {i for i,(q,d) in near.items() if d <= .00023}
    for f in native[s]["turn"]:
        if f < len(F) and all(i in corridor for i in F[f]) and min(abs(near[i][1]) for i in F[f]) < .0011:
            anchors.update(F[f])
    allowed = {i for i in corridor-anchors if near[i][1] < .009}
    hints = {i for f in native[s]["rim"] if f < len(F) for i in F[f] if i in corridor}
    hint_ring = hints | {j for i in hints for j in adj[i] if j in corridor}
    acc, mass, hits = defaultdict(lambda: Vector((0.,0.,0.))), defaultdict(float), defaultdict(int)
    for a in samples[s]:
        f,p,q,d = a["f"],a["p"],a["q"],a["d"]
        face = F[f]
        if not all(i in corridor for i in face) or (hint_ring and not any(i in hint_ring for i in face)):
            continue
        radial = (q-p).normalized()
        if radial.y < .06:
            continue
        aim = {"central": .00091, "outer": .00077, "medial": .00111}[a["zone"]]
        depth = clamp(x=d-aim, hi=.00172)
        dz = .00035 if a["zone"] == "central" else .00044
        delta = Vector((clamp(x=radial.x*depth*.40,lo=-.00042,hi=.00042),
                        depth*(.22+.78*radial.y),clamp(x=radial.z*depth*.40,lo=-dz,hi=dz)))
        if a["zone"] == "medial":
            delta *= .73
        for i in face:
            if i in allowed:
                w = math.exp(-(V[i]-p).length_squared/.0027**2)*(.68 if a["near"] else 1.)
                acc[i] += delta*w
                mass[i] += w
                hits[f] += 1
    seeds = {i: acc[i]/mass[i] for i in acc if mass[i] > .70}
    assert len(seeds) >= 8, "Insufficient verified visible orbital controls"
    geo, queue = dict.fromkeys(seeds,0.), [(0.,i) for i in sorted(seeds)]
    while queue:
        d,i = heappop(queue)
        if d != geo[i]:
            continue
        for j in adj[i] & allowed:
            nd = d+(V[j]-V[i]).length
            if nd < min(.0063,geo.get(j,1.)):
                geo[j] = nd
                heappush(queue,(nd,j))
    zero = Vector((0.,0.,0.))
    links = {i: {j: 1/max(.00075,(V[j]-V[i]).length) for j in adj[i] & corridor} for i in geo}
    field = dict(seeds)
    for _ in range(12):
        next_field = {}
        for i, row in links.items():
            avg = sum((field.get(j,zero)*w for j,w in row.items()), zero)/max(1.,sum(row.values()))
            t = .72+.20*clamp(x=mass.get(i,0.)/8.) if i in seeds else 0.
            next_field[i] = avg.lerp(seeds.get(i,zero),t)
        field = next_field
    for i,d in geo.items():
        t = 1.-clamp(x=d/.0063)
        delta = field[i]*(t*t*(3.-2.*t))
        q, gap = near[i]
        inward = max(0., delta.dot((q-V[i]).normalized()))
        delta *= min(1.,max(0.,gap-.00025)/max(.000001,inward))
        if delta.length > .000008:
            moves[i] = delta
    control_report[str(s)] = {"globe": e["name"], "sampled_polygons": sorted(hits),
                              "direct_vertices": sorted(seeds), "fixed_turn_vertices": sorted(anchors),
                              "support_vertices": sorted(i for i in geo if i not in seeds and i in moves)}

localT = [t for t in T if any(i in moves for i in t)]
padding = set(moves) | {j for i in moves for j in adj[i]}
testT = [t for t in T if any(i in padding for i in t)]

def overlap_sets(*, points):
    tree = bvh(vertices=points, faces=testT, triangles=True)
    self_pairs = {(i,j) for i,j in tree.overlap(tree) if i < j and not set(testT[i]).intersection(testT[j])}
    contact = {(s,i,j) for s,e in eyes.items() for i,j in tree.overlap(e["shell"])}
    return self_pairs, contact

old_self, old_contact = overlap_sets(points=V)
key = body.shape_key_add(name="TV_F091_Connected_Orbital_Rim_Fit", from_mix=False)
key.relative_key = body.data.shape_keys.reference_key
inv = body.matrix_world.to_3x3().inverted()
for i,item in enumerate(key.data):
    item.co = key.relative_key.data[i].co + (inv @ moves[i] if i in moves else Vector((0.,0.,0.)))

trials, best = [], None
for gain in (.70,.85,1.):
    key.value = gain
    bpy.context.view_layer.update()
    P = snapshot(obj=body)["v"]
    outside = max((p-V[i]).length for i,p in enumerate(P) if i not in moves)
    bad = 0
    for i,j,k in localT:
        a = (V[j]-V[i]).cross(V[k]-V[i])
        b = (P[j]-P[i]).cross(P[k]-P[i])
        bad += a.length > 1e-10 and (a.dot(b) <= 0. or b.length < .42*a.length)
    new_self, contact = overlap_sets(points=P)
    readings,_ = measure(tree=bvh(vertices=P,faces=F))
    ok = outside < .0000005 and not bad and not (new_self-old_self) and len({(s,i) for s,i,j in contact}-{(s,i) for s,i,j in old_contact}) <= 1
    gains, penalty = [], 0.
    for name,r0 in before.items():
        r1 = readings[name]
        mode = name.split("_")[1]
        a,b = r0["area_mm2"],r1["area_mm2"]
        floor = {"front":.95,"near":.93,"far":.94,"profile":.80}[mode]
        ok &= b >= floor*a and (mode != "front" or b <= 1.05*a) and r1["island_pixels"] <= r0["island_pixels"]+3
        if mode == "front":
            for lid in ("upper","lower"):
                k = "central_"+lid
                g0,g1 = r0["gap_mm"].get(k),r1["gap_mm"].get(k)
                gains.append(g0-g1 if g0 is not None and g1 is not None else -1.)
                x,y = r0["crest_relief_mm"].get(lid),r1["crest_relief_mm"].get(lid)
                if x is not None and y is not None:
                    penalty += max(0.,x-y-.22)
        if mode == "near":
            for k in ("central_upper","central_lower","outer_upper"):
                if k in r0["gap_mm"] and k in r1["gap_mm"]:
                    penalty += .25*max(0.,r1["gap_mm"][k]-r0["gap_mm"][k])
    score = min(gains)+.30*sum(gains)/len(gains)-.28*penalty if gains else -1.
    record = {"gain":gain,"accepted":bool(ok and min(gains,default=-1.) > .12),"score":round(score,3),
              "outside_mm":outside*1000,"bad_triangles":bad,"new_self_pairs":len(new_self-old_self),
              "new_globe_pairs":len(contact-old_contact),"removed_globe_pairs":len(old_contact-contact),
              "front_gap_reduction_mm":gains,"views":readings}
    trials.append(record)
    if record["accepted"] and (best is None or score > best["score"]):
        best = record
if best is None:
    body.shape_key_remove(key)
else:
    key.value = best["gain"]
bpy.context.view_layer.update()
print(json.dumps({"stage":"F091 orbital pair only","scope":body.name,"stand_off_target_met":bool(best and min(best["front_gap_reduction_mm"]) >= .35),
                  "probe":"Fixed parallel rays, front, mirrored 38-degree quarters and both profiles; not renders",
                  "pitch_mm":pitch*1000,"source_triangles":sum(len(p.vertices)-2 for p in body.data.polygons),
                  "evaluated_triangles":len(T),"controls":control_report,"before":before,"trials":trials,
                  "selected_gain":best["gain"] if best else None,"visual_review":"pending harness renders"}))