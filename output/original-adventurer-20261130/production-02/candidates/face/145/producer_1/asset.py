from mathutils.bvhtree import BVHTree

body = scene.objects["SM_BaseBody"]
key_name = "Tarin | Surface-fitted lids, nasal bridge and auricles"
head_group = body.vertex_groups["ANAT_Head"]
graph = bpy.context.evaluated_depsgraph_get()

def snapshot(*, obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        matrix = evaluated.matrix_world.copy()
        return {
            "points": [matrix @ v.co for v in mesh.vertices],
            "faces": [tuple(p.vertices) for p in mesh.polygons],
        }
    finally:
        evaluated.to_mesh_clear()

def tree(*, surface):
    return BVHTree.FromPolygons(surface["points"], surface["faces"])

def front(*, surface, x, z):
    return surface.ray_cast(Vector((x, -.45, z)), Vector((0, 1, 0)), .90)[0]

def lateral(*, surface, sign, y, z):
    return surface.ray_cast(Vector((sign * .35, y, z)), Vector((-sign, 0, 0)), .70)[0]

def limit(*, value, low, high):
    return min(high, max(low, value))

def smooth(*, value):
    t = limit(value=value, low=0., high=1.)
    return t * t * (3. - 2. * t)

def bell(*, value):
    return math.exp(-value * value)

before = snapshot(obj=body, depsgraph=graph)
skin = tree(surface=before)
source_faces = [tuple(p.vertices) for p in body.data.polygons]
uv_names = [uv.name for uv in body.data.uv_layers]
materials = list(body.data.materials)
shape_keys = body.data.shape_keys
assert shape_keys is not None and shape_keys.use_relative
assert key_name not in shape_keys.key_blocks
prior_keys = {k.name: k.value for k in shape_keys.key_blocks}
basis = shape_keys.reference_key
world = body.matrix_world.copy()
if before["faces"] == source_faces and len(before["points"]) == len(basis.data):
    controls = before["points"]
else:
    temporary = body.shape_key_add(name="Tarin temporary evaluated control cage", from_mix=True)
    controls = [world @ v.co for v in temporary.data]
    body.shape_key_remove(temporary)
assert all(p.length < 4. for p in controls)

eye_surfaces = []
for obj in scene.objects:
    name = obj.name.lower()
    if obj.type == "MESH" and "eye" in name and not any(t in name for t in ("lid", "lash", "brow")):
        surface = snapshot(obj=obj, depsgraph=graph)
        if surface["points"] and surface["faces"]:
            eye_surfaces.append(surface)

def measure_lid(*, sign):
    options = []
    for surface in eye_surfaces:
        sample = [p for p in surface["points"] if .005 < sign * p.x < .065 and 1.61 < p.z < 1.70]
        if not sample:
            continue
        bounds = [(min(p[i] for p in sample), max(p[i] for p in sample)) for i in range(3)]
        span = [b - a for a, b in bounds]
        if not (.014 < span[0] < .052 and .012 < span[2] < .046 and span[1] > .004):
            continue
        x = sum(bounds[0]) * .5
        z = sum(bounds[2]) * .5
        score = span[0] * span[1] * span[2] / (1. + 100. * abs(sign * x - .032))
        options.append({"surface": surface, "score": score, "x": x, "z": z, "width": span[0]})
    if not options:
        return None
    best = max(options, key=lambda item: item["score"])
    globe = tree(surface=best["surface"])
    cx, cz = best["x"], best["z"]
    width = best["width"]
    rows = []
    step = width / 64.
    for i in range(65):
        x = cx + (i - 32) * step
        exposed = []
        for j in range(-31, 32):
            z = cz + j * .00045
            eye = front(surface=globe, x=x, z=z)
            if eye is None:
                continue
            head = front(surface=skin, x=x, z=z)
            if head is None or eye.y + .00004 < head.y:
                exposed.append(z)
        if exposed and exposed[-1] - exposed[0] < .019:
            rows.append({"i": i, "x": x, "lo": exposed[0], "hi": exposed[-1]})
    groups = []
    for row in rows:
        if not groups or row["i"] != groups[-1][-1]["i"] + 1:
            groups.append([])
        groups[-1].append(row)
    rows = max(groups, key=len, default=[])
    if len(rows) < 10:
        return None
    canthi = [
        Vector((rows[0]["x"] - .35 * step, (rows[0]["lo"] + rows[0]["hi"]) * .5)),
        Vector((rows[-1]["x"] + .35 * step, (rows[-1]["lo"] + rows[-1]["hi"]) * .5)),
    ]
    arcs = []
    for label, direction in (("lo", -1.), ("hi", 1.)):
        nodes = [canthi[0]]
        for i, row in enumerate(rows):
            z = .25 * rows[max(i - 1, 0)][label] + .5 * row[label] + .25 * rows[min(i + 1, len(rows) - 1)][label]
            nodes.append(Vector((row["x"], z)))
        nodes.append(canthi[1])
        for a, b in zip(nodes, nodes[1:]):
            edge = b - a
            normal = direction * Vector((-edge.y, edge.x)).normalized()
            arcs.append({"a": a, "edge": edge, "normal": normal, "upper": direction > 0.})
    return {"arcs": arcs, "globe": globe, "canthi": canthi, "x": cx, "z": cz, "width": width}

lids = [item for sign in (-1., 1.) if (item := measure_lid(sign=sign)) is not None]
eye_z = sum(item["z"] for item in lids) / len(lids) if lids else 1.655

def lid_depth(*, p, lid):
    if abs(p.x - lid["x"]) > lid["width"] * .55 + .008:
        return 0.
    point = Vector((p.x, p.z))
    nearest = None
    best = .0085 ** 2
    for arc in lid["arcs"]:
        edge = arc["edge"]
        t = limit(value=(point - arc["a"]).dot(edge) / edge.length_squared, low=0., high=1.)
        q = arc["a"] + edge * t
        distance = (point - q).length_squared
        if distance < best:
            best = distance
            nearest = {"q": q, "arc": arc}
    if nearest is None:
        return 0.
    q, arc = nearest["q"], nearest["arc"]
    normal = arc["normal"]
    radial = (point - q).dot(normal)
    if radial < -.0012 or math.sqrt(best) > abs(radial) + .003:
        return 0.
    outward = max(0., radial)
    upper = arc["upper"]
    corner = min((q - c).length for c in lid["canthi"])
    taper = .30 + .70 * smooth(value=corner / .003)
    toward_eye = q - normal * .00065
    rim_sample = q + normal * .0011
    eye = front(surface=lid["globe"], x=toward_eye.x, z=toward_eye.y)
    rim = front(surface=skin, x=rim_sample.x, z=rim_sample.y)
    contact = 0.
    if eye is not None and rim is not None and abs(eye.y - rim.y) < .006:
        contact = limit(value=eye.y - .00045 - rim.y, low=-.0014, high=.0010)
    width = .00175 if upper else .00145
    roll = (.00086 if upper else .00070) * bell(value=(outward - .00075) / width)
    change = contact * bell(value=outward / .0024) - taper * roll
    if not upper and rim is not None and .0015 < outward < .008:
        cheek_sample = q + normal * .008
        cheek = front(surface=skin, x=cheek_sample.x, z=cheek_sample.y)
        if cheek is not None and abs(cheek.y - rim.y) < .012:
            t = (outward - .0011) / .0069
            blend = rim.y + (cheek.y - rim.y) * t
            difference = limit(value=blend - p.y, low=-.00145, high=.00145)
            change += difference * .57 * math.sin(math.pi * t) ** 2
    return change * smooth(value=(radial + .0012) / .0012) * smooth(value=(.0085 - outward) / .002)

cross_section = [p for p in before["points"] if abs(p.z - eye_z) < .008]
y_min = min(p.y for p in cross_section)
y_max = max(p.y for p in cross_section)
ear_seed = y_min + .60 * (y_max - y_min)
ear_z = eye_z - .008

def locate_ear(*, sign):
    weighted = []
    for k in range(-12, 13):
        y = ear_seed + k * .001
        relief = 0.
        for dz in (-.014, -.007, 0., .007, .014):
            side = lateral(surface=skin, sign=sign, y=y, z=ear_z + dz)
            fwd = lateral(surface=skin, sign=sign, y=y - .022, z=ear_z + dz)
            rear = lateral(surface=skin, sign=sign, y=y + .022, z=ear_z + dz)
            if all(p is not None for p in (side, fwd, rear)):
                relief += max(0., sign * (side.x - .5 * (fwd.x + rear.x)) - .0015) ** 2
        weighted.append({"y": y, "weight": relief * bell(value=k / 9.)})
    total = sum(a["weight"] for a in weighted)
    return sum(a["y"] * a["weight"] for a in weighted) / total if total > 0. else ear_seed

ear_centers = {sign: locate_ear(sign=sign) for sign in (-1., 1.)}

def ear_delta(*, p, sign):
    h = p.z - ear_z
    u = p.y - ear_centers[sign] - .23 * h
    if abs(h) > .030 or abs(u) > .019 or sign * p.x < .051:
        return Vector((0., 0., 0.))
    surface = lateral(surface=skin, sign=sign, y=p.y, z=p.z)
    if surface is None:
        return Vector((0., 0., 0.))
    gate = smooth(value=1. - abs(surface.x - p.x) / .0075)
    r = math.hypot(u / .0128, h / .0242)
    falloff = gate * smooth(value=(1.22 - r) / .26)
    rim = .00145 * bell(value=(r - .89) / .17) * (.55 + .45 * smooth(value=(u + .010) / .015))
    fork = .00165 * bell(value=(u - (.0034 - 5.5 * h * h)) / .0031) * bell(value=(h - .003) / .014)
    branch = .00110 * bell(value=(u + .0007 + .36 * h) / .0031) * bell(value=(h - .009) / .008)
    bowl = -.00125 * bell(value=(u + .0033) / .0044) * bell(value=(h + .006) / .0075)
    lobe = bell(value=(h + .018) / .0067) * bell(value=(u + .0013) / .0076)
    return falloff * Vector((sign * (rim + max(fork, branch) + bowl + .00165 * lobe),
                             .17 * (u + .0013) * lobe, .0014 * lobe))

def face_delta(*, p):
    sign = 1. if p.x >= 0. else -1.
    result = ear_delta(p=p, sign=sign)
    dz = p.z - eye_z
    if -.037 < dz < .030 and abs(p.x) < .069:
        surface = front(surface=skin, x=p.x, z=p.z)
        if surface is not None:
            gate = smooth(value=1. - abs(p.y - surface.y) / .0055)
            if gate > 0.:
                edge = smooth(value=(dz + .034) / .011) * smooth(value=(.029 - dz) / .010)
                root = .0030 * bell(value=(dz - .0045) / .0115)
                rise = .0031 * bell(value=(dz + .0097) / .0075)
                tip = .00055 * bell(value=(dz + .025) / .0042)
                bridge = edge * (-(root + rise) * bell(value=p.x / .0107) + tip * bell(value=p.x / .0098))
                lids_y = sum(lid_depth(p=p, lid=lid) for lid in lids)
                result.y += gate * (bridge + lids_y)
    return result

inverse = world.to_3x3().inverted()
deltas = {}
for i, p in enumerate(controls):
    if eye_z - .043 < p.z < eye_z + .032:
        offset = face_delta(p=p)
        if offset.length > .000012:
            deltas[i] = inverse @ offset
assert deltas, "No localized facial displacement found."
key = body.shape_key_add(name=key_name, from_mix=False)
key.relative_key = basis
zero = Vector((0., 0., 0.))
for i, vertex in enumerate(key.data):
    vertex.co = basis.data[i].co + deltas.get(i, zero)
key.value = 1.
bpy.context.view_layer.update()
after = snapshot(obj=body, depsgraph=bpy.context.evaluated_depsgraph_get())
unchanged = [i for i, p in enumerate(before["points"]) if not eye_z - .050 < p.z < eye_z + .040]
assert after["faces"] == before["faces"]
assert max((after["points"][i] - before["points"][i]).length for i in unchanged) < .000002
assert [uv.name for uv in body.data.uv_layers] == uv_names and list(body.data.materials) == materials
assert body.vertex_groups["ANAT_Head"].index == head_group.index
assert all(shape_keys.key_blocks[name].value == value for name, value in prior_keys.items())

result_skin = tree(surface=after)
LANDMARKS = {}
for label, x, z in (("nasal_root", 0., eye_z + .0045), ("nasal_bridge_break", 0., eye_z - .010)):
    p = front(surface=result_skin, x=x, z=z)
    if p is not None:
        LANDMARKS[label] = tuple(p)
for lid in lids:
    side = "L" if lid["x"] > 0. else "R"
    for i, point in enumerate(lid["canthi"]):
        p = front(surface=result_skin, x=point.x, z=point.y)
        if p is not None:
            end = "inner" if abs(point.x) < abs(lid["x"]) else "outer"
            LANDMARKS[f"canthus_{side}_{end}"] = tuple(p)
print(f"Scene-derived facial remodel: {len(deltas)} edited controls, {len(lids)} measured apertures. External offset table not applied.")