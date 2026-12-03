"""Fixed operations executed inside a dedicated Blender MCP scene."""

from __future__ import annotations

from collections import Counter
import json
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

from blender_orchestration import blender_toolkit as bt

from .jobs import record_progress

PBR_INPUTS = ("Base Color", "Metallic", "Roughness", "Alpha", "Normal", "Emission Color")
VIEWS = ("front", "three_quarter", "rear")


def bounds(meshes) -> dict:
    points = [obj.matrix_world @ Vector(corner) for obj in meshes for corner in obj.bound_box]
    if not points or any(not math.isfinite(axis) for point in points for axis in point):
        raise ValueError("Expected finite mesh bounds")
    low = [min(p[i] for p in points) for i in range(3)]
    high = [max(p[i] for p in points) for i in range(3)]
    return {"min": low, "max": high, "size": [b - a for a, b in zip(low, high)],
            "center": [(a + b) / 2 for a, b in zip(low, high)]}


def normalize(meshes, request: dict) -> dict:
    base = bounds(meshes)
    if base["size"][2] <= 1e-7:
        raise ValueError("The supplied mesh has no measurable height")
    origin = Vector(base["center"])
    if request["pivot"] == "floor_center":
        origin.z = base["min"][2]
    scale = request["height_m"] / base["size"][2] if request["height_m"] is not None else 1.0
    transform = Matrix.Scale(scale, 4) @ Matrix.Translation(-origin)
    for obj in meshes:
        obj.data.transform(transform)
        obj.data.update()
    bpy.context.view_layer.update()
    return bounds(meshes)


def import_draft(scene, input_file: Path, asset_name: str) -> list:
    if "FINISHED" not in bpy.ops.import_scene.gltf(filepath=str(input_file)):
        raise RuntimeError("Blender could not import the draft GLB")
    items = list(scene.objects)
    meshes = [obj for obj in items if obj.type == "MESH" and obj.data.polygons]
    if not meshes:
        raise ValueError("The draft has no nonempty Blender meshes")
    matrices = [obj.matrix_world.copy() for obj in meshes]
    output = bt.get_or_create_collection(scene, "COL_Export")
    for index, (obj, matrix) in enumerate(zip(meshes, matrices), 1):
        obj.name = f"SM_{asset_name}_{index:03}"
        obj.parent = None
        obj.matrix_world = Matrix.Identity(4)
        if obj.data.users > 1:
            obj.data = obj.data.copy()
        obj.data.transform(matrix)
        if matrix.to_3x3().determinant() < 0:
            obj.data.flip_normals()
        obj.data.update()
        bt.link_to_collection(obj, output)
    mesh_set = set(meshes)
    for obj in items:
        if obj not in mesh_set:
            bpy.data.objects.remove(obj, do_unlink=True)
    bpy.context.view_layer.update()
    return meshes


def invalid_area(area: float) -> bool:
    return not math.isfinite(area) or area <= 0


def remove_degenerate_faces(meshes) -> dict[str, int]:
    removed = {}
    for obj in meshes:
        mesh = obj.data
        invalid = [face.index for face in mesh.polygons if invalid_area(face.area)]
        if not invalid or len(invalid) == len(mesh.polygons):
            continue
        bm = bmesh.new()
        try:
            bm.from_mesh(mesh)
            bm.faces.ensure_lookup_table()
            bmesh.ops.delete(bm, geom=[bm.faces[index] for index in invalid], context="FACES")
            bm.to_mesh(mesh)
        finally:
            bm.free()
        mesh.update()
        removed[obj.name] = len(invalid)
    if removed:
        bpy.context.view_layer.update()
    return removed


def inventory(meshes) -> dict:
    material_set = {slot.material for obj in meshes for slot in obj.material_slots if slot.material}
    images = set()
    channels = {}
    for material in sorted(material_set, key=lambda mat: mat.name):
        nodes = material.node_tree.nodes if material.use_nodes and material.node_tree else []
        images.update(node.image for node in nodes if node.type == "TEX_IMAGE" and node.image and
                      any(socket.is_linked for socket in node.outputs))
        channels[material.name] = sorted({name for node in nodes if node.type == "BSDF_PRINCIPLED"
                                          for name in PBR_INPUTS if node.inputs.get(name) and node.inputs[name].is_linked})
    records = {}
    for image in sorted(images, key=lambda item: item.name):
        size = list(image.size)  # Embedded Blender images load lazily when size is read.
        records[image.name] = {"size": size, "loaded": all(size) and image.has_data,
                               "colorspace": image.colorspace_settings.name}
    triangles = 0
    invalid_faces, unassigned = 0, 0
    for obj in meshes:
        obj.data.calc_loop_triangles()
        triangles += len(obj.data.loop_triangles)
        slots = obj.material_slots
        invalid_faces += sum(invalid_area(p.area) for p in obj.data.polygons)
        unassigned += sum(p.material_index >= len(slots) or not slots[p.material_index].material for p in obj.data.polygons)
    return {
        "bounds": bounds(meshes), "mesh_count": len(meshes), "triangles": triangles,
        "pivots": {obj.name: list(obj.matrix_world.translation) for obj in meshes},
        "missing_uv": [obj.name for obj in meshes if not obj.data.uv_layers],
        "invalid_faces": invalid_faces, "unassigned_faces": unassigned, "textures": records, "channels": channels,
    }


def quality_checks(info: dict, request: dict) -> dict[str, bool]:
    box = info["bounds"]
    height = request["height_m"]
    tolerance = max(1e-6, (height or box["size"][2]) * 0.001)
    pivot_z = box["min"][2] if request["pivot"] == "floor_center" else box["center"][2]
    return {
        "geometry": info["triangles"] > 0 and info["invalid_faces"] == 0,
        "budget": info["triangles"] <= request["triangle_budget"],
        "height": height is None or abs(box["size"][2] - height) <= tolerance,
        "pivot": max(abs(box["center"][0]), abs(box["center"][1]), abs(pivot_z)) <= tolerance
        and all(max(map(abs, pivot)) <= tolerance for pivot in info["pivots"].values()),
        "uv": not info["missing_uv"],
        "materials": info["unassigned_faces"] == 0 and bool(info["channels"]),
        "textures": bool(info["textures"]) and all(image["loaded"] for image in info["textures"].values())
        and any("Base Color" in channels for channels in info["channels"].values()),
    }


def reduce_triangles(meshes, before: dict, budget: int) -> dict:
    counts = [len(obj.data.loop_triangles) for obj in meshes]
    floors = [min(count, 4) for count in counts]
    if budget < sum(floors):
        raise ValueError("The triangle budget is too small to retain each mesh part")
    remaining = budget - sum(floors)
    excess = before["triangles"] - sum(floors)
    reductions = {}
    for obj, count, floor in zip(meshes, counts, floors):
        target = floor + (count - floor) * remaining // excess
        if target >= count:
            continue
        modifier = obj.modifiers.new("TRELLIS_Decimate", "DECIMATE")
        modifier.ratio = target / count
        modifier.use_collapse_triangulate = True
        bpy.context.view_layer.update()
        reductions[obj.name] = bt.bake_static_decimation(obj, modifier.name)
    bpy.context.view_layer.update()
    return reductions


def compare_inventory(original: dict, objects, request: dict) -> dict:
    meshes = [obj for obj in objects if obj.type == "MESH" and obj.data.polygons]
    if not meshes:
        return {"valid": False, "checks": {"mesh": False}}
    other = inventory(meshes)
    checks = quality_checks(other, request)
    checks["triangle_count"] = other["triangles"] == original["triangles"]
    checks["dimensions"] = all(math.isclose(a, b, rel_tol=0.001, abs_tol=1e-6)
                               for a, b in zip(original["bounds"]["size"], other["bounds"]["size"]))
    checks["material_channels"] = Counter(map(tuple, other["channels"].values())) == Counter(
        map(tuple, original["channels"].values()))
    checks["texture_sizes"] = Counter(tuple(info["size"]) for info in other["textures"].values()) == Counter(
        tuple(info["size"]) for info in original["textures"].values())
    return {"valid": all(checks.values()), "checks": checks, "reimported": other}


def process_prop(input_file: str, work_dir: str, request: dict, render_settings: dict) -> dict:
    directory = Path(work_dir)
    record_progress(directory, "importing_draft", "Importing and validating the draft mesh in Blender")
    scene = bt.ensure_clean_scene("SCENE_TrellisProp")
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    meshes = import_draft(scene, Path(input_file), request["asset_name"])
    frame = normalize(meshes, request)
    repair = {"draft": remove_degenerate_faces(meshes)}
    if repair["draft"]:
        frame = normalize(meshes, request)
    before = inventory(meshes)
    report = {"blender_version": bpy.app.version_string, "before": before, "decimation": {},
              "removed_degenerate_faces": repair,
              "previews": {"before": [], "final": []}, "valid": False}

    def persist():
        (directory / "blender.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    def render(prefix: str) -> list[dict]:
        size = render_settings["resolution"]
        result = bt.render_standard_views(
            scene, str(directory), prefix, views=list(VIEWS), res=(size, size), samples=render_settings["samples"],
            mode="lookdev", use_gpu=False, comparison_bounds=frame,
        )
        return result["renders"]

    def save_checkpoint():
        bpy.ops.file.pack_all()
        result = bpy.ops.wm.save_as_mainfile(filepath=str(directory / "candidate.blend"), copy=True, relative_remap=False)
        if "FINISHED" not in result:
            raise RuntimeError("Blender could not save the candidate checkpoint")

    try:
        # Invalid draft data cannot be fixed by reducing polygon count.
        draft_checks = quality_checks(before, request)
        if not all(value for key, value in draft_checks.items() if key != "budget"):
            report["checks"] = draft_checks
            save_checkpoint()
            return report
        if before["triangles"] > request["triangle_budget"]:
            record_progress(directory, "optimizing_mesh", "Rendering the draft and reducing the triangle count")
            report["previews"]["before"] = render("before")
            report["decimation"] = reduce_triangles(meshes, before, request["triangle_budget"])
            repair["after_decimation"] = remove_degenerate_faces(meshes)
            # Re-anchor the final geometry using its measured bounds after decimation.
            normalize(meshes, request)
        after = inventory(meshes)
        report.update(after=after, checks=quality_checks(after, request))
        save_checkpoint()
        if not all(report["checks"].values()):
            return report
        record_progress(directory, "exporting_asset", "Rendering, exporting, and reimporting the GLB")
        report["previews"]["final"] = render("final")
        export = bt.export_and_verify_glb(
            scene, str(directory / "candidate.glb"),
            verify_reimport=lambda imported: compare_inventory(after, imported.objects, request),
        )
        report.update(export=export, valid=bool(export["valid"]))
        return report
    finally:
        persist()
