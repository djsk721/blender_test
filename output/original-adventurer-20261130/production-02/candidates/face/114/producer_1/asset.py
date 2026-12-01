from mathutils.bvhtree import BVHTree

def snapshot(*, obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        world = evaluated.matrix_world.copy()
        points = [world @ vertex.co for vertex in mesh.vertices]
        faces = [tuple(poly.vertices) for poly in mesh.polygons]
        return {"points": points, "faces": faces, "tris": sum(len(face) - 2 for face in faces)}
    finally:
        evaluated.to_mesh_clear()

def tree(*, sample):
    return BVHTree.FromPolygons(sample["points"], sample["faces"], all_triangles=False)

def clamp(*, value, lo, hi):
    return max(lo, min(hi, value))

def smooth(*, lo, hi, value):
    u = clamp(value=(value - lo) / (hi - lo), lo=0.0, hi=1.0)
    return u * u * (3.0 - 2.0 * u)

def median(*, values):
    ordered = sorted(values)
    n = len(ordered)
    return (ordered[n // 2] + ordered[(n - 1) // 2]) * 0.5

def safe_name(*, obj):
    return obj.name.lower().replace("_", "")

def ear_envelopes(*, center_y):
    clouds = {-1: [], 1: []}
    for obj in col_export.all_objects:
        if obj.type != "MESH" or not safe_name(obj=obj).startswith(("smear", "smheadear")):
            continue
        for p in snapshot(obj=obj)["points"]:
            if abs(p.x) > 0.045 and 1.585 < p.z < 1.706:
                clouds[1 if p.x > 0.0 else -1].append(p)
    boxes = {}
    for side, pts in clouds.items():
        if pts:
            y0, y1 = min(p.y for p in pts), max(p.y for p in pts)
            z0, z1 = min(p.z for p in pts), max(p.z for p in pts)
            boxes[side] = {"y": (y0 + y1) * 0.5, "hy": max(0.010, (y1-y0)*0.5),
                           "z": (z0 + z1) * 0.5, "hz": max(0.021, (z1-z0)*0.5)}
        else:
            boxes[side] = {"y": center_y + 0.017, "hy": 0.015, "z": 1.646, "hz": 0.031}
    return boxes

def ear_weight(*, box, y, z):
    d = math.hypot((y - box["y"]) / (box["hy"] + 0.003),
                   (z - box["z"]) / (box["hz"] + 0.002))
    return smooth(lo=1.0, hi=1.22, value=d)

def contour(*, points, center_y, count):
    step = math.tau / count
    cells = [[] for i in range(count)]
    for p in points:
        if math.hypot(p.x, p.y - center_y) < 0.030:
            continue
        a = math.atan2(p.x, center_y - p.y)
        cells[round(a / step) % count].append(p.z)
    occupied = {i: min(cell) for i, cell in enumerate(cells) if cell}
    assert len(occupied) >= count // 4, "Cropped scalp does not span the expected skull arc"
    edge = [0.0] * count
    for i in range(count):
        if i in occupied:
            edge[i] = occupied[i]
        else:
            back = next(k for k in range(1, count) if (i-k) % count in occupied)
            fore = next(k for k in range(1, count) if (i+k) % count in occupied)
            edge[i] = (fore * occupied[(i-back) % count] + back * occupied[(i+fore) % count]) / (fore+back)
    fair = edge.copy()
    for _ in range(5):
        fair = [(fair[(i-2) % count] + 4*fair[(i-1) % count] + 6*fair[i] +
                 4*fair[(i+1) % count] + fair[(i+2) % count]) / 16.0 for i in range(count)]
    return {"edge": edge, "fair": fair, "step": step}

def lookup(*, values, angle, step):
    t = angle / step
    i = math.floor(t)
    f = t - i
    return (1-f) * values[i % len(values)] + f * values[(i+1) % len(values)]

def radius_at(*, surface, center_y, angle, z):
    aim = Vector((math.sin(angle), -math.cos(angle), 0.0))
    origin = Vector((0.0, center_y, z))
    hit, normal, index, distance = surface.ray_cast(origin + 0.24 * aim, -aim, 0.24)
    return None if hit is None else 0.24 - distance

def hemisphere_weight(*, angle):
    return smooth(lo=0.83, hi=1.25, value=abs(angle))

def fit_vertex(*, p, profile, skin, shell, center_y, ears):
    r = math.hypot(p.x, p.y - center_y)
    if r < 0.034 or p.z >= 1.724:
        return Vector((0.0, 0.0, 0.0))
    a = math.atan2(p.x, center_y - p.y)
    box = ears[1 if p.x >= 0.0 else -1]
    raw = lookup(values=profile["edge"], angle=a, step=profile["step"])
    fair = lookup(values=profile["fair"], angle=a, step=profile["step"])
    height = max(0.0, p.z - raw)
    w = hemisphere_weight(angle=a)
    w *= 1.0 - smooth(lo=1.699, hi=1.724, value=p.z)
    w *= ear_weight(box=box, y=p.y, z=p.z)
    if w < 1e-4 or height > 0.034:
        return Vector((0.0, 0.0, 0.0))
    aft = math.exp(-((p.y - box["y"] - box["hy"] - 0.007) / 0.021)**2)
    temple = math.exp(-((abs(a) - 1.22) / 0.28)**2)
    seat = 1.0 - smooth(lo=0.001, hi=0.016, value=height)
    return_weight = smooth(lo=1.582, hi=1.611, value=p.z)
    dz = clamp(value=0.92 * (fair - raw) - return_weight * (0.0015*aft + 0.00085*temple),
               lo=-0.0034, hi=0.0030) * w * seat
    xz = p.z + dz
    if dz < 0.0:
        dz *= ear_weight(box=box, y=p.y, z=xz)
        xz = p.z + dz
    gaps = []
    for da in (0.0, -0.025, 0.025):
        for lift in (0.0007, 0.0024):
            az = a + da
            skull_r = radius_at(surface=skin, center_y=center_y, angle=az, z=xz+lift)
            shell_r = radius_at(surface=shell, center_y=center_y, angle=az, z=p.z+lift)
            if skull_r is None or shell_r is None:
                continue
            if abs(shell_r-r) > 0.009 or abs(skull_r-shell_r) > 0.017:
                continue
            sy = center_y - skull_r * math.cos(az)
            if ear_weight(box=box, y=sy, z=xz+lift) < 0.97:
                continue
            gaps.append(shell_r-skull_r)
    dr = 0.0
    if gaps:
        gap = median(values=gaps)
        lift = max(0.0, 0.0015-gap)
        settle = max(0.0, gap-0.0048)
        dr = min(0.0054, lift) - min(0.0013, settle) * max(aft, temple)
        dr *= w * (1.0 - smooth(lo=0.008, hi=0.033, value=height))
    return Vector((dr*math.sin(a), -dr*math.cos(a), dz))

def coverage(*, shell, skin, profile, center_y, ears):
    gaps = []
    missing = 0
    for i, z0 in enumerate(profile["edge"]):
        a = (i * profile["step"] + math.pi) % math.tau - math.pi
        if hemisphere_weight(angle=a) < 0.80:
            continue
        for offset in (0.0022, 0.0049, 0.0082):
            z = z0 + offset
            if z >= 1.724:
                continue
            r = radius_at(surface=skin, center_y=center_y, angle=a, z=z)
            if r is None:
                continue
            y = center_y - r*math.cos(a)
            if ear_weight(box=ears[1 if a >= 0.0 else -1], y=y, z=z) < 0.98:
                continue
            h = radius_at(surface=shell, center_y=center_y, angle=a, z=z)
            if h is None:
                missing += 1
            else:
                gaps.append(h-r)
    return {"rays_with_shell": len(gaps), "no_shell": missing,
            "buried": sum(g <= 0.0 for g in gaps),
            "median_clearance_mm": round(1000.0 * median(values=gaps), 3) if gaps else None}

def refit():
    obj = scene.objects["SM_Hair_CroppedScalp"]
    body = scene.objects["SM_BaseBody"]
    assert obj.type == body.type == "MESH" and obj.data.users == 1
    key_name = "Tarin_CroppedScalp_ContourRefit"
    keys = obj.data.shape_keys
    if keys is not None:
        assert keys.use_relative and keys.key_blocks.get(key_name) is None
    bpy.context.view_layer.update()
    prior = snapshot(obj=obj)
    head = snapshot(obj=body)
    skin = tree(sample=head)
    shell = tree(sample=prior)
    y_mid = []
    for z in (1.691, 1.699, 1.707, 1.715):
        front = radius_at(surface=skin, center_y=0.0, angle=0.0, z=z)
        back = radius_at(surface=skin, center_y=0.0, angle=math.pi, z=z)
        if front is not None and back is not None:
            y_mid.append((back-front)*0.5)
    assert y_mid, "Could not bracket the evaluated skull"
    cy = median(values=y_mid)
    ears = ear_envelopes(center_y=cy)
    profile = contour(points=prior["points"], center_y=cy, count=144)
    active = obj.active_shape_key_index
    world = obj.matrix_world.copy()
    inv = world.to_3x3().inverted()
    cage_count = len(obj.data.vertices)
    if len(prior["points"]) == cage_count:
        cage = prior["points"]
    elif keys is None:
        cage = [world @ v.co for v in obj.data.vertices]
    else:
        sample_key = obj.shape_key_add(name="Tarin_WorkingCageSample", from_mix=True)
        try:
            cage = [world @ v.co for v in sample_key.data]
        finally:
            obj.shape_key_remove(sample_key)
            obj.active_shape_key_index = active
    deltas = [fit_vertex(p=p, profile=profile, skin=skin, shell=shell, center_y=cy, ears=ears) for p in cage]
    changed = sum(d.length_squared > 1e-12 for d in deltas)
    assert changed > 0, "No eligible temple or nape vertices"
    before = coverage(shell=shell, skin=skin, profile=profile, center_y=cy, ears=ears)
    new_basis = None
    if keys is None:
        new_basis = obj.shape_key_add(name="Basis", from_mix=False)
    basis = obj.data.shape_keys.reference_key
    key = obj.shape_key_add(name=key_name, from_mix=False)
    try:
        key.relative_key = basis
        for i, delta in enumerate(deltas):
            key.data[i].co = basis.data[i].co + inv @ delta
        key.value = 1.0
        obj.active_shape_key_index = active
        obj.data.update()
        bpy.context.view_layer.update()
        out = snapshot(obj=obj)
        if out["faces"] != prior["faces"] or len(out["points"]) != len(prior["points"]):
            raise RuntimeError("Refit changed evaluated scalp topology")
        crown_before = max(p.z for p in prior["points"])
        crown_after = max(p.z for p in out["points"])
        if abs(crown_before - crown_after) > 0.00005:
            raise RuntimeError("Refit changed the protected scalp crown")
        moved = max((p-q).length for p, q in zip(out["points"], prior["points"]))
        if not (1e-5 < moved < 0.0075):
            raise RuntimeError("Evaluated scalp displacement is outside the refit envelope")
        after = coverage(shell=tree(sample=out), skin=skin, profile=profile, center_y=cy, ears=ears)
    except Exception:
        obj.shape_key_remove(key)
        if new_basis is not None:
            obj.shape_key_remove(new_basis)
        obj.active_shape_key_index = active
        bpy.context.view_layer.update()
        raise
    print(json.dumps({"edited_mesh": obj.name, "shape_key": key_name, "source_vertices_edited": changed,
                      "source_triangles": sum(len(p.vertices)-2 for p in obj.data.polygons),
                      "evaluated_triangles": out["tris"], "scalp_crown_z_m": crown_after,
                      "max_evaluated_delta_mm": round(1000.0*moved, 3),
                      "wearing_edge_probe_before": before, "wearing_edge_probe_after": after,
                      "remaining_review_regions": ["eyes", "face"]}))

refit()