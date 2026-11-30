from hashlib import sha256
from pathlib import Path
from mathutils.bvhtree import BVHTree

body_name = "SM_BaseBody"
names = (body_name, "SM_Eye_Seated_L", "SM_Eye_Seated_R")
body_key = "Tarin_RecessedOrbitalTissue"
eye_key = "Tarin_PosteriorGlobeSeat"
control_path = Path(bpy.data.filepath).resolve().parents[2] / "face-native-c117-recessed-orbital-assembly-controls.json"
raw_bytes = control_path.read_bytes()
if sha256(raw_bytes).hexdigest() != "ebeb263158ba4e6b857ef410b9d2c5ae6d1cf1d34ef8640b0b95432b122062c0":
    raise RuntimeError("Orbital control file SHA-256 mismatch")
data = json.loads(raw_bytes)

def field(record, names):
    for name in names:
        if name in record:
            return record[name]
    raise ValueError(f"Missing control field: {names}")

def micrometres(xyz):
    if not isinstance(xyz, (list, tuple)) or len(xyz) != 3 or any(type(v) is not int for v in xyz):
        raise ValueError("Expected three signed integer micrometre coordinates")
    return Vector(xyz) * 1e-6

def native_offsets(rows):
    if isinstance(rows, dict):
        ids = {int(i): xyz for i, xyz in rows.items() if i.isdecimal()}
        if ids:
            rows = [[i, xyz] for i, xyz in ids.items()]
        else:
            rows = field(record=rows, names=("vertex_offsets_um", "vertex_deltas_um", "offsets_um", "deltas_um", "rows"))
            return native_offsets(rows=rows)
    if not isinstance(rows, list) or len(rows) != 410:
        raise ValueError("Expected 410 orbital tissue controls")
    result = {}
    for row in rows:
        if isinstance(row, dict):
            i = field(record=row, names=("vertex_id", "vertex_index", "vertex", "id", "index"))
            if all(axis in row for axis in ("dx_um", "dy_um", "dz_um")):
                xyz = [row[axis] for axis in ("dx_um", "dy_um", "dz_um")]
            else:
                xyz = field(record=row, names=("world_offset_um", "world_delta_um", "offset_um", "delta_um"))
        elif len(row) == 4:
            i, xyz = row[0], row[1:]
        elif len(row) == 2:
            i, xyz = row
        else:
            raise ValueError("Unrecognized vertex control row")
        if type(i) is not int or i < 0 or i in result:
            raise ValueError(f"Invalid or duplicate native vertex ID: {i}")
        result[i] = micrometres(xyz=xyz)
    return result

objects = {name: scene.objects[name] for name in names}
tissue = native_offsets(rows=data[body_name][body_key])
uniform = {}
for name in names[1:]:
    xyz = data[name][eye_key]["uniform_world_offset_um"]
    if xyz != [0, 3087, 0] or len(objects[name].data.vertices) != 834:
        raise RuntimeError(f"Optical control or source count mismatch: {name}")
    uniform[name] = micrometres(xyz=xyz)
if max(tissue) >= len(objects[body_name].data.vertices) or not objects[body_name].vertex_groups.get("ANAT_Head"):
    raise RuntimeError("Continuous head or native vertex IDs do not match the source")

def key_name(name):
    return body_key if name == body_name else eye_key

for name, obj in objects.items():
    keys = obj.data.shape_keys
    if keys is None or not keys.use_relative or keys.key_blocks.get(key_name(name=name)) or obj.show_only_shape_key:
        raise RuntimeError(f"Expected an unmodified relative-key stack on {name}")

def snapshot(obj, graph):
    ev = obj.evaluated_get(graph)
    mesh = ev.to_mesh()
    try:
        transform = ev.matrix_world.copy()
        points = [transform @ v.co for v in mesh.vertices]
        faces = [tuple(p.vertices) for p in mesh.polygons]
        mesh.calc_loop_triangles()
        tris = [tuple(t.vertices) for t in mesh.loop_triangles]
        owners = [t.polygon_index for t in mesh.loop_triangles]
        return {"points": points, "faces": faces, "owners": owners,
                "bvh": BVHTree.FromPolygons(points, tris, all_triangles=True, epsilon=0.0)}
    finally:
        ev.to_mesh_clear()

def capture():
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    return {name: snapshot(obj=obj, graph=graph) for name, obj in objects.items()}

before = capture()
zero = Vector((0.0, 0.0, 0.0))
prior_indices = {name: obj.active_shape_key_index for name, obj in objects.items()}
added = {}
try:
    for name, obj in objects.items():
        basis = obj.data.shape_keys.reference_key
        inverse_linear = obj.matrix_world.to_3x3().inverted()
        key = obj.shape_key_add(name=key_name(name=name), from_mix=False)
        added[name] = key
        key.relative_key = basis
        globe_delta = inverse_linear @ uniform[name] if name in uniform else None
        for i, base in enumerate(basis.data):
            local_delta = globe_delta if globe_delta is not None else inverse_linear @ tissue.get(i, zero)
            key.data[i].co = base.co + local_delta
        key.value = 1.0
        obj.active_shape_key_index = obj.data.shape_keys.key_blocks.find(key.name)
    after = capture()
    for name in names:
        if before[name]["faces"] != after[name]["faces"] or len(before[name]["points"]) != len(after[name]["points"]):
            raise RuntimeError(f"Evaluated topology changed: {name}")
except Exception:
    for name, key in added.items():
        objects[name].shape_key_remove(key)
        objects[name].active_shape_key_index = prior_indices[name]
    bpy.context.view_layer.update()
    raise

def intersections(surface, moved):
    tree = surface["bvh"]
    owners = surface["owners"]
    faces = [set(f) for f in surface["faces"]]
    changed = {i for i, face in enumerate(faces) if not face.isdisjoint(moved)}
    result = set()
    for ti, tj in tree.overlap(tree):
        i, j = owners[ti], owners[tj]
        if i != j and (i in changed or j in changed) and faces[i].isdisjoint(faces[j]):
            result.add((min(i, j), max(i, j)))
    return result

def surface_components(surface):
    remaining = set(range(len(surface["points"])))
    links = [set() for _ in remaining]
    for face in surface["faces"]:
        for a, b in zip(face, face[1:] + face[:1]):
            links[a].add(b)
            links[b].add(a)
    sizes = []
    while remaining:
        queue = [remaining.pop()]
        for i in queue:
            neighbours = links[i] & remaining
            remaining.difference_update(neighbours)
            queue.extend(neighbours)
        sizes.append(len(queue))
    return sorted(sizes, reverse=True)

def mouth_witness(old, new):
    protected = [i for i, p in enumerate(old["points"])
                 if abs(p.x) < 0.038 and p.y < 0.0 and 1.550 <= p.z <= 1.615]
    drift = max(((old["points"][i] - new["points"][i]).length for i in protected), default=0.0)
    tree = new["bvh"]
    direction = Vector((0.0, 1.0, 0.0))
    misses, sharpest, deepest = 0, 0.0, 0.0
    for ix in range(-48, 49):
        depth = []
        for iz in range(121):
            origin = Vector((ix * 0.0005, -0.35, 1.570 + iz * 0.00025))
            hit, _, _, distance = tree.ray_cast(origin, direction, 0.35)
            depth.append(distance if hit is not None else None)
        misses += depth.count(None)
        if None in depth:
            continue
        sharpest = max(sharpest, max(abs(b - a) for a, b in zip(depth, depth[1:])))
        deepest = max(deepest, max(depth[i] - 0.5 * (depth[i - 8] + depth[i + 8])
                                   for i in range(8, len(depth) - 8)))
    return {"protected_vertices": len(protected), "max_drift_mm": drift * 1000.0,
            "no_front_hits": misses, "max_depth_step_mm": sharpest * 1000.0,
            "max_local_recess_mm": deepest * 1000.0,
            "closed_at_sample_resolution": bool(protected) and drift < 2e-6 and
            misses == 0 and sharpest < 0.004 and deepest < 0.006}

def views():
    face_cameras = [o for o in scene.objects if o.type == "CAMERA" and
                    o.data.type == "ORTHO" and "face" in o.name.lower()]
    if face_cameras:
        for cam in sorted(face_cameras, key=lambda o: o.name):
            rot = cam.matrix_world.to_quaternion()
            yield cam.name, rot @ Vector((0, 0, -1)), rot @ Vector((1, 0, 0)), rot @ Vector((0, 1, 0))
    else:
        for label, angle in {"front": 0, "right_three_quarter": -40,
                             "left_three_quarter": 40, "right_side": -90}.items():
            a = math.radians(angle)
            forward = Vector((-math.sin(a), math.cos(a), 0))
            up = Vector((0, 0, 1))
            yield label, forward, forward.cross(up), up

def optical_mask(eye, obstacles, forward, right, up):
    pitch = 0.00045
    xs = [v.dot(right) / pitch for v in eye["points"]]
    zs = [v.dot(up) / pitch for v in eye["points"]]
    visible = set()
    for j in range(math.floor(min(zs)), math.ceil(max(zs)) + 1):
        row = up * (j * pitch) - forward * 1.5
        for i in range(math.floor(min(xs)), math.ceil(max(xs)) + 1):
            ray = row + right * (i * pitch)
            hit, _, _, distance = eye["bvh"].ray_cast(ray, forward, 2.0)
            if hit is not None and all(tree.ray_cast(ray, forward, distance)[0] is None for tree in obstacles):
                visible.add((i, j))
    patches = []
    while visible:
        queue = [visible.pop()]
        for i, j in queue:
            for dx in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    neighbour = (i + dx, j + dz)
                    if neighbour in visible:
                        visible.remove(neighbour)
                        queue.append(neighbour)
        patches.append(len(queue))
    return {"area_mm2": round(sum(patches) * (pitch * 1000.0) ** 2, 2),
            "components_px": sorted(patches, reverse=True)}

report = {"control_sha256": sha256(raw_bytes).hexdigest(), "meshes": {}, "eye_projection": {}}
for name in names:
    old, new = before[name], after[name]
    delta = [b - a for a, b in zip(old["points"], new["points"])]
    moved = {i for i, v in enumerate(delta) if v.length > 2e-7}
    new_pairs = intersections(surface=new, moved=moved) - intersections(surface=old, moved=moved)
    entry = {"evaluated_vertices": len(delta), "displaced_vertices": len(moved),
             "mean_y_displacement_mm": sum(delta[i].y for i in moved) * 1000.0 / max(1, len(moved)),
             "max_displacement_mm": max(v.length for v in delta) * 1000.0,
             "new_nonadjacent_intersections": len(new_pairs),
             "new_polygon_pairs_sample": sorted(new_pairs)[:16]}
    if name in uniform:
        entry["max_uniform_offset_error_um"] = max((v - uniform[name]).length for v in delta) * 1e6
        entry["surface_components_before"] = surface_components(surface=old)
        entry["surface_components_after"] = surface_components(surface=new)
    else:
        entry["native_control_count"] = len(tissue)
        entry["max_below_orbit_displacement_mm"] = max(
            (v.length for p, v in zip(old["points"], delta) if p.z < 1.615), default=0.0) * 1000.0
    report["meshes"][name] = entry

for label, forward, right, up in views():
    report["eye_projection"][label] = {}
    for name, other in ((names[1], names[2]), (names[2], names[1])):
        report["eye_projection"][label][name] = {
            stage: optical_mask(eye=surfaces[name],
                                obstacles=[surfaces[body_name]["bvh"], surfaces[other]["bvh"]],
                                forward=forward, right=right, up=up)
            for stage, surfaces in (("before", before), ("after", after))
        }

report["mouth"] = mouth_witness(old=before[body_name], new=after[body_name])
print("TARIN_PHASE2_ORBITAL_AUDIT " + json.dumps(report, sort_keys=True))