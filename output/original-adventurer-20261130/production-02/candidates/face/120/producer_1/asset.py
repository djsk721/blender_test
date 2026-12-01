from hashlib import sha256
from pathlib import Path

body_name = "SM_BaseBody"
key_name = "Tarin_CleanCanthiAndDefinedNasalBridge"
checkpoint_hash = "2054586218e67dd50ee407ab85cb6fbe62afc9272b6bbeda22b54bb6a23f5fd3"
controls_hash = "1cc82ae345886ef224853ac9dd57e97b5fd021fc6b3e03bd8e127ea2f6c1eacc"

def load_controls():
    if not bpy.data.filepath:
        raise RuntimeError("The exact ckpt_131 source is required.")
    source = Path(bpy.data.filepath).resolve()
    try:
        controls_path = source.parents[2] / "face-native-c131-clean-orbit-and-bridged-nose-controls.json"
        digest = sha256()
        with source.open(mode="rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
        if digest.hexdigest() != checkpoint_hash:
            raise RuntimeError(f"Source is not the verified ckpt_131: {source}")
        raw = controls_path.read_bytes()
    except (OSError, IndexError) as exc:
        raise RuntimeError("The exact checkpoint and native control table are required.") from exc
    if sha256(raw).hexdigest() != controls_hash:
        raise RuntimeError(f"Native control checksum mismatch: {controls_path}")
    table = json.loads(raw)[body_name][key_name]
    if not isinstance(table, dict) or len(table) != 1026:
        raise RuntimeError("Expected 1026 native vertex controls.")
    return table

def snapshot(*, obj):
    evaluated = obj.evaluated_get(depsgraph=bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        world = evaluated.matrix_world.copy()
        positions = [world @ vertex.co for vertex in mesh.vertices]
        faces = [tuple(poly.vertices) for poly in mesh.polygons]
        triangles = sum(len(face) - 2 for face in faces)
        return {"positions": positions, "faces": faces, "triangles": triangles}
    finally:
        evaluated.to_mesh_clear()

def existing_stack(*, blocks):
    return [(k.name, k.value, k.mute, k.relative_key.name) for k in blocks]

def apply_correction(*, table):
    body = scene.objects.get(body_name)
    if body is None or body.type != "MESH" or body.vertex_groups.get("ANAT_Head") is None:
        raise RuntimeError("The approved continuous body and ANAT_Head group are required.")
    mesh = body.data
    if any(obj != body and obj.data == mesh for obj in bpy.data.objects if obj.type == "MESH"):
        raise RuntimeError("The body mesh is shared with another object.")
    keys = mesh.shape_keys
    if keys is None or not keys.use_relative or keys.reference_key is None:
        raise RuntimeError("The original relative Basis and fitted key stack are required.")
    if keys.key_blocks.get(key_name) is not None:
        raise RuntimeError(f"Correction already exists: {key_name}")

    basis = keys.reference_key
    old_stack = existing_stack(blocks=keys.key_blocks)
    bpy.context.view_layer.update()
    inverse = body.matrix_world.to_3x3().inverted()
    deltas = {}
    for native_id, xyz in table.items():
        index = int(native_id)
        if str(index) != native_id or not 0 <= index < len(mesh.vertices):
            raise RuntimeError(f"Invalid native vertex ID: {native_id}")
        if not isinstance(xyz, list) or len(xyz) != 3 or any(type(axis) is not int for axis in xyz):
            raise RuntimeError(f"Invalid world micrometre control at vertex {index}")
        deltas[index] = inverse @ Vector([axis * 1e-6 for axis in xyz])

    before = snapshot(obj=body)
    zero = Vector((0.0, 0.0, 0.0))
    correction = body.shape_key_add(name=key_name, from_mix=False)
    try:
        correction.relative_key = basis
        for index, point in enumerate(correction.data):
            point.co = correction.relative_key.data[index].co + deltas.get(index, zero)
        correction.value = 1.0
        mesh.update()
        bpy.context.view_layer.update()

        after = snapshot(obj=body)
        original = before["positions"]
        corrected = after["positions"]
        if len(original) != len(corrected) or before["faces"] != after["faces"]:
            raise RuntimeError("Evaluated topology changed during the facial correction.")
        if existing_stack(blocks=list(keys.key_blocks)[:-1]) != old_stack:
            raise RuntimeError("The fitted shape key stack changed.")
        peak, outside = 0.0, 0.0
        for a, b in zip(original, corrected):
            distance = (b - a).length
            if not math.isfinite(distance):
                raise RuntimeError("Evaluated body contains non-finite coordinates.")
            peak = max(peak, distance)
            if a.z < 1.50:
                outside = max(outside, distance)
        if peak <= 1e-6 or outside > 2e-6:
            raise RuntimeError(f"Unexpected evaluated displacement: peak={peak:.8g} m, outside={outside:.8g} m")
    except Exception:
        body.shape_key_remove(key=correction)
        bpy.context.view_layer.update()
        raise

    print(json.dumps({
        "object": body_name,
        "shape_key": key_name,
        "native_controls": len(deltas),
        "source_triangles": sum(len(poly.vertices) - 2 for poly in mesh.polygons),
        "evaluated_triangles": after["triangles"],
        "evaluated_topology_unchanged": True,
        "peak_displacement_m": peak,
        "peak_displacement_below_1_50_m": outside,
        "visual_review": "pending harness renders"
    }))

apply_correction(table=load_controls())