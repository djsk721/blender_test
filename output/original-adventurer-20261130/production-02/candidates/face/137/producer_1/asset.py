from array import array
from hashlib import sha256
from pathlib import Path

body_name = "SM_BaseBody"
key_name = "Tarin_FairedLowerLidAndCheekShoulder"
controls_name = "face-native-c148-lid-cheek-shoulder-controls.json"
controls_digest = "d6bd33133ebdc360861ea6c63a52b634891a5d691263bba268f0259a0eb7327d"
controls_path = Path(bpy.data.filepath).resolve().parents[2] / controls_name
payload = controls_path.read_bytes()
if sha256(payload).hexdigest() != controls_digest:
    raise RuntimeError(f"Control checksum mismatch: {controls_path}")

body = scene.objects.get(body_name)
if body is None or body.type != "MESH" or body.vertex_groups.get("ANAT_Head") is None:
    raise RuntimeError("Expected the continuous Tarin body with ANAT_Head")

mesh = body.data
keys = mesh.shape_keys
if keys is None or not keys.use_relative or keys.reference_key is None:
    raise RuntimeError("Expected the existing relative Basis")
if keys.key_blocks.get(key_name) is not None:
    raise RuntimeError(f"Expected the unpatched checkpoint; {key_name} already exists")

basis = keys.reference_key
controls = json.loads(payload)[body_name][key_name]
count = len(mesh.vertices)
if not isinstance(controls, dict) or len(controls) != 744:
    raise RuntimeError("Expected 744 native vertex controls")

bpy.context.view_layer.update()
world_to_local = body.matrix_world.to_3x3().inverted()
deltas = {}
for native_id, xyz_um in controls.items():
    index = int(native_id)
    if index in deltas or not 0 <= index < count:
        raise RuntimeError(f"Invalid native vertex ID: {native_id}")
    if len(xyz_um) != 3 or not all(math.isfinite(axis) for axis in xyz_um):
        raise RuntimeError(f"Invalid world displacement for vertex {native_id}")
    deltas[index] = world_to_local @ Vector([axis * 1e-6 for axis in xyz_um])

def evaluated_body(*, capture_triangles=False):
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = body.evaluated_get(depsgraph)
    world = evaluated.matrix_world.copy()
    temp = evaluated.to_mesh()
    try:
        vertices = [world @ v.co for v in temp.vertices]
        topology = tuple(tuple(p.vertices) for p in temp.polygons)
        triangles = None
        if capture_triangles:
            temp.calc_loop_triangles()
            triangles = [tuple(t.vertices) for t in temp.loop_triangles]
        return {"vertices": vertices, "topology": topology, "triangles": triangles}
    finally:
        evaluated.to_mesh_clear()

inventory = tuple(sorted(obj.name for obj in scene.objects if obj.type == "MESH"))
before = evaluated_body(capture_triangles=True)
coords = array("f", [0.0]) * (3 * count)
basis.data.foreach_get("co", coords)
for index, delta in deltas.items():
    offset = 3 * index
    coords[offset:offset + 3] = array("f", basis.data[index].co + delta)

key = body.shape_key_add(name=key_name, from_mix=False)
try:
    key.relative_key = basis
    key.data.foreach_set("co", coords)
    key.value = 1.0
    bpy.context.view_layer.update()

    after = evaluated_body()
    old = before["vertices"]
    new = after["vertices"]
    if len(old) != len(new) or before["topology"] != after["topology"]:
        raise RuntimeError("Evaluated topology changed")
    if inventory != tuple(sorted(obj.name for obj in scene.objects if obj.type == "MESH")):
        raise RuntimeError("Mesh inventory changed")

    changed = [(b - a).length for a, b in zip(old, new)]
    max_off_region = max((d for a, d in zip(old, changed) if a.z < 1.50), default=0.0)
    if max(changed, default=0.0) <= 1e-8 or max_off_region > 2e-6:
        raise RuntimeError("Unexpected evaluated displacement")

    degenerate = flipped = 0
    for i, j, k in before["triangles"]:
        if max(changed[i], changed[j], changed[k]) <= 1e-8:
            continue
        n0 = (old[j] - old[i]).cross(old[k] - old[i])
        n1 = (new[j] - new[i]).cross(new[k] - new[i])
        if n0.length_squared > 1e-22:
            if n1.length_squared <= 1e-22:
                degenerate += 1
            elif n0.dot(n1) <= 0.0:
                flipped += 1
    if degenerate or flipped:
        raise RuntimeError(f"New triangle defects: {degenerate} degenerate, {flipped} flipped")
except Exception:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
    raise

print(json.dumps({
    "selection": "continuous_lower_lid_and_malar_plane",
    "object": body_name,
    "key": key_name,
    "verified_controls_sha256": controls_digest,
    "native_controls": len(deltas),
    "mesh_objects_preserved": len(inventory),
    "evaluated_triangles": len(before["triangles"]),
    "max_evaluated_delta_mm": 1000.0 * max(changed),
    "max_delta_below_upper_neck_mm": 1000.0 * max_off_region,
    "new_degenerate_triangles": degenerate,
    "new_flipped_triangles": flipped,
}, sort_keys=True))