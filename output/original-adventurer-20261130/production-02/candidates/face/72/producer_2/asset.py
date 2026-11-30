from collections import defaultdict
from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
keys = body.data.shape_keys
assert keys and keys.use_relative and len(keys.key_blocks) == 19
assert len(body.data.vertices) == 11896 and body.vertex_groups.get("ANAT_Head")
assert not body.show_only_shape_key
inventory = {o.name: o.as_pointer() for o in scene.objects if o.type == "MESH"}
prior_keys = {k.name: k.value for k in keys.key_blocks}
active_index = body.active_shape_key_index
matrix = body.matrix_world.copy()

def sample(obj):
    dg = bpy.context.evaluated_depsgraph_get()
    ob = obj.evaluated_get(dg)
    mesh = ob.to_mesh()
    try:
        mesh.calc_loop_triangles()
        return ([ob.matrix_world @ v.co for v in mesh.vertices],
                [tuple(f.vertices) for f in mesh.polygons],
                [tuple(t.vertices) for t in mesh.loop_triangles])
    finally:
        ob.to_mesh_clear()

def edges(loop):
    return [tuple(sorted((a, b))) for a, b in zip(loop, loop[1:] + loop[:1])]

bpy.context.view_layer.update()
src, faces, tris = sample(obj=body)
assert len(src) == 11896 and faces == [tuple(f.vertices) for f in body.data.polygons]
edge_faces, vertex_faces, adj = defaultdict(dict), defaultdict(set), defaultdict(set)
for fi, loop in enumerate(faces):
    assert len(set(loop)) == len(loop)
    for a, b in zip(loop, loop[1:] + loop[:1]):
        edge_faces[tuple(sorted((a, b)))][fi] = a < b
        adj[a].add(b)
        adj[b].add(a)
        vertex_faces[a].add(fi)
assert set(edge_faces) == {tuple(sorted(e.vertices)) for e in body.data.edges}
assert all(len(uses) == 2 and sum(uses.values()) == 1 for uses in edge_faces.values())

raw = {
"L": """10073 10084 6027 6797 9942,11541 -.020164 -.810569 .585296 -.539936 .501535 .675968 3.56038 3.99248
10084 10085 6027 6794 11541 .680218 .368721 .633521 -.725165 .464612 .508204 2.26097 16.57685
10085 10096 6014 6777 11828 -.140006 -.822123 .551826 -.725165 .464612 .508204 2.37545 9.11249
10096 10097 6014 6776 11828,11825 .431025 .144504 .890694 -.878526 .292484 .377684 2.64330 13.80271
10097 10098 6012 6767 11825 .435498 .097885 .894852 -.898791 .102688 .426182 2.91863 16.70369
10098 10109 6000 6728 11817,11813 -.019074 -.980418 .196004 -.898791 .102688 .426182 2.26452 11.95757
10109 10117 5989 6723 11508,8874 -.096876 -.995002 .024194 -.983596 .099425 .150513 2.23240 12.06289
10117 10128 5979 7364 9470 -.097341 -.980836 -.168776 -.982770 .121501 -.139289 2.15726 12.40950
10128 10139 5969 7357 11649,8808 .055948 -.793915 -.605450 -.921128 .192920 -.338091 1.54684 16.36126
10138 10139 5961 7349 8808 .386806 .356244 -.850571 -.921128 .192920 -.338091 3.25581 10.47497
10137 10138 5963 7347 8808 .431968 .335168 -.837297 -.868355 .405366 -.285724 2.71703 10.86680
10137 10148 5963 7329 11638,11631 -.227428 -.500884 -.835100 -.755365 .631965 -.173333 1.71261 9.01291
10148 10159 5953 7278 11624 -.410181 -.061141 -.909953 -.548942 .813321 .192799 1.56568 28.40699
10159 10170 5934 7276 11624,11619 -.292813 .386230 -.874693 -.247274 .853081 .459465 1.97355 55.69922
9968 10170 6133 7274 11619,11612 .109213 .466453 -.877778 -.175655 .878219 .444833 2.20841 50.92584
9968 9978 6125 7267 11612,11609 .532539 .181535 -.826709 .146180 .942326 .301087 1.97940 19.35927
9978 9979 6125 7265 11609 -.597883 .457222 -.658395 .417286 .878829 .231368 2.89631 10.41562
9979 9989 6116 7257 11895 .661042 -.118825 -.740881 .417286 .878829 .231368 1.47178 38.55340
9989 9990 6116 7255 11895,8765 -.220774 .188137 -.957007 .820709 .565988 -.078064 3.02473 11.20864
9990 10000 6106 7247 11889,11595 .409581 -.678085 -.610282 .820709 .565988 -.078064 1.76988 17.81491
10000 10001 6106 7245 11595 -.141260 .037974 -.989244 .939480 .320199 -.121862 3.04335 7.86831
10001 10011 6097 6984 11874 .305453 -.943921 -.125345 .939480 .320199 -.121862 2.20628 12.71352
10011 10012 6097 6983 11874 .153899 .066903 -.985819 .983114 .089598 .159557 3.03064 17.48967
10012 10023 6088 6906 11568 .099872 -.993334 -.057564 .983114 .089598 .159557 2.25303 12.37988
10022 10023 6081 6904 11568,11564 -.150342 -.101617 .983398 .983114 .089598 .159557 3.02966 17.95
10021 10022 6082 6865 11564 -.158740 -.070215 .984821 .937082 .303414 .172678 3.03384 18.15350
10020 10021 6084 6864 11564 -.180239 -.046187 .982538 .833624 .523031 .177509 2.88560 17.05509
10020 10031 6084 6856 9954 .627823 -.752639 .198427 .637833 .643587 .423043 2.21134 11.65026
10030 10031 6065 6854 9954,11846 -.489352 -.085502 .867885 .637833 .643587 .423043 2.58102 13.68666
10030 10041 6065 6805 11552 .494040 -.777914 .388297 .494503 .618746 .610427 2.60043 2.37677
10041 10052 6055 6801 10822 .398402 -.764660 .506528 .257762 .623333 .738251 2.75170 7.51596
10051 10052 6047 6800 10822,9947 -.926580 -.057109 .371736 .257762 .623333 .738251 2.17922 8.97929
10051 10062 6047 6799 9947,11546 .091744 -.807605 .582543 .029916 .586982 .809048 4.28579 5.18406
10062 10073 6037 6798 11546,9942 -.006906 -.802561 .596530 -.260173 .577442 .773868 4.04100 5.90714""",
"R": """8720 8731 7299 12096 11474,11470 .023090 -.811181 .584339 .541661 .501421 .674671 3.55495 4.18849
8731 8732 7299 12095 11474 -.679192 .369335 .634264 .725790 .466559 .505521 2.26046 16.66771
8732 8743 7286 12094 10749,11474 .141807 -.820547 .553709 .725790 .466559 .505521 2.37745 9.02667
8743 8744 7286 12092 11480 -.430990 .146567 .890374 .877974 .295939 .376273 2.64215 13.69970
8744 8745 7284 12091 11480 -.434970 .099157 .894969 .898939 .105279 .425235 2.91822 16.66899
8745 8756 7272 12090 10754,11480 .020739 -.979832 .198743 .898939 .105279 .425235 2.26392 11.96532
8756 8767 7261 12087 11782,11779 .098479 -.994785 .026541 .983434 .101365 .150278 2.23305 12.06263
8767 8778 7251 12148 8882,11795 .099108 -.981214 -.165515 .982486 .122868 -.140091 2.16025 12.41673
8778 8789 7241 12142 9568 -.054768 -.795879 -.602974 .920586 .193612 -.339169 1.55044 16.34159
8788 8789 7233 12139 8933,9580 -.387871 .351905 -.851891 .920586 .193612 -.339169 3.24760 10.48770
8787 8788 7235 12138 8933 -.432027 .330795 -.839004 .867931 .405280 -.287132 2.71749 10.85429
8787 8798 7235 12137 11072,8933 .229788 -.504830 -.832072 .752589 .634262 -.176978 1.73132 9.06802
8798 8809 7225 12135 10223 .398252 -.074963 -.914208 .551500 .815967 .173339 1.57857 26.62802
8809 8820 7206 12133 10229 .298759 .366188 -.881277 .267610 .854256 .445682 1.95645 54.96102
8615 8820 7405 12131 11253 -.124301 .467157 -.875393 .160548 .880079 .446861 2.21751 51.39984
8615 8625 7397 12130 10529,11253 -.525725 .163337 -.834826 -.151798 .947627 .281000 1.98075 18.02838
8625 8626 7397 12129 10244,10529 .599108 .454120 -.659427 -.418921 .879658 .225183 2.89021 9.97366
8626 8636 7388 12128 10244 -.658840 -.123810 -.742025 -.418921 .879658 .225183 1.47199 38.41376
8636 8637 7388 12126 10248 .223666 .184622 -.957020 -.821123 .564689 -.082969 3.02453 11.06758
8637 8647 7378 12125 10254,10248 -.408604 -.683097 -.605327 -.821123 .564689 -.082969 1.77457 17.74095
8647 8648 7378 12122 10268 .143369 .040748 -.988830 -.939802 .318766 -.123125 3.03714 7.95108
8648 8658 7369 12121 10268 -.304719 -.944825 -.120219 -.939802 .318766 -.123125 2.21034 12.68780
8658 8669 7361 12116 11390 -.311278 -.949935 -.027021 -.937495 .302298 .172395 2.22630 12.55478
8668 8669 7354 12110 11409 .159113 -.068227 .984901 -.937495 .302298 .172395 3.03293 18.17851
8667 8668 7356 12109 11707,11409 .181198 -.044458 .982442 -.833986 .522470 .177460 2.88026 17.02819
8667 8678 7356 12108 11707 -.629466 -.750581 .201001 -.637426 .646732 .418839 2.20914 11.84666
8677 8678 7337 12104 11726 .488119 -.081657 .868949 -.637426 .646732 .418839 2.57674 13.90510
8677 8688 7337 12103 9185,11726 -.494477 -.776979 .389611 -.494876 .620164 .608683 2.59162 2.39237
8688 8699 7327 12101 11737 -.397064 -.764331 .508073 -.257731 .624165 .737558 2.75160 7.45588
8698 8699 7319 12099 11745 .927163 -.055071 .370590 -.257731 .624165 .737558 2.18061 8.98782
8698 8709 7319 12098 11753,11745 -.091326 -.808362 .581559 -.025523 .585707 .810121 4.25947 5.49451
8709 8720 7309 12097 11470,11753 .008822 -.802295 .596862 .257587 .578565 .773893 4.02169 5.84459"""
}
outer = {
    "L": dict(loop=(10342,11291,10776,10363,10359,10410,10382,10774,10409,10362,10748,10329,10384,10385,10386,10316,10389,10518,10388,11258,10472,11250,10299,10300,10537,11078,11076,11077,11095,10318,10521,10461),
              old=(628,5441,1140,1140,1139,1077,1077,850,913,1041,1040,1039,1039,5475,5391,5590,5591,5635,669,5678,5731,682,713,717,717,714,714,719,719,5458,5458,1143)),
    "R": dict(loop=(8987,9938,9421,9008,9004,9055,9027,9419,9054,9007,9393,8974,9029,9030,9031,8961,9034,9163,9033,9905,9117,9897,8944,8945,9182,9723,9721,9722,9740,8963,9166,9106),
              old=(6181,6779,6699,6699,6698,6636,6636,6403,6472,6600,6599,6598,6598,6813,6729,6862,6863,6907,6222,6950,7003,6235,6266,6270,6270,6267,6267,6272,6272,6796,6796,6702))
}
must = {(8787,8788):8933,(8731,8732):11474,(10084,10085):11541,(10137,10138):8808,(10138,10139):8808}

def normal(points, fi):
    a, *rest = faces[fi]
    return sum(((points[b]-points[a]).cross(points[c]-points[a]) for b,c in zip(rest,rest[1:])), Vector()).normalized()

def angle(points, edge, old, new):
    axis = (points[edge[1]]-points[edge[0]]).normalized()
    if not edge_faces[edge][old]:
        axis.negate()
    a,b = normal(points=points, fi=old),normal(points=points, fi=new)
    return math.copysign(math.degrees(a.angle(b, math.pi)), axis.dot(a.cross(b)))

def span(points, v, frame):
    return (points[v]-frame["mid"]).dot(frame["inward"])

seams, outside, protected = {}, set(), set()
for side, text in raw.items():
    for row in text.splitlines():
        fields = row.split()
        i,j,old,new = map(int,fields[:4])
        edge = tuple(sorted((i,j)))
        points = sorted(map(int, fields[4].split(",")))
        assert set(edge_faces[edge]) == {old,new} and set(points) == set(faces[new])-set(edge)
        axis = (src[j]-src[i]).normalized()
        d = Vector(tuple(map(float,fields[5:8])))
        d = (d-axis*d.dot(axis)).normalized()
        n = axis.cross(d).normalized()
        if n.dot(Vector(tuple(map(float,fields[8:11])))) < 0:
            n.negate()
        seams[edge] = dict(side=side,old=old,new=new,points=points,mid=(src[i]+src[j])*0.5,inward=d,normal=n,
                           width=float(fields[11])*0.001,reference_angle=float(fields[12]),
                           angle=angle(points=src,edge=edge,old=old,new=new))
        protected.update(faces[old])
    for edge,old in zip(edges(loop=outer[side]["loop"]),outer[side]["old"],strict=True):
        assert old in edge_faces[edge]
        outside.add(edge)
        protected.update(v for fi in edge_faces[edge] for v in faces[fi])
assert not outside.intersection(seams) and len(outside | set(seams)) == 130
bad = {e for e,s in seams.items() if abs(s["angle"]) > 100 and min(span(src,v,s) for v in s["points"]) < .00025} | set(must)
assert all(v in seams[e]["points"] and span(src,v,seams[e]) < 0 for e,v in must.items())
core = {v for e in bad for v in seams[e]["points"] if v not in protected}
assert set(must.values()) <= core
ring1 = set().union(*(adj[v] for v in core)) - protected - core
ring2 = set().union(*(adj[v] for v in ring1)) - protected - core - ring1
zone = sorted(core | ring1 | ring2)
zone_set = set(zone)
neighbors = {e for v in zone for fi in vertex_faces[v] for e in edges(loop=faces[fi])} - set(seams) - outside

def internal(points,e):
    a,b = edge_faces[e]
    return abs(angle(points=points,edge=e,old=a,new=b))

baseline = {e:internal(src,e) for e in neighbors}

def project(aim, planes, radius):
    if not planes:
        return aim if aim.length <= radius else aim.normalized()*radius
    x, debt = aim.copy(), [Vector() for _ in range(len(planes)+1)]
    for _ in range(48):
        for i,(n,b) in enumerate(planes):
            p = x+debt[i]
            x = p+n*max(0.0,b-n.dot(p))
            debt[i] = p-x
        p = x+debt[-1]
        x = p if p.length <= radius else p.normalized()*radius
        debt[-1] = p-x
    return x

def trial(fraction, cone, smooth, limit):
    constraints = defaultdict(list)
    for e,s in seams.items():
        d,n,m = s["inward"],s["normal"],s["mid"]
        for v in s["points"]:
            if v not in zone_set:
                continue
            w = span(src,v,s)
            floor = max(.00044,s["width"]*fraction) if e in bad else min(w,max(.00010,w-.00010))
            constraints[v].append((d,floor-w))
            if e in bad:
                for sign in (-1,1):
                    q = (cone*d+sign*n).normalized()
                    constraints[v].append((q,-q.dot(src[v]-m)))
    shifts = {v:Vector() for v in zone}
    for _ in range(22):
        result = {}
        for v in zone:
            aim = sum((shifts[u] for u in adj[v] if u in shifts),Vector())*(smooth/len(adj[v]))
            cap = limit if v in core else (.00058 if v in ring1 else .00025)
            result[v] = project(aim=aim,planes=constraints[v],radius=cap)
        shifts = result
    if any(n.dot(shifts[v]) < b-.000025 for v in zone for n,b in constraints[v]):
        return None
    p = src.copy()
    for v in zone:
        p[v] = src[v]+shifts[v]
    for e in bad:
        s = seams[e]
        if min(span(p,v,s) for v in s["points"]) <= .00040:
            return None
        if abs(angle(points=p,edge=e,old=s["old"],new=s["new"])) >= min(99,abs(s["angle"])-7):
            return None
    penalty = sum(max(0,internal(p,e)-max(55,a+6))**2 for e,a in baseline.items())
    return dict(cost=penalty+1e7*sum(d.length_squared for d in shifts.values()),points=p)

optics = {side:dict(points=[],triangles=[]) for side in raw}
for ob in scene.objects:
    name = ob.name.lower()
    if ob.type != "MESH" or not name.startswith("sm_eye") or any(t in name for t in ("lid","rim","lash","socket","cuff","tear","canth","brow","waterline")):
        continue
    p,_,t = sample(obj=ob)
    for side,data in optics.items():
        sign = 1 if side == "L" else -1
        used = [f for f in t if sign*sum(p[i].x for i in f)>0]
        ids = sorted({i for f in used for i in f})
        remap = {i:len(data["points"])+k for k,i in enumerate(ids)}
        data["points"].extend(p[i] for i in ids)
        data["triangles"].extend(tuple(remap[i] for i in f) for f in used)
target = Vector((.00001372396946,.008266426623,1.640435379744))
views = dict(front=(0,-.906681132317,.004317529202),quarter_L=(.598409547329,-.670944037914,.008635058403),
             quarter_R=(-.598409547329,-.670944037914,.008635058403),side_L=(.906681132317,0,.004317529202),
             side_R=(-.906681132317,0,.004317529202))
pitch, rays = .00020, {}
for side,data in optics.items():
    p = data["points"]
    assert p and max(v.z for v in p)-min(v.z for v in p)<.075
    tree = BVHTree.FromPolygons(p,data["triangles"],all_triangles=True)
    center = Vector(tuple((max(v[k] for v in p)+min(v[k] for v in p))/2 for k in range(3)))
    for view,offset in views.items():
        camera = target+Vector(offset)
        f = (target-camera).normalized()
        r = f.cross(Vector((0,0,1))).normalized()
        u = r.cross(f)
        depth = (center-camera).dot(f)
        uv = [(q-camera)*(depth/(q-camera).dot(f))-(center-camera) for q in p]
        bounds = [[v.dot(axis)/pitch for v in uv] for axis in (r,u)]
        samples = []
        for i in range(math.floor(min(bounds[0])),math.ceil(max(bounds[0]))+1):
            for j in range(math.floor(min(bounds[1])),math.ceil(max(bounds[1]))+1):
                ray = (center+r*(i*pitch)+u*(j*pitch)-camera).normalized()
                _,_,hit,dist = tree.ray_cast(camera,ray,depth+.09)
                if hit is not None:
                    samples.append(((i,j),ray,dist))
        rays[side,view] = dict(camera=camera,samples=samples)

def exposure(points, triangles):
    tree = BVHTree.FromPolygons(points,triangles,all_triangles=True)
    masks, contacts = {},{}
    for k,data in rays.items():
        masks[k],contacts[k] = set(),set()
        for ij,ray,dist in data["samples"]:
            _,_,hit,t = tree.ray_cast(data["camera"],ray,dist+.00012)
            if hit is None or t >= dist-.000003:
                masks[k].add(ij)
            if hit is not None and abs(t-dist)<.00012:
                contacts[k].add(ij)
    return masks,contacts

def width(mask):
    return max((i for i,_ in mask),default=0)-min((i for i,_ in mask),default=0)+bool(mask)

start,touch = exposure(points=src,triangles=tris)
assert all(len(start[s,"front"])>1500 for s in raw)

def optics_ok(end, contacts):
    return all(abs(len(end[k])-len(a))<=max(20,len(a)*.045) and len(end[k]^a)<=max(30,len(a)*.085)
               and abs(width(end[k])-width(a))<=3 and len(contacts[k]-touch[k])<=max(18,len(a)*.018)
               for k,a in start.items())

trials = [trial(fraction=f,cone=c,smooth=s,limit=l) for f,c,s,l in
          ((.44,1.2,.72,.003),(.38,1.45,.52,.003),(.31,1.65,.66,.0028),(.24,1.9,.46,.0027),(.24,2.25,.32,.0032),
           (.29,1.1,.35,.0036),(.20,1.5,.22,.0036),(.18,2.6,.65,.0036),(.20,.80,.50,.0038),
           (.18,1.9,0,.0034),(.27,2.15,.12,.0038),(.18,3,.38,.0038))]
chosen = next((t["points"] for t in sorted(filter(None,trials),key=lambda t:t["cost"])
               if optics_ok(*exposure(points=t["points"],triangles=tris))),None)
assert chosen is not None, "No bounded native-stencil repair passed the geometry and optics checks."

name = "Face_Orbital_NativeReturn"
assert not keys.key_blocks.get(name)
key = body.shape_key_add(name=name,from_mix=False)
try:
    key.relative_key = keys.key_blocks[0]
    inv = matrix.to_3x3().inverted()
    for i,v in enumerate(key.data):
        v.co = key.relative_key.data[i].co + (inv @ (chosen[i]-src[i]) if i in zone_set else Vector())
    key.value = 1.0
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()
    final,final_faces,final_tris = sample(obj=body)
    assert final_faces == faces and len(final) == len(src) and len(keys.key_blocks) == 20
    assert all(keys.key_blocks[n].value == v for n,v in prior_keys.items())
    assert max((p-q).length for p,q in zip(final,chosen)) < .000002
    fixed = max((final[i]-src[i]).length for i in range(len(src)) if i not in zone_set)
    assert fixed < .0000005 and max((final[i]-src[i]).length for i in core) > .0003
    assert all((final[b]-final[a]).cross(final[c]-final[a]).length > 2e-13 for a,b,c in final_tris)
    end,contacts = exposure(points=final,triangles=final_tris)
    assert optics_ok(end,contacts)
    report = {}
    for e in sorted(bad):
        s = seams[e]
        a = angle(points=final,edge=e,old=s["old"],new=s["new"])
        w = [span(final,v,s) for v in s["points"]]
        assert min(w) > .00039 and abs(a) < 99
        local = {k for v in s["points"] for fi in vertex_faces[v] for k in edges(loop=faces[fi])} & neighbors
        report[str(e)] = dict(side=s["side"],points=s["points"],original_width_mm=s["width"]*1000,
            original_angle_deg=s["reference_angle"],width_mm_before=[span(src,v,s)*1000 for v in s["points"]],
            width_mm_after=[x*1000 for x in w],depth_mm_before=[(src[v]-s["mid"]).dot(s["normal"])*1000 for v in s["points"]],
            depth_mm_after=[(final[v]-s["mid"]).dot(s["normal"])*1000 for v in s["points"]],
            signed_deg_before=s["angle"],signed_deg_after=a,magnitude_deg_before=abs(s["angle"]),magnitude_deg_after=abs(a),
            adjoining_deg={str(k):[baseline[k],internal(final,k)] for k in sorted(local)})
    assert inventory == {o.name:o.as_pointer() for o in scene.objects if o.type=="MESH"}
    print(json.dumps(dict(stage="orbital junction",vertices=len(final),preserved_keys=19,verified_seams=130,
        watertight=True,inconsistent_winding=0,degenerate_triangles=0,fixed_region_max_m=fixed,seam_repairs=report,
        optics={f"{s}_{v}":dict(area_mm2=[len(start[s,v])*.04,len(end[s,v])*.04],
                horizontal_span_mm=[width(start[s,v])*.2,width(end[s,v])*.2],
                near_coincident_rays=[len(touch[s,v]),len(contacts[s,v])]) for s,v in rays})))
except Exception:
    body.shape_key_remove(key)
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()
    raise