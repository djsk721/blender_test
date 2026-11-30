from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
eyes = {s: bpy.data.objects[f"SM_Eye_Seated_{s}"] for s in ("L", "R")}
blocks = body.data.shape_keys.key_blocks
root_key = blocks["Face | glabella to shallow dorsal break"]
root_value = root_key.value
inventory = sorted(o.name for o in col_export.all_objects if o.type == "MESH")
uvs = {o.name: [u.name for u in o.data.uv_layers] for o in (body, *eyes.values())}
group = body.vertex_groups["ANAT_Head"]
target = Vector((0.00001372396946, 0.008266426623, 1.640435379744))
offsets = {"front": (0,-.906681132317,.004317529202), "quarter_L": (.598409547329,-.670944037914,.008635058403),
           "quarter_R": (-.598409547329,-.670944037914,.008635058403), "side_L": (.906681132317,0,.004317529202),
           "side_R": (-.906681132317,0,.004317529202)}

def frame(offset):
    d = Vector(offset).normalized()
    u = Vector((0,0,1)).cross(d).normalized()
    return d, u, d.cross(u).normalized()

frames = {name: frame(offset=d) for name, d in offsets.items()}

def snapshot(obj):
    obj_eval = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = obj_eval.to_mesh()
    try:
        mw = obj_eval.matrix_world.copy()
        nm = mw.to_3x3().inverted().transposed()
        verts = [mw @ v.co for v in m.vertices]
        normals = [(nm @ v.normal).normalized() for v in m.vertices]
        faces = [tuple(p.vertices) for p in m.polygons]
    finally:
        obj_eval.to_mesh_clear()
    return {"verts": verts, "normals": normals, "faces": faces,
            "tree": BVHTree.FromPolygons(verts, faces, all_triangles=False)}

def capture():
    bpy.context.view_layer.update()
    return {"skin": snapshot(obj=body), **{s: snapshot(obj=o) for s, o in eyes.items()}}

def hit(tree, p, d):
    return tree.ray_cast(p + d * .38, -d, .76)

def front(tree, x, z):
    return hit(tree=tree, p=Vector((x,0,z)), d=Vector((0,-1,0)))

def optical(state):
    result = {}
    step = .0005
    for view, (d,u,v) in frames.items():
        measurements = {}
        for s, sign in (("L",1),("R",-1)):
            c = Vector((sign*.032,-.066,1.655))
            c = c - d * (c-target).dot(d)
            count, sum_u, sum_v, relief, gaps = 0, 0., 0., [], []
            other = "R" if s == "L" else "L"
            for i in range(-49,50):
                col = []
                p = c + u * (i*step)
                for j in range(-32,33):
                    q = p + v * (j*step)
                    skin = hit(tree=state["skin"]["tree"], p=q, d=d)[3]
                    eye = hit(tree=state[s]["tree"], p=q, d=d)[3]
                    seen = eye is not None and (skin is None or eye < skin - .000015)
                    if seen:
                        rival = hit(tree=state[other]["tree"], p=q, d=d)[3]
                        seen = rival is None or eye < rival
                    col.append({"skin": skin, "eye": eye if seen else None, "j": j})
                    if seen:
                        count += 1
                        sum_u += (q-target).dot(u)
                        sum_v += (q-target).dot(v)
                        if skin is not None and skin-eye < .025:
                            gaps.append((skin-eye)*1000)
                for k, sample in enumerate(col):
                    if sample["eye"] is None:
                        continue
                    low = next((a for a in reversed(col[:k]) if a["eye"] is None and a["skin"] is not None), None)
                    high = next((a for a in col[k+1:] if a["eye"] is None and a["skin"] is not None), None)
                    if low and high and high["j"]-low["j"] <= 53:
                        f = (sample["j"]-low["j"])/(high["j"]-low["j"])
                        relief.append((low["skin"]*(1-f)+high["skin"]*f-sample["eye"])*1000)
            measurements[s] = {"area_mm2": round(count*(step*1000)**2,3),
                               "uv_center_mm": [round(a*1000/count,3) for a in (sum_u,sum_v)] if count else None,
                               "max_ahead_of_interpolated_rim_mm": round(max(relief),3) if relief else None,
                               "max_near_skin_ray_gap_mm": round(max(gaps),3) if gaps else None,
                               "rim_sample_count": len(relief)}
        result[view] = measurements
    return result

trial = capture()
blocks["Orbit | traced lid margin, canthi and socket"].value = 0.0
for o in eyes.values():
    o.data.shape_keys.key_blocks["Seated globe | sculpted scleral return"].value = 0.0
base = capture()
skin = base["skin"]
tree = skin["tree"]
assert len(skin["verts"]) == len(body.data.vertices) and body.data.shape_keys.use_relative
assert any(any(g.group == group.index for g in v.groups) for v in body.data.vertices)

def clamp(x, lo=0., hi=1.):
    return min(hi,max(lo,x))

def smooth(x, a, b):
    t = clamp((x-a)/(b-a))
    return t*t*(3-2*t)

def band(x, a, b, c, d):
    return smooth(x=x,a=a,b=b)*(1-smooth(x=x,a=c,b=d))

def bell(x, center, radius):
    t = clamp(abs(x-center)/radius)
    return (1-t*t)**2

def depth(x, z):
    p = front(tree=tree,x=x,z=z)[0]
    return p.y if p is not None else 0.

def plane(x, z, axis):
    p,n,_,_ = front(tree=tree,x=x,z=z)
    a = Vector(axis)
    n = Vector((abs(n.x),min(n.y,-.08),clamp(x=n.z,lo=-.28,hi=.28))) if n is not None else a
    return {"p": p if p is not None else Vector((x,-.051,z)), "n": (a*.68+n*.32).normalized()}

malar = plane(x=.043,z=1.630,axis=(.58,-.79,.12))
masseter = plane(x=.049,z=1.602,axis=(.79,-.61,.07))
mouth = {}
for sign in (-1,1):
    lanes = []
    for i in range(15):
        x = sign*i*.002
        levels = [1.5798+j*.00035 for j in range(13)]
        seam = max(levels,key=lambda z: depth(x=x,z=z)-.50*abs(z-1.582))
        upper = min([seam+.0016+j*.00045 for j in range(16)],key=lambda z: depth(x=x,z=z))
        lower = min([seam-.002-j*.00045 for j in range(16)],key=lambda z: depth(x=x,z=z))
        lanes.append(Vector((seam,upper,lower)).lerp(Vector((1.582,1.586,1.576)),.28))
    mouth[sign] = [p if i in (0,14) else p*.60+(lanes[i-1]+lanes[i+1])*.20 for i,p in enumerate(lanes)]

def facial_delta(p, n):
    x,y,z = p
    a, s = abs(x), (1 if x >= 0 else -1)
    if not (1.545 < z < 1.643 and y < .041 and a < .075):
        return Vector((0,0,0))
    views = ("front", "quarter_L", "side_L") if s > 0 else ("front", "quarter_R", "side_R")
    visible = 0.
    for name in views:
        d = frames[name][0]
        if n.dot(d) > .07:
            q = hit(tree=tree,p=p,d=d)[0]
            if q is not None:
                visible = max(visible,1-smooth(x=(p-q).length,a=.00035,b=.0033))
    if visible == 0:
        return Vector((0,0,0))
    w = Vector((a,y,z))
    cheek = band(x=a,a=.027,b=.038,c=.050,d=.063)*band(x=z,a=1.611,b=1.624,c=1.632,d=1.643)*band(x=y,a=-.075,b=-.063,c=-.048,d=-.033)
    turn = band(x=a,a=.033,b=.044,c=.053,d=.066)*band(x=z,a=1.582,b=1.594,c=1.607,d=1.622)*band(x=y,a=-.070,b=-.055,c=-.034,d=-.015)
    malar_fit = clamp(x=-(w-malar["p"]).dot(malar["n"])*.28,lo=-.00065,hi=.00065)
    jaw_fit = clamp(x=-(w-masseter["p"]).dot(masseter["n"])*.25,lo=-.00055,hi=.00055)
    d = n*(cheek*(.00245+malar_fit)+turn*(-.00155+jaw_fit))
    rail = 1.557+.33*clamp(x=y+.045,lo=0.,hi=.075)
    jaw = band(x=a,a=.034,b=.045,c=.057,d=.069)*band(x=y,a=-.058,b=-.036,c=.009,d=.038)
    jaw *= band(x=z-rail,a=-.011,b=-.003,c=.009,d=.023)*smooth(x=s*n.x,a=.24,b=.69)
    d += Vector((s*.00285,.00045*n.y,.00025))*jaw
    chin = band(x=z,a=1.545,b=1.551,c=1.557,d=1.567)*band(x=y,a=-.092,b=-.077,c=-.057,d=-.044)
    chin_side = band(x=a,a=.010,b=.019,c=.027,d=.038)
    d += Vector((s*.00165*chin_side,-.00125*bell(x=a,center=.004,radius=.035)-.00042*chin_side,0))*chin
    i = min(13,int(a/.002))
    seam,upper,lower = mouth[s][i].lerp(mouth[s][i+1],clamp(a/.002-i))
    lip = (1-smooth(x=a,a=.020,b=.029))*smooth(x=-n.y,a=.35,b=.83)*(1-smooth(x=y,a=-.077,b=-.059))
    cusp = bell(x=a,center=.006,radius=.0065)
    up = bell(x=z,center=upper,radius=.0041)*smooth(x=z-seam,a=.0008,b=.0030)
    lo = bell(x=z,center=lower,radius=.0047)*smooth(x=seam-z,a=.0012,b=.004)
    wing = bell(x=a,center=.018,radius=.011)
    corner = bell(x=a,center=.024,radius=.006)*bell(x=z-seam,center=.0027,radius=.0031)
    philtrum = bell(x=a,center=.0054,radius=.0041)*band(x=z,a=1.588,b=1.591,c=1.595,d=1.600)
    labiomental = bell(x=z,center=lower-.006,radius=.0046)*bell(x=a,center=0.,radius=.022)
    dy = up*(.00103*bell(x=a,center=0.,radius=.015)-.00095*cusp-.00060*wing)+lo*.00064
    dy -= .00062*corner+.00055*philtrum+.00045*labiomental
    d += Vector((0,dy,up*(.00065*cusp-.00026*wing)))*lip
    return d*visible

world_delta = [facial_delta(p=p,n=n) for p,n in zip(skin["verts"],skin["normals"])]
neighbors = [[] for _ in world_delta]
for edge in body.data.edges:
    i,j = edge.vertices
    neighbors[i].append(j)
    neighbors[j].append(i)
key = body.shape_key_add(name="Face | malar planes, mandibular angle and vermilion",from_mix=False)
inv = body.matrix_world.to_3x3().inverted()
for i,d in enumerate(world_delta):
    ns = neighbors[i]
    if d.length_squared and ns:
        w = .14 if skin["verts"][i].z > 1.601 or abs(skin["verts"][i].x) > .030 else .06
        d = d.lerp(sum((world_delta[j] for j in ns),Vector((0,0,0)))/len(ns),w)
    key.data[i].co = key.relative_key.data[i].co + inv @ d
key.value = 1.0
final = capture()

def landmarks(state):
    tree = state["skin"]["tree"]
    sites = {"chin": (0,1.554), "upper_lip": (0,1.586), "mouth_seam": (0,1.582),
             "lower_lip": (0,1.576), "nasal_root_1660": (0,1.660), "nasal_root_1662": (0,1.662),
             "glabella_1678": (0,1.678)}
    hits = {name: front(tree=tree,x=x,z=z) for name,(x,z) in sites.items()}
    for s,sign in (("L",1),("R",-1)):
        for name,x,y,z in (("malar",.043,-.055,1.630),("masseter",.050,-.041,1.603),("jaw",.052,-.018,1.570)):
            hits[f"{name}_{s}"] = hit(tree=tree,p=Vector((sign*x,y,z)),d=frames[f"quarter_{s}"][0])
    return {name: {"point_m": list(p), "normal": list(n)} for name,(p,n,_,_) in hits.items() if p is not None}

def topology(state):
    faces = state["skin"]["faces"]
    return {"vertices":len(state["skin"]["verts"]),"polygons":len(faces),
            "triangles":sum(len(f)-2 for f in faces),"quads":sum(len(f)==4 for f in faces)}

before, after = skin["verts"], final["skin"]["verts"]
moved = [(q-p).length for p,q in zip(before,after)]
off_mask = max((d for d,v in zip(moved,world_delta) if not v.length_squared),default=0.)
assert final["skin"]["faces"] == skin["faces"] and off_mask < .000002 and max(moved) > .001
assert root_key.value == root_value and inventory == sorted(o.name for o in col_export.all_objects if o.type == "MESH")
assert uvs == {o.name: [u.name for u in o.data.uv_layers] for o in (body,*eyes.values())}
assert all(base[s]["verts"] == final[s]["verts"] for s in eyes)
sites = landmarks(state=final)
LANDMARKS = {name: tuple(v["point_m"]) for name,v in sites.items()}
print(json.dumps({"phase":PHASE,"source_topology":{"vertices":len(body.data.vertices),"polygons":len(body.data.polygons),
      "triangles":sum(len(p.vertices)-2 for p in body.data.polygons)},"evaluated_topology":topology(state=final),
      "max_move_mm":max(moved)*1000,"off_mask_mm":off_mask*1000,"uv_layers":uvs,
      "landmarks_before":landmarks(state=base),"landmarks_after":sites,
      "eye_trial":optical(state=trial),"eye_restored":optical(state=base),"eye_final":optical(state=final)}))