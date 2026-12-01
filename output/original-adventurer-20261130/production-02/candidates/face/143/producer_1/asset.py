from mathutils.bvhtree import BVHTree

body = scene.objects["SM_BaseBody"]
optics = {side: scene.objects[f"SM_Eye_Seated_{side}"] for side in ("L", "R")}
inventory = {obj.name: obj.as_pointer() for obj in scene.objects if obj.type == "MESH"}
head_group = body.vertex_groups["ANAT_Head"]
head_ids = [v.index for v in body.data.vertices if any(g.group == head_group.index for g in v.groups)]
key_name = "Tarin_RefinedCheekAndOrbitalFoundation"
seat = 0.00182
tau = math.tau
front = Vector((0, -1, 0))

def clamp(value, low=0.0, high=1.0):
    return min(high, max(low, value))

def ramp(value, low, high):
    t = clamp(value=(value - low) / (high - low))
    return t * t * (3.0 - 2.0 * t)

def dome(radius):
    return max(0.0, 1.0 - radius * radius) ** 2

def patch(x, z, cx, cz, rx, rz):
    return dome(radius=math.hypot((x - cx) / rx, (z - cz) / rz))

def snapshot(obj):
    eo = obj.evaluated_get(depsgraph=bpy.context.evaluated_depsgraph_get())
    mesh = eo.to_mesh()
    try:
        world = eo.matrix_world.copy()
        vertices = [world @ v.co for v in mesh.vertices]
        polygons = [tuple(p.vertices) for p in mesh.polygons]
    finally:
        eo.to_mesh_clear()
    tree = BVHTree.FromPolygons(vertices, polygons)
    return {"vertices": vertices, "polygons": polygons, "tree": tree}

def ray(tree, point, outward):
    return tree.ray_cast(point + outward * 0.30, -outward, 0.60)[0]

def depth(tree, x, z):
    hit = ray(tree=tree, point=Vector((x, 0, z)), outward=front)
    return hit.y if hit is not None else None

def topology(obj):
    mesh = obj.data
    return (len(mesh.vertices), len(mesh.edges), tuple(tuple(p.vertices) for p in mesh.polygons),
            tuple(layer.name for layer in mesh.uv_layers), tuple(mesh.materials))

def gap(skin, glass, x, z):
    a = depth(tree=skin, x=x, z=z)
    b = depth(tree=glass, x=x, z=z)
    return -1.0 if b is None else 1.0 if a is None else a - b

def aperture(obj, skin):
    data = snapshot(obj=obj)
    pts, glass = data["vertices"], data["tree"]
    lo = Vector(tuple(min(p[i] for p in pts) for i in range(3)))
    hi = Vector(tuple(max(p[i] for p in pts) for i in range(3)))
    center = (lo + hi) * 0.5
    rx, rz = (hi.x - lo.x) * 0.5, (hi.z - lo.z) * 0.5
    assert min(rx, rz) > 0.003, obj.name
    choices = []
    for i in range(-5, 6):
        for j in range(-4, 5):
            u, v = i / 6, j / 5
            x, z = center.x + u * rx, center.z + v * rz
            g = gap(skin=skin, glass=glass, x=x, z=z)
            if g > 0.00012:
                choices.append((min(g, 0.012) - 0.004 * (u*u + v*v), x, z))
    assert choices, f"No exposed optic on {obj.name}"
    _, cx, cz = max(choices)
    n = 48
    radii = []
    length = math.hypot(2 * rx, 2 * rz) + 0.001
    for k in range(n):
        a = tau * k / n
        ux, uz = math.cos(a), math.sin(a)
        low, high = 0.0, length
        for sample in range(1, 33):
            r = length * sample / 32
            if gap(skin=skin, glass=glass, x=cx + r*ux, z=cz + r*uz) <= 0.00006:
                high = r
                break
            low = r
        for iteration in range(9):
            r = (low + high) * 0.5
            if gap(skin=skin, glass=glass, x=cx + r*ux, z=cz + r*uz) > 0.00006:
                low = r
            else:
                high = r
        radii.append((low + high) * 0.5)
    filtered = [0.15*radii[(k-1) % n] + 0.70*r + 0.15*radii[(k+1) % n] for k,r in enumerate(radii)]
    return {"tree": glass, "center": center, "x": cx, "z": cz, "radii": filtered,
            "rx": rx, "rz": rz, "matrix": obj.matrix_world.copy(), "topology": topology(obj)}

def contour(fit, x, z):
    dx, dz = x - fit["x"], z - fit["z"]
    angle = math.atan2(dz, dx) % tau
    radii = fit["radii"]
    k = angle * len(radii) / tau
    i = int(k)
    frac = k - i
    r = radii[i % len(radii)] * (1-frac) + radii[(i+1) % len(radii)] * frac
    return math.hypot(dx, dz) - r, math.sin(angle), math.cos(angle)

def face_delta(p, fit, skin):
    x, z, cx, cz = p.x, p.z, fit["x"], fit["z"]
    side = 1 if cx > 0 else -1
    if x * side <= 0.004 or abs(x - cx) > 0.058 or not cz-0.064 < z < cz+0.022:
        return 0.0
    skin_y = depth(tree=skin, x=x, z=z)
    if skin_y is None:
        return 0.0
    band = 1.0 - ramp(value=p.y-skin_y, low=0.0025, high=0.009)
    if band <= 0.0:
        return 0.0
    d, sin_a, cos_a = contour(fit=fit, x=x, z=z)
    convergence = abs(cos_a) ** 6
    margin = d + 0.00012 + 0.00027 * convergence
    malar = -0.00285 * patch(x=x, z=z, cx=cx+side*0.009, cz=cz-0.024, rx=0.026, rz=0.020)
    submalar = 0.0022 * patch(x=x, z=z, cx=cx+side*0.019, cz=cz-0.041, rx=0.025, rz=0.019)
    cheek = (malar + submalar) * ramp(value=side*x, low=0.024, high=0.039)
    cheek *= ramp(value=z, low=cz-0.054, high=cz-0.047)
    dy = cheek * (1.0 - 0.94*dome(radius=margin/0.005))
    if margin < 0.005:
        upper = ramp(value=sin_a, low=-0.18, high=0.30)
        ridge_dist = 0.00125 + 0.00060 * upper
        ridge = (0.00064 + 0.00053*upper) * dome(radius=(margin-ridge_dist)/0.0021)
        dy -= ridge * (1.0 - 0.86*convergence)
        optic_y = depth(tree=fit["tree"], x=x, z=z)
        if optic_y is not None:
            target = optic_y + seat - 0.00022 - clamp(value=0.71*margin, low=-0.0011, high=0.00135)
            wrap = clamp(value=target-skin_y, low=-0.0027, high=0.0031)
            dy += wrap * dome(radius=margin/0.0044)
            if margin < -0.0007:
                room = clamp(value=optic_y+seat+0.00045-skin_y, high=0.0029)
                weight = ramp(value=-margin, low=0.0007, high=0.0026)
                dy = dy + weight * max(0.0, room-dy) if room > 0 else dy
    return band * clamp(value=dy, low=-0.0032, high=0.0032)

def lateral(tree, side, y, z):
    hit = ray(tree=tree, point=Vector((0, y, z)), outward=Vector((side, 0, 0)))
    return hit.x * side if hit is not None else 0.0

def locate_ear(skin, fit, side):
    cy = fit["center"].y + 0.080
    cz = fit["center"].z - 0.008
    best = {"score": 0.0}
    for iy in range(-6, 7):
        for iz in range(-4, 5):
            y, z = cy + iy*0.003, cz + iz*0.003
            bowl = lateral(tree=skin, side=side, y=y, z=z)
            rear = lateral(tree=skin, side=side, y=y+0.010, z=z+0.006)
            behind = lateral(tree=skin, side=side, y=y+0.020, z=z+0.006)
            upper = lateral(tree=skin, side=side, y=y+0.004, z=z+0.019)
            above = lateral(tree=skin, side=side, y=y+0.005, z=z+0.028)
            back_fall = rear - behind
            top_fall = upper - above
            bowl_rise = max(rear, upper) - bowl
            if min(bowl, behind, above) < 0.048 or bowl_rise < 0.0007 or back_fall < 0.0014:
                continue
            score = back_fall + 0.7*min(top_fall, 0.006) + 0.75*min(bowl_rise, 0.004)
            score -= 0.033*math.hypot(y-cy, z-cz)
            if score > best["score"]:
                best = {"score": score, "y": y, "z": z, "side": side}
    return best if best["score"] >= 0.0037 else None

def ear_delta(p, ear, skin):
    y, z, side = ear["y"], ear["z"], ear["side"]
    yy, zz = p.y-y, p.z-z
    if p.x*side < 0.055 or abs(yy) > 0.014 or not -0.029 < zz < 0.018:
        return Vector((0, 0, 0))
    surf = lateral(tree=skin, side=side, y=p.y, z=p.z)
    weight = 1.0 - ramp(value=surf-p.x*side, low=0.0013, high=0.005)
    t = clamp(value=(zz+0.011)/0.026)
    crest_y = 0.0010 + 0.0037*math.sin(math.pi*t) + 0.0010*t
    fold = 0.00165 * math.sin(math.pi*t)**1.25 * dome(radius=(yy-crest_y)/0.0056)
    lobe = patch(x=yy, z=zz, cx=-0.0045, cz=-0.021, rx=0.0082, rz=0.008)
    tip = patch(x=yy, z=zz, cx=-0.0035, cz=-0.025, rx=0.006, rz=0.005)
    return Vector((side*(fold+0.00135*lobe), -0.00055*lobe, 0.00067*tip))*weight

def viewport_exposure(skin, glass, fit, outward):
    right = Vector((-outward.y, outward.x, 0)).normalized()
    exposed, total = 0, 0
    span = math.hypot(fit["rx"], fit["rz"]) + 0.006
    for i in range(-20, 21):
        for j in range(-16, 17):
            p = fit["center"] + right*(span*i/20) + Vector((0, 0, span*j/16))
            g = ray(tree=glass, point=p, outward=outward)
            if g is None:
                continue
            total += 1
            s = ray(tree=skin, point=p, outward=outward)
            exposed += int(s is None or (g-s).dot(outward) > 0.00003)
    return {"visible_samples": exposed, "optic_samples": total}

bpy.context.view_layer.update()
before = snapshot(obj=body)
original_topology = topology(obj=body)
fits = {side: aperture(obj=obj, skin=before["tree"]) for side, obj in optics.items()}
has_companion_ear = any(obj.type == "MESH" and obj.name.startswith("SM_Ear") for obj in scene.objects)
ears = {} if has_companion_ear else {
    side: ear for side, fit in fits.items()
    if (ear := locate_ear(skin=before["tree"], fit=fit, side=1 if side == "L" else -1)) is not None
}

keys = body.data.shape_keys
if keys is None:
    body.shape_key_add(name="Basis", from_mix=False)
    keys = body.data.shape_keys
assert keys.use_relative and key_name not in keys.key_blocks
reference = keys.reference_key
key = body.shape_key_add(name=key_name, from_mix=True)
key.relative_key = reference
world = body.matrix_world.copy()
inverse = world.to_3x3().inverted()
cage = [world @ v.co for v in key.data]
eval_pts = before["vertices"]
same_cage = len(eval_pts) == len(cage) and max((a-b).length for a,b in zip(eval_pts,cage)) < 0.004
positions = eval_pts if same_cage else cage
head = [positions[i] for i in head_ids]
assert head and max(p.z for p in head) > 1.70
changed = 0
max_offset = 0.0
for i, p in enumerate(positions):
    delta = Vector((0, 0, 0))
    if 1.565 < p.z < 1.724:
        side = "L" if p.x >= 0 else "R"
        delta.y = face_delta(p=p, fit=fits[side], skin=before["tree"])
        if side in ears:
            delta += ear_delta(p=p, ear=ears[side], skin=before["tree"])
    local = inverse @ delta
    key.data[i].co = reference.data[i].co + local
    changed += int(delta.length > 0.000001)
    max_offset = max(max_offset, delta.length)
    assert (key.data[i].co - reference.data[i].co - local).length < 0.000001

assert changed > 0
key.value = 1.0
targets = {}
for side, obj in optics.items():
    target = fits[side]["matrix"].copy()
    target.translation = target.translation + Vector((0, seat, 0))
    targets[side] = target
    obj.matrix_world = target

bpy.context.view_layer.update()
after = snapshot(obj=body)
assert topology(obj=body) == original_topology and before["polygons"] == after["polygons"]
assert inventory == {obj.name: obj.as_pointer() for obj in scene.objects if obj.type == "MESH"}
unscoped = max(((a-b).length for a,b in zip(before["vertices"],after["vertices"]) if a.z < 1.535), default=0.0)
assert unscoped < 0.000002, f"Unexpected body drift: {unscoped:.8f} m"
assert max((a-b).length for a,b in zip(before["vertices"],after["vertices"])) > 0.0001

LANDMARKS = {}
report = {"source_controls_changed": changed, "max_source_delta_m": max_offset,
          "outside_face_max_delta_m": unscoped, "continuous_ear_folds": sorted(ears),
          "visual_review": "pending harness renders", "eyes": {}}
directions = {"front": front, "three_quarter": Vector((-0.58,-0.815,0)).normalized(),
              "right_profile": Vector((-1,0,0))}
for side, obj in optics.items():
    target, fit = targets[side], fits[side]
    assert max(abs(obj.matrix_world[r][c]-target[r][c]) for r in range(4) for c in range(4)) < 0.000002
    assert topology(obj=obj) == fit["topology"]
    glass = snapshot(obj=obj)["tree"]
    LANDMARKS[f"eye_{side}"] = tuple(fit["center"] + Vector((0, seat, 0)))
    report["eyes"][side] = {"delta_y_m": obj.matrix_world.translation.y-fit["matrix"].translation.y}
    for name, outward in directions.items():
        old = viewport_exposure(skin=before["tree"], glass=fit["tree"], fit=fit, outward=outward)
        new = viewport_exposure(skin=after["tree"], glass=glass, fit=fit, outward=outward)
        report["eyes"][side][name] = {"before": old, "after": new}
    for name, direction in (("inner", -1 if side == "L" else 1), ("outer", 1 if side == "L" else -1)):
        idx = 0 if direction == 1 else len(fit["radii"])//2
        x, z = fit["x"] + direction*fit["radii"][idx], fit["z"]
        y = depth(tree=after["tree"], x=x, z=z)
        if y is not None:
            LANDMARKS[f"canthus_{name}_{side}"] = (x,y,z)

print(json.dumps(report, sort_keys=True))