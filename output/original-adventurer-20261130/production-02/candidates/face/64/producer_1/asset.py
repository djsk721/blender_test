from mathutils.bvhtree import BVHTree
from collections import defaultdict

body = bpy.data.objects["SM_BaseBody"]
V = Vector
def fade(v, a, b):
    t = max(0., min(1., (v-a)/(b-a)))
    return 1-t*t*(3-2*t)
def g(v, c, r):
    return math.exp(-((v-c)/r)**2)
def tree(objects):
    dg = bpy.context.evaluated_depsgraph_get()
    verts, faces = [], []
    for obj in objects:
        ev = obj.evaluated_get(depsgraph=dg)
        me = ev.to_mesh()
        n, mw = len(verts), ev.matrix_world.copy()
        verts.extend(mw @ v.co for v in me.vertices)
        faces.extend(tuple(n+i for i in p.vertices) for p in me.polygons)
        ev.to_mesh_clear()
    return BVHTree.FromPolygons(verts, faces, all_triangles=False) if faces else None
def ray(b, x, z):
    return b.ray_cast(V((x,-.28,z)), V((0,1,0)), .51) if b else (None,None,None,None)
def mix_positions(o):
    w = bt.evaluated_world_vertices(obj=o)
    if len(w) == len(o.data.vertices):
        return w
    k = o.shape_key_add(name="TEMP_FittedSnapshot", from_mix=True)
    w = [o.matrix_world @ p.co for p in k.data]
    o.shape_key_remove(key=k)
    return w
def layer(o, name, ds):
    if max((d.length for d in ds), default=0) < .000001:
        return False
    if not o.data.shape_keys:
        o.shape_key_add(name="Basis", from_mix=False)
    k = o.shape_key_add(name=name, from_mix=False)
    k.relative_key = o.data.shape_keys.reference_key
    m = o.matrix_world.inverted_safe().to_3x3()
    for j,d in enumerate(ds):
        k.data[j].co = k.relative_key.data[j].co + m @ d
    k.value = 1.
    return True

bpy.context.view_layer.update()
before = tree(objects=[body])
world0 = bt.evaluated_world_vertices(obj=body)
controls = mix_positions(o=body)
eyes = [o for o in scene.objects if o.type == 'MESH' and o.name.startswith(("SM_Eye_", "SM_Eyes_"))]
optic = tree(objects=eyes)
shells = [o for o in eyes if any(k in o.name.lower() for k in ("globe","sclera","eyeball"))]
globe = tree(objects=shells) if shells else optic
def edge_sample(x, z):
    e, n, _, _ = ray(b=optic, x=x, z=z)
    b, _, _, _ = ray(b=before, x=x, z=z)
    return e is not None and (b is None or e.y < b.y-.000025)
def contour(s):
    result = []
    for i in range(51):
        u = .010+i*.001
        samples = [1.636+j*.0004 for j in range(101) if edge_sample(x=s*u, z=1.636+j*.0004)]
        if len(samples) >= 3:
            result.append({"u":u,"low":samples[0]-.00016,"high":samples[-1]+.00016})
    return result if len(result) >= 6 else []
rings = {s:contour(s=s) for s in (-1,1)}
def profile(rows, z):
    if z <= rows[0]["z"]:
        return rows[0]["d"]
    if z >= rows[-1]["z"]:
        return rows[-1]["d"]
    j = next(i for i in range(len(rows)-1) if z <= rows[i+1]["z"])
    def slope(i):
        if i == 0 or i == len(rows)-1:
            return 0.
        a,b,c = rows[i-1:i+2]
        p,q = (b["d"]-a["d"])/(b["z"]-a["z"]), (c["d"]-b["d"])/(c["z"]-b["z"])
        return 2*p*q/(p+q) if p*q > 0. else 0.
    a,b = rows[j:j+2]
    h = b["z"]-a["z"]
    t = (z-a["z"])/h
    return (1+2*t)*(1-t)**2*a["d"] + t*(1-t)**2*h*slope(j) + t*t*(3-2*t)*b["d"] + t*t*(t-1)*h*slope(j+1)
def center_section(targets):
    rows = []
    for z, y in targets.items():
        p = ray(b=before, x=0., z=z/1000)[0]
        rows.append({"z":z/1000, "d":0. if y is None or p is None else max(-.004,min(.004,y/1000-p.y))})
    return rows
nose = center_section(targets={1639:None,1644:None,1650:-77.9,1656:-74.1,1659:-74.55,1662:-74.85,1666:-75.15,1670:-76.00,1674:-77.25,1678:-78.75,1682:-81.3,1687:None})
oral = center_section(targets={1545:None,1550:None,1554:-72.10,1558:-72.35,1564:-70.0,1569:None,1576:-81.55,1582:None,1586:-81.85,1592:None,1598:None})
def facial(p):
    x,y,z = p
    u,s = abs(x), (-1 if x < 0 else 1)
    if u > .076 or not 1.545 < z < 1.690 or y > -.021:
        return V((0,0,0))
    f = ray(b=before, x=x, z=z)[0]
    if f is None:
        return V((0,0,0))
    front = fade(y-f.y,.0020,.010) * fade(y,-.049,-.024)
    dy = profile(rows=nose,z=z)*fade(u,.004,.019) + profile(rows=oral,z=z)*fade(u,.009,.027)
    dx = s*.0017*g(u,.028,.012)*g(z,1.555,.007)*fade(u,.037,.053)
    dy -= .00125*g(u,.041,.013)*g(z,1.634,.007)
    dz = 0.
    rows = rings[s]
    if rows and rows[0]["u"] < u < rows[-1]["u"] and 1.632 < z < 1.678:
        ww = [g(u,r["u"],.00155) for r in rows]
        lo,hi = [sum(w*r[k] for w,r in zip(ww,rows))/sum(ww) for k in ("low","high")]
        canthus = (1-fade(u,rows[0]["u"],rows[0]["u"]+.0032))*fade(u,rows[-1]["u"]-.0032,rows[-1]["u"])
        upper = z >= (hi+lo)*.5
        sign, rim = (1,hi) if upper else (-1,lo)
        t = sign*(z-rim)
        dz = sign*(.00080 if upper else .00018)*canthus*g(t,0.,.004)
        t_new = sign*(z+dz-rim)-(.00080 if upper else .00018)*canthus
        e = ray(b=globe,x=x,z=z+dz)[0]
        a = ray(b=globe,x=x,z=rim)[0]
        if a is not None and abs(t) < .0065:
            sy = a.y if e is None else max(a.y-.0024,min(a.y+.0024,e.y))
            roll = (.00122 if upper else .00073)*g(t_new,.0018,.00145)
            gap = -.00012-roll-.16*max(0.,t_new) if t_new >= 0. else -.00012+min(.0022,-.64*t_new)
            dy += canthus*fade(abs(t_new),.0012,.0054)*max(-.0025,min(.0025,sy+gap-f.y))
        dy += canthus*(.00063*g(t,.0056,.0019)-.00027*g(t,.0088,.0022) if upper else .00068*g(t,.0043,.0024)-.00064*g(t,.0082,.0035))
    return front*V((dx,dy,dz))

layer(o=body,name="P02_OrbitalSections_Dorsum_Muzzle",ds=[facial(p=p) for p in controls])
bpy.context.view_layer.update()
after = tree(objects=[body])
scar = bpy.data.objects.get("SM_Brow_HealedCut_R")
if scar:
    def seat(p):
        a,b = [ray(b=m,x=p.x,z=p.z)[0] for m in (before,after)]
        return V((0,max(-.0015,min(.0015,b.y-a.y)),0)) if a is not None and b is not None else V()
    layer(o=scar,name="P02_ConformalScar",ds=[seat(p=p) for p in mix_positions(o=scar)])

ear = {}
for tag in ("L","R"):
    obj = bpy.data.objects.get("SM_Ear_ConchaHelix_"+tag)
    if obj:
        ew = bt.evaluated_world_vertices(obj=obj)
        if ew:
            ear[1 if sum(v.x for v in ew)>0 else -1] = {"y":max(v.y for v in ew),"z":max(v.z for v in ew)}
cap = bpy.data.objects.get("SM_Hair_CroppedScalp")
cap0 = tree(objects=[cap]) if cap else None
def radial(b,p):
    c = V((0,.025,p.z))
    d = p-c
    if b is None or d.length < .02:
        return None
    n = d.normalized()
    return b.ray_cast(c+.17*n,-n,.147)[0]
def hair_contact(o, cropped, scalp):
    w = mix_positions(o=o)
    adj = defaultdict(list)
    for e in o.data.edges:
        i,j = e.vertices
        adj[i].append(j)
        adj[j].append(i)
    weights = []
    for p in w:
        e = ear.get(1 if p.x>0 else -1)
        weights.append(g(p.y,e["y"]+.003,.021)*g(p.z,e["z"]+.002,.012)*fade(p.z,1.681,1.704)*(1-fade(abs(p.x),.046,.063)) if e else 0.)
    q = [p.copy() for p in w]
    for _ in range(4):
        q = [p+.26*a*(sum((q[j]-p for j in adj[i]),V())/len(adj[i])) if a>.004 and adj[i] else p for i,(p,a) in enumerate(zip(q,weights))]
    for i,(p,a) in enumerate(zip(w,weights)):
        if a < .004:
            continue
        q[i] += a*V((0,.00365,.00375)) if not cropped else V()
        h = radial(b=scalp,p=q[i])
        if h is not None:
            n = h-V((0,.025,h.z))
            n.normalize()
            gap = (q[i]-h).dot(n)
            if cropped and -.0035 < gap < .0038:
                q[i] += n*a*max(0.,.0014-gap)
            if not cropped and -.0007 < gap < .008:
                q[i] -= n*a*.69*max(0.,gap-.0012)
    layer(o=o,name="P02_TempleContactShell",ds=[a-b for a,b in zip(q,w)])

if cap:
    hair_contact(o=cap,cropped=True,scalp=after)
bpy.context.view_layer.update()
cap1 = tree(objects=[cap]) if cap else None
for label in ("SM_Hair_BrowRoll","SM_Hair_NapeRoll"):
    o = bpy.data.objects.get(label)
    if o:
        hair_contact(o=o,cropped=False,scalp=cap1)
bpy.context.view_layer.update()

target = V((.00001372396946,.008266426623,1.640435379744))
views = {"front":(0,-.906681132317,.004317529202),"qL":(.598409547329,-.670944037914,.008635058403),"qR":(-.598409547329,-.670944037914,.008635058403),"sL":(.906681132317,0,.004317529202),"sR":(-.906681132317,0,.004317529202)}
def projected(b, offset):
    cam = target+V(offset)
    f = (target-cam).normalized()
    u = f.cross(V((0,0,1))).normalized()
    v = u.cross(f)
    pitch = .0002
    counts = [0,0]
    for j in range(350):
        line = target+v*((j-70)*pitch)
        for i in range(-300,301):
            d = (line+u*(i*pitch)-cam).normalized()
            e,_,_,ed = optic.ray_cast(cam,d,1.2)
            if e is not None:
                _,_,_,bd = b.ray_cast(cam,d,1.2)
                if bd is None or ed+.000025 < bd:
                    counts[int(e.x>0)] += 1
    return [round(c*pitch*pitch*1e6,2) for c in counts]
def sections(b):
    return {str(x):[{ "z_mm":z,"y_mm":round(h[0].y*1000,2),"normal":list(h[1])} for z in (1554,1558,1564,1576,1582,1586,1640,1656,1659,1662,1666,1674,1678,1682,1687) if (h:=ray(b=b,x=x,z=z/1000))[0] is not None] for x in (-.011,0.,.011)}
def topology():
    m = bmesh.new()
    m.from_mesh(body.data)
    d = {"verts":len(m.verts),"open":sum(e.is_boundary for e in m.edges),"nonmanifold":sum(not e.is_manifold for e in m.edges),"winding":sum(e.is_manifold and not e.is_contiguous for e in m.edges),"degenerate":sum(f.calc_area()<1e-12 for f in m.faces),"uv_layers":list(body.data.uv_layers.keys())}
    m.free()
    return d
w1 = bt.evaluated_world_vertices(obj=body)
export = [o for o in col_export.all_objects if o.type=="MESH"]
def tris(mesh):
    return sum(len(p.vertices)-2 for p in mesh.polygons)
dg = bpy.context.evaluated_depsgraph_get()
LANDMARKS = {f"eye_{s}":(s*(r[0]["u"]+r[-1]["u"])/2, -.07, (r[len(r)//2]["low"]+r[len(r)//2]["high"])/2) for s,r in rings.items() if r}
for k,p in list(LANDMARKS.items()):
    h = ray(b=optic,x=p[0],z=p[2])[0]
    if h is not None:
        LANDMARKS[k] = tuple(h)
print(json.dumps({"phase":PHASE,"profile_before":sections(b=before),"profile_after":sections(b=after),"projected_eye_area_mm2_RL":{k:{"before":projected(b=before,offset=v),"after":projected(b=after,offset=v)} for k,v in views.items()} if optic else None,"body_topology":topology(),"body_key_count":len(body.data.shape_keys.key_blocks) if body.data.shape_keys else 0,"outside_face_drift_m":max(((b-a).length for a,b in zip(world0,w1) if a.z<1.54 or a.z>1.70 or a.y>0.),default=0.) if len(world0)==len(w1) else None,"export_meshes":len(export),"source_tris":sum(tris(mesh=o.data) for o in export),"evaluated_tris":sum(tris(mesh=o.evaluated_get(depsgraph=dg).data) for o in export)}))