from mathutils.bvhtree import BVHTree

lid_table = """
8614 .03856 8645 -.09221 8646 .21185 8665 -.04507 8666 .42248 8687 .16865 8753 -.81976 8786 -.01770 8906 .02202 8907 -.27360 8908 -1.04727 8944 -.02779
8964 -.02527 8971 .10697 9167 -1.03522 9392 .03547 9393 -.02268 9405 .01707 9419 -.01709 9459 .14891 9466 .12784 9468 -.05317 9469 -.61514 9472 -1.36500
9567 -1.36500 9572 .02149 9573 -1.32023 9574 -.22126 9578 -.06305 9579 -.28461 9716 -.02543 9717 -.33889 9745 -.02060 9898 -.43287 9936 .08453 9939 .03468
9944 -.03458 9950 -.03400 9952 .28755 9955 -.01778 9956 -.03399 9959 -.58581 9962 -1.44220 9999 -.14666 10007 .10339 10010 -.06631 10029 .04014 10147 -.12160
10158 -.34273 10169 .36312 10227 .11410 10233 .02562 10237 -.07521 10242 -.03655 10243 -.07125 10247 -.09217 10252 .21345 10253 .52803 10259 -.01747 10260 -.21620
10265 -.09891 10266 -.61826 10299 -.03560 10329 -.04960 10409 -.01926 10415 -.11776 10538 .13111 10541 -.08713 10751 -.12115 10756 -.14799 10758 .01825 10759 -.58601
10761 .02785 10774 -.01903 10814 -.07047 10824 -.20111 10826 .16946 10922 -.17455 10924 .01828 10927 -.17496 10930 -.21357 10931 -1.33654 10934 -.09778 10935 -.59116
11071 .06118 11100 -.02812 11267 .15748 11292 -.13973 11473 -.03888 11477 -.02551 11482 .06732 11483 .02369 11485 .15448 11490 -.33917 11491 -.40082 11493 -.32170
11497 -.12667 11517 -.07848 11521 -.36897 11525 -.23105 11529 -.09621 11530 -.17720 11533 .09373 11534 .11704 11537 .05940 11540 -.07040 11543 .01606 11550 -.03267
11553 .06748 11555 -.08324 11557 .02836 11560 .03739 11563 -.43482 11567 -.64760 11570 -.05497 11594 -.59150 11598 -.74744 11600 -.07283 11602 -.05611 11603 .25523
11608 -.08533 11616 -.01837 11617 -.08941 11622 .07725 11629 -.04306 11630 .10544 11635 -.07324 11636 .26540 11637 .08460 11642 -.06102 11643 .33598 11648 -.08326
11651 -.53626 11654 -.84706 11656 .02532 11659 .02123 11698 -.03271 11703 .02023 11704 -.23315 11705 -.30645 11711 .03392 11712 -.41577 11716 .02527 11717 -.27785
11718 -.45528 11724 -.11065 11729 .06662 11735 .02487 11743 .03476 11752 .01959 11767 .02077 11768 -.04270 11770 .03935 11771 .02968 11773 -.39716 11776 .23501
11778 -.11206 11781 -1.27537 11783 .01547 11784 -1.13053 11807 .01752 11812 -.85003 11815 .01509 11816 -1.34940 11820 -.60615 11824 -.15174 11827 -.40611 11830 .01955
11833 -.04856 11836 -.03188 11839 .01758 11843 -.07242 11850 -.18931 11852 -.27383 11854 .01839 11857 -.24348 11881 -.20844 11884 -.17217 11888 -.09276 11894 .06448
""".split()
lid_field = {int(lid_table[j]): float(lid_table[j + 1]) * .001 for j in range(0, len(lid_table), 2)}
fixed = {8787, 8933, 9575, 9580, 11558, 11561, 11725, 11730, 11848, 10461, 10521, 9106, 9166, 8788, 8789}
body = scene.objects["SM_BaseBody"]
native = body.data
assert (len(native.vertices), len(native.polygons)) == (11896, 12149)
assert body.vertex_groups.get("ANAT_Head") is not None
assert len(lid_table) == 360 and len(lid_field) == 180 and not fixed.intersection(lid_field)
assert min(lid_field) == 8614 and max(lid_field) == 11894
keys = native.shape_keys
assert keys and keys.use_relative and len(keys.key_blocks) > 1
basis = keys.reference_key
linear = body.matrix_world.to_3x3()
local_y = linear.inverted() @ Vector((0, 1, 0))
inventory = tuple(sorted((o.name, o.data.name) for o in scene.objects if o.type == "MESH"))
old_keys = {k.name: (k.value, k.relative_key.name) for k in keys.key_blocks}
active = body.active_shape_key_index

def snapshot(*, obj):
    ev = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = ev.to_mesh()
    try:
        matrix = ev.matrix_world.copy()
        mesh.calc_loop_triangles()
        return [matrix @ v.co for v in mesh.vertices], [tuple(t.vertices) for t in mesh.loop_triangles]
    finally:
        ev.to_mesh_clear()

def refresh():
    keys.update_tag()
    body.update_tag(refresh={"DATA"})
    bpy.context.view_layer.update()

def install(*, name, field):
    assert keys.key_blocks.get(name) is None
    key = body.shape_key_add(name=name, from_mix=False)
    key.relative_key = basis
    for i, point in enumerate(key.data):
        point.co = key.relative_key.data[i].co + local_y * field.get(i, 0.0)
    for i, point in enumerate(key.data):
        delta = linear @ (point.co - basis.data[i].co)
        assert (delta - Vector((0, field.get(i, 0.0), 0))).length < 5e-7, i
    key.value = 1.0
    refresh()
    return key

def verify_delta(*, start, end, field, scale=1.0):
    assert len(start) == len(end) == 11896
    for i, (p, q) in enumerate(zip(start, end)):
        assert ((q - p) - Vector((0, field.get(i, 0.0) * scale, 0))).length < 2e-6, i

def tree(*, points, faces):
    return BVHTree.FromPolygons(points, faces, all_triangles=True) if faces else None

def front_hit(*, surface, x, z):
    return surface.ray_cast(Vector((x, -.28, z)), Vector((0, 1, 0)), .48)

def combine(*, objects):
    points, faces = [], []
    for obj in objects:
        verts, tris = snapshot(obj=obj)
        offset = len(points)
        points.extend(verts)
        faces.extend(tuple(offset + i for i in t) for t in tris)
    return points, faces

bpy.context.view_layer.update()
p0, all_faces = snapshot(obj=body)
assert len(p0) == 11896
assert all(.007 < abs(p0[i].x) < .080 and p0[i].y < .035 and 1.624 < p0[i].z < 1.704 for i in lid_field)
faces = [f for f in all_faces if max(p0[i].z for i in f) > 1.53]
s0 = tree(points=p0, faces=faces)
lid = install(name="C097_CanthalShoulders_180", field=lid_field)
p1 = bt.evaluated_world_vertices(obj=body)
verify_delta(start=p0, end=p1, field=lid_field)
s1 = tree(points=p1, faces=faces)

meshes = [o for o in scene.objects if o.type == "MESH" and not o.hide_render]
eye_parts = [o for o in meshes if o.name.lower().startswith("sm_eye") and not any(t in o.name.lower() for t in ("brow", "lash", "lid", "cuff", "rim", "tear", "socket"))]
occluders = [o for o in meshes if o != body and o not in eye_parts and o.name.startswith(("SM_Hair", "SM_Eye", "SM_Lash", "SM_Brow", "SM_Ear", "SM_Nose", "SM_Mouth"))]
ep, ef = combine(objects=eye_parts)
op, of = combine(objects=occluders)
eye_surface = tree(points=ep, faces=ef)
occlusion = tree(points=op, faces=of)
focus = Vector((.00001372396946, .008266426623, 1.640435379744))
views = {"front": (0, -.906681132317, .004317529202),
         "quarter_L": (.598409547329, -.670944037914, .008635058403),
         "quarter_R": (-.598409547329, -.670944037914, .008635058403),
         "side_L": (.906681132317, 0, .004317529202),
         "side_R": (-.906681132317, 0, .004317529202)}
step = .00018
pixel_area = (1000 * step) ** 2
rays = {}
if eye_surface:
    for name, camera in views.items():
        axis = Vector(camera).normalized()
        ray = -axis
        right = Vector((0, 0, 1)).cross(axis).normalized()
        up = axis.cross(right)
        us, vs = [(p - focus).dot(right) for p in ep], [(p - focus).dot(up) for p in ep]
        probes = []
        for v in range(math.floor(min(vs) / step), math.ceil(max(vs) / step) + 1):
            row = focus + axis * .30 + v * step * up
            for u in range(math.floor(min(us) / step), math.ceil(max(us) / step) + 1):
                origin = row + u * step * right
                hit, _, _, depth = eye_surface.ray_cast(origin, ray, .48)
                if hit is not None and (occlusion is None or occlusion.ray_cast(origin, ray, depth)[0] is None):
                    probes.append((u, v, 1 if hit.x > 0 else -1, origin, depth))
        rays[name] = {"direction": ray, "samples": probes}

def apertures(*, surface):
    return {name: {s: {(u, v) for u, v, side, origin, depth in cfg["samples"]
                      if side == s and surface.ray_cast(origin, cfg["direction"], depth)[0] is None}
                   for s in (-1, 1)} for name, cfg in rays.items()}

def components(*, pixels):
    pending, sizes = set(pixels), []
    while pending:
        queue = [pending.pop()]
        for u, v in queue:
            for du in (-1, 0, 1):
                for dv in (-1, 0, 1):
                    q = (u + du, v + dv)
                    if q in pending:
                        pending.remove(q)
                        queue.append(q)
        sizes.append(len(queue))
    return sorted(sizes, reverse=True)

def areas(*, masks):
    return {name: {s: round(len(p) * pixel_area, 3) for s, p in eyes.items()} for name, eyes in masks.items()}

def clearance(*, masks, reference):
    if "front" not in masks:
        return False
    for view, eyes in masks.items():
        for side, pixels in eyes.items():
            size = len(pixels) * pixel_area
            if sum(n >= 3 for n in components(pixels=pixels)[1:]) > sum(n >= 3 for n in components(pixels=reference[view][side])[1:]):
                return False
            if view == "front" and not 168 <= size <= 175:
                return False
            if view.startswith("quarter"):
                near = (view == "quarter_L") == (side == 1)
                if (near and not 126 <= size <= 132) or (not near and size < 91.5):
                    return False
            if view.startswith("side") and pixels - reference[view][side]:
                return False
    return True

a0, a1 = apertures(surface=s0), apertures(surface=s1)
strip = [(x * .00025, 1.65058 + z * .000183) for x in range(-22, 23) for z in range(41)]
guard = set(fixed)
strip_y = {}
for x, z in strip:
    for surface in (s0, s1):
        hit, _, j, _ = front_hit(surface=surface, x=x, z=z)
        if hit is not None:
            guard.update(faces[j])
            if surface is s1:
                strip_y[x, z] = hit.y

def target(*, x, z):
    knots = [(1.6405, 0), (1.64265, .00039), (1.64765, -.00092), (1.64915, 0)]
    t = min(1.0, max(0.0, (abs(x) - .0025) / .0077))
    for (a, da), (b, db) in zip(knots, knots[1:]):
        if a <= z <= b:
            u = (z - a) / (b - a)
            return (da + (db - da) * u * u * (3 - 2 * u)) * (1 - t * t * (3 - 2 * t))
    return 0.0

def bary_xz(*, point, face):
    a, b, c = (p1[i] for i in face)
    ux, uz, vx, vz = b.x - a.x, b.z - a.z, c.x - a.x, c.z - a.z
    x, z = point.x - a.x, point.z - a.z
    det = ux * vz - uz * vx
    if abs(det) < 1e-12:
        return None
    v, w = (x * vz - z * vx) / det, (ux * z - uz * x) / det
    return (1 - v - w, v, w)

field, equations, adj = {}, [], {}
for xi in range(-12, 13):
    for zi in range(47):
        x, z = xi * .0009, 1.63975 + zi * .00025
        hit, normal, j, _ = front_hit(surface=s1, x=x, z=z)
        if hit is None or abs(normal.y) < .2:
            continue
        face = faces[j]
        weights = bary_xz(point=hit, face=face)
        if weights is None:
            continue
        row = {}
        for i, w in zip(face, weights):
            p = p1[i]
            if i not in guard and abs(p.x) < .0103 and 1.6405 < p.z < 1.6497 and w > 0.0:
                field[i] = target(x=p.x, z=p.z)
                row[i] = w
                adj.setdefault(i, []).append((len(equations), w))
        if row:
            equations.append((row, target(x=x, z=z)))
prior = field.copy()
residual = [sum(w * field[i] for i, w in row.items()) - goal for row, goal in equations]
for _ in range(36):
    for i, links in adj.items():
        error = .85 * (field[i] - prior[i]) + sum(w * residual[j] for j, w in links)
        proposal = field[i] - error / (.85 + sum(w * w for _, w in links))
        bound = 1 - min(1, max(0, (abs(p1[i].x) - .003) / .0073)) ** 2
        new = min(.00055 * bound, max(-.00103 * bound, proposal))
        for j, w in links:
            residual[j] += w * (new - field[i])
        field[i] = new
field = {i: d for i, d in field.items() if abs(d) >= 1e-6}
assert not guard.intersection(field)

def local_quality(*, before, after, changed):
    ratio, rotation = 1.0, 0.0
    for i, j, k in changed:
        a = (before[j] - before[i]).cross(before[k] - before[i])
        b = (after[j] - after[i]).cross(after[k] - after[i])
        if a.length > 1e-11:
            ratio = min(ratio, b.length / a.length)
            rotation = max(rotation, math.degrees(a.angle(b)) if b.length > 1e-11 else 180.0)
    return ratio, rotation

def intersections(*, points, surface, changed):
    patch = tree(points=points, faces=[faces[j] for j in changed])
    return {(changed[k], j) for k, j in patch.overlap(surface) if not set(faces[changed[k]]).intersection(faces[j])}

def same_strip(*, surface):
    for (x, z), y in strip_y.items():
        hit, _, _, _ = front_hit(surface=surface, x=x, z=z)
        if hit is None or abs(hit.y - y) > 5e-7:
            return False
    return True

nose_z = [1.641 + i * .00025 for i in range(35)]
def profile(*, surface, x, samples):
    return [front_hit(surface=surface, x=x, z=z) for z in samples]

base_profile = profile(surface=s1, x=0, samples=nose_z)
final_surface, final_aperture, final_points = s1, a1, p1
selected, evidence = 0.0, []
if field and rays:
    changed = [j for j, f in enumerate(faces) if any(i in field for i in f)]
    before_pairs = intersections(points=p1, surface=s1, changed=changed)
    patch_faces = [faces[j] for j in changed]
    nose = install(name="C097_LowerDorsalPlane_Constrained", field=field)
    for weight in (1.0, .85, .70, .55):
        nose.value = weight
        refresh()
        points = bt.evaluated_world_vertices(obj=body)
        verify_delta(start=p1, end=points, field=field, scale=weight)
        surface = tree(points=points, faces=faces)
        trial_profile = profile(surface=surface, x=0, samples=nose_z)
        lift = max((1000 * (a[0].y - b[0].y) for z, a, b in zip(nose_z, base_profile, trial_profile)
                    if 1.6455 <= z <= 1.6491 and a[0] is not None and b[0] is not None), default=0.0)
        ratio, rotation = local_quality(before=p1, after=points, changed=patch_faces)
        row = {"weight": weight, "ridge_lift_mm": round(lift, 3), "min_area_ratio": round(ratio, 3), "max_normal_turn_deg": round(rotation, 2)}
        evidence.append(row)
        if not (.35 <= lift <= .96 and ratio >= .643 and rotation <= 33.3 and same_strip(surface=surface)):
            continue
        if intersections(points=points, surface=surface, changed=changed) - before_pairs:
            continue
        trial = apertures(surface=surface)
        row["aperture_mm2"] = areas(masks=trial)
        if clearance(masks=trial, reference=a1):
            selected, final_surface, final_aperture, final_points = weight, surface, trial, points
            break
    if not selected:
        body.shape_key_remove(nose)
        refresh()

assert lid.value == 1.0 and all(keys.key_blocks[n].value == v and keys.key_blocks[n].relative_key.name == r for n, (v, r) in old_keys.items())
verify_delta(start=p0, end=bt.evaluated_world_vertices(obj=body),
             field={**lid_field, **{i: lid_field.get(i, 0.0) + selected * d for i, d in field.items()}})
assert tuple(sorted((o.name, o.data.name) for o in scene.objects if o.type == "MESH")) == inventory
assert (len(native.vertices), len(native.polygons)) == (11896, 12149)
body.active_shape_key_index = active

def trace(*, surface, x, samples):
    return [None if h is None else {"z_mm": round(1000 * z, 3), "y_mm": round(1000 * h.y, 3),
            "normal_yz": [round(n.y, 4), round(n.z, 4)]}
            for z, (h, n, _, _) in zip(samples, profile(surface=surface, x=x, samples=samples))]

dorsal = trace(surface=final_surface, x=0, samples=nose_z)
sections = {str(x): {"before": trace(surface=s0, x=x, samples=[1.655 + i * .0005 for i in range(35)]),
                      "after": trace(surface=s1, x=x, samples=[1.655 + i * .0005 for i in range(35)])}
            for x in (-.043, -.042, -.0225, .0225, .042, .043)}
tip, _, _, _ = front_hit(surface=final_surface, x=0, z=1.62125)
LANDMARKS = {"nose_tip_section": tuple(tip)} if tip is not None else {}
print(json.dumps({"stage": "Phase 2 facial structure", "native_vertices": len(native.vertices),
                  "native_polygons": len(native.polygons), "lid_controls": len(lid_field), "lid_weight": lid.value,
                  "aperture_baseline_mm2": areas(masks=a0), "aperture_lid_mm2": areas(masks=a1),
                  "aperture_neutral_mm2": areas(masks=final_aperture), "lid_mask_difference_mm2":
                  {v: {s: round(len(a0[v][s] ^ a1[v][s]) * pixel_area, 3) for s in a0[v]} for v in a0},
                  "neutral_component_pixels": {v: {s: components(pixels=p) for s, p in e.items()} for v, e in final_aperture.items()},
                  "dorsal_weight": selected, "dorsal_trials": evidence, "dorsal_before": trace(surface=s1, x=0, samples=nose_z),
                  "dorsal_neutral": dorsal, "upper_shoulder_sections": sections}))