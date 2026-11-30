from heapq import heappush, heappop
from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
eyes = [bpy.data.objects[f"SM_Eye_Seated_{side}"] for side in ("L", "R")]
scar = bpy.data.objects.get("SM_Brow_HealedCut_R")
target = Vector((.00001372396946, .008266426623, 1.640435379744))
offsets = {"front": (0,-.906681132317,.004317529202), "left_quarter": (.598409547329,-.670944037914,.008635058403), "right_quarter": (-.598409547329,-.670944037914,.008635058403), "left_profile": (.906681132317,0,.004317529202), "right_profile": (-.906681132317,0,.004317529202)}
seat, sx, sz, plane = .00245, .0132, .0048, -.057
forward = Vector((0,1,0))
bpy.context.view_layer.update()

def snapshot(*, obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    try:
        mesh.calc_loop_triangles()
        p = [ev.matrix_world @ v.co for v in mesh.vertices]
        t = [tuple(f.vertices) for f in mesh.loop_triangles]
        return dict(points=p, tree=BVHTree.FromPolygons(p,t,all_triangles=True), tris=len(t))
    finally:
        ev.to_mesh_clear()

def smooth(*, t):
    t = min(1.,max(0.,t))
    return t*t*(3.-2.*t)

def bump(*, v, c, r):
    return 1.-smooth(t=abs(v-c)/r)

def depth(*, tree, x, z):
    p = tree.ray_cast(Vector((x,-.27,z)),forward,.45)[0]
    return None if p is None else p.y

def ray_pair(*, skin, optic, cam, point):
    direction = (point-cam).normalized()
    return skin.ray_cast(cam,direction,1.6), optic.ray_cast(cam,direction,1.6)

def visible(*, pair):
    a,b = pair
    return b[0] is not None and (a[0] is None or b[3] < a[3])

before = snapshot(obj=body)
optics = {}
for eye in eyes:
    data = snapshot(obj=eye)
    xs = [p.x for p in data["points"]]
    optics[1 if min(xs)+max(xs)>0 else -1] = data
assert len(optics)==2
frontcam = target+Vector(offsets["front"])

def fit_contour(*, s):
    tree = optics[s]["tree"]
    def exposed(*, u, z):
        return visible(pair=ray_pair(skin=before["tree"],optic=tree,cam=frontcam,point=Vector((s*(.032+u),plane,z))))
    column = [1.646+i*.00025 for i in range(76) if exposed(u=0.,z=1.646+i*.00025)]
    if not column:
        return dict(z=1.6542,r=[1.]*96,traced=False)
    zc = (column[0]+column[-1])*.5
    rings = []
    for i in range(96):
        a = math.tau*i/96
        c,h = math.cos(a),math.sin(a)
        lo,hi = 0.,1.85
        for _ in range(13):
            m = (lo+hi)*.5
            if exposed(u=sx*c*m,z=zc+sz*h*m):
                lo = m
            else:
                hi = m
        rings.append((lo+hi)*.5)
    rings = [(rings[(i-1)%96]+2*rings[i]+rings[(i+1)%96])*.25 for i in range(96)]
    return dict(z=zc,r=rings,traced=True)

contours = {s:fit_contour(s=s) for s in optics}

def frame(*, p, s):
    ring = contours[s]
    u,v = (s*p.x-.032)/sx,(p.z-ring["z"])/sz
    r = math.hypot(u,v)
    a = math.atan2(v,u)%math.tau
    k = a*96/math.tau
    i = int(k)%96
    f = k%1.
    c,h = math.cos(a),math.sin(a)
    rim = ring["r"][i]*(1-f)+ring["r"][(i+1)%96]*f
    d = (r-rim)/math.hypot(c/sx,h/sz)
    return dict(c=c,h=h,d=d,x=s*(.032+sx*c*rim),z=ring["z"]+sz*h*rim)

if body.data.shape_keys is None:
    body.shape_key_add(name="Basis",from_mix=False)
assert body.data.shape_keys.use_relative
mix = body.shape_key_add(name="Tarin_SamplingMix",from_mix=True)
world = body.matrix_world.copy()
raw = [world @ v.co for v in mix.data]
body.shape_key_remove(mix)
points = before["points"] if len(before["points"])==len(raw) else raw
adj = [[] for p in points]
for edge in body.data.edges:
    i,j = edge.vertices
    length = (points[i]-points[j]).length
    adj[i].append((j,length))
    adj[j].append((i,length))

def support(*, s):
    dist = {}
    heap = []
    for i,p in enumerate(points):
        if not (.013<s*p.x<.053 and 1.643<p.z<1.667 and p.y<-.025):
            continue
        f = frame(p=p,s=s)
        if abs(f["d"])>.0028:
            continue
        y = depth(tree=optics[s]["tree"],x=f["x"],z=f["z"])
        if y is not None and abs(y-p.y)<.014:
            dist[i] = abs(f["d"])
            heappush(heap,(dist[i],i))
    seeds = len(heap)
    while heap:
        d,i = heappop(heap)
        if d!=dist[i]:
            continue
        for j,length in adj[i]:
            nd = d+length
            if nd<.024 and nd<dist.get(j,.024):
                dist[j] = nd
                heappush(heap,(nd,j))
    return dict(dist=dist,seeds=seeds)

regions = {s:support(s=s) for s in optics}
profile = [(z,depth(tree=before["tree"],x=.004,z=z)) for z in [1.578+i*.0004 for i in range(25)]]
peaks = [(profile[i][1]-(profile[i-5][1]+profile[i+5][1])*.5,profile[i][0]) for i in range(5,20) if all(profile[j][1] is not None for j in (i-5,i,i+5))]
seam = max(peaks)[1] if peaks and max(peaks)[0]>.00012 else 1.583

def sculpt(*, p, i):
    x,y,z = p
    ax,s = abs(x),1 if x>=0 else -1
    skin = smooth(t=(.012-y)/.044)
    dy = .00325*bump(v=ax,c=.032,r=.022)*bump(v=z,c=1.675,r=.0115)
    dy -= .00215*bump(v=ax,c=0.,r=.015)*bump(v=z,c=1.662,r=.008)
    dy -= .00160*bump(v=ax,c=0.,r=.017)*bump(v=z,c=1.640,r=.0105)
    lip = bump(v=ax,c=0.,r=.026)
    dy -= lip*(.00115*bump(v=z,c=seam+.0028,r=.0037)+.00165*bump(v=z,c=seam-.0037,r=.0048))
    dy += .00145*lip*bump(v=z,c=seam-.0105,r=.0048)
    dy += .0015*bump(v=ax,c=.053,r=.022)*bump(v=z,c=1.584+.36*(ax-.053),r=.018)
    dy -= .00065*bump(v=ax,c=.048,r=.021)*bump(v=z,c=1.566,r=.009)
    dy *= skin
    g = regions[s]["dist"].get(i)
    if g is None:
        return Vector((0,dy,0))
    f = frame(p=p,s=s)
    c,h,d = f["c"],f["h"],f["d"]
    upper = smooth(t=(h+.15)/.55)
    outer = .019-.004*upper
    w = (1.-smooth(t=(max(d,0.)-.00055)/outer))*(1.-smooth(t=(max(-d,0.)-.001)/.0065))
    w *= 1.-smooth(t=(g-.013)/.011)
    w *= smooth(t=(-y-.017)/.016)
    dx = s*c*abs(c)**2*(.00114+.00028*c)
    dz = .00218*max(0.,h)**1.08-.00053*max(0.,-h)**1.45+.00040*max(0.,c)**5
    tree = optics[s]["tree"]
    ya = depth(tree=tree,x=f["x"],z=f["z"])
    yb = depth(tree=tree,x=f["x"]+dx,z=f["z"]+dz)
    if ya is not None and yb is None:
        dx,dz = dx*.48,dz*.75
        yb = depth(tree=tree,x=f["x"]+dx,z=f["z"]+dz)
    roll = min(.003,max(-.002,yb-ya)) if ya is not None and yb is not None else 0.
    cup = w*(seat+roll)
    arch = abs(h)**.62
    upper_turn = -.00123*bump(v=d,c=.00165,r=.00335)+.00100*bump(v=d,c=.0056,r=.0035)
    lower_turn = -.00037*bump(v=d,c=.0003,r=.0013)+.00170*bump(v=d,c=.0037,r=.0048)-.00060*bump(v=d,c=.0098,r=.0063)
    cup += w*arch*(upper*upper_turn+(1.-upper)*lower_turn)
    return Vector((dx*w,dy+cup,dz*w))

def apply_key(*, obj, name, deltas):
    if obj.data.shape_keys is None:
        obj.shape_key_add(name="Basis",from_mix=False)
    key = obj.shape_key_add(name=name,from_mix=False)
    inv = obj.matrix_world.to_3x3().inverted_safe()
    for i,delta in enumerate(deltas):
        key.data[i].co = key.relative_key.data[i].co + inv @ delta
    key.value = 1.

deltas = [sculpt(p=p,i=i) if 1.553<p.z<1.689 and abs(p.x)<.078 else Vector((0,0,0)) for i,p in enumerate(points)]
apply_key(obj=body,name="Tarin_ConnectedOrbitalReblock",deltas=deltas)
for eye in eyes:
    mx = eye.matrix_world.copy()
    mx.translation = mx.translation+Vector((0,seat,0))
    eye.matrix_world = mx
bpy.context.view_layer.update()
after = snapshot(obj=body)

if scar is not None and scar.type=="MESH":
    scar_mix = scar.shape_key_add(name="Tarin_ScarSamplingMix",from_mix=True) if scar.data.shape_keys else None
    ps = [scar.matrix_world @ v.co for v in (scar_mix.data if scar_mix else scar.data.vertices)]
    if scar_mix:
        scar.shape_key_remove(scar_mix)
    def attachment(*, p):
        a = depth(tree=before["tree"],x=p.x,z=p.z)
        b = depth(tree=after["tree"],x=p.x,z=p.z)
        return Vector((0,b-a if a is not None and b is not None else 0.,0))
    apply_key(obj=scar,name="Tarin_HealedCutSurfaceTransfer",deltas=[attachment(p=p) for p in ps])
bpy.context.view_layer.update()
seated = {s:dict(tree=data["tree"]) for s,data in optics.items()}
for eye in eyes:
    data = snapshot(obj=eye)
    xs = [p.x for p in data["points"]]
    seated[1 if min(xs)+max(xs)>0 else -1] = data

def patch(*, skin, optic, offset, s):
    off = Vector(offset)
    cam,aim = target+off,-off.normalized()
    rot = aim.to_track_quat("-Z","Y")
    right,up = rot @ Vector((1,0,0)),rot @ Vector((0,1,0))
    stride = Vector((s*.032,plane,1.656))-cam
    center = cam+stride*(stride.length/stride.dot(aim))
    step = .0002
    def sample(*, i, j):
        return ray_pair(skin=skin,optic=optic,cam=cam,point=center+step*(i*right+j*up))
    grid = {(i,j) for i in range(-95,96) for j in range(-55,56) if visible(pair=sample(i=i,j=j))}
    def column(*, i):
        return sorted(j for u,j in grid if u==i)
    def index(*, x):
        line = Vector((s*x,plane,1.656))-cam
        return round((cam+line*((center-cam).dot(aim)/line.dot(aim))-center).dot(right)/step)
    mid = column(i=0)
    rim = {}
    if mid:
        for label,j,dir in (("lower",mid[0],-1),("upper",mid[-1],1)):
            globe = sample(i=0,j=j)[1][0]
            patch_skin,patch_eye = sample(i=0,j=j+dir)
            rim[label] = dict(globe_xyz=list(globe),skin_xyz=list(patch_skin[0]) if patch_skin[0] is not None else None,signed_depth_mm=1000*(patch_eye[3]-patch_skin[3]) if patch_skin[0] is not None and patch_eye[0] is not None else None)
    return dict(area_mm2=round(.04*len(grid),2), heights_mm={str(x):round(.2*len(column(i=index(x=x*.001))),2) for x in (27,32,38)} if not off.x else {}, gaze_visible=visible(pair=sample(i=0,j=0)), middle_column_breaks=(mid[-1]-mid[0]+1-len(mid) if mid else None),rim=rim)

evidence = {}
for name,offset in offsets.items():
    evidence[name] = {str(s):{stage:patch(skin=skin["tree"],optic=eye[s]["tree"],offset=offset,s=s) for stage,skin,eye in (("before",before,optics),("after",after,seated))} for s in optics}
bm = bmesh.new()
bm.from_mesh(body.data)
topology = dict(source_tris=sum(len(f.verts)-2 for f in bm.faces),evaluated_tris_before=before["tris"],evaluated_tris_after=after["tris"],nonmanifold_edges=sum(not e.is_manifold for e in bm.edges),body_uv_layers=len(body.data.uv_layers),head_group=body.vertex_groups.get("ANAT_Head") is not None)
bm.free()
fixed = [i for i,p in enumerate(before["points"]) if p.z<=1.55 or p.z>=1.69 or abs(p.x)>=.078]
drift = max(((after["points"][i]-before["points"][i]).length for i in fixed),default=0.) if len(after["points"])==len(before["points"]) else None
LANDMARKS = {f"upper_orbit_{s}":tuple(evidence["front"][str(s)]["after"]["rim"]["upper"]["globe_xyz"]) for s in optics if "upper" in evidence["front"][str(s)]["after"]["rim"]}
print("TARIN_PHASE2 "+json.dumps(dict(optic_seat_m=seat,locked_region_max_drift_m=drift,source_topology=topology,contours={s:dict(traced=contours[s]["traced"],rows_seeded=regions[s]["seeds"]) for s in optics},views=evidence)))