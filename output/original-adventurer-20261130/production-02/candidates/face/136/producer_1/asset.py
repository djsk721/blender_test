from hashlib import sha256
from pathlib import Path
from mathutils.bvhtree import BVHTree

BODY = "SM_BaseBody"
KEY = "Tarin_ContinuousOrbitalRollAndMidface"
CONTROL_FILE = "face-native-c147-stable-lid-roll-controls.json"
CONTROL_HASH = "077d5b301e1162724ccd79fe071a04deb46800b7c11e71b55f0ae0d89d327c33"

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def snapshot(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        world = evaluated.matrix_world.copy()
        mesh.calc_loop_triangles()
        return {
            "points": [world @ vertex.co for vertex in mesh.vertices],
            "polygons": [tuple(poly.vertices) for poly in mesh.polygons],
            "triangles": [tuple(tri.vertices) for tri in mesh.loop_triangles],
        }
    finally:
        evaluated.to_mesh_clear()

def eye_snapshot(objects):
    return {obj.name: bt.evaluated_world_vertices(obj=obj) for obj in objects}

def max_motion(before, after):
    require(len(before) == len(after), "Evaluated vertex count changed")
    return max(((b - a).length for a, b in zip(before, after)), default=0.0)

def normal(points, triangle):
    a, b, c = (points[i] for i in triangle)
    return (b - a).cross(c - a)

def overlaps(points, triangles, incident, affected):
    tree = BVHTree.FromPolygons(points, triangles, all_triangles=True, epsilon=0.0)
    return {
        (min(a, b), max(a, b))
        for a, b in tree.overlap(tree)
        if a != b and (a in affected or b in affected)
        and incident[a].isdisjoint(incident[b])
    }

def validate(before, after):
    old, new = before["points"], after["points"]
    require(len(old) == len(new) and before["polygons"] == after["polygons"],
            "Evaluated body connectivity changed")
    motion = [(b - a).length for a, b in zip(old, new)]
    changed = {i for i, distance in enumerate(motion) if distance > 1e-8}
    require(changed, "Facial key produced no evaluated displacement")
    outside = max((distance for p, distance in zip(old, motion) if p.z < 1.50), default=0.0)
    require(outside <= 2e-7, "Unexpected displacement below the face and upper neck")
    tris = before["triangles"]
    affected = {i for i, tri in enumerate(tris) if any(v in changed for v in tri)}
    collapsed, overturned = 0, 0
    for i in affected:
        n0 = normal(points=old, triangle=tris[i])
        n1 = normal(points=new, triangle=tris[i])
        if n0.length_squared > 1e-20:
            collapsed += int(n1.length_squared <= 1e-20)
            overturned += int(n1.length_squared > 1e-20 and n0.dot(n1) < 0.0)
    incident = [frozenset(tri) for tri in tris]
    new_pairs = overlaps(points=new, triangles=tris, incident=incident, affected=affected)
    if new_pairs:
        new_pairs -= overlaps(points=old, triangles=tris, incident=incident, affected=affected)
    return {
        "evaluated_triangles": len(after["triangles"]),
        "evaluated_quad_ratio": round(sum(len(p) == 4 for p in after["polygons"]) / len(after["polygons"]), 4),
        "evaluated_vertices_moved": len(changed),
        "peak_motion_mm": round(max(motion) * 1000.0, 4),
        "peak_motion_below_upper_neck_mm": round(outside * 1000.0, 6),
        "new_collapsed_triangles": collapsed,
        "new_overturned_triangles": overturned,
        "new_nonincident_triangle_overlaps": len(new_pairs),
    }

def apply_facial_revision():
    require(bool(bpy.data.filepath), "Expected the staged ckpt_147 working scene")
    path = Path(bpy.data.filepath).resolve().parents[2] / CONTROL_FILE
    payload = path.read_bytes()
    require(sha256(payload).hexdigest() == CONTROL_HASH, "Facial control SHA-256 mismatch")
    controls = json.loads(payload)[BODY][KEY]
    require(isinstance(controls, dict) and len(controls) == 768, "Expected 768 native facial controls")

    body = scene.objects.get(BODY)
    require(body is not None and body.type == "MESH", "Continuous body is missing")
    keys = body.data.shape_keys
    require(keys is not None and keys.use_relative, "Expected the approved relative shape-key stack")
    basis = keys.reference_key
    require(basis is not None and keys.key_blocks.get(KEY) is None, "Missing Basis or repair already present")
    require(body.vertex_groups.get("ANAT_Head") is not None, "Missing ANAT_Head measurement group")

    bpy.context.view_layer.update()
    inverse = body.matrix_world.to_3x3().inverted()
    offsets = {}
    for index, value in controls.items():
        i = int(index)
        require(0 <= i < len(basis.data) and i not in offsets, "Invalid native vertex ID")
        xyz = [value[axis] for axis in ("x", "y", "z")] if isinstance(value, dict) else value
        require(isinstance(xyz, list) and len(xyz) == 3 and
                all(type(v) in (int, float) and math.isfinite(v) for v in xyz),
                "Invalid signed micrometre vector")
        offsets[i] = inverse @ (Vector(xyz) * 1e-6)

    mesh_names = {obj.name for obj in scene.objects if obj.type == "MESH"}
    eyes = [scene.objects[name] for name in sorted(mesh_names) if name.startswith("SM_Eye")]
    eyes_before = eye_snapshot(objects=eyes)
    before = snapshot(obj=body)
    active_index = body.active_shape_key_index
    key = body.shape_key_add(name=KEY, from_mix=False)
    try:
        key.relative_key = basis
        for i, point in enumerate(key.data):
            source = basis.data[i].co
            point.co = source + offsets[i] if i in offsets else source
        key.value = 1.0
        body.active_shape_key_index = active_index
        bpy.context.view_layer.update()

        report = validate(before=before, after=snapshot(obj=body))
        eyes_after = eye_snapshot(objects=eyes)
        eye_motion = max(
            (max_motion(before=points, after=eyes_after[name]) for name, points in eyes_before.items()),
            default=0.0,
        )
        require(eye_motion <= 2e-7, "Companion eye geometry moved")
        require(mesh_names == {obj.name for obj in scene.objects if obj.type == "MESH"},
                "Mesh inventory changed")
    except Exception:
        body.shape_key_remove(key=key)
        body.active_shape_key_index = active_index
        bpy.context.view_layer.update()
        raise

    report.update({
        "object": BODY,
        "shape_key": KEY,
        "native_control_vertices": len(offsets),
        "source_triangles": sum(len(poly.vertices) - 2 for poly in body.data.polygons),
        "mesh_objects_preserved": len(mesh_names),
        "peak_companion_eye_motion_mm": round(eye_motion * 1000.0, 6),
    })
    print(json.dumps(report, sort_keys=True))

apply_facial_revision()