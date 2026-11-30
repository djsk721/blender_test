from collections import Counter
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform, delaunay_2d_cdt
from math import sin, cos, pi, exp, degrees

o = bpy.data.objects["SM_BaseBody"]
m = o.data
assert len(m.vertices) == 12502 and len(m.polygons) == 12500 and o.mode == "OBJECT"
I = o.matrix_world.inverted()
def snapshot(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    try:
        me.calc_loop_triangles()
        return dict(p=[ev.matrix_world @ v.co for v in me.vertices], t=[tuple(t.vertices) for t in me.loop_triangles],
                    l=[tuple(t.loops) for t in me.loop_triangles], f=[t.polygon_index for t in me.loop_triangles])
    finally: ev.to_mesh_clear()
def aligned(snap):
    return len(snap["p"]) == len(m.vertices) and len(snap["t"]) == sum(len(f.vertices)-2 for f in m.polygons) and all(
        l < len(m.loops) and m.loops[l].vertex_index == v for t,ll in zip(snap["t"],snap["l"]) for v,l in zip(t,ll))
old = snapshot(obj=o)
assert aligned(snap=old)
P = old["p"]
skin = BVHTree.FromPolygons(P,old["t"],all_triangles=True)
eyes = [snapshot(obj=a) for a in col_export.all_objects if a.type == "MESH" and a.name.lower().startswith("sm_eye") and not any(w in a.name.lower() for w in ("lid","lash","socket"))]
optics = {}
for s in (1,-1):
    gp,gt = [],[]
    for a in eyes:
        off = len(gp); gp.extend(a["p"])
        gt.extend(tuple(off+i for i in t) for t in a["t"] if all(s*a["p"][i].x>0 for i in t))
    assert gt, "Missing preserved optical geometry"
    vp = [gp[i] for i in {i for t in gt for i in t}]
    optics[s] = dict(tree=BVHTree.FromPolygons(gp,gt,all_triangles=True),center=Vector(tuple((min(p[k] for p in vp)+max(p[k] for p in vp))/2 for k in range(3))))
eye_cut = "307,311-312,318,321-322,325-326,343,346,350,352,369,376,382-384,426,529-539,541-557,559,561-569,571-573,576-583,585-587,597-603,615,620-645,647-676,681-686,737,740-743,748,750,1271-1440,1823-1827,1829-1833,1837-1842,1845-1848,1851-1966"
mouth_cut = "204-206,208,214-218,220-231,233-240,246-254,259,272-280,289-293,296-297,302-303,389,392-393,397,399,401,407,416-421,470,479,481,646,688-701,734,736,738,1484-1690,1702-1717,1728-1822"
def indices(text, offset=0):
    return {i+offset for r in text.split(",") for a in [list(map(int,r.split("-")))] for i in range(a[0],a[-1]+1)}
specs = [
    dict(name="left_orbit",side=1,cut=indices(text=eye_cut),rim=[363,381,812,817,591,679,687,704,692,684,702,706,683,695,605,589,590,374,431,376,442,372,380,720,1915,367,418,409,1927,365,368,399,364,629,481,613,600,593,615,594,370,710]),
    dict(name="right_orbit",side=-1,cut=indices(text=eye_cut,offset=6250),rim=[6692,6710,7103,7108,6920,7008,7016,7033,7021,7013,7031,7035,7012,7024,6934,6918,6919,6703,6760,6705,6771,6701,6709,7049,8129,6696,6747,6738,8140,6694,6697,6728,6693,6958,6810,6942,6929,6922,6944,6923,6699,7039]),
    dict(name="mouth_chin",side=0,cut=indices(text=mouth_cut)|indices(text=mouth_cut,offset=6250),rim=[226,455,457,449,451,447,454,798,6783,6776,6780,6778,6786,6784,6555,6794,6788,6587,6588,6642,6882,6879,6876,6561,6624,6797,6791,799,462,468,295,232,547,550,553,313,259,258,459,465])]
def edges(q): return zip(q,q[1:]+q[:1])
def edge(a,b): return (min(a,b),max(a,b))
def cross(a,b,c): return (b-a).cross(c-a)
def area(q): return sum(a.cross(b) for a,b in edges(q))
def inside(p,q):
    return sum((a.y>p.y)!=(b.y>p.y) and p.x<a.x+(b.x-a.x)*(p.y-a.y)/(b.y-a.y) for a,b in edges(q))%2==1
def intersect(a,b,c,d): return cross(a,b,c)*cross(a,b,d)<0 and cross(c,d,a)*cross(c,d,b)<0
def simple(q): return not any(intersect(a,b,c,d) for i,(a,b) in enumerate(edges(q)) for j,(c,d) in enumerate(edges(q)) if 1<j-i<len(q)-1)
def nested(a,b): return all(inside(p,b) for p in a) and not any(intersect(p,q,r,t) for p,q in edges(a) for r,t in edges(b))
def near(p,q):
    rows = []
    for i,(a,b) in enumerate(edges(q)):
        d = b-a; u = max(0.,min(1.,(p-a).dot(d)/d.length_squared)); v = a+d*u
        rows.append(dict(dist=(p-v).length,i=i,u=u,p=v))
    return min(rows,key=lambda r:r["dist"])
def ramp(t):
    t = min(1.,max(0.,t)); return t*t*(3-2*t)
def cdt(q,rings,hole=None):
    xy,_,fs,src,_,_ = delaunay_2d_cdt(q,[e for r in rings for e in edges(r)],[],0,1e-9)
    assert len(xy)==len(q) and all(len(v)==1 for v in src)
    outer = [q[i] for i in rings[0]]
    for f in fs:
        c = sum((xy[i] for i in f),Vector((0.,0.)))/3
        if inside(c,outer) and (hole is None or not inside(c,hole)):
            t = [src[i][0] for i in f]
            yield t if area([q[i] for i in t])>0 else t[::-1]
def normal(f,p):
    a = p[f[0]]
    return sum(((p[b]-a).cross(p[c]-a) for b,c in zip(f[1:],f[2:])),Vector((0.,0.,0.))).normalized()
faces = [list(f.vertices) for f in m.polygons]
uses = {}
for j,f in enumerate(faces):
    for a,b in edges(f): uses.setdefault(edge(a,b),[]).append((j,a,b))
assert all(len(v)==2 and v[0][1:]==v[1][1:][::-1] for v in uses.values())
cut_all = set.union(*(d["cut"] for d in specs))
assert len(cut_all)==sum(len(d["cut"]) for d in specs)
N = [normal(f,P) for f in faces]; raw = [v.co.copy() for v in m.vertices]
key_coords = {k.name:[p.co.copy() for p in k.data] for k in m.shape_keys.key_blocks} if m.shape_keys else {}
bm = bmesh.new(); bm.from_mesh(m)
V,F = list(bm.verts),list(bm.faces)
uv,weights = list(bm.loops.layers.uv.values()),bm.verts.layers.deform.active
slots = {v:i for i,v in enumerate(V)}
records,plans,LANDMARKS = [],{},{}

def patch(d):
    s,cut,rim = d["side"],d["cut"],d["rim"][:]
    assert len(cut)==(453 if s else 818)
    pocket = Counter(edge(a,b) for j in cut for a,b in edges(faces[j]))
    assert {e for e,k in pocket.items() if k==1}=={edge(a,b) for a,b in edges(rim)}
    src = {(a,b):j for j in cut for a,b in edges(faces[j]) if pocket[edge(a,b)]==1}
    if tuple(rim[:2]) not in src: rim.reverse()
    assert all(e in src for e in edges(rim))
    adj = [next(j for j,_,_ in uses[edge(a,b)] if j not in cut_all) for a,b in edges(rim)]
    free = sorted({i for j in cut for i in faces[j]}-set(rim))
    for skew in (0.,.08,-.08,.16,-.16):
        q = [Vector((P[i].x,P[i].z+skew*(P[i].y+.085))) for i in rim]
        if area(q)>0 and simple(q): break
    else: raise ValueError("No simple positive projection for "+d["name"])
    n = len(q); D = Vector((0.,1.,-skew)).normalized()
    def hit(p,tree=skin): return tree.ray_cast(Vector((p.x,-.26,p.y+skew*.175)),D,.55)
    slopes = []
    for j in adj:
        js = {k for a,b in edges(faces[j]) for k,_,_ in uses[edge(a,b)] if k not in cut_all}
        g = (N[j]*3+sum((N[k] for k in js),Vector((0.,0.,0.)))).normalized()
        den = min(-.15,g.y-skew*g.z); slopes.append(Vector((-g.x/den,-g.z/den)))
    c = optics[s]["center"] if s else Vector((0.,-.085,1.583))
    cx,cz = c.x,c.z+skew*(c.y+.085); globe = optics[s]["tree"] if s else None
    def field(p):
        h = near(p,q[:n]); i,u = h["i"],h["u"]
        tangent = P[rim[i]].lerp(P[rim[(i+1)%n]],u).y+max(-.008,min(.008,slopes[i].dot(p-h["p"])))
        x,z = p; loc = hit(p=p)[0]; base = loc.y if loc is not None else -.086
        if s: return tangent+(base-tangent)*ramp(h["dist"]/.009)-.0016*exp(-((z-cz+.009)/.008)**2-((x-cx)/.022)**2)*ramp(h["dist"]/.007)
        chin = -.085+.0018*min(2.,(abs(x)/.025)**4)+.0019*exp(-((z-1.574)/.003)**2)
        lip = -.0867+.0048*min(1.5,(x/.027)**2)+.0011*exp(-(x/.0035)**2-((z-1.593)/.004)**2)
        target = chin+(lip-chin)*ramp((z-1.574)/.007)
        target += (base-target)*max(ramp((z-1.594)/.008),ramp((abs(x)-.024)/.012))
        return tangent+(target-tangent)*ramp(h["dist"]/.009)
    rows = dict(w=(1.36,1.19,1.09,1.035,1.,.965,.84),hi=(2.75,1.92,1.45,1.19,1.,.88,.60),lo=(3.35,2.22,1.58,1.26,1.,.80,.54),depth=(-.0022,-.0018,-.00155,-.00115,-.00048,.00030,.0055)) if s else dict(w=(.030,.0285,.0274,.0264,.0259,.0255),hi=(.011,.0077,.0051,.0027,.00115,.00014),lo=(.012,.0084,.0056,.0040,.00165,.00014),depth=(0.,-.0006,-.0021,-.0037,-.0023,.0010))
    def rail(j,k,f):
        u,v = cos(k),sin(k); w,h = rows["w"][j],rows["hi" if v>=0 else "lo"][j]
        if s: return Vector((cx+.01625*w*u*f,cz+s*.00125*u*f+(.0051 if v>=0 else .0039)*h*v*abs(v)**.66*f))
        x = w*u*f
        bow = (.00125*exp(-((abs(x)-.007)/.004)**2)-.00038)*max(v,0)*min(1.,rows["hi"][j]/.0048)
        return Vector((x,cz-.0008*u*u+(h*v+bow)*f))
    for f in (1.,.96,.92,.88,.84,.80,.74,.68):
        strips = [[rail(j=j,k=k*pi/18,f=f) for k in range(36)] for j in range(len(rows["w"]))]
        if nested(strips[0],q) and all(nested(b,a) for a,b in zip(strips,strips[1:])) and (not s or all(hit(p=p,tree=globe)[0] is not None for p in strips[4])): break
    else: raise ValueError("Feature rails do not fit "+d["name"])
    depths,rr = [P[i].y for i in rim],[]
    for k,strip in enumerate(strips):
        rr.append(list(range(len(q),len(q)+len(strip))))
        for p in strip:
            y,dep = field(p=p),rows["depth"][k]
            if s:
                g = hit(p=p,tree=globe)[0]
                if g is not None: y = min(y,g.y+dep) if k<3 else g.y+dep
            else: y += dep*max(0.,1-(abs(p.x)/(.028*f))**2)**.65*(1.12 if p.y<cz and k==3 else 1.)
            q.append(p); depths.append(y)
    collar = strips[0]
    def add(p):
        if not inside(p,q[:n]) or inside(p,collar) or min(near(p,collar)["dist"],near(p,q[:n])["dist"],min((p-v).length for v in q))<=.00065: return
        y = field(p=p)
        if s and (g:=hit(p=p,tree=globe)[0]) is not None: y += min(0.,g.y-.0016-y)*ramp(near(p,q[:n])["dist"]/.003)
        q.append(p); depths.append(y)
    for a,b in edges(q[:n]):
        mid,v = (a+b)/2,Vector((a.y-b.y,b.x-a.x)).normalized(); gap = near(mid,collar)["dist"]
        if gap>.002:
            for t in (.22,.49,.74): add(p=mid+v*gap*t)
    if not s:
        for z in (1.552,1.557,1.562,1.568,1.573,1.577,1.592,1.596):
            for x in range(-27,28,4): add(p=Vector((x*.001,z)))
    outer = list(range(n)); boundary = set(edges(outer))
    fs = list(cdt(q=q,rings=[outer,rr[0]],hole=collar))
    chords = {edge(a,b) for f in fs for a,b in edges(f) if max(a,b)<n and (a,b) not in boundary and (b,a) not in boundary}
    for a,b in sorted(chords):
        if not any(j not in cut_all for j,_,_ in uses.get(edge(rim[a],rim[b]),())): continue
        k = len(q); q.append((q[a]+q[b])/2); depths.append((depths[a]+depths[b])/2)
        for j,f in enumerate(fs[:]):
            for i,l in edges(f):
                if edge(i,l)==(a,b):
                    c = next(v for v in f if v not in (i,l)); fs[j] = [i,k,c]; fs.append([k,l,c]); break
    while len(q)-n<len(free):
        j = max(range(len(fs)),key=lambda i:area([q[k] for k in fs[i]]))
        a,b,c = fs[j]; k = len(q)
        q.append((q[a]+q[b]+q[c])/3); depths.append((depths[a]+depths[b]+depths[c])/3)
        fs[j] = [a,b,k]; fs.extend(([b,c,k],[c,a,k]))
    for a,b in zip(rr,rr[1:]): fs.extend([i,j,l,k] for (i,j),(k,l) in zip(edges(a),edges(b)))
    fs.extend([rr[-1][i] for i in t] for t in cdt(q=strips[-1],rings=[list(range(36))]))
    assert len(q)-n==len(free), "Replacement exceeds source slots"
    assert all(min(cross(q[f[0]],q[f[k]],q[f[k+1]]) for k in range(1,len(f)-1))>1e-13 for f in fs)
    assert abs(sum(area([q[i] for i in f]) for f in fs)-area(q[:n]))<1e-9
    directed = Counter(e for f in fs for e in edges(f))
    assert all(directed[e]==1 for e in boundary) and all(k==1 and directed[b,a]==(0 if (a,b) in boundary else 1) for (a,b),k in directed.items())
    xyz = [P[i] for i in rim]+[Vector((p.x,y,p.y-skew*(y+.085))) for p,y in zip(q[n:],depths[n:])]
    verts,refs = [V[i] for i in rim],[None]*n
    for slot,p,target in zip(free,q[n:],xyz[n:]):
        loc,_,j,_ = hit(p=p); assert loc is not None
        ids = old["t"][j]
        w = barycentric_transform(loc,*(P[i] for i in ids),Vector((1,0,0)),Vector((0,1,0)),Vector((0,0,1)))
        co = I@target+sum(((raw[i]-I@P[i])*a for i,a in zip(ids,w)),Vector((0.,0.,0.)))
        b = bm.verts.new(co); slots[b] = slot; verts.append(b)
        refs.append(dict(w=w,loops=old["l"][j],face=old["f"][j]))
        plans[slot] = dict(target=target,keys={name:co+sum(((arr[i]-raw[i])*a for i,a in zip(ids,w)),Vector((0.,0.,0.))) for name,arr in key_coords.items()})
        if weights is not None:
            for g in {g for i in ids for g in V[i][weights].keys()}:
                a = sum(V[i][weights].get(g,0.)*k for i,k in zip(ids,w))
                if a>1e-7: b[weights][g] = a
    seam,local = {},{v:i for i,v in enumerate(verts)}
    for f in fs:
        b = bm.faces.new([verts[i] for i in f]); b.smooth = True
        h = next((refs[i] for i in f if i>=n),None)
        b.material_index = m.polygons[h["face"] if h else src[rim[f[0]],rim[(f[0]+1)%n]]].material_index
        for loop in b.loops:
            i = local[loop.vert]; j = src[rim[i],rim[(i+1)%n]] if i<n else None
            for layer in uv:
                loop[layer].uv = next(l[layer].uv for l in F[j].loops if l.vert==V[rim[i]]) if j is not None else sum((m.uv_layers[layer.name].data[l].uv*w for l,w in zip(refs[i]["loops"],refs[i]["w"])),Vector((0.,0.)))
        for i,j in edges(f):
            if (i,j) in boundary: seam[i] = b
    for i,(a,b) in enumerate(edges(rim)):
        records.append(dict(site=d["name"],edge=[a,b],outside=[slots[v] for v in F[adj[i]].verts],after=[slots[v] for v in seam[i].verts],old_inside=list(N[src[a,b]]),old_outside=list(N[adj[i]])))
    LANDMARKS[d["name"]] = [tuple(xyz[rr[4][i]]) for i in (0,18)] if s else tuple(xyz[rr[-1][9]])

for d in specs: patch(d=d)
bmesh.ops.delete(bm,geom=[F[j] for j in cut_all],context="FACES_ONLY")
for e in list(bm.edges):
    if not e.link_faces: bm.edges.remove(e)
for v in list(bm.verts):
    if not v.link_edges: bm.verts.remove(v)
fixed = [i for i,v in enumerate(V) if v.is_valid]
assert set(fixed).isdisjoint(plans) and len(fixed)+len(plans)==len(raw)==len(bm.verts)
expected = {slots[v]:v.co.copy() for v in bm.verts}
bm.verts.sort(key=lambda v:slots[v]); bm.verts.index_update()
assert all(v.index==i and (v.co-expected[i]).length<1e-9 for i,v in enumerate(bm.verts)), "Replacement vertex order changed"
assert all(e.is_manifold and e.is_contiguous for e in bm.edges), "Replacement weld is not closed and consistently wound"
assert sum(len(f.verts)-2 for f in bm.faces)<=27000
bm.to_mesh(m); bm.free()
for name,arr in key_coords.items():
    data = m.shape_keys.key_blocks[name].data; assert len(data)==len(raw)
    for i in fixed: data[i].co = arr[i]
    for i,r in plans.items(): data[i].co = r["keys"][name]
def refresh():
    if m.shape_keys: m.shape_keys.update_tag()
    m.update(); o.update_tag(refresh={"DATA"}); bpy.context.view_layer.update()
    snap = snapshot(obj=o); assert aligned(snap=snap), "Evaluated vertex correspondence changed"
    return snap
new = refresh()
assert max((m.vertices[i].co-raw[i]).length for i in fixed)<1e-7
for step in range(4):
    delta = {i:I.to_3x3()@(r["target"]-new["p"][i]) for i,r in plans.items()}
    if max(v.length for v in delta.values())<2e-6: break
    for i,v in delta.items():
        m.vertices[i].co += v
        for name in key_coords: m.shape_keys.key_blocks[name].data[i].co += v
    new = refresh()
frozen = max((new["p"][i]-P[i]).length for i in fixed)
assert frozen<2e-6 and max((new["p"][i]-r["target"]).length for i,r in plans.items())<5e-5
newskin = BVHTree.FromPolygons(new["p"],new["t"],all_triangles=True)
for r in records:
    a,b = normal(r.pop("outside"),new["p"]),normal(r.pop("after"),new["p"])
    r.update(new_outside=list(a),new_inside=list(b),old_deg=degrees(Vector(r["old_outside"]).angle(Vector(r["old_inside"]))),new_deg=degrees(a.angle(b)))
def exposure(tree,optic,theta):
    d = Vector((sin(theta),cos(theta),0.)); u,v,c = Vector((d.y,-d.x,0.))*.0006,Vector((0.,0.,.0006)),optic["center"]-d*.25
    cells = set()
    for i in range(-42,43):
        for j in range(-25,26):
            p = c+u*i+v*j; g,h = optic["tree"].ray_cast(p,d,.52)[3],tree.ray_cast(p,d,.52)[3]
            if g is not None and (h is None or g<h): cells.add((i,j))
    total,groups = len(cells),[]
    while cells:
        todo,count = [cells.pop()],0
        while todo:
            x,z = todo.pop(); count += 1
            for p in ((x-1,z),(x+1,z),(x,z-1),(x,z+1)):
                if p in cells: cells.remove(p); todo.append(p)
        groups.append(round(count*.36,2))
    return dict(mm2=round(total*.36,2),components_mm2=sorted(groups,reverse=True))
def contour(tree,x,z):
    p = tree.ray_cast(Vector((x*.001,-.25,z*.001)),Vector((0.,1.,0.)),.5)[0]
    return None if p is None else p.y*1000
o["Tarin_Phase2_FaceEvidence"] = json.dumps(dict(seams=records,source_tris=len(old["t"]),evaluated_tris=len(new["t"]),fixed_vertices=len(fixed),fixed_max_mm=frozen*1000,contours=[dict(x_mm=x,z_mm=z,old_y_mm=contour(tree=skin,x=x,z=z),new_y_mm=contour(tree=newskin,x=x,z=z)) for x in (-16,0,16) for z in (1560,1574,1579,1583,1587,1593)],optics={str(s):{str(a):dict(old=exposure(tree=skin,optic=g,theta=a*pi/180),new=exposure(tree=newskin,optic=g,theta=a*pi/180)) for a in (0,45,-45,90,-90)} for s,g in optics.items()}))