from hashlib import sha256
from pathlib import Path
from itertools import product

SPEC = {
    "SM_BaseBody": {"key": "Tarin_CamberedLidContact", "rows": 201, "poles": ()},
    "SM_Eye_Seated_L": {"key": "Tarin_AnatomicalGlobeCamber", "rows": 552, "poles": (832, 833)},
    "SM_Eye_Seated_R": {"key": "Tarin_AnatomicalGlobeCamber", "rows": 552, "poles": (832, 833)},
}
POS_TOL = 5e-7
CONTACT_TOL = 1e-7
CELL = 0.008

def require(*, condition, message):
    if not condition:
        raise RuntimeError(message)

def framing():
    r = scene.render
    return {
        "active": scene.camera.name if scene.camera else None,
        "markers": [(m.frame, m.camera.name) for m in scene.timeline_markers if m.camera],
        "output": (r.resolution_x, r.resolution_y, r.resolution_percentage,
                   r.pixel_aspect_x, r.pixel_aspect_y, r.use_border, r.use_crop_to_border,
                   r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y),
        "cameras": {
            o.name: {
                "matrix": tuple(tuple(row) for row in o.matrix_world),
                "projection": (o.data.type, o.data.ortho_scale, o.data.lens, o.data.sensor_fit,
                               o.data.sensor_width, o.data.sensor_height, o.data.shift_x,
                               o.data.shift_y, o.data.clip_start, o.data.clip_end),
            }
            for o in scene.objects if o.type == "CAMERA"
        },
    }

def snapshot(*, obj, graph):
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        matrix = evaluated.matrix_world.copy()
        return {
            "vertices": [matrix @ v.co for v in mesh.vertices],
            "polygons": [tuple(p.vertices) for p in mesh.polygons],
            "triangles": [tuple(t.vertices) for t in mesh.loop_triangles],
        }
    finally:
        evaluated.to_mesh_clear()

def degenerate(*, vertices, triangles):
    bad = set()
    for tri in triangles:
        a, b, c = (vertices[i] for i in tri)
        if (b - a).cross(c - a).length_squared <= 1e-24:
            bad.add(tuple(sorted(tri)))
    return bad

def bounds(*, points):
    return tuple(min(p[k] for p in points) for k in range(3)), tuple(
        max(p[k] for p in points) for k in range(3)
    )

def box_contact(*, first, second):
    return all(first[0][k] <= second[1][k] + CONTACT_TOL and
               second[0][k] <= first[1][k] + CONTACT_TOL for k in range(3))

def cells(*, box):
    lo, hi = box
    return product(*(range(math.floor((lo[k] - CONTACT_TOL) / CELL),
                           math.floor((hi[k] + CONTACT_TOL) / CELL) + 1) for k in range(3)))

def triangle_contact(*, first, second):
    origin = first[0]
    a = [p - origin for p in first]
    b = [p - origin for p in second]
    ea = [(a[(i + 1) % 3] - a[i]).normalized() for i in range(3)]
    eb = [(b[(i + 1) % 3] - b[i]).normalized() for i in range(3)]
    na, nb = ea[0].cross(ea[1]), eb[0].cross(eb[1])
    axes = [na, nb] + [u.cross(v) for u in ea for v in eb]
    axes += [na.cross(u) for u in ea] + [nb.cross(v) for v in eb]
    for axis in axes:
        norm = axis.length
        if norm <= 1e-10:
            continue
        pa = [p.dot(axis) for p in a]
        pb = [p.dot(axis) for p in b]
        tol = CONTACT_TOL * norm
        if max(pa) < min(pb) - tol or max(pb) < min(pa) - tol:
            return False
    return True

def new_self_contacts(*, before, after, triangles, moved):
    active = {i for i, tri in enumerate(triangles) if moved.intersection(tri)}
    if not active:
        return []
    roi = bounds(points=[after[v] for i in active for v in triangles[i]])
    points = [tuple(after[v] for v in tri) for tri in triangles]
    boxes = [bounds(points=tri) for tri in points]
    grid = {}
    for i, box in enumerate(boxes):
        if box_contact(first=box, second=roi):
            for cell in cells(box=box):
                grid.setdefault(cell, []).append(i)
    hits = []
    for i in sorted(active):
        candidates = {j for cell in cells(box=boxes[i]) for j in grid.get(cell, ())}
        for j in sorted(candidates):
            if i == j or (j in active and j < i) or set(triangles[i]).intersection(triangles[j]):
                continue
            if not box_contact(first=boxes[i], second=boxes[j]):
                continue
            if triangle_contact(first=points[i], second=points[j]):
                a = tuple(before[v] for v in triangles[i])
                b = tuple(before[v] for v in triangles[j])
                if not triangle_contact(first=a, second=b):
                    hits.append((i, j))
    return hits

def legacy_keys(*, obj, excluded=""):
    keys = obj.data.shape_keys
    if keys is None:
        return {}
    return {
        k.name: {"value": k.value, "muted": k.mute, "relative": k.relative_key.name}
        for k in keys.key_blocks if k.name != excluded
    }

def prepare(*, name, spec, document, graph):
    obj = scene.objects.get(name)
    require(condition=obj is not None and obj.type == "MESH", message=f"Missing mesh: {name}")
    require(condition=all(o == obj or o.data != obj.data for o in bpy.data.objects if o.type == "MESH"),
            message=f"Shared mesh data: {name}")
    keys = obj.data.shape_keys
    require(condition=not obj.show_only_shape_key and
            (keys is None or (keys.use_relative and keys.key_blocks.get(spec["key"]) is None)),
            message=f"Unexpected shape key state: {name}")
    rows = document[name][spec["key"]]
    require(condition=isinstance(rows, dict) and len(rows) == spec["rows"],
            message=f"Invalid control count: {name}")
    matrix = obj.matrix_world.to_3x3().copy()
    inverse = matrix.inverted()
    offsets = {}
    for index, xyz in rows.items():
        i = int(index)
        require(condition=str(i) == index and 0 <= i < len(obj.data.vertices) and
                isinstance(xyz, list) and len(xyz) == 3 and all(type(v) is int for v in xyz),
                message=f"Invalid native row: {name}[{index}]")
        offsets[i] = Vector(tuple(v * 1e-6 for v in xyz))
    zero = Vector((0.0, 0.0, 0.0))
    require(condition=all(p < len(obj.data.vertices) and offsets.get(p, zero).length_squared == 0.0
                          for p in spec["poles"]), message=f"Optical pole offset: {name}")
    return {
        "object": obj, "spec": spec, "offsets": offsets, "inverse": inverse, "matrix": matrix,
        "world": obj.matrix_world.copy(), "before": snapshot(obj=obj, graph=graph),
        "active": obj.active_shape_key_index, "legacy": legacy_keys(obj=obj), "had_keys": keys is not None,
    }

def apply(*, item):
    obj, spec = item["object"], item["spec"]
    if not item["had_keys"]:
        item["created_basis"] = obj.shape_key_add(name="Basis", from_mix=False)
    basis = obj.data.shape_keys.reference_key
    key = obj.shape_key_add(name=spec["key"], from_mix=False)
    item["created_key"] = key
    require(condition=key.name == spec["key"], message=f"Key name conflict: {obj.name}")
    key.relative_key = basis
    local = {i: item["inverse"] @ delta for i, delta in item["offsets"].items()}
    for i, point in enumerate(key.data):
        rest = key.relative_key.data[i].co
        point.co = rest + local[i] if i in local else rest
    key.value = 1.0
    obj.active_shape_key_index = item["active"]
    obj.data.update()

def verify(*, item, graph):
    obj, spec = item["object"], item["spec"]
    key = item["created_key"]
    basis = key.relative_key
    zero = Vector((0.0, 0.0, 0.0))
    expected = item["offsets"]
    native_delta = [item["matrix"] @ (p.co - basis.data[i].co) for i, p in enumerate(key.data)]
    error = max((d - expected.get(i, zero)).length for i, d in enumerate(native_delta))
    require(condition=error <= POS_TOL and key.value == 1.0 and
            all(native_delta[p].length_squared == 0.0 for p in spec["poles"]) and
            all(d.length_squared == 0.0 for i, d in enumerate(native_delta) if i not in expected),
            message=f"Native control verification failed: {obj.name}")
    prior = legacy_keys(obj=obj, excluded=key.name)
    if not item["had_keys"]:
        prior.pop(basis.name)
    require(condition=prior == item["legacy"] and obj.matrix_world == item["world"],
            message=f"Legacy state changed: {obj.name}")
    obj.data.calc_loop_triangles()
    source_tri = [tuple(t.vertices) for t in obj.data.loop_triangles]
    base = [item["world"] @ p.co for p in basis.data]
    control = [item["world"] @ p.co for p in key.data]
    source_bad = degenerate(vertices=control, triangles=source_tri) - degenerate(
        vertices=base, triangles=source_tri
    )
    before, after = item["before"], snapshot(obj=obj, graph=graph)
    old, new = before["vertices"], after["vertices"]
    require(condition=len(old) == len(new) and before["polygons"] == after["polygons"],
            message=f"Evaluated topology changed: {obj.name}")
    delta = [b - a for a, b in zip(old, new)]
    moved = {i for i, d in enumerate(delta) if d.length > POS_TOL}
    require(condition=bool(moved), message=f"Control has no settled effect: {obj.name}")
    settled_bad = degenerate(vertices=new, triangles=after["triangles"]) - degenerate(
        vertices=old, triangles=before["triangles"]
    )
    contacts = new_self_contacts(before=old, after=new, triangles=after["triangles"], moved=moved)
    require(condition=not source_bad and not settled_bad and not contacts,
            message=f"{obj.name}: new degenerate triangles {len(source_bad)}/{len(settled_bad)}, "
                    f"new nonadjacent self-contacts {contacts[:12]}")
    report = {
        "key": key.name, "table_rows": len(expected), "native_max_residual_um": error * 1e6,
        "settled_moved_vertices": len(moved), "settled_max_delta_mm": 1000 * max(d.length for d in delta),
        "settled_y_range_mm": [1000 * f(delta[i].y for i in moved) for f in (min, max)],
        "native_triangles": len(source_tri), "evaluated_triangles": len(after["triangles"]),
        "new_degenerate_triangles": 0, "new_nonadjacent_self_contacts": 0,
    }
    same_indexing = len(new) == len(key.data) and after["polygons"] == [
        tuple(p.vertices) for p in obj.data.polygons
    ]
    if same_indexing:
        report["settled_max_native_residual_um"] = 1e6 * max(
            (d - expected.get(i, zero)).length for i, d in enumerate(delta)
        )
        if spec["poles"]:
            pole_delta = max(delta[p].length for p in spec["poles"])
            require(condition=pole_delta <= POS_TOL, message=f"Settled optical pole moved: {obj.name}")
            report["settled_pole_delta_um"] = pole_delta * 1e6
    if obj.name == "SM_BaseBody":
        mouth = [i for i, p in enumerate(old) if abs(p.x) <= 0.039 and 1.556 <= p.z <= 1.604]
        require(condition=bool(mouth), message="No settled mouth-region samples")
        mouth_delta = max(delta[i].length for i in mouth)
        outside = max((d.length for p, d in zip(old, delta) if p.z < 1.535), default=0.0)
        require(condition=max(mouth_delta, outside) <= POS_TOL,
                message="The accepted mouth region or body moved")
        report.update(mouth_samples=len(mouth), mouth_region_max_delta_um=mouth_delta * 1e6,
                      below_upper_neck_max_delta_um=outside * 1e6)
    return report

def run():
    require(condition=bool(bpy.data.filepath), message="Registered checkpoint is not loaded")
    checkpoint = Path(bpy.data.filepath).resolve()
    source_digest = sha256(checkpoint.read_bytes()).hexdigest()
    require(condition=source_digest == "94e069ba2cfde6a19ca3d13c14df74ec6501d72a515a8105db9a9652e7e9d0fa",
            message=f"Wrong registered checkpoint: {checkpoint}")
    path = checkpoint.parents[2] / "face-native-c116-cambered-optics-and-lid-controls.json"
    raw = path.read_bytes()
    require(condition=sha256(raw).hexdigest() == "9ee7bcd1b93fbdec991c6ef1345d293e3e9ed55c719c183ddd4936035ca2f99a",
            message=f"Control digest mismatch: {path}")
    document = json.loads(raw)
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    frame = framing()
    inventory = {o.name: o.as_pointer() for o in scene.objects}
    items = [prepare(name=name, spec=spec, document=document, graph=graph) for name, spec in SPEC.items()]
    try:
        for item in items:
            apply(item=item)
        bpy.context.view_layer.update()
        graph = bpy.context.evaluated_depsgraph_get()
        report = {item["object"].name: verify(item=item, graph=graph) for item in items}
        require(condition=framing() == frame, message="Locked camera state changed")
        require(condition=inventory == {o.name: o.as_pointer() for o in scene.objects},
                message="Scene object inventory changed")
    except Exception:
        for item in reversed(items):
            obj = item["object"]
            if "created_key" in item:
                obj.shape_key_remove(item["created_key"])
            if "created_basis" in item:
                obj.shape_key_remove(item["created_basis"])
            obj.active_shape_key_index = item["active"]
        bpy.context.view_layer.update()
        raise
    print(json.dumps({
        "checkpoint_sha256": source_digest, "meshes": report, "locked_framing_unchanged": True,
        "image_validation": "Pending harness renders; compare all nine views with the registered framing.",
        "independent_review": {"status": "pending_external_dispatch", "requested_fresh_reviewers": 3,
                               "requested_model": "GPT-6.2 Sol"},
    }, sort_keys=True))

run()