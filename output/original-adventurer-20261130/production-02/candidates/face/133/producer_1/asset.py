from hashlib import sha256
from pathlib import Path


def require(condition, *, message):
    if not condition:
        raise RuntimeError(message)


def file_digest(*, path):
    digest = sha256()
    with path.open(mode="rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            digest.update(block)
    return digest.hexdigest()


def native_id(value):
    if type(value) is int:
        return value
    if isinstance(value, str) and value.isascii() and value.isdecimal():
        return int(value)
    raise ValueError("Invalid native vertex ID")


def world_vector(value):
    if isinstance(value, dict):
        value = [value[axis] for axis in ("x", "y", "z")]
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError("Expected a world XYZ vector")
    if not all(type(component) in (int, float) and math.isfinite(component) for component in value):
        raise ValueError("Non-finite or non-numeric control vector")
    return tuple(value)


def control_row(row):
    if isinstance(row, list) and len(row) == 4:
        return row[0], row[1:]
    if isinstance(row, list) and len(row) == 2:
        return row[0], row[1]
    if isinstance(row, dict):
        index = next(row[field] for field in ("vertex_id", "index", "id", "vertex") if field in row)
        vector = next((row[field] for field in ("delta_world_um", "world_xyz_um", "delta_um", "delta", "xyz_um") if field in row), row)
        return index, vector
    raise ValueError("Unknown vertex control row")


def control_tables(node, *, count):
    if isinstance(node, dict):
        if len(node) == count:
            yield node.items()
        columns = [value for value in node.values() if isinstance(value, list) and len(value) == count]
        for ids in columns:
            if all(type(value) in (int, str) for value in ids):
                for vectors in columns:
                    if vectors is not ids:
                        yield zip(ids, vectors)
        for child in node.values():
            yield from control_tables(child, count=count)
    elif isinstance(node, list) and len(node) == count:
        yield (control_row(row) for row in node)


def read_controls(*, node, count, vertex_count):
    matches = []
    for table in control_tables(node, count=count):
        try:
            pairs = [(native_id(index), world_vector(delta)) for index, delta in table]
        except (KeyError, StopIteration, TypeError, ValueError):
            continue
        controls = dict(pairs)
        if len(pairs) == len(controls) == count and all(0 <= index < vertex_count for index in controls):
            if controls not in matches:
                matches.append(controls)
    require(len(matches) == 1, message="Expected one unambiguous table of 493 native vertex controls")
    return matches[0]


def topology(*, mesh):
    return (
        len(mesh.vertices),
        tuple(tuple(edge.vertices) for edge in mesh.edges),
        tuple(tuple(polygon.vertices) for polygon in mesh.polygons),
    )


def evaluated_state(*, obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.data
    transform = evaluated.matrix_world.copy()
    return {
        "topology": topology(mesh=mesh),
        "positions": [transform @ vertex.co for vertex in mesh.vertices],
        "triangles": sum(len(polygon.vertices) - 2 for polygon in mesh.polygons),
    }


def mesh_inventory(*, target_scene):
    return {obj.name: obj.as_pointer() for obj in target_scene.objects if obj.type == "MESH"}


def snapshot(*, target_scene, inventory):
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get()
    return {name: evaluated_state(obj=target_scene.objects[name], depsgraph=depsgraph) for name in inventory}


def apply_measured_lids(*, target_scene):
    body_name = "SM_BaseBody"
    key_name = "Tarin_ExpandedTarsalSkinBand"
    checkpoint_sha = "1c0ced69c1a172fd4d9ef221b9f92e2fee7929a75ec46258b2e375439275e762"
    controls_sha = "575c1d0d535ec54818f1760852b536f29b3761bc7a1ed1ee3c651e835f38be86"
    require(bool(bpy.data.filepath), message="No saved source checkpoint")
    checkpoint = Path(bpy.data.filepath).resolve()
    require(file_digest(path=checkpoint) == checkpoint_sha, message="Source does not match ckpt_143")
    path = checkpoint.parents[2] / "face-native-c143-wider-lid-volumes-controls.json"
    payload = path.read_bytes()
    require(sha256(payload).hexdigest() == controls_sha, message="Lid control file SHA-256 mismatch")

    body = target_scene.objects[body_name]
    mesh = body.data
    keys = mesh.shape_keys
    require(keys is not None and keys.use_relative, message="Expected existing relative body keys")
    basis = keys.reference_key
    require(basis is not None and basis.name == "Basis", message="Expected the approved Basis")
    require(keys.key_blocks.get(key_name) is None, message="Measured lid key already exists")
    require(not body.show_only_shape_key, message="Isolated shape-key display is active")
    controls = read_controls(node=json.loads(payload)[body_name], count=493, vertex_count=len(mesh.vertices))

    inventory = mesh_inventory(target_scene=target_scene)
    before = snapshot(target_scene=target_scene, inventory=inventory)
    source_topology = topology(mesh=mesh)
    forward = body.matrix_world.to_3x3()
    inverse = forward.inverted()
    local_deltas = {index: inverse @ Vector(tuple(component * 1e-6 for component in vector))
                    for index, vector in controls.items()}
    prior = [(block.name, block.value, block.mute, block.relative_key.name) for block in keys.key_blocks]
    active_index = body.active_shape_key_index
    tolerance = 5e-7
    key = body.shape_key_add(name=key_name, from_mix=False)
    try:
        require(key.name == key_name, message="Unexpected lid key name")
        key.relative_key = basis
        for index, point in enumerate(key.data):
            reference = key.relative_key.data[index].co
            delta = local_deltas.get(index)
            point.co = reference if delta is None else reference + delta
            if delta is None:
                require(point.co == reference, message=f"Non-control source vertex changed: {index}")
            else:
                expected = Vector(tuple(component * 1e-6 for component in controls[index]))
                error = (forward @ (point.co - reference) - expected).length
                require(error <= tolerance, message=f"World-space replay error at vertex {index}")
        key.value = 1.0
        body.active_shape_key_index = active_index
        body.update_tag(refresh={"DATA"})
        after = snapshot(target_scene=target_scene, inventory=inventory)

        require(mesh_inventory(target_scene=target_scene) == inventory, message="Mesh inventory changed")
        require(topology(mesh=mesh) == source_topology, message="Source body connectivity changed")
        retained = [(block.name, block.value, block.mute, block.relative_key.name)
                    for block in keys.key_blocks if block.name != key_name]
        require(retained == prior and key.value == 1.0, message="Body key stack or evaluated blend changed")

        direct = not any(mod.show_viewport for mod in body.modifiers)
        moved = 0
        max_shift = 0.0
        for name, old in before.items():
            new = after[name]
            require(old["topology"] == new["topology"], message=f"Evaluated connectivity changed: {name}")
            for index, (a, b) in enumerate(zip(old["positions"], new["positions"])):
                shift = (b - a).length
                if name != body_name:
                    require(shift <= tolerance, message=f"Companion mesh changed: {name} at {index}")
                    continue
                if direct:
                    expected = controls.get(index, (0, 0, 0))
                    expected_m = Vector(tuple(component * 1e-6 for component in expected))
                    require((b - a - expected_m).length <= tolerance,
                            message=f"Unexpected evaluated body displacement at vertex {index}")
                elif not 1.585 <= a.z <= 1.735:
                    require(shift <= tolerance, message=f"Evaluated movement outside the orbital band: {index}")
                moved += int(shift > tolerance)
                max_shift = max(max_shift, shift)
        require(moved > 0, message="Lid controls did not change evaluated geometry")
    except Exception:
        body.shape_key_remove(key)
        body.active_shape_key_index = active_index
        bpy.context.view_layer.update()
        raise

    print(json.dumps({
        "checkpoint": "ckpt_143",
        "body": body_name,
        "active_correction": key_name,
        "native_control_count": len(controls),
        "evaluated_vertices_moved": moved,
        "maximum_evaluated_movement_m": max_shift,
        "body_source_triangles": sum(len(polygon.vertices) - 2 for polygon in mesh.polygons),
        "body_evaluated_triangles": after[body_name]["triangles"],
        "other_meshes_verified_unchanged": len(inventory) - 1,
        "visual_review": "pending on the original nine fixed views",
    }))


apply_measured_lids(target_scene=scene)