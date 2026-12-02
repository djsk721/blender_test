body = bpy.data.objects["SM_BaseBody"]
assert body.type == "MESH" and body.vertex_groups.get("ANAT_Head") is not None
stamp = "tarin_silhouette_pose_v1"
world = body.matrix_world.copy()
local = world.inverted()
keys = body.data.shape_keys
basis = keys.reference_key.data if keys else body.data.vertices
source = [world @ v.co for v in basis]
front = Vector((0, -1, 0))
up = Vector((0, 0, 1))
targets = {"upper_drop_deg": 35.0, "elbow_flex_deg": 10.0, "wrist_out_deg": 4.0,
           "ankle_spacing_m": .24, "ankle_z_m": .13, "knee_z_m": .49,
           "hip_z_m": .94, "shoulder_z_m": 1.47, "toe_out_deg": 5.0}

def smooth(*, x, lo, hi):
    t = min(1.0, max(0.0, (x - lo) / (hi - lo)))
    return t * t * (3.0 - 2.0 * t)

def anchors(*, sign):
    rows = {"shoulder": (.1861, .0537, 1.4484), "elbow": (.2914, .0733, 1.2114),
            "wrist": (.3877, .0373, .9549), "hand": (.4159, .0387, .8467),
            "hip": (.07434, .01697, .94), "knee": (.0918, .0383, .4791),
            "ankle": (.1053, .0398, .0969)}
    return {name: Vector((sign*x, y, z)) for name, (x, y, z) in rows.items()}

def toe_angle(*, points, sign):
    foot = [p for p in points if p.x*sign > .025 and p.z < .055]
    lo, hi = min(p.y for p in foot), max(p.y for p in foot)
    step = .17*(hi-lo)
    toe = [p.x for p in foot if p.y <= lo+step]
    heel = [p.x for p in foot if p.y >= hi-step]
    dx = .5*(min(toe)+max(toe)-min(heel)-max(heel))
    return math.atan2(dx, hi-lo-step)

def arm_plan(*, a, sign):
    s, e, w, h = (a[n] for n in ("shoulder", "elbow", "wrist", "hand"))
    u, f = (e-s).normalized(), (w-e).normalized()
    angle = math.radians(targets["upper_drop_deg"])
    span = math.sqrt(1-u.y*u.y)
    nu = Vector((sign*span*math.cos(angle), u.y, -span*math.sin(angle)))
    forward = (front - nu*front.dot(nu)).normalized()
    flex = math.radians(targets["elbow_flex_deg"])
    nf = nu*math.cos(flex) + forward*math.sin(flex)
    ru = u.rotation_difference(nu)
    rf = (ru @ f).rotation_difference(nf)
    outward = Vector((sign, 0, 0))
    outward = (outward-nf*outward.dot(nf)).normalized()
    dev = math.radians(targets["wrist_out_deg"])
    nh = nf*math.cos(dev) + outward*math.sin(dev)
    rh = (rf @ (ru @ (h-w).normalized())).rotation_difference(nh)
    ns = Vector((s.x, s.y, targets["shoulder_z_m"]))
    ne, nw = ns+nu*(e-s).length, ns+nu*(e-s).length+nf*(w-e).length
    return {"shoulder": ns, "elbow": ne, "wrist": nw, "upper_q": ru, "fore_q": rf,
            "hand_q": rh, "elbow_axis": (u+f).normalized(), "wrist_axis": f}

def arm_warp(*, p, a, plan, sign):
    x = p.x*sign
    root = smooth(x=x, lo=.132, hi=.225)
    root *= 1.0-smooth(x=p.z, lo=1.487, hi=1.538)
    if root == 0.0 or p.z < .70:
        return p
    q = plan["shoulder"] + plan["upper_q"] @ (p-a["shoulder"])
    elbow = smooth(x=(p-a["elbow"]).dot(plan["elbow_axis"]), lo=-.048, hi=.048)
    wrist = smooth(x=(p-a["wrist"]).dot(plan["wrist_axis"]), lo=-.017, hi=.032)
    q = q.lerp(plan["elbow"] + plan["fore_q"] @ (q-plan["elbow"]), elbow)
    q = q.lerp(plan["wrist"] + plan["hand_q"] @ (q-plan["wrist"]), wrist)
    return p.lerp(q, root*smooth(x=p.z, lo=.70, hi=.78))

def leg_warp(*, p, a, goal, yaw):
    ankle, knee, hip = (a[n] for n in ("ankle", "knee", "hip"))
    da, dk = goal["ankle"]-ankle, goal["knee"]-knee
    z = p.z
    d = da.lerp(dk, smooth(x=z, lo=ankle.z, hi=knee.z))
    d *= 1.0-smooth(x=z, lo=knee.z, hi=hip.z)
    d.z *= smooth(x=z, lo=.025, hi=ankle.z)
    twist = yaw*(1.0-smooth(x=z, lo=.055, hi=.155))
    rotated = ankle + Matrix.Rotation(twist, 3, 'Z') @ (p-ankle)
    return rotated + d*smooth(x=abs(p.x), lo=0.0, hi=.052)

if stamp not in body:
    plans = {}
    LANDMARKS = {"chin": (.0002056, -.087456, 1.559621)}
    for side, sign in {"L": 1, "R": -1}.items():
        a = anchors(sign=sign)
        arm = arm_plan(a=a, sign=sign)
        leg = {"hip": a["hip"], "knee": Vector((sign*.097, .021, targets["knee_z_m"])),
               "ankle": Vector((sign*targets["ankle_spacing_m"]/2, a["ankle"].y, targets["ankle_z_m"]))}
        yaw = sign*math.radians(targets["toe_out_deg"])-toe_angle(points=source, sign=sign)
        plans[sign] = {"a": a, "arm": arm, "leg": leg, "yaw": yaw}
        for name in ("shoulder", "elbow", "wrist", "hip", "knee", "ankle"):
            LANDMARKS[f"{name}_{side}"] = tuple(arm[name] if name in arm else leg[name])
    for block in keys.key_blocks if keys else [None]:
        for vertex in block.data if block else body.data.vertices:
            p = world @ vertex.co
            sign = 1 if p.x >= 0 else -1
            plan = plans[sign]
            if p.z < .94 and abs(p.x) < .22:
                q = leg_warp(p=p, a=plan["a"], goal=plan["leg"], yaw=plan["yaw"])
            else:
                q = arm_warp(p=p, a=plan["a"], plan=plan["arm"], sign=sign)
            if (q-p).length_squared > 1e-18:
                vertex.co = local @ q
    body.data.update()
    body[stamp] = json.dumps(LANDMARKS)
else:
    LANDMARKS = json.loads(body[stamp])

bpy.context.view_layer.update()
evaluated = body.evaluated_get(bpy.context.evaluated_depsgraph_get())
posed = [evaluated.matrix_world @ v.co for v in evaluated.data.vertices]
ground, crown = min(p.z for p in posed), max(posed, key=lambda p: p.z)
LANDMARKS["crown"] = tuple(crown)
qa = {"ground_z_m": ground, "bare_height_m": crown.z-ground, "target_hair_crown_z_m": 1.79,
      "source_tris": sum(len(p.vertices)-2 for p in body.data.polygons),
      "evaluated_tris": sum(len(p.vertices)-2 for p in evaluated.data.polygons),
      "quad_ratio": sum(len(p.vertices)==4 for p in body.data.polygons)/len(body.data.polygons),
      "uv_layers": len(body.data.uv_layers), "anchor_method": "Tracked joint centers from surveyed input"}
for side, sign in {"L": 1, "R": -1}.items():
    s, e, w = (Vector(LANDMARKS[f"{n}_{side}"]) for n in ("shoulder", "elbow", "wrist"))
    u = e-s
    qa[side] = {"upper_drop_deg": math.degrees(math.atan2(-u.z, abs(u.x))),
                "elbow_flex_deg": math.degrees(u.angle(w-e)),
                "measured_toe_out_deg": sign*math.degrees(toe_angle(points=posed, sign=sign)),
                "contact_z_m": min(p.z for p in posed if sign*p.x > .025)}
body["tarin_pose_qa"] = json.dumps(qa)
print(json.dumps({"stage": "silhouette_pose", "targets": targets, "LANDMARKS": LANDMARKS, "qa": qa}))