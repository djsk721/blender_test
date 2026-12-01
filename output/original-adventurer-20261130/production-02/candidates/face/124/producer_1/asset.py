from hashlib import sha256
from pathlib import Path

def file_digest(*, path):
    digest = sha256()
    with path.open(mode="rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            digest.update(block)
    return digest.hexdigest()

def body_snapshot(*, obj):
    graph = bpy.context.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh()
    try:
        world = evaluated.matrix_world.copy()
        return {
            "points": tuple(world @ vertex.co for vertex in mesh.vertices),
            "edges": tuple(tuple(edge.vertices) for edge in mesh.edges),
            "faces": tuple(tuple(face.vertices) for face in mesh.polygons),
        }
    finally:
        evaluated.to_mesh_clear()

def eye_snapshot(*, objects):
    return {
        obj.name: {
            "world": obj.matrix_world.copy(),
            "points": bt.evaluated_world_vertices(obj=obj),
        }
        for obj in objects
    }

def stats(*, faces):
    return {
        "faces": len(faces),
        "quads": sum(len(face) == 4 for face in faces),
        "triangles": sum(len(face) - 2 for face in faces),
    }

def apply_measured_face():
    body_name = "SM_BaseBody"
    key_name = "Tarin_ContactFittedLidBandsAndNasalPlanes"
    if not bpy.data.filepath:
        raise RuntimeError("The measured correction requires the saved ckpt_134 source.")
    source = Path(bpy.data.filepath).resolve()
    if file_digest(path=source) != "c2f1642176f7ba22bce5083ee6e56348b8a5f30d9ab2ccf9d18da1ed97779398":
        raise RuntimeError(f"ckpt_134 source SHA-256 mismatch: {source}")
    controls_path = source.parents[2] / "face-native-c134-sclera-contact-and-nose-plane-controls.json"
    payload = controls_path.read_bytes()
    if sha256(payload).hexdigest() != "048fa2f3f12b4713f34ee542fe6d46cac80efcc7ff446c50d57c8f776926ea74":
        raise RuntimeError(f"Measured controls SHA-256 mismatch: {controls_path}")

    body = scene.objects.get(body_name)
    if body is None or body.type != "MESH" or body.vertex_groups.get("ANAT_Head") is None:
        raise RuntimeError("The continuous SM_BaseBody with ANAT_Head is required.")
    keys = body.data.shape_keys
    if keys is None or not keys.use_relative or keys.reference_key is None:
        raise RuntimeError("The approved relative shape-key stack is missing.")
    if keys.key_blocks.get(key_name) is not None:
        raise RuntimeError(f"Correction key already exists: {key_name}")
    basis = keys.reference_key
    count = len(body.data.vertices)
    if len(basis.data) != count:
        raise RuntimeError("Basis and source vertex counts differ.")

    section = json.loads(payload)[body_name]
    controls = section.get(key_name, section) if isinstance(section, dict) else None
    if not isinstance(controls, dict) or len(controls) != 1285:
        raise RuntimeError("Expected 1285 measured source-vertex vectors.")
    bpy.context.view_layer.update()
    inverse = body.matrix_world.to_3x3().inverted()
    deltas = {}
    for vertex_id, xyz_um in controls.items():
        if not vertex_id.isascii() or not vertex_id.isdecimal():
            raise RuntimeError(f"Invalid source vertex ID: {vertex_id}")
        idx = int(vertex_id)
        if not 0 <= idx < count or idx in deltas:
            raise RuntimeError(f"Invalid or duplicate source vertex index: {idx}")
        if not isinstance(xyz_um, list) or len(xyz_um) != 3 or any(type(v) is not int for v in xyz_um):
            raise RuntimeError(f"Invalid world XYZ micrometre vector for source vertex {idx}")
        deltas[idx] = inverse @ Vector(tuple(v * 1e-6 for v in xyz_um))

    eyes = tuple(obj for obj in scene.objects if obj.type == "MESH" and obj.name.startswith("SM_Eye"))
    if not eyes:
        raise RuntimeError("The approved companion eye meshes are missing.")
    before = body_snapshot(obj=body)
    eyes_before = eye_snapshot(objects=eyes)
    source_stats = stats(faces=tuple(tuple(face.vertices) for face in body.data.polygons))
    active_index = body.active_shape_key_index
    key = body.shape_key_add(name=key_name, from_mix=False)
    try:
        key.relative_key = basis
        zero = Vector((0.0, 0.0, 0.0))
        for idx, point in enumerate(key.data):
            point.co = key.relative_key.data[idx].co + deltas.get(idx, zero)
        key.value = 1.0
        body.active_shape_key_index = active_index
        bpy.context.view_layer.update()

        after = body_snapshot(obj=body)
        if len(after["points"]) != len(before["points"]) or any(
            after[field] != before[field] for field in ("edges", "faces")
        ):
            raise RuntimeError("Evaluated body connectivity changed.")
        peak = 0.0
        outside_peak = 0.0
        for old, new in zip(before["points"], after["points"]):
            movement = (new - old).length
            peak = max(peak, movement)
            if old.z < 1.48:
                outside_peak = max(outside_peak, movement)
        if peak < 1e-6 or outside_peak > 2e-7:
            raise RuntimeError(f"Unexpected evaluated body displacement: peak={peak}, below neck={outside_peak}")

        for name, current in eye_snapshot(objects=eyes).items():
            original = eyes_before[name]
            if (current["world"] != original["world"]
                or len(current["points"]) != len(original["points"])
                or any((p - q).length > 2e-7 for p, q in zip(current["points"], original["points"]))):
                raise RuntimeError(f"Companion eye changed: {name}")
    except Exception:
        body.shape_key_remove(key)
        body.active_shape_key_index = active_index
        bpy.context.view_layer.update()
        raise

    print(json.dumps({
        "object": body_name,
        "key": key_name,
        "verified_control_count": len(deltas),
        "max_evaluated_displacement_mm": round(peak * 1000, 4),
        "max_displacement_below_neck_mm": round(outside_peak * 1000, 6),
        "unchanged_eye_meshes": sorted(eyes_before),
        "source_topology": source_stats,
        "evaluated_topology": stats(faces=after["faces"]),
    }))

apply_measured_face()