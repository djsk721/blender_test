from hashlib import sha256
from pathlib import Path

BODY_NAME = "SM_BaseBody"
KEY_NAME = "Tarin_TaperedUpperSkinShoulder"
SOURCE_SHA = "20e29ed35ceb1fc8cc62491aa1adbd1c26c9836ff56459e61cd5467d2aa37cb8"
CONTROL_SHA = "49b49e7c3d4a4f4a1c3c196a346dd5dc6a79351ea5f05b0f8160832b75ea97b4"
TOL = 8e-7

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def file_sha(path):
    digest = sha256()
    with path.open(mode="rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def read_controls(path, vertex_count):
    payload = path.read_bytes()
    require(sha256(payload).hexdigest() == CONTROL_SHA, f"Control digest mismatch: {path}")
    rows = json.loads(payload)[BODY_NAME][KEY_NAME]
    require(isinstance(rows, dict) and len(rows) == 504, "Expected 504 native controls")
    offsets = {}
    for native_id, components in rows.items():
        require(native_id.isdecimal(), f"Invalid native vertex ID: {native_id}")
        index = int(native_id)
        require(0 <= index < vertex_count and index not in offsets, f"Invalid or duplicate ID: {index}")
        if isinstance(components, dict):
            require(set(components) == {"x", "y", "z"}, f"Expected XYZ fields at vertex {index}")
            components = [components[axis] for axis in ("x", "y", "z")]
        require(isinstance(components, list) and len(components) == 3, f"Expected XYZ at vertex {index}")
        require(all(type(c) in (int, float) and math.isfinite(c) for c in components), f"Invalid XYZ at vertex {index}")
        offsets[index] = Vector([c * 1e-6 for c in components])
        require(offsets[index].length <= 0.01, f"Out-of-scale orbital offset at vertex {index}")
    require(any(delta.length_squared > 0 for delta in offsets.values()), "Empty correction")
    return offsets

def surface(obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        world = evaluated.matrix_world.copy()
        mesh.calc_loop_triangles()
        return {
            "points": [world @ vertex.co for vertex in mesh.vertices],
            "edges": tuple(tuple(edge.vertices) for edge in mesh.edges),
            "faces": tuple(tuple(poly.vertices) for poly in mesh.polygons),
            "triangles": tuple(tuple(tri.vertices) for tri in mesh.loop_triangles),
        }
    finally:
        evaluated.to_mesh_clear()

def orbital_envelope(point):
    return abs(point.x) <= 0.074 and point.y <= 0.025 and 1.623 <= point.z <= 1.717

def triangle_normal(points, triangle):
    a, b, c = (points[index] for index in triangle)
    return (b - a).cross(c - a)

def validate_surface(before, after, offsets, native_indexed):
    require(before["edges"] == after["edges"] and before["faces"] == after["faces"],
            "Evaluated body connectivity changed")
    require(len(before["triangles"]) == len(after["triangles"]), "Evaluated triangle count changed")
    old_points, new_points = before["points"], after["points"]
    require(len(old_points) == len(new_points), "Evaluated vertex count changed")
    zero = Vector((0.0, 0.0, 0.0))
    moved = set()
    outside_max = 0.0
    max_delta = 0.0
    for index, (old, new) in enumerate(zip(old_points, new_points)):
        delta = new - old
        distance = delta.length
        require(math.isfinite(distance), f"Non-finite evaluated vertex: {index}")
        max_delta = max(max_delta, distance)
        if not orbital_envelope(point=old):
            outside_max = max(outside_max, distance)
        if native_indexed:
            require((delta - offsets.get(index, zero)).length <= TOL,
                    f"Evaluated offset differs from the matched control at vertex {index}")
        if distance > 0.0:
            moved.add(index)
    require(max_delta > TOL, "The new key did not affect the evaluated body")
    require(outside_max <= TOL, "Evaluated motion escaped the orbital repair region")
    old_triangles = set(before["triangles"])
    for triangle in after["triangles"]:
        if triangle in old_triangles and not moved.intersection(triangle):
            continue
        previous = triangle_normal(points=old_points, triangle=triangle)
        current = triangle_normal(points=new_points, triangle=triangle)
        if previous.length_squared > 1e-20:
            require(current.length_squared > 1e-20 and previous.dot(current) > 0.0,
                    f"New degenerate or inverted triangle: {triangle}")
        elif triangle not in old_triangles:
            require(current.length_squared > 1e-20, f"New degenerate triangle: {triangle}")
    return {"max_body_delta_m": max_delta, "max_outside_orbit_delta_m": outside_max}

require(bool(bpy.data.filepath), "The vetted checkpoint must already be open")
checkpoint = Path(bpy.data.filepath).resolve()
require(file_sha(path=checkpoint) == SOURCE_SHA, f"Expected the verified ckpt_149: {checkpoint}")
control_path = checkpoint.parents[2] / "face-native-c149-debulk-upper-lid-controls.json"
body = scene.objects.get(BODY_NAME)
require(body is not None and body.type == "MESH" and body.mode == "OBJECT", "Expected continuous body in Object Mode")
keys = body.data.shape_keys
require(keys is not None and keys.use_relative and keys.reference_key is not None, "Expected existing relative body keys")
require(keys.key_blocks.get(KEY_NAME) is None and not body.show_only_shape_key, "Correction already exists or shape keys are pinned")
head = body.vertex_groups.get("ANAT_Head")
require(head is not None, "Missing ANAT_Head")
offsets = read_controls(path=control_path, vertex_count=len(body.data.vertices))
for index, delta in offsets.items():
    if delta.length_squared > 0:
        require(any(group.group == head.index and group.weight > 0.0 for group in body.data.vertices[index].groups),
                f"Control outside ANAT_Head: {index}")

bpy.context.view_layer.update()
before = surface(obj=body)
inventory = {obj.name: obj for obj in scene.objects if obj.type == "MESH"}
companions = {
    name: bt.evaluated_world_vertices(obj=obj)
    for name, obj in inventory.items() if obj != body
}
native_faces = tuple(tuple(poly.vertices) for poly in body.data.polygons)
native_indexed = native_faces == before["faces"] and len(before["points"]) == len(body.data.vertices)
if native_indexed:
    for index, delta in offsets.items():
        if delta.length_squared > 0:
            require(orbital_envelope(point=before["points"][index]), f"Control outside orbital tissue: {index}")

world_inverse = body.matrix_world.to_3x3().inverted()
local_offsets = {index: world_inverse @ delta for index, delta in offsets.items()}
zero = Vector((0.0, 0.0, 0.0))
basis = keys.reference_key
active_index = body.active_shape_key_index
new_key = None
try:
    new_key = body.shape_key_add(name=KEY_NAME, from_mix=False)
    new_key.relative_key = basis
    for index, point in enumerate(new_key.relative_key.data):
        new_key.data[index].co = point.co + local_offsets.get(index, zero)
    new_key.value = 1.0
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()
    after = surface(obj=body)
    report = validate_surface(
        before=before,
        after=after,
        offsets=offsets,
        native_indexed=native_indexed and not any(mod.show_viewport for mod in body.modifiers),
    )
    require({obj.name: obj for obj in scene.objects if obj.type == "MESH"} == inventory,
            "Scene mesh inventory changed")
    companion_max = 0.0
    for name, old_points in companions.items():
        new_points = bt.evaluated_world_vertices(obj=inventory[name])
        require(len(old_points) == len(new_points), f"Companion vertex count changed: {name}")
        drift = max(((new - old).length for old, new in zip(old_points, new_points)), default=0.0)
        require(drift <= TOL, f"Companion geometry moved: {name}")
        companion_max = max(companion_max, drift)
except Exception:
    if new_key is not None:
        body.shape_key_remove(new_key)
        body.active_shape_key_index = active_index
        bpy.context.view_layer.update()
    raise

report.update({
    "checkpoint": "ckpt_149",
    "shape_key": KEY_NAME,
    "matched_native_controls": len(offsets),
    "mesh_objects": len(inventory),
    "max_companion_delta_m": companion_max,
    "body_source_triangles": sum(len(face) - 2 for face in native_faces),
    "body_evaluated_triangles": len(after["triangles"]),
    "production_render_set": "nine fixed views, harness capture pending",
})
print(json.dumps(report, sort_keys=True))