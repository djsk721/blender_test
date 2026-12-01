from hashlib import sha256
from pathlib import Path

LOCKS = ("SM_Hair_CrownRoll", "SM_Hair_BrowRoll", "SM_Hair_NapeRoll")
CONTROL_FILE = "face-native-c127-baked-closed-hair-lock-controls.json"
CONTROL_SHA = "3281ba9ba42389b57bcab4e746e2fbccf8a1ac565e8513bd86be85b266c58bd7"

def check(*, condition, message):
    if not condition:
        raise RuntimeError(f"Tarin ckpt_127 hair transfer: {message}")

def load_controls():
    check(condition=bool(bpy.data.filepath), message="the staged Blender checkpoint has no filepath")
    path = Path(bpy.data.filepath).resolve()
    check(condition=len(path.parents) > 2, message=f"cannot locate controls relative to {path}")
    path = path.parents[2] / CONTROL_FILE
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise RuntimeError(f"Tarin ckpt_127 hair transfer: cannot read {path}: {exc}") from exc
    digest = sha256(raw).hexdigest()
    check(condition=digest == CONTROL_SHA, message=f"{path}: expected SHA-256 {CONTROL_SHA}, got {digest}")
    try:
        root = json.loads(raw)
    except (ValueError, UnicodeError) as exc:
        raise RuntimeError(f"Tarin ckpt_127 hair transfer: invalid JSON in {path}: {exc}") from exc
    check(condition=isinstance(root, dict), message="expected named lock records")
    return root if all(name in root for name in LOCKS) else root.get("objects", {})

def numeric_rows(*, rows, count, width):
    return isinstance(rows, list) and len(rows) == count and all(
        isinstance(row, list) and len(row) == width
        and all(type(value) in (int, float) and math.isfinite(value) for value in row)
        for row in rows
    )

def legacy_modifiers(*, obj, records):
    def record_name(*, record, fallback=None):
        if isinstance(record, str):
            return record
        if isinstance(record, dict):
            return record.get("name", record.get("modifier_name", fallback))
        return fallback
    if isinstance(records, dict) and isinstance(records.get("modifiers"), list):
        records = records["modifiers"]
    if isinstance(records, dict):
        names = [record_name(record=value, fallback=key) if isinstance(value, dict) else key
                 for key, value in records.items()]
    else:
        names = [record_name(record=value) for value in records] if isinstance(records, list) else []
    check(condition=len(names) == 2 and all(isinstance(name, str) and name for name in names)
          and names[0] != names[1], message=f"{obj.name}: expected two named legacy modifiers")
    mods = [obj.modifiers.get(name) for name in names]
    check(condition=all(mod is not None for mod in mods) and {mod.type for mod in mods} == {"SUBSURF", "SOLIDIFY"},
          message=f"{obj.name}: listed subdivision/solidify pair not found: {names}")
    return [{"modifier": mod, "viewport": mod.show_viewport, "render": mod.show_render} for mod in mods]

def plan_lock(*, name, entry):
    obj = bpy.data.objects.get(name)
    check(condition=obj is not None and obj.type == "MESH" and obj.mode == "OBJECT"
          and scene.objects.get(name) == obj, message=f"{name}: expected an existing scene mesh in Object Mode")
    check(condition=isinstance(entry, dict), message=f"{name}: missing lock record")
    old = obj.data
    verts = entry.get("vertices_local_m")
    faces = entry.get("polygons")
    uv = entry.get("loop_uv")
    nearest = entry.get("nearest_previous_vertices")
    check(condition=numeric_rows(rows=verts, count=2030, width=3), message=f"{name}: invalid vertex array")
    check(condition=numeric_rows(rows=uv, count=8216, width=2), message=f"{name}: invalid loop UV array")
    check(condition=isinstance(nearest, list) and len(nearest) == len(verts)
          and all(type(i) is int and 0 <= i < len(old.vertices) for i in nearest),
          message=f"{name}: original mesh does not match the vertex correspondence")
    check(condition=isinstance(faces, list) and len(faces) == 2080, message=f"{name}: invalid face array")
    directed, used = set(), set()
    for face in faces:
        check(condition=isinstance(face, list) and len(face) >= 3
              and all(type(i) is int and 0 <= i < len(verts) for i in face) and len(set(face)) == len(face),
              message=f"{name}: invalid polygon indices")
        used.update(face)
        for a, b in zip(face, face[1:] + face[:1]):
            check(condition=(a, b) not in directed, message=f"{name}: inconsistent edge winding")
            directed.add((a, b))
    check(condition=len(directed) == len(uv) and len(used) == len(verts)
          and all((b, a) in directed for a, b in directed), message=f"{name}: surface is not closed")
    groups = [{"name": group.name, "locked": group.lock_weight} for group in obj.vertex_groups]
    weights = [{} for group in groups]
    for index, previous in enumerate(nearest):
        for element in old.vertices[previous].groups:
            check(condition=0 <= element.group < len(groups), message=f"{name}: invalid source group index")
            weights[element.group].setdefault(element.weight, []).append(index)
    return {
        "obj": obj, "old": old, "fake_user": old.use_fake_user, "world": obj.matrix_world.copy(),
        "vertices": verts, "faces": faces, "uv": uv, "nearest": nearest,
        "uv_name": old.uv_layers.active.name if old.uv_layers.active else "UVMap",
        "materials": list(old.materials),
        "slots": [{"link": slot.link, "material": slot.material} for slot in obj.material_slots],
        "active_material": obj.active_material_index, "groups": groups, "weights": weights,
        "active_group": obj.vertex_groups.active_index,
        "modifiers": legacy_modifiers(obj=obj, records=entry.get("baked_rebuild_uses_legacy_modifiers_dormant")),
    }

def material_indices(*, plan):
    old = plan["old"]
    used = {polygon.material_index for polygon in old.polygons}
    if len(used) < 2:
        return [next(iter(used), 0)] * len(plan["faces"])
    votes = [{} for vertex in old.vertices]
    for face in old.polygons:
        for i in face.vertices:
            vote = votes[i]
            vote[face.material_index] = vote.get(face.material_index, 0) + 1
    result = []
    for face in plan["faces"]:
        score = {}
        for i in face:
            vote = votes[plan["nearest"][i]]
            for slot, count in vote.items():
                score[slot] = score.get(slot, 0.0) + count / sum(vote.values())
        result.append(max(score, key=lambda slot: (score[slot], -slot)) if score else 0)
    return result

def populate(*, mesh, plan):
    mesh.from_pydata(vertices=plan["vertices"], edges=[], faces=plan["faces"])
    check(condition=not mesh.validate(verbose=False, clean_customdata=False),
          message=f"{plan['obj'].name}: Blender rejected the exact topology")
    mesh.update()
    for material in plan["materials"]:
        mesh.materials.append(material)
    mesh.polygons.foreach_set("material_index", material_indices(plan=plan))
    mesh.polygons.foreach_set("use_smooth", [True] * len(plan["faces"]))
    layer = mesh.uv_layers.new(name=plan["uv_name"], do_init=False)
    mesh.uv_layers.active_index = 0
    layer.active_render = True
    layer.uv.foreach_set("vector", [value for row in plan["uv"] for value in row])
    mesh.update()

def restore_slots(*, plan):
    obj = plan["obj"]
    check(condition=len(obj.material_slots) == len(plan["slots"]), message=f"{obj.name}: material slot count changed")
    for slot, state in zip(obj.material_slots, plan["slots"]):
        if slot.link != state["link"]:
            slot.link = state["link"]
        if slot.link == "OBJECT" and slot.material != state["material"]:
            slot.material = state["material"]
        check(condition=slot.material == state["material"], message=f"{obj.name}: material slot did not transfer")
    obj.active_material_index = plan["active_material"]

def transfer_groups(*, plan):
    obj = plan["obj"]
    states = plan["groups"]
    if not obj.vertex_groups:
        for state in states:
            obj.vertex_groups.new(name=state["name"])
    check(condition=[group.name for group in obj.vertex_groups] == [state["name"] for state in states],
          message=f"{obj.name}: vertex group order changed")
    for group, state, batches in zip(obj.vertex_groups, states, plan["weights"]):
        for weight, indices in batches.items():
            group.add(index=indices, weight=weight, type="REPLACE")
        group.lock_weight = state["locked"]
    if 0 <= plan["active_group"] < len(states):
        obj.vertex_groups.active_index = plan["active_group"]

def verify(*, plan, graph):
    obj = plan["obj"]
    evaluated = obj.evaluated_get(graph)
    mesh = evaluated.to_mesh(preserve_all_data_layers=True, depsgraph=graph)
    try:
        check(condition=mesh is not None and len(mesh.vertices) == len(plan["vertices"])
              and len(mesh.polygons) == len(plan["faces"]) and len(mesh.loops) == len(plan["uv"]),
              message=f"{obj.name}: evaluated topology does not match the baked lock")
        check(condition=all(list(poly.vertices) == face and poly.use_smooth
                            for poly, face in zip(mesh.polygons, plan["faces"])),
              message=f"{obj.name}: evaluated face order, winding, or shading changed")
        matrix = evaluated.matrix_world.copy()
        delta = max((matrix @ vertex.co - plan["world"] @ Vector(co)).length
                    for vertex, co in zip(mesh.vertices, plan["vertices"]))
        check(condition=delta < 0.000001, message=f"{obj.name}: evaluated world-space deviation {delta:.8g} m")
        uv_layer = mesh.uv_layers.get(plan["uv_name"])
        check(condition=uv_layer is not None, message=f"{obj.name}: evaluated UV layer missing")
        flat = [0.0] * (2 * len(mesh.loops))
        uv_layer.uv.foreach_get("vector", flat)
        check(condition=all(abs(actual - expected) <= 2e-7 * max(1.0, abs(expected))
                            for actual, expected in zip(flat, (v for row in plan["uv"] for v in row))),
              message=f"{obj.name}: evaluated loop UVs differ from controls")
        check(condition=all(not state["modifier"].show_viewport and not state["modifier"].show_render
                            for state in plan["modifiers"]),
              message=f"{obj.name}: legacy modifiers are not dormant")
        mesh.calc_loop_triangles()
        return {"object": obj.name, "vertices": len(mesh.vertices), "faces": len(mesh.polygons),
                "source_triangles": sum(len(face) - 2 for face in plan["faces"]),
                "evaluated_triangles": len(mesh.loop_triangles), "max_world_error_m": delta}
    finally:
        evaluated.to_mesh_clear()

controls = load_controls()
check(condition=isinstance(controls, dict), message="missing named lock records")
plans = [plan_lock(name=name, entry=controls.get(name)) for name in LOCKS]
created, touched = [], []
try:
    for plan in plans:
        mesh = bpy.data.meshes.new(name=f"{plan['obj'].name}_C127Closed")
        created.append(mesh)
        plan["new"] = mesh
        populate(mesh=mesh, plan=plan)
    for plan in plans:
        touched.append(plan)
        plan["old"].use_fake_user = True
        plan["obj"].data = plan["new"]
        restore_slots(plan=plan)
        transfer_groups(plan=plan)
        for state in plan["modifiers"]:
            state["modifier"].show_viewport = False
            state["modifier"].show_render = False
    bpy.context.view_layer.update()
    graph = bpy.context.evaluated_depsgraph_get()
    report = [verify(plan=plan, graph=graph) for plan in plans]
except Exception:
    for plan in reversed(touched):
        plan["obj"].data = plan["old"]
        plan["old"].use_fake_user = plan["fake_user"]
        restore_slots(plan=plan)
        if 0 <= plan["active_group"] < len(plan["groups"]):
            plan["obj"].vertex_groups.active_index = plan["active_group"]
        for state in plan["modifiers"]:
            state["modifier"].show_viewport = state["viewport"]
            state["modifier"].show_render = state["render"]
    for mesh in created:
        if mesh.users == 0:
            bpy.data.meshes.remove(mesh, do_unlink=False)
    bpy.context.view_layer.update()
    raise
print(json.dumps({"controls_sha256": CONTROL_SHA, "verified_locks": report}, sort_keys=True))