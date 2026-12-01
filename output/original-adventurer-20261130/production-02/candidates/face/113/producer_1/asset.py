from hashlib import sha256
from pathlib import Path

control_path = Path(bpy.data.filepath).resolve().parents[2] / "face-native-c121-conforming-socket-and-scleral-roll-controls.json"
payload = control_path.read_bytes()
if sha256(payload).hexdigest() != "e4a8697a3178435b98784dea93e7ee6bb8f31ae3ae99359d79dc392f77a1b26b":
    raise ValueError("The c121 facial control file failed SHA-256 verification")
data = json.loads(payload)

scope = {
    "SM_BaseBody": {"key": "Tarin_CurveFittedOrbitalLids", "rows": 417},
    "SM_Eye_Seated_L": {"key": "Tarin_TemporalConformingSclera", "rows": 834},
    "SM_Eye_Seated_R": {"key": "Tarin_TemporalConformingSclera", "rows": 834},
}

def unpack_row(*, row):
    if isinstance(row, dict):
        vertex_field = next(field for field in ("vertex_id", "id", "index", "vid") if field in row)
        delta_field = next(
            field for field in ("delta_world_um", "world_delta_um", "delta_um", "world_xyz_um", "xyz_um", "delta")
            if field in row
        )
        return row[vertex_field], row[delta_field]
    if len(row) == 2:
        return row[0], row[1]
    if len(row) == 4:
        return row[0], row[1:]
    raise ValueError("Invalid facial control row")

def prepare(*, name, spec):
    obj = scene.objects.get(name)
    if obj is None or obj.type != "MESH":
        raise ValueError(f"Missing checkpoint mesh: {name}")
    keys = obj.data.shape_keys
    if keys is None or not keys.use_relative or keys.reference_key is None:
        raise ValueError(f"Missing relative Basis: {name}")
    if keys.key_blocks.get(spec["key"]) is not None:
        raise ValueError(f"Target key already exists: {name}/{spec['key']}")
    table = data[name][spec["key"]]
    if len(table) != spec["rows"]:
        raise ValueError(f"Incorrect control row count: {name}")
    rows = ((int(index), xyz) for index, xyz in table.items()) if isinstance(table, dict) else (
        unpack_row(row=row) for row in table
    )
    world_to_local = obj.matrix_world.to_3x3().inverted()
    deltas = {}
    for index, xyz in rows:
        if type(index) is not int or not 0 <= index < len(obj.data.vertices) or index in deltas:
            raise ValueError(f"Invalid or repeated native vertex ID: {name}/{index}")
        if len(xyz) != 3 or any(type(component) is not int for component in xyz):
            raise ValueError(f"Expected three signed integer micrometre deltas: {name}/{index}")
        deltas[index] = world_to_local @ Vector(tuple(component * 1e-6 for component in xyz))
    return {
        "obj": obj,
        "basis": keys.reference_key,
        "key_name": spec["key"],
        "delta": deltas,
        "active_index": obj.active_shape_key_index,
        "before": bt.evaluated_world_vertices(obj=obj),
    }

bpy.context.view_layer.update()
plans = [prepare(name=name, spec=spec) for name, spec in scope.items()]
created = []
report = {}
zero = Vector((0.0, 0.0, 0.0))
try:
    for plan in plans:
        obj = plan["obj"]
        key = obj.shape_key_add(name=plan["key_name"], from_mix=False)
        created.append({"plan": plan, "key": key})
        key.relative_key = plan["basis"]
        for index, point in enumerate(key.data):
            point.co = key.relative_key.data[index].co + plan["delta"].get(index, zero)
        key.value = 1.0

    bpy.context.view_layer.update()
    for plan in plans:
        obj = plan["obj"]
        before = plan["before"]
        after = bt.evaluated_world_vertices(obj=obj)
        if len(after) != len(before) or any(not math.isfinite(axis) for point in after for axis in point):
            raise RuntimeError(f"Invalid evaluated mesh: {obj.name}")
        shifts = [(b - a).length for a, b in zip(before, after, strict=True)]
        peak = max(shifts, default=0.0)
        if peak <= 1e-7:
            raise RuntimeError(f"No evaluated change: {obj.name}")
        record = {"control_rows": len(plan["delta"]), "max_evaluated_shift_mm": round(peak * 1000, 4)}
        if obj.name == "SM_BaseBody":
            outside = max((shift for a, shift in zip(before, shifts, strict=True) if a.z < 1.50), default=0.0)
            if outside > 1e-6:
                raise RuntimeError("Evaluated body moved below the facial and upper-neck edit zone")
            record["max_shift_below_edit_zone_mm"] = round(outside * 1000, 6)
        report[obj.name] = record
except Exception:
    for item in reversed(created):
        plan = item["plan"]
        plan["obj"].shape_key_remove(key=item["key"])
        plan["obj"].active_shape_key_index = plan["active_index"]
    bpy.context.view_layer.update()
    raise

print(json.dumps({"c121_facial_geometry": report}, sort_keys=True))