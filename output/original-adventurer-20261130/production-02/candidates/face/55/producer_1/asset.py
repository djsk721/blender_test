from mathutils.bvhtree import BVHTree

body = bpy.data.objects["SM_BaseBody"]
assert body.vertex_groups.get("ANAT_Head") is not None
assert "ckpt_066" not in bpy.data.filepath.lower(), "Stage retained ckpt_065 before running this correction"
assert not body.show_only_shape_key
inventory = sorted(o.name for o in col_export.all_objects if o.type == 'MESH')
optics = [o for o in col_export.all_objects if o.type == 'MESH' and o.name.startswith(("SM_Eye_", "SM_Eyes_"))
          and not any(s in o.name.lower() for s in ("lid", "lash", "rim", "tear", "cornea"))]
assert optics, "No retained optical meshes found"
topology = (len(body.data.vertices), len(body.data.edges), tuple(len(p.vertices) for p in body.data.polygons))
active_key = body.active_shape_key_index

def snapshot(obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    try:
        return {"vertices": [ev.matrix_world @ v.co for v in mesh.vertices],
                "faces": [tuple(p.vertices) for p in mesh.polygons]}
    finally:
        ev.to_mesh_clear()

def tree(data):
    return BVHTree.FromPolygons(data["vertices"], data["faces"])

def assembly(objects):
    data = {"vertices": [], "faces": []}
    for obj in objects:
        part = snapshot(obj)
        n = len(data["vertices"])
        data["vertices"].extend(part["vertices"])
        data["faces"].extend(tuple(n+i for i in f) for f in part["faces"])
    return data

def window(value, center, radius):
    t = min(1., abs(value-center)/radius)
    return (1-t)**3*(1+3*t+6*t*t)

def ramp(t):
    t = min(1., max(0., t))
    return t*t*(3-2*t)

def depth(skin, x, z):
    hit = skin.ray_cast(Vector((x,-.25,z)), Vector((0,1,0)), .37)[0]
    return hit.y if hit is not None else None

original = snapshot(obj=body)
skin0 = tree(data=original)
optical = tree(data=assembly(objects=optics))
center = Vector((.00001372396946,.008266426623,1.640435379744))
offsets = {"front": Vector((0,-.906681132317,.004317529202)),
           "quarter_L": Vector((.598409547329,-.670944037914,.008635058403)),
           "side_L": Vector((.906681132317,0,.004317529202))}
offsets["quarter_R"] = Vector((-offsets["quarter_L"].x, offsets["quarter_L"].y, offsets["quarter_L"].z))
offsets["side_R"] = Vector((-offsets["side_L"].x, 0, offsets["side_L"].z))
pitch = .0002
patches = {}
for view in ("front", "quarter_L", "quarter_R"):
    off = offsets[view]
    origin, aim = center+off, -off.normalized()
    q = aim.to_track_quat('-Z','Y')
    u, v = q @ Vector((1,0,0)), q @ Vector((0,1,0))
    for side, sign in {"R": -1, "L": 1}.items():
        stride = Vector((sign*.032,-.057,1.656))-origin
        plane = origin+stride*(stride.length/stride.dot(aim))
        eye = {}
        for i in range(-112,113):
            row = plane+u*(i*pitch)-origin
            for j in range(-65,66):
                ray = (row+v*(j*pitch)).normalized()
                loc, _, _, dist = optical.ray_cast(origin, ray, 1.3)
                if dist is not None and sign*loc.x > 0:
                    eye[i,j] = {"ray": ray, "distance": dist}
        near = {(i+di,j+dj) for i,j in eye for di,dj in ((0,0),(1,0),(-1,0),(0,1),(0,-1))}
        rays = {(i,j): (plane+u*(i*pitch)+v*(j*pitch)-origin).normalized() for i,j in near}
        gaze = optical.ray_cast(Vector((sign*.032,-.18,1.656)), Vector((0,1,0)), .20)[0]
        patches[view,side] = {"origin": origin, "eye": eye, "rays": rays, "gaze": gaze}

def observe(skin):
    result, contacts = {}, {}
    for label, patch in patches.items():
        origin, eye, rays = patch["origin"], patch["eye"], patch["rays"]
        face = {ij: skin.ray_cast(origin, ray, 1.3)[3] for ij,ray in rays.items()}
        visible = {ij for ij,d in eye.items() if face[ij] is None or d["distance"] < face[ij]}
        steps = []
        for i,j in visible:
            optic = eye[i,j]["distance"]
            for di,dj in ((1,0),(-1,0),(0,1),(0,-1)):
                ij = (i+di,j+dj)
                sd = face[ij]
                if ij not in visible and sd is not None and sd > optic:
                    steps.append({"step": sd-optic, "skin": origin+rays[ij]*sd,
                                  "optic": origin+rays[i,j]*optic})
        steps.sort(key=lambda item: item["step"])
        jumps = [s["step"]*1000 for s in steps]
        gaze = patch["gaze"]
        sight = False
        if gaze is not None:
            delta = gaze-origin
            hit = skin.ray_cast(origin, delta.normalized(), delta.length-.00005)[3]
            sight = hit is None
        result[label] = {"area_mm2": len(visible)*(pitch*1000)**2, "max_mm": max(jumps,default=0.),
                         "p90_mm": jumps[int(.9*(len(jumps)-1))] if jumps else 0.,
                         "over_2mm": sum(d > 2. for d in jumps), "gaze_sample_visible": sight}
        contacts[label] = steps
    return result, contacts

before, contacts = observe(skin=skin0)
supports = {}
for side, sign, view in (("R",-1,"quarter_L"),("L",1,"quarter_R")):
    seed = Vector((sign*.046615,-.049969,1.655105))
    local = [s for s in contacts[view,side] if (s["skin"]-seed).length < .009 and s["step"] > .002][-24:]
    if local:
        target = sum((s["skin"]*s["step"] for s in local), Vector((0,0,0)))/sum(s["step"] for s in local)
        seed = seed.lerp(target, .65)
    supports[side] = {"center": seed, "axis": (patches[view,side]["origin"]-seed).normalized(),
                      "gain": 1. if side == "R" else min(.80, max(.22, (before[view,side]["max_mm"]-2.)/.008e3))}

lip_grid, seam = [i*.002 for i in range(-13,14)], []
for x in lip_grid:
    def seam_score(z):
        samples = [depth(skin=skin0, x=x, z=z+k) for k in (0.,-.002,.002)]
        if any(y is None for y in samples):
            return -1.
        return samples[0]-.5*(samples[1]+samples[2])-.18*abs(z-1.582)
    seam.append(max((1.582+i*.0005 for i in range(-4,5)), key=seam_score))
seam = [sum(seam[max(0,i-1):i+2])/len(seam[max(0,i-1):i+2]) for i in range(len(seam))]

lower = {}
for i in range(-59,60):
    x = i*.001
    if .022 < abs(x) < .055:
        for j in range(-36,3):
            z = 1.656+j*.0003
            _, _, _, ed = optical.ray_cast(Vector((x,-.25,z)), Vector((0,1,0)), .30)
            sy = depth(skin=skin0, x=x, z=z)
            if ed is not None and (sy is None or ed < sy+.25):
                lower[i] = z
                break

if body.data.shape_keys is None:
    body.shape_key_add(name="Basis", from_mix=False)
if len(original["vertices"]) == len(body.data.vertices):
    source = original["vertices"]
else:
    mix = body.shape_key_add(name="Fit_Sample", from_mix=True)
    source = [body.matrix_world @ v.co for v in mix.data]
    body.shape_key_remove(key=mix)
key = body.shape_key_add(name="Phase2_CanthusRoll_OralPlanes", from_mix=False)
key.relative_key = body.data.shape_keys.reference_key
reference = [v.co.copy() for v in key.relative_key.data]
inverse = body.matrix_world.to_3x3().inverted()
fields = {}
for i,p in enumerate(source):
    x,y,z = p
    a = abs(x)
    if not (1.548 < z < 1.670 and y < .003 and a < .069):
        continue
    k = min(25,max(0,math.floor(x/.002+13)))
    t = max(0.,min(1.,(x-lip_grid[k])/.002))
    line = (1-t)*seam[k]+t*seam[k+1]
    h = z-line
    sy = depth(skin=skin0, x=x, z=z) if 1.555 < z < 1.601 and a < .032 else None
    lip = ramp((.028-a)/.006)*ramp((-.055-y)/.013)
    if sy is not None:
        lip *= ramp((sy+.007-y)/.006)
    oral = lip*(-.00104*window(h,0,.0037)+.00086*window(h,.0044,.006)
                +.00092*window(h,-.0056,.0065)+.00067*window(z,1.567,.008))
    bow = lip*window(h,0,.006)*(.00073*window(a,.008,.010)-.00031*window(a,0,.0055))
    nasal = -.00146*window(x,0,.014)*window(z,1.641,.010)*ramp((-.047-y)/.019)
    plane = window(a,.048,.025)*window(y,-.045,.047)*(.00135*window(z,1.609,.024)
            -.00095*window(z,1.577,.021)-.00038*window(z,1.560,.011))
    base = Vector((0,oral+nasal+plane,bow))
    side = "R" if x < 0 else "L"
    support = supports[side]
    d = p-support["center"]
    rim = lower.get(round(x*1000))
    hollow = 0. if rim is None else .00074*window(rim-z,.0042,.0043)*ramp((a-.024)/.007)*ramp((.057-a)/.009)*window(y,-.057,.023)
    fields[i] = {"base": base, "axis": support["axis"], "radius": math.sqrt((d.x/.015)**2+
                 (d.y/.021)**2+(d.z/.011)**2), "gate": support["gain"]*ramp((a-.033)/.008)
                 *ramp((1.670-z)/.006), "hollow": hollow}

def apply(case):
    shifts = {}
    for i,f in fields.items():
        roll = 1-ramp((f["radius"]/case["spread"]-.16)/.84)
        d = f["base"]+f["axis"]*(case["lift"]*f["gate"]*roll)
        d.y += case["lower"]*f["hollow"]
        if d.length_squared > 0:
            shifts[i] = d
    for i,co in enumerate(reference):
        key.data[i].co = co+inverse @ shifts[i] if i in shifts else co
    key.value = 1.
    body.update_tag(refresh={'DATA'})
    bpy.context.view_layer.update()
    return shifts

def rank(metrics):
    score = 0.
    for label,m in metrics.items():
        view,side = label
        old = before[label]
        a = m["area_mm2"]
        score += (45. if old["gaze_sample_visible"] and not m["gaze_sample_visible"] else 0.)
        if view == "front":
            score += 3.*max(0.,m["max_mm"]-max(1.,old["max_mm"]))+.26*max(0.,160.-a,a-195.)
            score += .05*max(0.,abs(a-old["area_mm2"])-6.)
        elif view.endswith(side):
            score += 3.*max(0.,m["max_mm"]-max(2.3,old["max_mm"]))+2.*max(0.,m["p90_mm"]-old["p90_mm"])
            score += .13*max(0,m["over_2mm"]-old["over_2mm"])
        else:
            score += (1. if side == "R" else .65)*(m["max_mm"]+.85*m["p90_mm"])
    return score

cases = [{"lift": mm*.001,"spread": width,"lower": rim} for mm,width,rim in
         ((2.1,.91,.50),(2.7,1.03,.75),(3.3,1.00,.65),(3.9,.93,.75),(3.6,1.14,.40),(2.8,.87,1.))]
trials = []
for case in cases:
    apply(case=case)
    metrics, _ = observe(skin=tree(data=snapshot(obj=body)))
    trials.append({"case": case,"metrics": metrics,"score": rank(metrics=metrics)})
best = min(trials,key=lambda trial: trial["score"])
shifts = apply(case=best["case"])
body.active_shape_key_index = active_key
final = snapshot(obj=body)
after, actual_contacts = observe(skin=tree(data=final))
outside = max(((p-q).length for p,q in zip(original["vertices"],final["vertices"])
               if p.z <= 1.545 or p.z >= 1.674 or p.y >= .008 or abs(p.x) >= .073),default=0.)
assert outside < .000005 and len(original["vertices"]) == len(final["vertices"])
assert topology == (len(body.data.vertices), len(body.data.edges), tuple(len(p.vertices) for p in body.data.polygons))
assert inventory == sorted(o.name for o in col_export.all_objects if o.type == 'MESH')
sections = [{"x_mm": x*1000,"z_mm": z*1000,"y_before_after_m": [depth(skin=s,x=x,z=z) for s in (skin0,tree(data=final))]}
            for x,z in [(0.,j*.001) for j in range(1554,1655,2)]+[(.045,1.577),(-.045,1.609),(.02,1.616),(-.02,1.616)]]
LANDMARKS = {"canthus_support_"+s: tuple(f["center"]) for s,f in supports.items()}
LANDMARKS.update({"gaze_"+s: tuple(patches["front",s]["gaze"]) for s in ("R","L") if patches["front",s]["gaze"] is not None})
print("TARIN_PHASE2 "+json.dumps({"input": bpy.data.filepath,"selected": best["case"],"mask_vertices": len(shifts),
    "peak_xyz_edits": [{"vertex": i,"sample_m": tuple(source[i]),"delta_m": tuple(shifts[i])} for i in
                       sorted(shifts,key=lambda i: shifts[i].length_squared,reverse=True)[:12]],
    "before": {"/".join(k): v for k,v in before.items()},"after": {"/".join(k): v for k,v in after.items()},
    "worst_pairs_m": {"/".join(k): {n: tuple(v[-1][n]) for n in ("skin","optic")} for k,v in actual_contacts.items() if v},
    "trial_scores": [{"case": t["case"],"score": t["score"]} for t in trials],"sections": sections,
    "outside_delta_m": outside,"landmarks": LANDMARKS,"source_tris": sum(n-2 for n in topology[2]),
    "evaluated_tris": sum(len(f)-2 for f in final["faces"]),"source_quads": topology[2].count(4),
    "preserved": ["optical meshes and UVs","ear and hair geometry","neck and body","costume","camera and light rig"]}))