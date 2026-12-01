from hashlib import sha256
from pathlib import Path

name = "Tarin_LowerLidWrapAndCorners"
digest = "87b94a67b438876fc6fd64396824caf5a4c61a308005d40105cd67557c0ac693"
path = Path(bpy.data.filepath).resolve().parents[2] / "face-native-c153-selected-face-planes-controls.json"
payload = path.read_bytes()
if sha256(payload).hexdigest() != digest:
    raise RuntimeError(f"Facial control checksum mismatch: {path}")

body = scene.objects["SM_BaseBody"]
keys = body.data.shape_keys
if keys is None or not keys.use_relative or keys.reference_key is None:
    raise RuntimeError("Expected the fitted continuous body with relative shape keys")
if keys.key_blocks.get(name) is not None:
    raise RuntimeError(f"{name} already exists; expected the unmodified checkpoint")

basis = keys.reference_key
count = len(body.data.vertices)
controls = json.loads(payload)[body.name][name]
if not isinstance(controls, dict) or len(controls) != 1152 or len(basis.data) != count:
    raise RuntimeError("Facial control count or Basis topology does not match the work order")

world_offsets = {}
for native_id, xyz in controls.items():
    i = int(native_id)
    if not 0 <= i < count or i in world_offsets:
        raise RuntimeError(f"Invalid or duplicate native vertex ID: {native_id}")
    if isinstance(xyz, dict):
        xyz = [xyz[axis] for axis in "xyz"]
    if len(xyz) != 3 or any(type(v) not in (int, float) or not math.isfinite(v) for v in xyz):
        raise RuntimeError(f"Invalid micrometre vector at vertex {i}")
    world_offsets[i] = Vector([v * 1e-6 for v in xyz])

def sample_body(*, obj):
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        matrix = evaluated.matrix_world.copy()
        mesh.calc_loop_triangles()
        return {
            "points": [matrix @ v.co for v in mesh.vertices],
            "faces": [tuple(p.vertices) for p in mesh.polygons],
            "triangles": [tuple(t.vertices) for t in mesh.loop_triangles],
            "edges": len(mesh.edges),
        }
    finally:
        evaluated.to_mesh_clear()

def triangle_normal(*, points, ids):
    a, b, c = (points[i] for i in ids)
    return (b - a).cross(c - a)

bpy.context.view_layer.update()
before = sample_body(obj=body)
eyes = [obj for obj in scene.objects if obj.type == "MESH" and obj.name.startswith("SM_Eye")]
eye_before = {obj.name: bt.evaluated_world_vertices(obj=obj) for obj in eyes}
inverse = body.matrix_world.to_3x3().inverted()
local_offsets = {i: inverse @ offset for i, offset in world_offsets.items()}
zero = Vector((0.0, 0.0, 0.0))
active_index = body.active_shape_key_index
key = body.shape_key_add(name=name, from_mix=False)

try:
    key.relative_key = basis
    for i, point in enumerate(key.data):
        point.co = key.relative_key.data[i].co + local_offsets.get(i, zero)
    key.value = 1.0
    body.active_shape_key_index = active_index
    keys.update_tag()
    bpy.context.view_layer.update()

    after = sample_body(obj=body)
    p0, p1 = before["points"], after["points"]
    if (len(p0) != len(p1) or before["faces"] != after["faces"]
            or before["edges"] != after["edges"]
            or len(before["triangles"]) != len(after["triangles"])):
        raise RuntimeError("Evaluated body connectivity changed")

    tol = 6e-7
    deltas = [b - a for a, b in zip(p0, p1, strict=True)]
    if max(delta.length for delta in deltas) <= tol:
        raise RuntimeError("The new key did not deform the evaluated face")
    if any(delta.length > tol for a, delta in zip(p0, deltas, strict=True) if a.z < 1.50):
        raise RuntimeError("Evaluated geometry moved below the face and upper neck")
    if len(p0) == count and not any(mod.show_viewport for mod in body.modifiers):
        if any((delta - world_offsets.get(i, zero)).length > tol for i, delta in enumerate(deltas)):
            raise RuntimeError("Evaluated offsets differ from the native controls")

    moved = {i for i, delta in enumerate(deltas) if delta.length > tol}
    for ids in before["triangles"]:
        if moved.isdisjoint(ids):
            continue
        n0 = triangle_normal(points=p0, ids=ids)
        n1 = triangle_normal(points=p1, ids=ids)
        if n0.length_squared > 1e-24 and (n1.length_squared <= 1e-24 or n0.dot(n1) <= 0):
            raise RuntimeError(f"New degenerate or flipped facial triangle: {ids}")

    for obj in eyes:
        previous = eye_before[obj.name]
        current = bt.evaluated_world_vertices(obj=obj)
        if len(previous) != len(current) or any(
            (a - b).length > tol for a, b in zip(previous, current, strict=True)
        ):
            raise RuntimeError(f"Companion eye geometry moved: {obj.name}")
except Exception:
    body.shape_key_remove(key)
    body.active_shape_key_index = active_index
    bpy.context.view_layer.update()
    raise

body.data.calc_loop_triangles()
print(json.dumps({
    "phase": PHASE,
    "body": body.name,
    "shape_key": name,
    "controls_sha256": digest,
    "native_control_count": len(world_offsets),
    "evaluated_vertices_moved": len(moved),
    "max_evaluated_displacement_m": max(delta.length for delta in deltas),
    "source_body_triangles": len(body.data.loop_triangles),
    "evaluated_body_triangles": len(after["triangles"]),
    "unchanged_eyes": sorted(eye_before),
}, sort_keys=True))