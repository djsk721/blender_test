from mathutils.bvhtree import BVHTree

body = scene.objects["SM_BaseBody"]
inventory = sorted(o.name for o in scene.objects if o.type == "MESH")
active_index = body.active_shape_key_index
old_keys = {k.name: k.value for k in body.data.shape_keys.key_blocks} if body.data.shape_keys else {}
source_signature = (len(body.data.vertices), len(body.data.edges), len(body.data.polygons),
                    tuple(body.data.uv_layers.keys()), tuple(body.vertex_groups.keys()))
front = Vector((0, 1, 0))

def snapshot(*, obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        transform = evaluated.matrix_world.copy()
        mesh.calc_loop_triangles()
        return {"points": [(transform @ v.co) * 1000 for v in mesh.vertices],
                "faces": [tuple(p.vertices) for p in mesh.polygons],
                "triangles": len(mesh.loop_triangles)}
    finally:
        evaluated.to_mesh_clear()

def surface(*, data):
    return BVHTree.FromPolygons(data["points"], data["faces"]) if data["faces"] else None

def combined(*, objects):
    points, faces = [], []
    for obj in objects:
        data = snapshot(obj=obj)
        offset = len(points)
        points.extend(data["points"])
        faces.extend(tuple(offset + i for i in face) for face in data["faces"])
    return surface(data={"points": points, "faces": faces})

def hit(*, tree, x, z):
    return tree.ray_cast(Vector((x, -240, z)), front, 440)[0] if tree is not None else None

def smooth(*, a, b, x):
    u = max(0.0, min(1.0, (x-a)/(b-a)))
    return u*u*u*(10.0+u*(-15.0+6.0*u))

def band(*, x, lo, inner_lo, inner_hi, hi):
    return smooth(a=lo, b=inner_lo, x=x) * smooth(a=hi, b=inner_hi, x=x)

def dome(*, x):
    return max(0.0, 1.0-x*x)**3

def clamp(*, x, lo, hi):
    return max(lo, min(hi, x))

bpy.context.view_layer.update()
base = snapshot(obj=body)
skin = surface(data=base)
globe_objects, brow_objects = [], []
for obj in scene.objects:
    if obj == body or obj.type != "MESH" or obj.hide_render:
        continue
    name = obj.name.lower()
    if any(tag in name for tag in ("brow", "scar")):
        brow_objects.append(obj)
    elif "lid" not in name and "lash" not in name and (
        name.startswith(("sm_eye", "eye_")) or
        any(m and any(tag in m.name.lower() for tag in ("sclera", "iris", "pupil")) for m in obj.data.materials)
    ):
        globe_objects.append(obj)
globe = combined(objects=globe_objects)
brow = combined(objects=brow_objects)
source = base["points"]
same_vertex_count = len(source) == len(body.data.vertices)
if not same_vertex_count:
    mix = body.shape_key_add(name="F089_MixProbe", from_mix=True) if old_keys else None
    coords = mix.data if mix else body.data.vertices
    source = [(body.matrix_world @ v.co)*1000 for v in coords]
    if mix:
        body.shape_key_remove(mix)

def trace_aperture(*, tree):
    rows = {}
    if globe is None:
        return rows
    for side in (-1, 1):
        for ax in range(16, 51):
            x = side*ax
            runs, current_run = [], []
            for i in range(117):
                z = 1641.0 + .25*i
                e, p = hit(tree=globe, x=x, z=z), hit(tree=tree, x=x, z=z)
                if e is not None and (p is None or p.y-e.y > .09):
                    current_run.append(z)
                elif current_run:
                    runs.append(current_run)
                    current_run = []
            if current_run:
                runs.append(current_run)
            best = max(runs, key=len, default=[])
            if len(best) >= 4:
                rows[side*ax] = {"lower": best[0]-.125, "upper": best[-1]+.125}
    return rows

aperture = trace_aperture(tree=skin)

def boundary(*, x, edge):
    ax = abs(x)
    side = -1 if x < 0 else 1
    i = math.floor(ax)
    def read(*, col):
        row = aperture.get(side*col)
        if row:
            return row[edge]
        t = min(1.0, abs(col-32)/16.0)
        return (1649.8 + 4.6*t*t) if edge == "lower" else (1662.1 - 5.0*t*t)
    left, right = read(col=i), read(col=i+1)
    return left+(ax-i)*(right-left)

def cheek(*, x, z):
    ax = abs(x)
    dx = ax-34.0
    ridge = 1624.0+.55*dx+.0095*dx**2 if ax <= 54 else 1638.8+.93*(ax-54)-.024*(ax-54)**2
    crest = -2.88 * band(x=ax, lo=24, inner_lo=43, inner_hi=54, hi=67) * dome(x=(z-ridge)/16.8)
    recess = 2.16 * band(x=ax, lo=33, inner_lo=45, inner_hi=55, hi=66) * dome(x=(z-1617.8-.31*(ax-46))/15)
    return crest + recess*smooth(a=4.9, b=11.0, x=ridge-z)

def lid_pad(*, x, z):
    width = band(x=abs(x), lo=23.5, inner_lo=29, inner_hi=41, hi=46)
    margin = smooth(a=.45, b=1.85, x=boundary(x=x, edge="lower")-z)
    return 1.29*width*margin*dome(x=(z-1647.4)/7.7)

def make_guide(*, x):
    top = min(1651.6, boundary(x=x, edge="lower")-.88)
    bottom = min(1641.3, top-5.6)
    span = top-bottom
    ys = []
    for z in (top, top+(-.15*span), bottom+.15*span, bottom):
        p = hit(tree=skin, x=x, z=z)
        if p is None:
            return None
        ys.append(p.y + cheek(x=x, z=z) + lid_pad(x=x, z=z))
    rise = ys[-1]-ys[0]
    if rise < .55:
        return None
    m0, m1 = max(0.0, (ys[1]-ys[0])/.15), max(0.0, (ys[3]-ys[2])/.15)
    factor = min(1.0, 2.9*rise/max(1e-6, math.hypot(m0, m1)))
    return {"top": top, "span": span, "start": ys[0], "end": ys[3], "m0": m0*factor, "m1": m1*factor}

guides = {s*i: make_guide(x=s*i) for s in (-1, 1) for i in range(24, 47)}

def guide_residual(*, g, z, y):
    if g is None:
        return 0.0
    t = (g["top"]-z)/g["span"]
    if not 0.0 < t < 1.0:
        return 0.0
    h = t*t*(3-2*t)
    fitted = (1-h)*g["start"] + h*g["end"] + t*(1-t)*((1-t)*g["m0"]-t*g["m1"])
    return clamp(x=.56*(fitted-y), lo=-.55, hi=.55)*band(x=t, lo=0, inner_lo=.24, inner_hi=.74, hi=1)

def limit_at_globe(*, p, delta):
    e = hit(tree=globe, x=p.x, z=p.z)
    if e is None:
        return delta
    clearance = e.y-p.y
    if clearance <= .4:
        return 0.0
    d = delta*smooth(a=.4, b=1.85, x=clearance)
    return min(d, clearance-.4)

visible = {}
corridor = set()
seeds = []
tol = .66 if same_vertex_count else 2.1
for i, p in enumerate(source):
    ax = abs(p.x)
    if not (1602 < p.z < 1698 and ax < 67 and p.y < 4):
        continue
    q, normal, face, _ = skin.ray_cast(Vector((p.x, -240, p.z)), front, 440)
    if q is None or abs(p.y-q.y) >= tol:
        continue
    weight = smooth(a=tol, b=.10, x=abs(p.y-q.y)) * smooth(a=.05, b=.32, x=-normal.y)
    if weight <= 0:
        continue
    visible[i] = weight
    if 23 < ax < 67 and 1602 < p.z < 1654:
        corridor.add(i)
        if 32 < ax < 59 and 1621 < p.z < 1640:
            seeds.append(i)

adjacent = {i: [] for i in corridor}
for edge in body.data.edges:
    a, b = edge.vertices
    if a in corridor and b in corridor:
        adjacent[a].append(b)
        adjacent[b].append(a)
connected = set(seeds)
pending = seeds[:]
while pending:
    for j in adjacent[pending.pop()]:
        if j not in connected:
            connected.add(j)
            pending.append(j)

lower, upper, dorsal = {}, {}, {}
for i, weight in visible.items():
    p = source[i]
    x, y, z = p
    ax = abs(x)
    if i in connected:
        bone = cheek(x=x, z=z)
        pad = lid_pad(x=x, z=z)
        if 24 <= ax < 46 and 1640 < z < 1652:
            a = math.floor(ax)
            s = -1 if x < 0 else 1
            f = ax-a
            model = y+bone+pad
            trim = ((1-f)*guide_residual(g=guides.get(s*a), z=z, y=model)
                    +f*guide_residual(g=guides.get(s*(a+1)), z=z, y=model))
            t = smooth(a=.55, b=2.25, x=boundary(x=x, edge="lower")-z)
            pad = clamp(x=pad+t*trim, lo=-.30, hi=1.45)
        lower[i] = weight*limit_at_globe(p=p, delta=bone+pad) if z > 1641 else weight*(bone+pad)
    if 15 < ax < 58 and 1663 < z < 1698:
        shelf = 1.91*band(x=ax, lo=15, inner_lo=25, inner_hi=43, hi=58)*dome(x=(z-1682)/15.2)
        support = -.57*band(x=ax, lo=18, inner_lo=27, inner_hi=43, hi=55)*dome(x=(z-1672.3)/8.8)
        margin = smooth(a=1.4, b=6.1, x=z-boundary(x=x, edge="upper"))
        ornament = 1.0
        if brow is not None:
            _, _, _, distance = brow.find_nearest(p, 8.0)
            if distance is not None:
                ornament = smooth(a=1.1, b=5.4, x=distance)
        upper[i] = weight*margin*ornament*limit_at_globe(p=p, delta=shelf+support)
    if ax < 9.8 and 1636.4 < z < 1656.4:
        dorsal[i] = -1.56*weight*dome(x=math.hypot(x/9.8, (z-1646.2)/(9.8 if z < 1646.2 else 10.2)))

inverse = body.matrix_world.to_3x3().inverted()
if body.data.shape_keys is None:
    body.shape_key_add(name="Basis", from_mix=False)

def write_key(*, name, offsets):
    key = body.shape_key_add(name=name, from_mix=False)
    relative = key.relative_key
    for i, v in enumerate(key.data):
        local_delta = inverse @ Vector((0.0, .001*offsets.get(i, 0.0), 0.0))
        v.co = relative.data[i].co + local_delta
    key.value = 1.0
    return {"name": key.name, "vertices": sum(abs(d) > .01 for d in offsets.values()),
            "y_delta_mm": [round(min(offsets.values(), default=0), 3), round(max(offsets.values(), default=0), 3)]}

controls = [write_key(name="F089_LowerOrbit_MalarPlane", offsets=lower),
            write_key(name="F089_SupraorbitalTransition", offsets=upper),
            write_key(name="F089_NasalDorsalBreak", offsets=dorsal)]
body.active_shape_key_index = active_index
body.data.shape_keys.update_tag()
body.update_tag(refresh={"DATA"})
bpy.context.view_layer.update()

final = snapshot(obj=body)
finished = surface(data=final)
assert base["faces"] == final["faces"] and base["triangles"] == final["triangles"]
assert len(base["points"]) == len(final["points"])
assert source_signature == (len(body.data.vertices), len(body.data.edges), len(body.data.polygons),
                            tuple(body.data.uv_layers.keys()), tuple(body.vertex_groups.keys()))
assert inventory == sorted(o.name for o in scene.objects if o.type == "MESH")
assert all(body.data.shape_keys.key_blocks[n].value == v for n, v in old_keys.items())
outside = max(((a-b).length for a, b in zip(base["points"], final["points"])
               if a.z <= 1598 or a.z >= 1704 or abs(a.x) >= 72 or a.y >= 11), default=0.0)
assert outside <= .005, "Protected evaluated geometry moved by more than 5 micrometres"

def optical_mask(*, tree, angle):
    theta = math.radians(angle)
    outward = Vector((math.sin(theta), -math.cos(theta), 0))
    horizontal = Vector((math.cos(theta), math.sin(theta), 0))
    found = set()
    if globe is not None:
        for s in (-1, 1):
            for i in range(-18, 19):
                for j in range(-10, 11):
                    o = Vector((32*s, -61, 1655+j)) + i*horizontal + 235*outward
                    e = globe.ray_cast(o, -outward, 405)[3]
                    if e is not None:
                        p = tree.ray_cast(o, -outward, 405)[3]
                        if p is None or e+.09 < p:
                            found.add((s, i, j))
    return found

optical = {}
for angle in (0, -42, 42, -90, 90):
    a, b = optical_mask(tree=skin, angle=angle), optical_mask(tree=finished, angle=angle)
    optical[str(angle)] = {"baseline_samples": len(a), "after_samples": len(b),
                           "covered_samples": len(a-b), "newly_exposed_samples": len(b-a)}

LANDMARKS, sections = {}, {}
for s, side in ((-1, "R"), (1, "L")):
    for ax, z, label in ((32, 1648, "lower_pad"), (32, 1642, "lower_turn"), (40, 1648, "lateral_pad"),
                         (40, 1642, "lateral_turn"), (48, 1634, "malar_apex"), (56, 1634, "malar_side"),
                         (48, 1619, "submalar"), (35, 1682, "brow_shelf")):
        sections[f"{label}_{side}"] = {"x": s*ax, "z": z}
for z, name in ((1638, "dorsal_low"), (1646, "dorsal_apex"), (1660, "dorsal_high")):
    sections[name] = {"x": 0, "z": z}
for label, point in sections.items():
    p, q = hit(tree=skin, **point), hit(tree=finished, **point)
    if p is not None and q is not None:
        LANDMARKS[label] = tuple(float(v*.001) for v in q)
        point.update({"before_y_mm": round(p.y, 3), "after_y_mm": round(q.y, 3), "delta_y_mm": round(q.y-p.y, 3)})

new_aperture = trace_aperture(tree=finished)
print("Tarin F089 " + json.dumps({
    "scope": body.name, "controls": controls, "sections_mm": sections,
    "evaluated_vertices": len(final["points"]), "evaluated_polygons": len(final["faces"]),
    "evaluated_body_triangles": final["triangles"], "source_body_triangles": sum(len(p.vertices)-2 for p in body.data.polygons),
    "export_meshes": sum(o.type == "MESH" for o in col_export.all_objects),
    "protected_max_delta_mm": round(outside, 6), "globe_objects_unchanged": [o.name for o in globe_objects],
    "mid_aperture_mm": {str(x): {"before": aperture.get(x), "after": new_aperture.get(x)} for x in (-40, -32, 32, 40)},
    "orthographic_eye_ray_checks": optical, "fixed_visual_review": "pending harness renders"
}, sort_keys=True))