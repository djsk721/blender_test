from hashlib import sha256
from pathlib import Path

SCAR = "SM_Brow_HealedCut_R"
KEY = "Tarin_SeatedHealedBrowScar"
CHECKPOINT_SHA = "840f863bc94a5dfe711228f76d9cff8e7d9b417cf57733083d2f19ce8b46178b"
CONTROLS_SHA = "0a1cdf7e2f8ef5fa0085dfcc774c89f4c44d8f386e8eb906ca3de88c241a4ad8"
TOLERANCE_M = 5e-7


def require(*, condition, message):
    if not condition:
        raise RuntimeError(message)


def verified_bytes(*, path, expected_sha):
    data = path.read_bytes()
    require(condition=sha256(data).hexdigest() == expected_sha,
            message=f"SHA-256 mismatch: {path}")
    return data


def mesh_inventory():
    return {obj.name: obj.as_pointer() for obj in scene.objects if obj.type == "MESH"}


def apply_scar():
    require(condition=bool(bpy.data.filepath), message="Expected the loaded ckpt_152 blend.")
    checkpoint = Path(bpy.data.filepath).resolve(strict=True)
    verified_bytes(path=checkpoint, expected_sha=CHECKPOINT_SHA)
    path = checkpoint.parents[2] / "face-native-c152-reregister-original-scar-controls.json"
    doc = json.loads(verified_bytes(path=path, expected_sha=CONTROLS_SHA))
    controls = doc["edits_by_mesh"][SCAR][KEY]

    obj = scene.objects.get(SCAR)
    require(condition=obj is not None and obj.type == "MESH",
            message=f"Missing scar mesh: {SCAR}")
    mesh = obj.data
    require(condition=not any(other != obj and other.type == "MESH" and other.data == mesh
                              for other in bpy.data.objects),
            message="Scar mesh is shared with another object.")
    keys = mesh.shape_keys
    require(condition=keys is not None and keys.use_relative,
            message="Expected existing relative scar keys.")
    basis = keys.reference_key
    require(condition=basis is not None and basis.name == "Basis" and KEY not in keys.key_blocks,
            message="Expected the saved Basis and no prior repair key.")

    count = len(mesh.vertices)
    require(condition=count == 192 and isinstance(controls, dict)
            and set(controls) == {str(i) for i in range(count)},
            message="Controls must cover the 192 saved scar indices exactly.")
    deltas = {}
    for index, xyz in controls.items():
        if isinstance(xyz, dict):
            xyz = [xyz[axis] for axis in ("x", "y", "z")]
        require(condition=isinstance(xyz, list) and len(xyz) == 3
                and all(type(v) in (int, float) and math.isfinite(v) for v in xyz),
                message=f"Invalid world XYZ offset at scar index {index}.")
        deltas[int(index)] = Vector([v * 1e-6 for v in xyz])

    inventory = mesh_inventory()
    bpy.context.view_layer.update()
    before = bt.evaluated_world_vertices(obj=obj)
    require(condition=len(before) == count,
            message="Evaluated scar does not preserve control vertex count.")
    world_to_local = obj.matrix_world.to_3x3().inverted()
    active_index = obj.active_shape_key_index
    key = None
    try:
        key = obj.shape_key_add(name=KEY, from_mix=False)
        key.relative_key = basis
        for i, delta_world in deltas.items():
            local_delta = world_to_local @ delta_world
            key.data[i].co = key.relative_key.data[i].co + local_delta
        key.value = 1.0
        obj.active_shape_key_index = active_index
        bpy.context.view_layer.update()

        installed = scene.objects[SCAR].data.shape_keys.key_blocks.get(KEY)
        require(condition=installed is not None and installed.value == 1.0,
                message="Scar repair key is not active at full influence.")
        after = bt.evaluated_world_vertices(obj=obj)
        require(condition=len(after) == count and mesh_inventory() == inventory,
                message="Scar vertex count or scene mesh inventory changed.")
        errors = [(after[i] - before[i] - deltas[i]).length for i in range(count)]
        worst = max(range(count), key=errors.__getitem__)
        require(condition=all(math.isfinite(e) and e <= TOLERANCE_M for e in errors),
                message=f"Evaluated scar offset mismatch at index {worst}: {errors[worst]:.3g} m")
    except Exception:
        if key is not None:
            obj.shape_key_remove(key)
        obj.active_shape_key_index = active_index
        bpy.context.view_layer.update()
        raise

    print(f"{SCAR}: verified {count} evaluated world-space offsets; "
          f"maximum error {errors[worst] * 1e6:.3f} µm. "
          "Fixed-view capture left to the harness.")


apply_scar()