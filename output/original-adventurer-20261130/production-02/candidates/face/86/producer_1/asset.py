from array import array
from bisect import bisect_left
from mathutils.bvhtree import BVHTree

body = scene.objects["SM_BaseBody"]
eyes = [scene.objects[name] for name in ("SM_Eye_Seated_L", "SM_Eye_Seated_R")]
mesh = body.data
keys = mesh.shape_keys
key_name = "Face_Palpebral_OrbitalFold"
native = bpy.data.materials["Tarin amber eye enamel"]
source = bpy.data.images["Tarin_Painted_Amber"]
assert keys and keys.use_relative and key_name not in keys.key_blocks
assert not body.show_only_shape_key and tuple(source.size) == (128, 128)
assert all(len(eye.data.vertices) == 834 and len(eye.data.uv_layers) for eye in eyes)
slots = [[i for i, slot in enumerate(eye.material_slots) if slot.material == native] for eye in eyes]
assert all(slots)
shader = next(node for node in native.node_tree.nodes if node.type == "BSDF_PRINCIPLED")
base_link = shader.inputs["Base Color"].links[0]
assert base_link.from_node.type == "TEX_IMAGE" and base_link.from_node.image == source
assert not shader.inputs["Roughness"].is_linked

def snapshot(*, obj, deps):
    ev = obj.evaluated_get(deps)
    matrix = ev.matrix_world.copy()
    temporary = ev.to_mesh()
    try:
        points = [matrix @ v.co for v in temporary.vertices]
        faces = [tuple(p.vertices) for p in temporary.polygons]
    finally:
        ev.to_mesh_clear()
    tree = BVHTree.FromPolygons(points, faces, all_triangles=False)
    return {"points": points, "faces": faces, "tree": tree}

def smooth(*, lo, hi, x):
    t = max(0.0, min(1.0, (x - lo) / (hi - lo)))
    return t * t * (3.0 - 2.0 * t)

def front(*, tree, x, z):
    return tree.ray_cast(Vector((x, -.24, z)), Vector((0, 1, 0)), .42)

def exposed(*, skin, optic, origin, direction):
    distance = optic.ray_cast(origin, direction, 1.2)[3]
    return distance is not None and skin.ray_cast(origin, direction, distance)[0] is None

def bounds(*, points):
    return {label: Vector(tuple(fn(p[i] for p in points) for i in range(3)))
            for label, fn in (("lo", min), ("hi", max))}

def sections(*, optic, skin):
    box = bounds(points=optic["points"])
    lo, hi = box["lo"], box["hi"]
    result = []
    for i in range(81):
        x = lo.x + (hi.x - lo.x) * i / 80
        step = (hi.z - lo.z + .002) / 112
        zs = [lo.z - .001 + j * step for j in range(113)]
        def visible(z):
            return exposed(skin=skin, optic=optic["tree"], origin=Vector((x, -.24, z)),
                           direction=Vector((0, 1, 0)))
        hits = [j for j, z in enumerate(zs) if visible(z)]
        runs = []
        for j in hits:
            if not runs or j > runs[-1][-1] + 1:
                runs.append([])
            runs[-1].append(j)
        run = max(runs, key=len, default=[])
        if len(run) < 3 or not (run[0] > 0 and run[-1] < 112):
            continue
        margins = []
        for a, b, low_open in ((run[0]-1, run[0], False), (run[-1], run[-1]+1, True)):
            low, high = zs[a], zs[b]
            for _ in range(6):
                mid = (low + high) * .5
                if visible(mid) == low_open:
                    low = mid
                else:
                    high = mid
            margins.append((low + high) * .5)
        result.append({"x": x, "lower": margins[0], "upper": margins[1]})
    assert len(result) > 12, "Native eye opening not found"
    for i in range(2, len(result) - 2):
        if result[i+2]["x"] - result[i-2]["x"] < 5 * (hi.x-lo.x)/80:
            for edge in ("upper", "lower"):
                result[i][edge + "_fit"] = sum(result[i+j][edge]*w for j,w in
                                               zip(range(-2, 3), (1, 4, 6, 4, 1))) / 16
    return {"rows": result, "xs": [row["x"] for row in result], "center": (lo+hi)*.5}

def margin(*, section, x, edge):
    xs, rows = section["xs"], section["rows"]
    i = bisect_left(xs, x)
    if not 0 < i < len(xs) or xs[i] - xs[i-1] > .0012:
        return None
    left, right = (rows[j].get(edge+"_fit", rows[j][edge]) for j in (i-1, i))
    return left + (right-left) * (x-xs[i-1]) / (xs[i]-xs[i-1])

target = Vector((.00001372396946, .008266426623, 1.640435379744))
offsets = {"front": (0,-.906681132317,.004317529202)}
for s, side in ((1, "L"), (-1, "R")):
    offsets["quarter_"+side] = (s*.598409547329,-.670944037914,.008635058403)
    offsets["side_"+side] = (s*.906681132317,0,.004317529202)

grid = .00025

def rays(*, points, center, offset):
    camera = target + Vector(offset)
    forward = (target-camera).normalized()
    right = forward.cross(Vector((0,0,1))).normalized()
    up = right.cross(forward)
    depth = (center-camera).dot(forward)
    projected = [camera+(p-camera)*(depth/(p-camera).dot(forward))-center for p in points]
    extents = [[p.dot(axis)/grid for p in projected] for axis in (right, up)]
    for i in range(math.floor(min(extents[0])), math.ceil(max(extents[0]))+1):
        for j in range(math.floor(min(extents[1])), math.ceil(max(extents[1]))+1):
            yield (i,j), (center-camera+grid*(i*right+j*up)).normalized()

def visibility(*, skin, samples):
    result = {}
    for name, sample in samples.items():
        origin, candidates = sample["origin"], sample["candidates"]
        lit = {cell for cell, ray, distance in candidates if skin.ray_cast(origin, ray, distance)[0] is None}
        area = len(lit)*grid**2*1e6
        components = []
        while lit:
            pending = [lit.pop()]
            count = 0
            while pending:
                i,j = pending.pop()
                count += 1
                for dx in (-1,0,1):
                    for dy in (-1,0,1):
                        cell = (i+dx,j+dy)
                        if cell in lit:
                            lit.remove(cell)
                            pending.append(cell)
            components.append(count)
        result[name] = {"mm2": round(area,3), "components_cells": sorted(components, reverse=True)}
    return result

def preserves(*, before, after):
    for name, value in after.items():
        if name.startswith("side"):
            continue
        old = before[name]
        a, b = old["mm2"], value["mm2"]
        if abs(a-b) > max(4.5, .043*a):
            return False
        if sum(value["components_cells"][1:]) > max(2, sum(old["components_cells"][1:])):
            return False
        if name.startswith("quarter") and name.split("_")[1] != name[-1] and b < min(a-.8, 90):
            return False
    return True

bpy.context.view_layer.update()
deps = bpy.context.evaluated_depsgraph_get()
old = snapshot(obj=body, deps=deps)
optics = [snapshot(obj=eye, deps=deps) for eye in eyes]
profiles = [sections(optic=optic, skin=old["tree"]) for optic in optics]
samples = {}
for name, offset in offsets.items():
    for side, optic, profile in zip(("L","R"), optics, profiles):
        camera = target + Vector(offset)
        candidates = []
        for cell, ray in rays(points=optic["points"], center=profile["center"], offset=offset):
            distance = optic["tree"].ray_cast(camera, ray, 1.2)[3]
            if distance is not None:
                candidates.append((cell, ray, distance))
        samples[name+"_"+side] = {"origin": camera, "candidates": candidates}
before = visibility(skin=old["tree"], samples=samples)

controls = {8787,8933,9575,9580,11558,11561,11725,11730,11848}
seams = ((10461,10521),(9106,9166),(8788,8789))
controls.update(i for edge in seams for i in edge)
assert max(controls) < len(mesh.vertices)
source_faces = [tuple(poly.vertices) for poly in mesh.polygons]
incident = [face for face in source_faces if controls.intersection(face)]
protected = set().union(*incident)
active_index = body.active_shape_key_index
indexed = old["faces"] == source_faces and len(old["points"]) == len(mesh.vertices)
if indexed:
    fitted = old["points"]
else:
    mixed = body.shape_key_add(name="FacialMeasurementScratch", from_mix=True)
    fitted = [body.matrix_world @ point.co for point in mixed.data]
    body.shape_key_remove(mixed)
    body.active_shape_key_index = active_index
head = body.vertex_groups.get("ANAT_Head")
fence = [fitted[i] for i in protected if abs(fitted[i].x) < .055 and fitted[i].y < -.033]
delta, cells = {}, {"upper_L": [], "upper_R": [], "lower_L": [], "lower_R": []}
for i, p in enumerate(fitted):
    x = abs(p.x)
    if i in protected or not (.019 < x < .048 and p.y < -.032):
        continue
    if head and not any(g.group == head.index for g in mesh.vertices[i].groups):
        continue
    j = 0 if p.x > 0 else 1
    profile = profiles[j]
    u = margin(section=profile, x=p.x, edge="upper")
    l = margin(section=profile, x=p.x, edge="lower")
    if u is None or l is None:
        continue
    if p.z > u:
        edge, r = "upper", p.z-u
        taper = smooth(lo=.019,hi=.025,x=x) * (1-smooth(lo=.041,hi=.048,x=x))
        peak = 1-smooth(lo=.002,hi=.014,x=abs(x-.033))
        bed = smooth(lo=.00325,hi=.0052,x=r)*(1-smooth(lo=.0060,hi=.0113,x=r))
        roll = smooth(lo=.00185,hi=.0029,x=r)*(1-smooth(lo=.00305,hi=.0041,x=r))
        dy = taper*((.00112+.00036*peak)*bed-.00034*roll)
    elif p.z < l:
        edge, r = "lower", l-p.z
        taper = smooth(lo=.034,hi=.0375,x=x)*(1-smooth(lo=.042,hi=.045,x=x))
        dy = .00098*taper*smooth(lo=.00255,hi=.00445,x=r)*(1-smooth(lo=.00575,hi=.00925,x=r))
    else:
        continue
    if abs(dy) < .000004:
        continue
    surface = front(tree=old["tree"], x=p.x, z=p.z)[0]
    if surface is None:
        continue
    dy *= 1-smooth(lo=.0013,hi=.004,x=abs(p.y-surface.y))
    if fence:
        gap = min((p-q).length for q in fence)
        dy *= smooth(lo=.00065,hi=.0030,x=gap)
    if abs(dy) >= .000012:
        delta[i] = dy
        cells[edge+"_"+("L" if j == 0 else "R")].append({"index": i, "x": p.x, "r": r, "dy": dy})

assert all(cells.values()) and min(max(row["dy"] for row in cells["upper_"+side]) for side in ("L","R")) > .00065
inv = body.matrix_world.to_3x3().inverted()
key = body.shape_key_add(name=key_name, from_mix=False)
key.relative_key = keys.reference_key
zero = Vector((0,0,0))
for i, point in enumerate(key.data):
    local_delta = inv @ Vector((0,delta[i],0)) if i in delta else zero
    point.co = key.relative_key.data[i].co + local_delta
body.active_shape_key_index = active_index
for gain in (1.0, .90, .80, .70):
    key.value = gain
    mesh.update()
    bpy.context.view_layer.update()
    current = snapshot(obj=body, deps=bpy.context.evaluated_depsgraph_get())
    after = visibility(skin=current["tree"], samples=samples)
    if preserves(before=before, after=after):
        break
else:
    body.shape_key_remove(key)
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()
    raise RuntimeError("Orbital fold did not preserve projected native apertures")

assert current["faces"] == old["faces"]
movement = [(b-a).length for a,b in zip(old["points"], current["points"])]
outside = max((d for p,d in zip(old["points"],movement) if p.z < 1.60 or abs(p.x) > .060 or p.y > -.025), default=0)
assert outside < .000002 and max(movement) > .00045
if indexed:
    assert max(movement[i] for i in protected) < .000002

def seam_angles(*, points):
    result = []
    for a,b in seams:
        normals = []
        for face in incident:
            if a in face and b in face:
                poly = [points[i] for i in face]
                normal = sum(((p-poly[0]).cross(q-poly[0]) for p,q in zip(poly,poly[1:]+poly[:1])), Vector((0,0,0)))
                if normal.length > 1e-12:
                    normals.append(normal.normalized())
        result.append(round(math.degrees(normals[0].angle(normals[1])),3) if len(normals)==2 else None)
    return result

LANDMARKS, registered = {}, {}
for side, profile, sign in zip(("L","R"), profiles, (1,-1)):
    LANDMARKS["eye_center_"+side] = tuple(profile["center"])
    for edge, x, distances, direction in (("upper",.032,(.0021,.0032,.0048,.0058,.0068,.0090),1),
                                           ("lower",.039,(.00135,.0021,.0048,.0058,.0080),-1)):
        label = edge+"_"+side
        m = margin(section=profile, x=sign*x, edge=edge)
        registered[label] = []
        if m is None:
            continue
        for r in distances:
            z = m+direction*r
            a, an, _, _ = front(tree=old["tree"], x=sign*x, z=z)
            b, bn, _, _ = front(tree=current["tree"], x=sign*x, z=z)
            if a is not None and b is not None:
                registered[label].append({"r_mm": r*1000, "old_y_mm": round(a.y*1000,3),
                                           "new_y_mm": round(b.y*1000,3),
                                           "normal_delta_deg": round(math.degrees(an.angle(bn)),2)})

pixels = array("f", [0.0]) * (128*128*4)
source.pixels.foreach_get(pixels)
paint = array("f", pixels)
for j in range(128):
    for i in range(128):
        r = math.hypot(((i+.5)/128-.5)*.036, ((j+.5)/128-.5)*.020)
        t = smooth(lo=.00575, hi=.00750, x=r)
        k = 4*(j*128+i)
        for channel, factor in enumerate((.890,.880,.869)):
            paint[k+channel] *= 1-t*(1-factor)
finish = bpy.data.images.new(name="Tarin_Painted_Amber_Ivory", width=128, height=128,
                             alpha=True, float_buffer=source.is_float)
finish.colorspace_settings.name = source.colorspace_settings.name
finish.alpha_mode = source.alpha_mode
finish.pixels.foreach_set(paint)
finish.update()
finish.pack()
assert finish.packed_file is not None
enamel = native.copy()
enamel.name = "Tarin amber eye enamel - warm ivory"
enamel.node_tree.nodes[base_link.from_node.name].image = finish
enamel.node_tree.nodes[shader.name].inputs["Roughness"].default_value = .365
source.use_fake_user = True
native.use_fake_user = True
for eye, indices in zip(eyes, slots):
    for i in indices:
        eye.material_slots[i].link = "OBJECT"
        eye.material_slots[i].material = enamel
bpy.context.view_layer.update()
for eye, original in zip(eyes, optics):
    live = snapshot(obj=eye, deps=bpy.context.evaluated_depsgraph_get())
    assert live["faces"] == original["faces"] and live["points"] == original["points"]

FACE_VALIDATION = {"gain": gain, "protected_count": len(protected), "outside_max_m": outside,
                   "native_cells": cells, "max_evaluated_change_mm": 1000*max(movement),
                   "registered_sections": registered, "projection_before": before,
                   "projection_after": after, "seams_before_deg": seam_angles(points=old["points"]) if indexed else None,
                   "seams_after_deg": seam_angles(points=current["points"]) if indexed else None}
print(json.dumps(FACE_VALIDATION, separators=(",",":")))