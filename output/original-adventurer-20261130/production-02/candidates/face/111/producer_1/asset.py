from pathlib import Path
from hashlib import sha256

body_name = "SM_BaseBody"
key_name = "Tarin_MandibularProfileAndBridgeCrest"
digest = "bd49125064fac9875df11597de7f46740be6493a31168d8aca71994cbf883d5e"

def parse_controls(*, table, vertex_count):
    rows = table.items() if isinstance(table, dict) else table
    controls = {}
    for row in rows:
        if len(row) == 2:
            index, xyz = row
        elif len(row) == 4:
            index, dx, dy, dz = row
            xyz = (dx, dy, dz)
        else:
            raise ValueError("Invalid control row.")
        if isinstance(index, str) and index.isascii() and index.isdecimal():
            index = int(index)
        if type(index) is not int or not 0 <= index < vertex_count or index in controls:
            raise ValueError(f"Invalid or duplicate vertex ID: {index!r}")
        if not isinstance(xyz, (list, tuple)) or len(xyz) != 3 or any(type(v) is not int for v in xyz):
            raise ValueError(f"Expected integer world XYZ micrometres for vertex {index}.")
        controls[index] = Vector([v * 1e-6 for v in xyz])
    if len(controls) != 448:
        raise ValueError(f"Expected 448 controls, found {len(controls)}.")
    if not 0.0 < max(v.length for v in controls.values()) < 0.020:
        raise ValueError("Control magnitudes are outside the localized repair envelope.")
    return controls

def apply_profile(*, obj, controls):
    keys = obj.data.shape_keys
    if keys is None or not keys.use_relative or keys.key_blocks.get("Basis") is None:
        raise RuntimeError("The fitted relative Basis is missing.")
    if keys.key_blocks.get(key_name) is not None:
        raise RuntimeError(f"Refusing to overwrite the existing {key_name} key.")
    if obj.vertex_groups.get("ANAT_Head") is None:
        raise RuntimeError("The continuous body's ANAT_Head group is missing.")

    bpy.context.view_layer.update()
    before = bt.evaluated_world_vertices(obj=obj)
    if len(before) != len(obj.data.vertices):
        raise RuntimeError("Evaluated body no longer matches the calibrated vertex count.")
    head = [p for p in before if 1.55 <= p.z <= 1.70]
    if not head:
        raise RuntimeError("No evaluated head found at the calibrated elevation.")
    front = min(p.y for p in head)
    back = max(p.y for p in head)
    depth_limit = front + 0.66 * (back - front)

    def in_scope(*, point):
        return 1.50 <= point.z <= 1.705 and abs(point.x) <= 0.083 and point.y <= depth_limit

    for index, delta in controls.items():
        if delta.length_squared and not in_scope(point=before[index]):
            raise ValueError(f"Control {index} falls outside the facial repair region.")

    basis = keys.key_blocks["Basis"]
    inverse = obj.matrix_world.to_3x3().inverted()
    active = obj.active_shape_key_index
    key = obj.shape_key_add(name=key_name, from_mix=False)
    try:
        key.relative_key = basis
        zero = Vector((0.0, 0.0, 0.0))
        local = {i: inverse @ delta for i, delta in controls.items()}
        for i, point in enumerate(key.data):
            point.co = key.relative_key.data[i].co + local.get(i, zero)
        key.value = 1.0
        obj.active_shape_key_index = active
        obj.update_tag(refresh={"DATA"})
        bpy.context.view_layer.update()

        after = bt.evaluated_world_vertices(obj=obj)
        if len(after) != len(before):
            raise RuntimeError("Evaluated topology changed during the profile correction.")
        moved = [(q - p).length for p, q in zip(before, after)]
        outside = max((d for p, d in zip(before, moved) if not in_scope(point=p)), default=0.0)
        if outside > 1e-6 or max(moved) < 1e-5:
            raise RuntimeError("Evaluated shape key failed the locality or displacement check.")
    except Exception:
        obj.shape_key_remove(key=key)
        obj.active_shape_key_index = active
        bpy.context.view_layer.update()
        raise

    print(json.dumps({
        "mesh": obj.name,
        "shape_key": key.name,
        "control_count": len(controls),
        "evaluated_vertices": len(after),
        "max_face_displacement_mm": round(1000 * max(moved), 4),
        "max_displacement_outside_scope_mm": round(1000 * outside, 4)
    }))

if not bpy.data.filepath:
    raise RuntimeError("The calibrated checkpoint must already be loaded by the harness.")
body = scene.objects.get(body_name)
if body is None or body.type != "MESH":
    raise RuntimeError(f"Missing calibrated body: {body_name}")
path = Path(bpy.data.filepath).resolve().parents[2] / "face-native-c121-chin-and-crest-controls.json"
raw = path.read_bytes()
if sha256(raw).hexdigest() != digest:
    raise RuntimeError("The calibrated control package failed SHA-256 verification.")
data = json.loads(raw)
controls = parse_controls(table=data[body_name][key_name], vertex_count=len(body.data.vertices))
apply_profile(obj=body, controls=controls)