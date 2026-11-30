"""Semantic Base Mesh manipulation, body-aware garment extraction, Bezier hair, and hand grip utilities.

Designed for approved CC0 anatomical Base Meshes (e.g., Blender Studio Human Base Meshes)
loaded natively via `bpy.data.libraries.load` after fail-closed SHA-256 provenance validation.
Strict zero asset-specific hardcoding: all landmark mapping, stylization controls, garment slicing,
curve-based hair, and hand grip helpers operate dynamically from mesh geometry in Blender.
"""

from __future__ import annotations

from collections import deque
import hashlib
import json
import math
from pathlib import Path
from typing import Any

from . import blender_toolkit as bt
from .mcp_adapter import verify_approved_base_mesh_manifest

try:
    import bpy  # type: ignore
    import bmesh  # type: ignore
    from mathutils import Euler, Matrix, Vector  # type: ignore
except ImportError:  # Allow importing outside Blender for signature/unit tests
    bpy = None
    bmesh = None
    Euler = Matrix = Vector = None


def _require_blender() -> None:
    if bpy is None or bmesh is None:
        raise RuntimeError("base_mesh_ops functions must execute inside Blender (bpy/bmesh required).")


# Allowed semantic stylization parameter ranges (validated & clamped)
SEMANTIC_CONTROL_LIMITS: dict[str, tuple[float, float]] = {
    "head_scale": (-0.45, 0.25),
    "eye_size": (-0.25, 0.28),
    "eye_separation": (-0.18, 0.18),
    "jaw_width": (-0.35, 0.30),
    "chin_length": (-0.30, 0.30),
    "nose_size": (-0.30, 0.30),
    "ear_pointedness": (0.0, 1.0),
    "shoulder_width": (-0.30, 0.25),
    "waist_taper": (-0.35, 0.25),
    "hip_width": (-0.25, 0.25),
    "chest_depth": (-0.25, 0.35),
    "glute_depth": (-0.25, 0.35),
    "torso_length": (-0.25, 0.25),
    "leg_length": (-0.20, 0.25),
    "limb_slenderness": (-0.30, 0.30),
    "hand_scale": (-0.25, 0.20),
    "neck_length": (-0.25, 0.35),
}


def _eval_mesh_world_verts(obj: Any) -> tuple[list[Any], Any]:
    """Return world-space vertex positions from the evaluated depsgraph mesh."""
    _require_blender()
    deps = bpy.context.evaluated_depsgraph_get()
    eval_obj = obj.evaluated_get(deps)
    mesh = eval_obj.to_mesh()
    mat = eval_obj.matrix_world.copy()
    try:
        verts = [mat @ v.co for v in mesh.vertices]
        polys = [
            {
                "verts": list(p.vertices),
                "center": mat @ p.center,
                "normal": (mat.to_3x3() @ p.normal).normalized(),
            }
            for p in mesh.polygons
        ]
    finally:
        eval_obj.to_mesh_clear()
    return verts, polys


def _auto_detect_front_axis(obj: Any) -> float:
    """Estimate Z rotation (degrees) needed to orient a humanoid mesh to face -Y."""
    zs = [v.co.z for v in obj.data.vertices]
    if not zs:
        return 0.0
    z0, z1 = min(zs), max(zs)
    h = max(z1 - z0, 1e-4)

    # Determine lateral (shoulder-to-shoulder) axis from torso/arms band (0.50..0.85 height)
    upper_pts = [v.co for v in obj.data.vertices if 0.50 <= (v.co.z - z0) / h <= 0.85] or list(
        v.co for v in obj.data.vertices
    )
    upper_span_x = max(p.x for p in upper_pts) - min(p.x for p in upper_pts)
    upper_span_y = max(p.y for p in upper_pts) - min(p.y for p in upper_pts)

    foot_pts = [v.co for v in obj.data.vertices if (v.co.z - z0) / h <= 0.05]
    ankle_pts = [v.co for v in obj.data.vertices if 0.05 < (v.co.z - z0) / h <= 0.10]
    probe = foot_pts if len(foot_pts) >= 8 else [v.co for v in obj.data.vertices if 0.87 <= (v.co.z - z0) / h <= 0.95]
    if not probe:
        return 0.0

    if upper_span_x >= upper_span_y:
        # Left-right is already along X; forward is either -Y (0 deg) or +Y (180 deg)
        ref_y = (sum(p.y for p in ankle_pts) / len(ankle_pts)) if ankle_pts else (sum(p.y for p in probe) / len(probe))
        max_pos_y = max(p.y for p in probe) - ref_y
        max_neg_y = ref_y - min(p.y for p in probe)
        return 180.0 if max_pos_y > max_neg_y else 0.0

    # Left-right is along Y; forward is +X (-90 deg turns +X to -Y) or -X (+90 deg turns -X to -Y)
    ref_x = (sum(p.x for p in ankle_pts) / len(ankle_pts)) if ankle_pts else (sum(p.x for p in probe) / len(probe))
    max_pos_x = max(p.x for p in probe) - ref_x
    max_neg_x = ref_x - min(p.x for p in probe)
    return -90.0 if max_pos_x > max_neg_x else 90.0


def verify_and_load_base_mesh(
    scene: Any,
    manifest_path: Path | str,
    object_name: str,
    *,
    target_height_m: float = 1.65,
    collection: Any | None = None,
    new_name: str = "SM_BaseBody",
    rotate_z_deg: float | None = None,
    expected_source: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Verify SHA-256 provenance, append approved Base Mesh via bpy.data.libraries.load, and normalize."""
    _require_blender()
    prov = verify_approved_base_mesh_manifest(manifest_path, require_archive=expected_source is not None)
    if expected_source is not None and prov | {'object_name': object_name} != expected_source:
        raise ValueError('Approved base mesh source changed after preflight')
    blend_path = prov["blend_path"]

    bt.remove_object_if_exists(new_name)
    col = collection or bt.get_or_create_collection(scene, "COL_Export")

    with bpy.data.libraries.load(blend_path, link=False) as (data_from, data_to):
        avail = list(data_from.objects)
        if object_name not in avail:
            if expected_source is not None:
                raise ValueError(f'Exact approved object {object_name!r} not found in {blend_path}')
            matches = [n for n in avail if n.lower() == object_name.lower() or object_name.lower() in n.lower()]
            if not matches:
                raise ValueError(f"Object {object_name!r} not found in verified bundle {blend_path}. Available: {avail}")
            resolved_name = matches[0]
        else:
            resolved_name = object_name
        companion_eye_names = [
            cand for cand in (f"{resolved_name}.eye.L", f"{resolved_name}.eye.R") if cand in avail
        ]
        data_to.objects = [resolved_name] + companion_eye_names

    appended = [o for o in data_to.objects if o is not None]
    if not appended:
        raise RuntimeError(f"Failed to append object {resolved_name!r} from {blend_path}")
    obj = appended[0]
    if obj.type != "MESH" or obj.data is None:
        raise ValueError(f"Appended object {obj.name!r} is type {obj.type}, expected MESH.")

    companion_objs = [o for o in appended[1:] if o.type == "MESH" and o.data is not None]

    # Link first & update view layer so Blender evaluates parent + matrix_parent_inverse + location into matrix_world!
    all_loaded = [obj] + companion_objs
    for loaded_obj in all_loaded:
        bt.link_to_collection(loaded_obj, col)
    bpy.context.view_layer.update()

    # Bake initial world transforms (including parent offsets before clearing parent) into vertices
    for loaded_obj in all_loaded:
        mat_w = loaded_obj.matrix_world.copy()
        loaded_obj.parent = None
        for m in list(loaded_obj.modifiers):
            if m.type == "ARMATURE":
                loaded_obj.modifiers.remove(m)
        for v in loaded_obj.data.vertices:
            v.co = mat_w @ v.co
        loaded_obj.matrix_world = Matrix.Identity(4)

    obj.name = new_name
    obj.data.name = f"{new_name}_Mesh"

    mesh = obj.data
    rot_deg = _auto_detect_front_axis(obj) if rotate_z_deg is None else float(rotate_z_deg)
    rmat = Euler((0.0, 0.0, math.radians(rot_deg)), "XYZ").to_matrix().to_4x4() if abs(rot_deg) > 1e-4 else None
    if rmat is not None:
        for loaded_obj in all_loaded:
            for v in loaded_obj.data.vertices:
                v.co = rmat @ v.co

    # Center X/Y near 0 and ground min_z = 0.0, scaling uniformly to target_height_m
    xs = [v.co.x for v in mesh.vertices]
    ys = [v.co.y for v in mesh.vertices]
    zs = [v.co.z for v in mesh.vertices]
    min_z, max_z = min(zs), max(zs)
    cur_h = max(max_z - min_z, 1e-4)
    scale_f = float(target_height_m) / cur_h
    cx = 0.5 * (min(xs) + max(xs))
    cy = 0.5 * (min(ys) + max(ys))

    eye_names: list[str] = []
    eye_radii: list[float] = []
    for idx, loaded_obj in enumerate(all_loaded):
        for v in loaded_obj.data.vertices:
            v.co = Vector(((v.co.x - cx) * scale_f, (v.co.y - cy) * scale_f, (v.co.z - min_z) * scale_f))
        loaded_obj.data.update()
        bt.set_smooth(loaded_obj, True)
        if len(loaded_obj.data.uv_layers) == 0:
            bt.smart_uv_unwrap(loaded_obj)
        if idx > 0:
            side_tag = "L" if loaded_obj.name.endswith(".L") else "R"
            ename = f"{new_name}_Eye_{side_tag}"
            bt.remove_object_if_exists(ename)
            loaded_obj.name = ename
            loaded_obj.data.name = f"{ename}_Mesh"
            bt.link_to_collection(loaded_obj, col)
            eye_names.append(ename)
            e_pts = [v.co for v in loaded_obj.data.vertices]
            if e_pts:
                exs = [p.x for p in e_pts]
                eys = [p.y for p in e_pts]
                ezs = [p.z for p in e_pts]
                e_ctr = [
                    round(0.5 * (min(exs) + max(exs)), 5),
                    round(0.5 * (min(eys) + max(eys)), 5),
                    round(0.5 * (min(ezs) + max(ezs)), 5),
                ]
                obj[f"_bmo_eye_{side_tag}_orig"] = json.dumps(e_ctr)
                eye_radii.append(0.5 * (max(exs) - min(exs)))
    if eye_radii:
        obj["_bmo_eye_radius"] = round(sum(eye_radii) / len(eye_radii), 5)

    landmarks = inspect_anatomical_regions(obj, assign_vertex_groups=True)
    return {
        "object": obj,
        "object_name": obj.name,
        "companion_eyes": eye_names,
        "original_asset_name": resolved_name,
        "provenance": prov,
        "rotate_z_deg": rot_deg,
        "target_height_m": target_height_m,
        "vertices": len(mesh.vertices),
        "polygons": len(mesh.polygons),
        "uv_layers": [u.name for u in mesh.uv_layers],
        "landmarks": landmarks,
    }


def inspect_library_selection(blend_path: str, name: str) -> dict[str, Any]:
    """Inspect the exact object without leaving any imported datablocks in the run scene."""
    _require_blender()
    before = set(bpy.data.user_map())
    try:
        with bpy.data.libraries.load(blend_path, link=True) as (src, dst):
            names = list(src.objects)
            if name in names:
                dst.objects = [name]
        if name not in names:
            raise ValueError(f'Base mesh object {name!r} not found in {blend_path} (exact name required). Available: {names}')
        obj = dst.objects[0]
        if obj is None or obj.type != 'MESH' or not len(obj.data.vertices) or not len(obj.data.polygons):
            raise ValueError(f'Base mesh object {name!r} is not a nonempty polygon mesh')
        return {'name': name, 'type': obj.type, 'vertices': len(obj.data.vertices),
                'polygons': len(obj.data.polygons), 'materials': [m.name for m in obj.data.materials if m],
                'parent': obj.parent.name if obj.parent else None,
                'armature': obj.find_armature().name if obj.find_armature() else None,
                'modifiers': [m.type for m in obj.modifiers]}
    finally:
        bpy.data.batch_remove(ids=set(bpy.data.user_map()) - before)


APPROVED_FACE_GUIDE = 'GEO-head_animation_realistic'


def verify_and_read_face_guide(scene: Any, source: dict[str, Any]) -> dict[str, Any]:
    """Return detached mesh data for a pinned generic head and remove its temporary Blender IDs."""
    _require_blender()
    name = source['object_name']
    provenance = verify_approved_base_mesh_manifest(source['manifest_path'], require_archive=True)
    if name != APPROVED_FACE_GUIDE or provenance | {'object_name': name} != source:
        raise ValueError('Approved face guide changed after verification')
    names = [name, f'{name}.sclera.L', f'{name}.sclera.R']
    before = set(bpy.data.user_map())
    try:
        with bpy.data.libraries.load(source['blend_path'], link=False) as (available, loaded):
            if any(object_name not in available.objects for object_name in names):
                raise ValueError('Missing exact approved generic head or sclera objects')
            loaded.objects = list(names)
        if any(obj is None or obj.type != 'MESH' or not obj.data.vertices for obj in loaded.objects):
            raise ValueError('Approved face guide requires three nonempty mesh objects')
        for obj in loaded.objects:
            scene.collection.objects.link(obj)
        bpy.context.view_layer.update()
        head, left, right = loaded.objects
        structure = body_structure(head)
        if structure['components'] != 1 or any(structure[key] for key in (
            'boundary_edges', 'non_manifold_edges', 'inconsistent_winding_edges', 'degenerate_faces',
        )):
            raise ValueError('Approved face guide is not a watertight anatomical mesh')
        if not head.data.uv_layers.active:
            raise ValueError('Approved face guide has no UV layout')

        def world_bounds(obj):
            points = [obj.matrix_world @ Vector(point) for point in obj.bound_box]
            return tuple(Vector(tuple(extreme(v[i] for v in points) for i in range(3))) for extreme in (min, max))

        def detached_mesh(obj):
            return {'vertices': [obj.matrix_world @ vert.co for vert in obj.data.vertices],
                    'faces': [tuple(face.vertices) for face in obj.data.polygons]}

        eyes = {'L': left, 'R': right}
        eye_bounds = {side: world_bounds(obj) for side, obj in eyes.items()}
        uv = head.data.uv_layers.active.data
        return {
            **detached_mesh(head),
            'face_uvs': [tuple(tuple(uv[i].uv) for i in face.loop_indices) for face in head.data.polygons],
            'eye_centers': {side: (lo + hi) * 0.5 for side, (lo, hi) in eye_bounds.items()},
            'eye_bounds': eye_bounds,
            'eye_surfaces': {side: detached_mesh(obj) for side, obj in eyes.items()},
            'evidence': {'source': source, 'source_object_ids': names, 'structure': structure,
                         'uv_layer': head.data.uv_layers.active.name, 'blender_version': bpy.app.version_string},
        }
    finally:
        bpy.data.batch_remove(ids=set(bpy.data.user_map()) - before)
        bpy.context.view_layer.update()


def body_structure(obj: Any) -> dict[str, Any]:
    """Measure raw topology and local shape, independent of object transforms and material edits."""
    _require_blender()
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        remaining = set(bm.verts)
        components = 0
        shape = hashlib.sha256()
        origin = obj.data.vertices[0].co if len(obj.data.vertices) else Vector((0, 0, 0))
        for vert in obj.data.vertices:
            shape.update(','.join(f'{v:.6f}' for v in (vert.co - origin)).encode() + b';')
        if obj.data.shape_keys:
            for key in obj.data.shape_keys.key_blocks:
                shape.update(repr((key.name, round(key.value, 6))).encode())
                for vert in key.data:
                    shape.update(','.join(f'{v:.6f}' for v in vert.co - origin).encode() + b';')
        while remaining:
            components += 1
            pending = [remaining.pop()]
            while pending:
                for edge in pending.pop().link_edges:
                    for vert in edge.verts:
                        if vert in remaining:
                            remaining.remove(vert)
                            pending.append(vert)
        return {'vertices': len(bm.verts), 'polygons': len(bm.faces), 'components': components,
                'boundary_edges': sum(e.is_boundary for e in bm.edges),
                'non_manifold_edges': sum(not e.is_manifold and not e.is_boundary for e in bm.edges),
                'inconsistent_winding_edges': sum(e.is_manifold and not e.is_contiguous for e in bm.edges),
                'degenerate_faces': sum(f.calc_area() <= 1e-12 for f in bm.faces),
                'shape_sha256': shape.hexdigest()}
    finally:
        bm.free()


def _find_head_shoulder_splits(verts: list[Any], z_min: float, h: float) -> dict[str, float]:
    """Estimate X/Z anatomical transition heights from silhouette width profile."""
    # Detect narrowest neck slice around 0.80..0.88 height
    neck_z = z_min + 0.84 * h
    best_w = 1e9
    for step in range(20):
        z_probe = z_min + (0.79 + 0.005 * step) * h
        band = [v for v in verts if abs(v.z - z_probe) <= 0.012 * h and abs(v.x) <= 0.14 * h]
        if len(band) >= 6:
            w = max(v.x for v in band) - min(v.x for v in band)
            if w < best_w:
                best_w = w
                neck_z = z_probe
    # Shoulder height slightly below neck where torso+arms widen
    shoulder_z = neck_z - 0.045 * h
    waist_z = z_min + 0.60 * h
    hip_z = z_min + 0.50 * h
    knee_z = z_min + 0.27 * h
    ankle_z = z_min + 0.055 * h
    return {
        "neck_z": round(neck_z, 4),
        "shoulder_z": round(shoulder_z, 4),
        "waist_z": round(waist_z, 4),
        "hip_z": round(hip_z, 4),
        "knee_z": round(knee_z, 4),
        "ankle_z": round(ankle_z, 4),
    }


def _pt_seg_dist(p: Any, a: Any, b: Any) -> float:
    ab = b - a
    l2 = ab.length_squared
    if l2 < 1e-8:
        return (p - a).length
    t = max(0.0, min(1.0, (p - a).dot(ab) / l2))
    return (p - (a + ab * t)).length


def _get_arm_vertex_indices(obj: Any) -> dict[str, Any]:
    """Identify true arm, elbow, wrist, and hand vertex indices cleanly in unposed space."""
    _require_blender()
    mesh = obj.data
    saved_vals: list[tuple[Any, float]] = []
    if mesh.shape_keys:
        for kb in mesh.shape_keys.key_blocks:
            if kb.name in ("SK_ArmPose_L", "SK_ArmPose_R", "SK_HandPose_L", "SK_HandPose_R"):
                saved_vals.append((kb, kb.value))
                kb.value = 0.0
        if saved_vals:
            mesh.update()
    try:
        verts_pre, _ = _eval_mesh_world_verts(obj)
    finally:
        if saved_vals:
            for kb, val in saved_vals:
                kb.value = val
            mesh.update()

    if not verts_pre:
        empty_v = Vector((0.0, 0.0, 0.0))
        return {
            "arm_L": set(), "arm_R": set(), "hand_L": set(), "hand_R": set(),
            "elbow_L": set(), "elbow_R": set(), "wrist_L": set(), "wrist_R": set(),
            "sh_L": empty_v, "sh_R": empty_v, "el_L": empty_v, "el_R": empty_v,
            "wr_L": empty_v, "wr_R": empty_v,
        }

    zs = [v.z for v in verts_pre]
    z_min, z_max = min(zs), max(zs)
    h = max(z_max - z_min, 1e-4)
    splits = _find_head_shoulder_splits(verts_pre, z_min, h)
    neck_z = splits["neck_z"]
    shoulder_z = splits["shoulder_z"]
    waist_z = splits["waist_z"]
    hip_z = splits["hip_z"]

    torso_pts = [v for v in verts_pre if waist_z <= v.z <= neck_z]
    max_arm_x = max((abs(v.x) for v in torso_pts), default=0.35 * h)
    arm_threshold_x = min(0.14 * h, 0.42 * max_arm_x)
    outer_arm_pts = [v for v in verts_pre if abs(v.x) > arm_threshold_x and hip_z * 0.7 <= v.z <= neck_z]

    def _avg(pts: list[Any], fb: tuple[float, float, float]) -> Any:
        if not pts:
            return Vector(fb)
        return sum(pts, Vector((0.0, 0.0, 0.0))) / len(pts)

    sh_l = _avg([v for v in verts_pre if 0.08 * h <= v.x <= 0.14 * h and abs(v.z - shoulder_z) <= 0.04 * h], (0.11 * h, 0.0, shoulder_z))
    sh_r = _avg([v for v in verts_pre if -0.14 * h <= v.x <= -0.08 * h and abs(v.z - shoulder_z) <= 0.04 * h], (-0.11 * h, 0.0, shoulder_z))

    arm_l_pts = sorted([v for v in outer_arm_pts if v.x > 0], key=lambda p: p.x)
    arm_r_pts = sorted([v for v in outer_arm_pts if v.x < 0], key=lambda p: -p.x)
    el_l = _avg(arm_l_pts[int(len(arm_l_pts) * 0.35) : int(len(arm_l_pts) * 0.52)] if len(arm_l_pts) > 8 else [sh_l], (sh_l.x + 0.14, 0.0, waist_z + 0.05))
    el_r = _avg(arm_r_pts[int(len(arm_r_pts) * 0.35) : int(len(arm_r_pts) * 0.52)] if len(arm_r_pts) > 8 else [sh_r], (sh_r.x - 0.14, 0.0, waist_z + 0.05))
    wr_l = _avg(arm_l_pts[int(len(arm_l_pts) * 0.72) : int(len(arm_l_pts) * 0.85)] if len(arm_l_pts) > 8 else [el_l], (max_arm_x * 0.78, 0.0, hip_z + 0.07))
    wr_r = _avg(arm_r_pts[int(len(arm_r_pts) * 0.72) : int(len(arm_r_pts) * 0.85)] if len(arm_r_pts) > 8 else [el_r], (-max_arm_x * 0.78, 0.0, hip_z + 0.07))
    hd_l = _avg(arm_l_pts[-max(1, len(arm_l_pts) // 5) :] if arm_l_pts else [wr_l], (max_arm_x * 0.92, 0.0, hip_z))
    hd_r = _avg(arm_r_pts[-max(1, len(arm_r_pts) // 5) :] if arm_r_pts else [wr_r], (-max_arm_x * 0.92, 0.0, hip_z))

    out: dict[str, Any] = {
        "sh_L": sh_l, "sh_R": sh_r, "el_L": el_l, "el_R": el_r,
        "wr_L": wr_l, "wr_R": wr_r,
    }
    adj: list[list[int]] = [[] for _ in range(len(verts_pre))]
    for e in mesh.edges:
        v0, v1 = int(e.vertices[0]), int(e.vertices[1])
        if v0 < len(verts_pre) and v1 < len(verts_pre):
            adj[v0].append(v1)
            adj[v1].append(v0)

    for s_tag, side_sign, sh_p, el_p, wr_p, hd_p in (
        ("L", 1.0, sh_l, el_l, wr_l, hd_l),
        ("R", -1.0, sh_r, el_r, wr_r, hd_r),
    ):
        arm_set: set[int] = set()
        hand_set: set[int] = set()
        elbow_set: set[int] = set()
        wrist_set: set[int] = set()
        sh_x_cut = max(0.082 * h, abs(sh_p.x) - 0.022)
        fore_dir = wr_p - el_p
        if fore_dir.length < 1e-4:
            fore_dir = hd_p - wr_p
        fore_dir = fore_dir.normalized() if fore_dir.length > 1e-4 else Vector((side_sign, 0.0, -0.8)).normalized()
        tip_p = wr_p + fore_dir * 0.28

        for idx, vp in enumerate(verts_pre):
            if vp.x * side_sign < sh_x_cut or vp.z > neck_z + 0.02 or vp.z < hip_z * 0.40:
                continue
            d_up = _pt_seg_dist(vp, sh_p, el_p)
            d_lo = _pt_seg_dist(vp, el_p, tip_p)
            if d_up <= 0.120 or d_lo <= 0.165:
                arm_set.add(idx)

        # Full BFS edge-connectivity flood so 100% of distal finger/thumb vertices are captured
        q_arm = deque(arm_set)
        while q_arm:
            cur = q_arm.popleft()
            for nb in adj[cur]:
                if nb not in arm_set:
                    vp = verts_pre[nb]
                    if vp.x * side_sign >= sh_x_cut and hip_z * 0.40 <= vp.z <= neck_z + 0.02:
                        arm_set.add(nb)
                        q_arm.append(nb)

        for idx in arm_set:
            vp = verts_pre[idx]
            if (vp - wr_p).dot(fore_dir) >= -0.005:
                hand_set.add(idx)
            if (vp - el_p).length <= 0.048:
                elbow_set.add(idx)
            if (vp - wr_p).length <= 0.036:
                wrist_set.add(idx)
        q_hand = deque(hand_set)
        while q_hand:
            cur = q_hand.popleft()
            for nb in adj[cur]:
                if nb in arm_set and nb not in hand_set:
                    vp = verts_pre[nb]
                    if (vp - wr_p).dot(fore_dir) >= -0.005:
                        hand_set.add(nb)
                        q_hand.append(nb)
        out[f"arm_{s_tag}"] = arm_set
        out[f"hand_{s_tag}"] = hand_set
        out[f"elbow_{s_tag}"] = elbow_set
        out[f"wrist_{s_tag}"] = wrist_set
    return out


def inspect_anatomical_regions(obj: Any, *, assign_vertex_groups: bool = True) -> dict[str, Any]:
    """Inspect existing vertex groups/shape keys and map verified anatomical landmarks & ANAT_* groups."""
    _require_blender()
    if obj.type != "MESH" or obj.data is None:
        raise ValueError(f"Expected MESH object, got {obj.type}")

    mesh = obj.data
    verts, _ = _eval_mesh_world_verts(obj)
    if not verts:
        raise ValueError(f"Base mesh {obj.name} has zero vertices.")

    xs = [v.x for v in verts]
    ys = [v.y for v in verts]
    zs = [v.z for v in verts]
    z_min, z_max = min(zs), max(zs)
    h = max(z_max - z_min, 1e-4)
    splits = _find_head_shoulder_splits(verts, z_min, h)
    neck_z = splits["neck_z"]
    head_h = max(z_max - neck_z, 0.10 * h)

    # Measure head center and front surface from head vertices
    head_pts = [v for v in verts if v.z >= neck_z]
    head_x_span = (max(v.x for v in head_pts) - min(v.x for v in head_pts)) if head_pts else 0.16
    head_y_min = min((v.y for v in head_pts), default=-0.10)
    head_y_max = max((v.y for v in head_pts), default=0.10)
    head_cy = 0.5 * (head_y_min + head_y_max)

    # Torso shoulder/wrist detection by X extent in upper body
    torso_pts = [v for v in verts if splits["waist_z"] <= v.z <= neck_z]
    max_arm_x = max((abs(v.x) for v in torso_pts), default=0.35 * h)
    arm_threshold_x = min(0.14 * h, 0.42 * max_arm_x)
    # Check if arms are in A-pose (angling down) or T-pose
    outer_arm_pts = [v for v in verts if abs(v.x) > arm_threshold_x and splits["hip_z"] * 0.7 <= v.z <= neck_z]
    shoulder_half_w = min(0.115 * h, 0.35 * max_arm_x)

    def _mean_pt(pts: list[Any], fallback: tuple[float, float, float]) -> list[float]:
        if not pts:
            return [round(c, 4) for c in fallback]
        n = len(pts)
        return [
            round(sum(p.x for p in pts) / n, 4),
            round(sum(p.y for p in pts) / n, 4),
            round(sum(p.z for p in pts) / n, 4),
        ]

    # Read actual companion eye socket centers if present inside head Z band; fallback to custom props / heuristics
    def _eye_world_info(eye_name: str) -> tuple[list[float], float] | None:
        eobj = bpy.data.objects.get(eye_name)
        if eobj is None or eobj.type != "MESH" or eobj.data is None:
            return None
        ev, _ = _eval_mesh_world_verts(eobj)
        if not ev:
            return None
        exs = [p.x for p in ev]
        eys = [p.y for p in ev]
        ezs = [p.z for p in ev]
        ctr = [
            round(0.5 * (min(exs) + max(exs)), 4),
            round(0.5 * (min(eys) + max(eys)), 4),
            round(0.5 * (min(ezs) + max(ezs)), 4),
        ]
        if neck_z <= ctr[2] <= z_max:
            return ctr, max(0.008, 0.5 * (max(exs) - min(exs)))
        return None

    def _eye_prop(key: str) -> list[float] | None:
        raw = obj.get(key)
        if not raw:
            return None
        try:
            vals = json.loads(raw) if isinstance(raw, str) else list(raw)
            if len(vals) == 3 and neck_z <= float(vals[2]) <= z_max:
                return [round(float(vals[0]), 4), round(float(vals[1]), 4), round(float(vals[2]), 4)]
        except Exception:
            pass
        return None

    eye_x = 0.21 * head_x_span
    eye_l_info = _eye_world_info(f"{obj.name}_Eye_L")
    eye_r_info = _eye_world_info(f"{obj.name}_Eye_R")
    eye_radius_m = float(obj.get("_bmo_eye_radius", 0.017))
    if eye_l_info and eye_r_info:
        eye_l_pos, rl = eye_l_info
        eye_r_pos, rr = eye_r_info
        eye_radius_m = 0.5 * (rl + rr)
        eye_z = 0.5 * (eye_l_pos[2] + eye_r_pos[2])
    else:
        prop_l = _eye_prop("_bmo_eye_L_orig")
        prop_r = _eye_prop("_bmo_eye_R_orig")
        if prop_l and prop_r:
            eye_l_pos, eye_r_pos = prop_l, prop_r
            eye_z = 0.5 * (eye_l_pos[2] + eye_r_pos[2])
        else:
            eye_z = neck_z + 0.56 * head_h
            eye_l_pos = _front_near(eye_x, eye_z, 0.02, 0.018)
            eye_r_pos = _front_near(-eye_x, eye_z, 0.02, 0.018)

    brow_z = min(z_max - 0.02, eye_z + 0.14 * head_h)
    forehead_z = min(z_max - 0.01, eye_z + 0.28 * head_h)
    nose_z = max(neck_z + 0.04, eye_z - 0.13 * head_h)
    chin_z = neck_z + 0.08 * head_h
    mouth_z = chin_z + 0.34 * max(eye_z - chin_z, 0.04)

    def _front_near(x_target: float, z_target: float, x_tol: float = 0.025, z_tol: float = 0.022) -> list[float]:
        cands = [v for v in head_pts if abs(v.x - x_target) <= x_tol and abs(v.z - z_target) <= z_tol and v.y <= head_cy]
        if not cands:
            cands = [v for v in head_pts if abs(v.z - z_target) <= z_tol * 1.6 and v.y <= head_cy]
        if cands:
            cands.sort(key=lambda p: p.y)
            front = cands[: max(1, len(cands) // 3)]
            return _mean_pt(front, (x_target, head_y_min, z_target))
        return [round(x_target, 4), round(head_y_min, 4), round(z_target, 4)]

    eye_x_ref = max(0.02, 0.5 * (abs(eye_l_pos[0]) + abs(eye_r_pos[0])))
    ear_pts_l = [v for v in head_pts if v.x >= 0.43 * head_x_span and neck_z + 0.35 * head_h <= v.z <= neck_z + 0.68 * head_h]
    ear_pts_r = [v for v in head_pts if v.x <= -0.43 * head_x_span and neck_z + 0.35 * head_h <= v.z <= neck_z + 0.68 * head_h]

    # Hand/finger landmarks by spatial X-span along shoulder->tip so dense fingers do not skew elbow toward wrist
    sh_l_pts = [v for v in verts if 0.08 * h <= v.x <= 0.14 * h and abs(v.z - splits["shoulder_z"]) <= 0.04 * h]
    sh_r_pts = [v for v in verts if -0.14 * h <= v.x <= -0.08 * h and abs(v.z - splits["shoulder_z"]) <= 0.04 * h]
    arm_l_pts = sorted([v for v in outer_arm_pts if v.x > 0], key=lambda p: p.x)
    arm_r_pts = sorted([v for v in outer_arm_pts if v.x < 0], key=lambda p: -p.x)

    def _slice_arm_span(pts: list[Any], sh_pts: list[Any]) -> tuple[list[Any], list[Any], list[Any]]:
        if not pts:
            return [], [], []
        if len(pts) <= 8:
            return [], pts, pts
        sh_x = (sum(abs(p.x) for p in sh_pts) / len(sh_pts)) if sh_pts else shoulder_half_w
        tip_x = abs(pts[-1].x)
        span = max(tip_x - sh_x, 0.15)
        el_pts = [p for p in pts if 0.36 <= (abs(p.x) - sh_x) / span <= 0.46]
        wr_pts = [p for p in pts if 0.74 <= (abs(p.x) - sh_x) / span <= 0.82]
        hn_pts = [p for p in pts if (abs(p.x) - sh_x) / span >= 0.80]
        if not el_pts:
            el_pts = pts[int(len(pts) * 0.35) : int(len(pts) * 0.52)]
        if not wr_pts:
            wr_pts = pts[int(len(pts) * 0.72) : int(len(pts) * 0.85)]
        if not hn_pts:
            hn_pts = pts[-max(1, len(pts) // 5):]
        return el_pts, wr_pts, hn_pts

    elbow_l_pts, wrist_l_pts, hand_l_pts = _slice_arm_span(arm_l_pts, sh_l_pts)
    elbow_r_pts, wrist_r_pts, hand_r_pts = _slice_arm_span(arm_r_pts, sh_r_pts)

    if mesh.shape_keys and any(
        (kb := mesh.shape_keys.key_blocks.get(k)) is not None and abs(kb.value) > 1e-3
        for k in ("SK_ArmPose_L", "SK_ArmPose_R", "SK_HandPose_L", "SK_HandPose_R")
    ):
        arm_idx = _get_arm_vertex_indices(obj)
        n_verts = len(verts)
        if arm_idx["hand_L"]:
            hand_l_pts = [verts[i] for i in arm_idx["hand_L"] if i < n_verts]
        if arm_idx["hand_R"]:
            hand_r_pts = [verts[i] for i in arm_idx["hand_R"] if i < n_verts]
        if arm_idx["elbow_L"]:
            elbow_l_pts = [verts[i] for i in arm_idx["elbow_L"] if i < n_verts]
        if arm_idx["elbow_R"]:
            elbow_r_pts = [verts[i] for i in arm_idx["elbow_R"] if i < n_verts]
        if arm_idx["wrist_L"]:
            wrist_l_pts = [verts[i] for i in arm_idx["wrist_L"] if i < n_verts]
        if arm_idx["wrist_R"]:
            wrist_r_pts = [verts[i] for i in arm_idx["wrist_R"] if i < n_verts]

    feet_l_pts = [v for v in verts if v.x > 0.01 and v.z <= splits["ankle_z"]]
    feet_r_pts = [v for v in verts if v.x < -0.01 and v.z <= splits["ankle_z"]]
    cranium_pts = [v for v in head_pts if v.z >= eye_z + 0.020 and abs(v.x) <= 0.11]
    if cranium_pts:
        cranium_rx_m = max(0.055, min(0.095, 0.5 * (max(v.x for v in cranium_pts) - min(v.x for v in cranium_pts))))
        cranium_ry_m = max(0.065, min(0.115, 0.5 * (max(v.y for v in cranium_pts) - min(v.y for v in cranium_pts))))
    else:
        cranium_rx_m = max(0.055, min(0.095, 0.5 * head_x_span * 0.62))
        cranium_ry_m = 0.090

    landmarks: dict[str, Any] = {
        "ground_z": round(z_min, 4),
        "head_top_z": round(z_max, 4),
        "height_m": round(h, 4),
        "neck": _mean_pt([v for v in verts if abs(v.z - neck_z) <= 0.02 * h and abs(v.x) <= 0.06 * h], (0.0, 0.0, neck_z)),
        "head_center": [0.0, round(head_cy, 4), round(0.5 * (neck_z + z_max), 4)],
        "cranium_rx_m": round(cranium_rx_m, 4),
        "cranium_ry_m": round(cranium_ry_m, 4),
        "forehead": _front_near(0.0, forehead_z, 0.035, 0.025),
        "eye_L": eye_l_pos,
        "eye_R": eye_r_pos,
        "eye_radius_m": round(eye_radius_m, 4),
        "eyebrow_L": _front_near(eye_x_ref, brow_z, 0.022, 0.016),
        "eyebrow_R": _front_near(-eye_x_ref, brow_z, 0.022, 0.016),
        "nose_bridge": _front_near(0.0, 0.5 * (eye_z + nose_z), 0.015, 0.016),
        "nose_tip": _front_near(0.0, nose_z, 0.015, 0.016),
        "cheek_L": _front_near(0.32 * head_x_span, 0.5 * (nose_z + mouth_z), 0.022, 0.022),
        "cheek_R": _front_near(-0.32 * head_x_span, 0.5 * (nose_z + mouth_z), 0.022, 0.022),
        "lips": _front_near(0.0, mouth_z, 0.022, 0.016),
        "chin": _front_near(0.0, chin_z, 0.022, 0.02),
        "ear_L": _mean_pt(ear_pts_l, (0.48 * head_x_span, head_cy, eye_z)),
        "ear_R": _mean_pt(ear_pts_r, (-0.48 * head_x_span, head_cy, eye_z)),
        "shoulder_L": _mean_pt(sh_l_pts, (shoulder_half_w, 0.0, splits["shoulder_z"])),
        "shoulder_R": _mean_pt(sh_r_pts, (-shoulder_half_w, 0.0, splits["shoulder_z"])),
        "waist": [0.0, 0.0, splits["waist_z"]],
        "hips": [0.0, 0.0, splits["hip_z"]],
        "hand_L": _mean_pt(hand_l_pts, (max_arm_x * 0.92, 0.0, splits["hip_z"])),
        "hand_R": _mean_pt(hand_r_pts, (-max_arm_x * 0.92, 0.0, splits["hip_z"])),
        "wrist_L": _mean_pt(wrist_l_pts, (max_arm_x * 0.78, 0.0, splits["hip_z"] + 0.07)),
        "wrist_R": _mean_pt(wrist_r_pts, (-max_arm_x * 0.78, 0.0, splits["hip_z"] + 0.07)),
        "elbow_L": _mean_pt(elbow_l_pts or sh_l_pts, (shoulder_half_w + 0.14, 0.0, splits["waist_z"] + 0.05)),
        "elbow_R": _mean_pt(elbow_r_pts or sh_r_pts, (-shoulder_half_w - 0.14, 0.0, splits["waist_z"] + 0.05)),
        "knee_L": _mean_pt([v for v in verts if v.x > 0.01 and abs(v.z - splits["knee_z"]) <= 0.02 * h], (0.065 * h, 0.0, splits["knee_z"])),
        "knee_R": _mean_pt([v for v in verts if v.x < -0.01 and abs(v.z - splits["knee_z"]) <= 0.02 * h], (-0.065 * h, 0.0, splits["knee_z"])),
        "ankle_L": _mean_pt([v for v in verts if v.x > 0.01 and abs(v.z - splits["ankle_z"]) <= 0.02 * h], (0.065 * h, 0.0, splits["ankle_z"])),
        "ankle_R": _mean_pt([v for v in verts if v.x < -0.01 and abs(v.z - splits["ankle_z"]) <= 0.02 * h], (-0.065 * h, 0.0, splits["ankle_z"])),
        "foot_L": _mean_pt(feet_l_pts, (0.065 * h, -0.03, 0.02)),
        "foot_R": _mean_pt(feet_r_pts, (-0.065 * h, -0.03, 0.02)),
        "bbox_min": [round(min(xs), 4), round(min(ys), 4), round(z_min, 4)],
        "bbox_max": [round(max(xs), 4), round(max(ys), 4), round(z_max, 4)],
    }

    anat_groups_created: list[str] = []
    if assign_vertex_groups:
        # Define verified anatomical regions cleanly around detected landmarks
        region_spheres: dict[str, tuple[list[float], float]] = {
            "ANAT_Head": (landmarks["head_center"], head_h * 0.65),
            "ANAT_Forehead": (landmarks["forehead"], head_h * 0.28),
            "ANAT_EyeSockets": ([0.0, landmarks["eye_L"][1], eye_z], head_x_span * 0.42),
            "ANAT_Eyebrows": ([0.0, landmarks["eyebrow_L"][1], brow_z], head_x_span * 0.40),
            "ANAT_Nose": (landmarks["nose_tip"], head_h * 0.16),
            "ANAT_Cheeks": ([0.0, landmarks["cheek_L"][1], 0.5 * (nose_z + mouth_z)], head_x_span * 0.48),
            "ANAT_Lips": (landmarks["lips"], head_h * 0.14),
            "ANAT_JawChin": (landmarks["chin"], head_h * 0.28),
            "ANAT_Ear_L": (landmarks["ear_L"], head_h * 0.18),
            "ANAT_Ear_R": (landmarks["ear_R"], head_h * 0.18),
            "ANAT_Neck": (landmarks["neck"], head_h * 0.28),
            "ANAT_Hand_L": (landmarks["hand_L"], 0.11),
            "ANAT_Hand_R": (landmarks["hand_R"], 0.11),
        }
        for gname, (center, rad) in region_spheres.items():
            existing_vg = obj.vertex_groups.get(gname)
            if existing_vg is not None:
                obj.vertex_groups.remove(existing_vg)
            vg = obj.vertex_groups.new(name=gname)
            cvec = Vector(center)
            rad = max(1e-4, rad)
            for idx, wco in enumerate(verts):
                dist = (wco - cvec).length
                if dist < rad:
                    w = 0.5 * (1.0 + math.cos(math.pi * dist / rad))
                    if w > 0.02:
                        vg.add([idx], w, "REPLACE")
            anat_groups_created.append(gname)

    return {
        "object_name": obj.name,
        "existing_vertex_groups": [g.name for g in obj.vertex_groups if not g.name.startswith("ANAT_")],
        "anat_groups_created": anat_groups_created,
        "existing_shape_keys": [k.name for k in mesh.shape_keys.key_blocks] if mesh.shape_keys else [],
        "landmarks": landmarks,
    }


def validate_stylization_controls(controls):
    if not isinstance(controls, dict) or not controls:
        raise ValueError('Stylization controls must be a nonempty dict of signed deltas')
    for key, value in controls.items():
        if key not in SEMANTIC_CONTROL_LIMITS:
            raise ValueError(f'Unknown stylization control {key!r}; allowed: {sorted(SEMANTIC_CONTROL_LIMITS)}')
        lo, hi = SEMANTIC_CONTROL_LIMITS[key]
        if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value) or not lo <= value <= hi:
            raise ValueError(f'{key} must be a finite signed delta in [{lo}, {hi}], got {value!r}')


def _normalize_stylization_controls(controls: dict[str, float]) -> dict[str, float]:
    raw_items = {
        key: float(raw_val)
        for key, raw_val in (controls or {}).items()
        if key in SEMANTIC_CONTROL_LIMITS
    }
    non_ear_vals = [val for key, val in raw_items.items() if key != "ear_pointedness"]
    is_multiplier_style = any(val >= 0.70 for val in non_ear_vals) or (
        sum(1 for val in non_ear_vals if 0.65 <= val <= 1.45) >= 2
    )
    validated: dict[str, float] = {}
    for key, val in raw_items.items():
        if is_multiplier_style and key != "ear_pointedness" and val >= 0.60:
            val = val - 1.0
        lo, hi = SEMANTIC_CONTROL_LIMITS[key]
        validated[key] = max(lo, min(hi, val))
    return validated


def _stylization_context(lm: dict[str, Any]) -> dict[str, Any]:
    neck_z = lm["neck"][2]
    return {
        "head_c": Vector(lm["head_center"]),
        "neck_z": neck_z,
        "waist_z": lm["waist"][2],
        "hip_z": lm["hips"][2],
        "sh_z": lm["shoulder_L"][2],
        "h": lm["height_m"],
        "head_h": max(lm["head_top_z"] - neck_z, 0.16),
        "eye_l": Vector(lm["eye_L"]),
        "eye_r": Vector(lm["eye_R"]),
        "chin": Vector(lm["chin"]),
        "nose_t": Vector(lm["nose_tip"]),
        "ear_l": Vector(lm["ear_L"]),
        "ear_r": Vector(lm["ear_R"]),
        "hand_l": Vector(lm["hand_L"]),
        "hand_r": Vector(lm["hand_R"]),
    }


def _stylization_delta(
    wp: Any,
    validated: dict[str, float],
    ctx: dict[str, Any],
    *,
    include_facial_rbf: bool = True,
    profile_m: dict[str, float] | None = None,
) -> Any:
    def _rbf(p: Vector, c: Vector, rad: float) -> float:
        d = (p - c).length
        return math.exp(-((d / max(rad, 1e-4)) ** 2)) if d < rad * 2.4 else 0.0

    head_c = ctx["head_c"]
    neck_z = ctx["neck_z"]
    waist_z = ctx["waist_z"]
    hip_z = ctx["hip_z"]
    sh_z = ctx["sh_z"]
    h = ctx["h"]
    head_h = ctx["head_h"]
    delta = Vector((0.0, 0.0, 0.0))

    hs = validated.get("head_scale", 0.0)
    if abs(hs) > 1e-4 and wp.z > neck_z - 0.02:
        w_neck = min(1.0, max(0.0, (wp.z - (neck_z - 0.02)) / 0.05))
        pivot = Vector((0.0, head_c.y, neck_z))
        delta += (wp - pivot) * (hs * 0.45 * w_neck)

    nl = validated.get("neck_length", 0.0)
    if abs(nl) > 1e-4 and wp.z > sh_z:
        w_n = min(1.0, max(0.0, (wp.z - sh_z) / max(0.04, neck_z - sh_z)))
        delta.z += nl * 0.045 * w_n

    if include_facial_rbf:
        es = validated.get("eye_size", 0.0)
        ep = validated.get("eye_separation", 0.0)
        if abs(es) > 1e-4 or abs(ep) > 1e-4:
            for side_sign, ec in ((1.0, ctx["eye_l"]), (-1.0, ctx["eye_r"])):
                w = _rbf(wp, ec, head_h * 0.16)
                if w > 1e-4:
                    delta += (wp - ec) * (es * 0.35 * w)
                    delta.x += side_sign * ep * 0.015 * w

        jw = validated.get("jaw_width", 0.0)
        cl = validated.get("chin_length", 0.0)
        if (abs(jw) > 1e-4 or abs(cl) > 1e-4) and neck_z <= wp.z <= ctx["eye_l"].z:
            w_jaw = _rbf(wp, ctx["chin"], head_h * 0.34)
            delta.x += wp.x * jw * 0.40 * w_jaw
            delta.z -= cl * 0.028 * w_jaw
            delta.y += -cl * 0.012 * w_jaw

        ns = validated.get("nose_size", 0.0)
        if abs(ns) > 1e-4:
            nose_t = ctx["nose_t"]
            w_nose = _rbf(wp, nose_t, head_h * 0.14)
            delta += (wp - nose_t) * (ns * 0.45 * w_nose)
            delta.y += -ns * 0.012 * w_nose

        ear_pt = validated.get("ear_pointedness", 0.0)
        if ear_pt > 1e-4:
            for side_sign, ec in ((1.0, ctx["ear_l"]), (-1.0, ctx["ear_r"])):
                if abs(wp.x) >= abs(ec.x) * 0.85:
                    w_e = _rbf(wp, ec, head_h * 0.16)
                    if w_e > 1e-4:
                        outer_t = max(0.0, min(1.0, (abs(wp.x) - abs(ec.x) * 0.85) / 0.03))
                        delta += Vector((side_sign * 0.048, 0.036, 0.022)) * (ear_pt * w_e * (0.25 + 0.75 * outer_t))

        hnd_s = validated.get("hand_scale", 0.0)
        if abs(hnd_s) > 1e-4:
            for hc in (ctx["hand_l"], ctx["hand_r"]):
                w_h = _rbf(wp, hc, 0.11)
                if w_h > 1e-4:
                    delta += (wp - hc) * (hnd_s * 0.40 * w_h)

    sw = validated.get("shoulder_width", 0.0)
    wt = validated.get("waist_taper", 0.0)
    hw = validated.get("hip_width", 0.0)
    tl = validated.get("torso_length", 0.0)
    if abs(sw) > 1e-4 and abs(wp.z - sh_z) < 0.14 * h:
        w_sh = math.exp(-(((wp.z - sh_z) / (0.09 * h)) ** 2))
        delta.x += wp.x * sw * 0.32 * w_sh
    if abs(wt) > 1e-4 and abs(wp.z - waist_z) < 0.12 * h and abs(wp.x) < 0.22 * h:
        w_wa = math.exp(-(((wp.z - waist_z) / (0.075 * h)) ** 2))
        delta.x += wp.x * wt * 0.35 * w_wa
        delta.y += wp.y * wt * 0.25 * w_wa
    if abs(hw) > 1e-4 and abs(wp.z - hip_z) < 0.12 * h and abs(wp.x) < 0.22 * h:
        w_hp = math.exp(-(((wp.z - hip_z) / (0.08 * h)) ** 2))
        delta.x += wp.x * hw * 0.30 * w_hp
        delta.y += wp.y * hw * 0.20 * w_hp
    cd = validated.get("chest_depth", 0.0)
    if abs(cd) > 1e-4 and wp.y < 0.0 and abs(wp.x) < 0.16 * h:
        chest_z = waist_z + 0.62 * max(0.10, sh_z - waist_z)
        w_ch = math.exp(-(((wp.z - chest_z) / (0.08 * h)) ** 2)) * max(0.0, 1.0 - (abs(wp.x) / (0.16 * h)) ** 2)
        delta.y -= cd * 0.045 * w_ch
    gd = validated.get("glute_depth", 0.0)
    if abs(gd) > 1e-4 and wp.y > 0.0 and abs(wp.x) < 0.18 * h:
        w_gl = math.exp(-(((wp.z - hip_z) / (0.085 * h)) ** 2)) * max(0.0, 1.0 - (abs(wp.x) / (0.18 * h)) ** 2)
        delta.y += gd * 0.040 * w_gl
    if abs(tl) > 1e-4 and wp.z > hip_z:
        w_tl = min(1.0, max(0.0, (wp.z - hip_z) / max(0.15, sh_z - hip_z)))
        delta.z += tl * 0.09 * w_tl

    ls = validated.get("limb_slenderness", 0.0)
    if abs(ls) > 1e-4 and 0.04 * h < wp.z < hip_z - 0.04 * h:
        leg_cx = math.copysign(0.065 * h, wp.x) if abs(wp.x) > 0.015 else 0.0
        delta.x += (wp.x - leg_cx) * (-ls * 0.22)
        delta.y += wp.y * (-ls * 0.22)

    ll = validated.get("leg_length", 0.0)
    if abs(ll) > 1e-4:
        leg_shift = ll * max(0.25, hip_z)
        w_leg = min(1.0, max(0.0, (wp.z - 0.02 * h) / max(0.12, hip_z - 0.02 * h)))
        delta.z += leg_shift * w_leg

    if profile_m:
        bd = profile_m.get("bust_depth_m", 0.0)
        if abs(bd) > 1e-5 and wp.y < 0.0 and abs(wp.x) < 0.16 * h:
            chest_z = waist_z + 0.65 * max(0.10, sh_z - waist_z)
            w_ch = math.exp(-(((wp.z - chest_z) / (0.048 * h)) ** 2)) * max(0.0, 1.0 - (abs(wp.x) / (0.16 * h)) ** 2)
            delta.y -= bd * w_ch
        gd = profile_m.get("glute_depth_m", 0.0)
        if abs(gd) > 1e-5 and wp.y > 0.0 and abs(wp.x) < 0.18 * h:
            w_gl = math.exp(-(((wp.z - hip_z) / (0.085 * h)) ** 2)) * max(0.0, 1.0 - (abs(wp.x) / (0.18 * h)) ** 2)
            delta.y += gd * w_gl
        ld = profile_m.get("lumbar_depth_m", 0.0)
        if abs(ld) > 1e-5 and wp.y > 0.0 and abs(wp.x) < 0.16 * h:
            w_lu = math.exp(-(((wp.z - waist_z) / (0.075 * h)) ** 2)) * max(0.0, 1.0 - (abs(wp.x) / (0.16 * h)) ** 2)
            delta.y -= ld * w_lu
        wc = profile_m.get("waist_cinch_m", 0.0)
        torso_span = max(0.10, sh_z - waist_z)
        if abs(wc) > 1e-5 and (waist_z - 0.11 * h) <= wp.z <= (waist_z + 0.42 * torso_span) and abs(wp.x) < 0.22 * h:
            w_wc = math.exp(-(((wp.z - waist_z) / (0.070 * h)) ** 2))
            if abs(wp.x) > 1e-4:
                delta.x -= math.copysign(1.0, wp.x) * (wc * min(1.0, abs(wp.x) / 0.11) * w_wc)
            if wp.y < -1e-4:
                # Smooth plateau-bell indentation across the underbust-to-waist corset zone in front view/side view
                corset_mid_z = waist_z + 0.14 * torso_span
                corset_half = 0.16 * torso_span
                z_d = max(0.0, abs(wp.z - corset_mid_z) - corset_half * 0.45)
                w_corset = math.exp(-((z_d / max(0.035, 0.055 * h)) ** 2))
                w_front_y = max(w_wc, w_corset)
                delta.y += wc * 0.72 * min(1.0, abs(wp.y) / 0.09) * w_front_y
            elif wp.y > 1e-4:
                delta.y -= wc * 0.60 * min(1.0, abs(wp.y) / 0.09) * w_wc
        sw_m = profile_m.get("shoulder_width_delta_m", 0.0)
        if abs(sw_m) > 1e-5:
            w_torso = (
                min(1.0, (abs(wp.x) - 0.03) / 0.11) * math.exp(-(((wp.z - sh_z) / (0.085 * h)) ** 2))
                if (abs(wp.z - sh_z) < 0.14 * h and abs(wp.x) > 0.03)
                else 0.0
            )
            arm_t = max(0.0, min(1.0, (sh_z - wp.z) / max(0.15, sh_z - (waist_z - 0.15 * h))))
            x_arm_start = 0.145 + 0.075 * arm_t
            w_arm = (
                min(1.0, (abs(wp.x) - x_arm_start) / 0.045)
                * min(1.0, max(0.0, (wp.z - (waist_z - 0.16 * h)) / (0.06 * h)))
                if (abs(wp.x) > x_arm_start and (waist_z - 0.16 * h) <= wp.z <= sh_z + 0.12 * h)
                else 0.0
            )
            w_sh_m = max(w_torso, w_arm)
            if w_sh_m > 1e-5:
                delta.x += math.copysign(1.0, wp.x) * (0.5 * sw_m * w_sh_m)
        hw_m = profile_m.get("hip_width_delta_m", 0.0)
        if abs(hw_m) > 1e-5 and 0.31 * h <= wp.z <= waist_z - 0.01 and 0.02 < abs(wp.x) < min(0.145 * h, 0.225):
            hip_focus_z = hip_z - 0.055 * h
            z_span = max(0.0, abs(wp.z - hip_focus_z) - 0.045 * h)
            w_knee = min(1.0, max(0.0, (wp.z - 0.31 * h) / (0.06 * h)))
            w_waist = min(1.0, max(0.0, ((waist_z - 0.01) - wp.z) / (0.05 * h)))
            w_hp_m = min(1.0, (abs(wp.x) - 0.02) / 0.10) * math.exp(-((z_span / (0.095 * h)) ** 2)) * w_knee * w_waist
            delta.x += math.copysign(1.0, wp.x) * (0.5 * hw_m * w_hp_m)

    return delta


def apply_semantic_stylization(obj: Any, controls: dict[str, float], *, strict: bool = False) -> dict[str, Any]:
    """Apply clamped semantic artistic stylization via non-destructive Blender Shape Keys."""
    if strict:
        validate_stylization_controls(controls)
    _require_blender()
    if obj.type != "MESH" or obj.data is None:
        raise ValueError(f"Expected MESH object, got {obj.type}")

    validated = _normalize_stylization_controls(controls)

    mesh = obj.data
    if not mesh.shape_keys:
        obj.shape_key_add(name="Basis", from_mix=False)
    sk = mesh.shape_keys.key_blocks.get("SK_Stylization")
    if sk is None:
        sk = obj.shape_key_add(name="SK_Stylization", from_mix=False)
    basis = mesh.shape_keys.key_blocks["Basis"]

    # Measure clean un-stylized / un-posed landmarks from Basis so repeated calls stay 100% idempotent
    saved_sk_vals: list[tuple[Any, float]] = []
    for kb in mesh.shape_keys.key_blocks:
        if kb.name != "Basis":
            saved_sk_vals.append((kb, kb.value))
            kb.value = 0.0
    for i in range(len(basis.data)):
        sk.data[i].co = basis.data[i].co.copy()
    mesh.update()
    try:
        info = inspect_anatomical_regions(obj, assign_vertex_groups=True)
        lm = info["landmarks"]
    finally:
        for kb, val in saved_sk_vals:
            kb.value = val
        sk.value = 1.0
        mesh.update()

    inv_mat = obj.matrix_world.inverted()
    mat = obj.matrix_world
    ctx = _stylization_context(lm)

    moved = 0
    for i, bco in enumerate(basis.data):
        wp = mat @ bco.co
        delta = _stylization_delta(wp, validated, ctx, include_facial_rbf=True)
        if delta.length > 1e-6:
            sk.data[i].co = inv_mat @ (wp + delta)
            moved += 1

    mesh.update()
    # Keep object grounded cleanly at min_z == 0.0 after neck/chin/torso changes
    verts_after, _ = _eval_mesh_world_verts(obj)
    min_z_after = min(v.z for v in verts_after)
    if abs(min_z_after) > 1e-4:
        for i in range(len(sk.data)):
            sk.data[i].co.z -= min_z_after
        for i in range(len(basis.data)):
            basis.data[i].co.z -= min_z_after
        mesh.update()

    # Sync companion eye objects idempotently using eye shape keys so eyeballs never lag or compound drift
    eye_scale_val = 1.0 + validated.get("eye_size", 0.0) * 0.35 + validated.get("head_scale", 0.0) * 0.45
    eye_sep_dx = validated.get("eye_separation", 0.0) * 0.015
    eye_pivot = Vector((0.0, ctx["head_c"].y, ctx["neck_z"]))
    hs_val = validated.get("head_scale", 0.0) * 0.45
    leg_shift = validated.get("leg_length", 0.0) * max(0.25, ctx["hip_z"])
    dz_head = (
        validated.get("neck_length", 0.0) * 0.045
        + validated.get("torso_length", 0.0) * 0.09
        + leg_shift
        - (min_z_after if abs(min_z_after) > 1e-4 else 0.0)
    )
    for side_tag, side_sign in (("L", 1.0), ("R", -1.0)):
        eye_obj = bpy.data.objects.get(f"{obj.name}_Eye_{side_tag}")
        if eye_obj and eye_obj.type == "MESH" and eye_obj.data and len(eye_obj.data.vertices) > 0:
            emesh = eye_obj.data
            if not emesh.shape_keys:
                eye_obj.shape_key_add(name="Basis", from_mix=False)
            esk = emesh.shape_keys.key_blocks.get("SK_Stylization") or eye_obj.shape_key_add(name="SK_Stylization", from_mix=False)
            esk.value = 1.0
            ebasis = emesh.shape_keys.key_blocks["Basis"]
            e_pts = [b.co for b in ebasis.data]
            ec_orig = sum(e_pts, Vector((0.0, 0.0, 0.0))) / len(e_pts)
            ec_new = ec_orig + (ec_orig - eye_pivot) * hs_val + Vector((side_sign * eye_sep_dx, 0.0, dz_head))
            for idx_e, b_item in enumerate(ebasis.data):
                esk.data[idx_e].co = ec_new + (b_item.co - ec_orig) * eye_scale_val
            emesh.update()

    after_info = inspect_anatomical_regions(obj, assign_vertex_groups=True)

    return {
        "object_name": obj.name,
        "shape_key_name": sk.name,
        "validated_controls": validated,
        "vertices_modified": moved,
        "before_height_m": info["landmarks"]["height_m"],
        "after_height_m": after_info["landmarks"]["height_m"],
        "landmarks_after": after_info["landmarks"],
        "_stylization_ctx": ctx,
    }


def _anat_head_height(obj: Any) -> float | None:
    group = obj.vertex_groups.get("ANAT_Head") if getattr(obj, "vertex_groups", None) else None
    if group is None:
        return None
    deps = bpy.context.evaluated_depsgraph_get()
    eo = obj.evaluated_get(deps)
    me = eo.to_mesh()
    mw = eo.matrix_world.copy()
    try:
        zs = [(mw @ v.co).z for v in me.vertices if any(g.group == group.index and g.weight > 0.05 for g in v.groups)]
    finally:
        eo.to_mesh_clear()
    return (max(zs) - min(zs)) if zs else None


def reproportion_character_assembly(
    body_obj: Any,
    target_objects: list[Any] | None = None,
    *,
    target_height_m: float | None = None,
    target_heads_tall: float | None = None,
    head_scale: float = 0.0,
    neck_length: float = 0.0,
    leg_length: float = 0.0,
    shoulder_width: float = 0.0,
    waist_taper: float = 0.0,
    hip_width: float = 0.0,
    chest_depth: float = 0.0,
    glute_depth: float = 0.0,
    bust_depth_m: float = 0.0,
    glute_depth_m: float = 0.0,
    lumbar_depth_m: float = 0.0,
    waist_cinch_m: float = 0.0,
    shoulder_width_delta_m: float = 0.0,
    hip_width_delta_m: float = 0.0,
    torso_length: float = 0.0,
    limb_slenderness: float = 0.0,
    anchor_below_z: float | None = None,
) -> dict[str, Any]:
    """Reproportion the body and companions in world space.

    With anchor_below_z, vertices at or below that height in metres stay
    fixed. The deformation blends in up to shoulder height. This mode
    preserves existing ground placement and disables automatic leg elongation.
    """
    _require_blender()
    if body_obj is None or body_obj.type != "MESH" or body_obj.data is None:
        raise ValueError("Expected MESH body_obj")
    if target_height_m is not None:
        target_height_m = float(target_height_m)
        if not math.isfinite(target_height_m) or not 0.3 <= target_height_m <= 4.0:
            raise ValueError("target_height_m must be finite and in [0.3, 4.0] metres")
    if target_heads_tall is not None:
        target_heads_tall = float(target_heads_tall)
        if not math.isfinite(target_heads_tall) or not 4.5 <= target_heads_tall <= 8.5:
            raise ValueError("target_heads_tall must be finite and in [4.5, 8.5]")

    before_info = inspect_anatomical_regions(body_obj, assign_vertex_groups=False)
    cur_lm = before_info["landmarks"]
    if anchor_below_z is not None:
        anchor_below_z = float(anchor_below_z)
        if not math.isfinite(anchor_below_z) or anchor_below_z >= cur_lm["shoulder_L"][2]:
            raise ValueError("anchor_below_z must be finite and below the shoulder landmark")
        if target_height_m is not None:
            raise ValueError("anchor_below_z is incompatible with whole-assembly target_height_m")
        anchor_span = cur_lm["shoulder_L"][2] - anchor_below_z
    cur_h = max(1e-4, float(cur_lm["height_m"]))
    raw_head_h = max(0.05, float(cur_lm["head_top_z"]) - float(cur_lm["neck"][2]))
    anat_head_h = _anat_head_height(body_obj) or 0.0
    cur_head_h = max(anat_head_h, raw_head_h)
    if target_heads_tall is not None:
        ratio = cur_h / cur_head_h
        if anchor_below_z is None and abs(float(leg_length)) < 1e-6:
            leg_length = max(-0.20, min(0.25, ((target_heads_tall / ratio) - 1.0) * 0.45))
        est_body_h = cur_h + float(leg_length) * max(0.25, float(cur_lm["hips"][2])) - cur_head_h
        head_h_target = est_body_h / max(1.0, target_heads_tall - 1.0)
        scale_gain = 1.11 if anat_head_h > raw_head_h else 1.0
        computed_head_scale = max(-0.45, min(0.25, (head_h_target - cur_head_h) / max(0.05, 0.45 * raw_head_h * scale_gain)))
        if abs(float(head_scale)) < 1e-6:
            head_scale = computed_head_scale
        elif float(head_scale) * computed_head_scale > 0.0:
            head_scale = (
                min(float(head_scale), computed_head_scale)
                if computed_head_scale < 0.0
                else max(float(head_scale), computed_head_scale)
            )

    controls = {
        "head_scale": head_scale,
        "neck_length": neck_length,
        "leg_length": leg_length,
        "shoulder_width": shoulder_width,
        "waist_taper": waist_taper,
        "hip_width": hip_width,
        "chest_depth": chest_depth,
        "glute_depth": glute_depth,
        "torso_length": torso_length,
        "limb_slenderness": limb_slenderness,
    }
    validated = _normalize_stylization_controls(controls)
    profile_m = {
        "bust_depth_m": max(-0.03, min(0.06, float(bust_depth_m))),
        "glute_depth_m": max(-0.03, min(0.06, float(glute_depth_m))),
        "lumbar_depth_m": max(-0.02, min(0.04, float(lumbar_depth_m))),
        "waist_cinch_m": max(-0.02, min(0.04, float(waist_cinch_m))),
        "shoulder_width_delta_m": max(-0.04, min(0.06, float(shoulder_width_delta_m))),
        "hip_width_delta_m": max(-0.06, min(0.04, float(hip_width_delta_m))),
    }
    ctx = _stylization_context(cur_lm)

    if target_objects is None:
        col = body_obj.users_collection[0] if body_obj.users_collection else bpy.data.collections.get("COL_Export")
        companions = [
            o for o in (col.objects if col else bpy.data.objects)
            if o != body_obj and o.type == "MESH" and o.data is not None and not o.name.startswith("SM_Studio")
        ]
    else:
        companions = [o for o in target_objects if o is not None and o != body_obj and o.type == "MESH" and o.data is not None]

    base_eyes = {f"{body_obj.name}_Eye_L", f"{body_obj.name}_Eye_R"}
    scale_set: list[Any] = [body_obj] + companions
    seen_names: set[str] = {o.name for o in scale_set}
    for ename in base_eyes:
        eobj = bpy.data.objects.get(ename)
        if eobj and eobj.type == "MESH" and eobj.data and ename not in seen_names:
            scale_set.append(eobj)
            seen_names.add(ename)

    has_delta = any(abs(v) > 1e-6 for v in validated.values()) or any(abs(v) > 1e-6 for v in profile_m.values())
    companions_updated: list[str] = []
    if has_delta:
        for mobj in scale_set:
            mmesh = mobj.data
            if not mmesh.vertices:
                continue
            mmat = mobj.matrix_world
            minv = mmat.inverted()
            point_sets = [block.data for block in mmesh.shape_keys.key_blocks] if mmesh.shape_keys else [mmesh.vertices]
            for points in point_sets:
                for point in points:
                    wp = mmat @ point.co
                    if anchor_below_z is not None and wp.z <= anchor_below_z:
                        continue
                    delta = _stylization_delta(wp, validated, ctx, include_facial_rbf=False, profile_m=profile_m)
                    if anchor_below_z is not None:
                        weight = min(1.0, (wp.z - anchor_below_z) / anchor_span)
                        delta *= weight * weight * (3.0 - 2.0 * weight)
                    if delta.length > 1e-6:
                        point.co = minv @ (wp + delta)
            mmesh.update()
            if mobj != body_obj and mobj.name not in base_eyes:
                companions_updated.append(mobj.name)
    else:
        companions_updated = [c.name for c in companions if c.name not in base_eyes and len(c.data.vertices) > 0]

    scale_factor = 1.0
    all_zs: list[float] = []
    if anchor_below_z is None:
        for mobj in scale_set:
            mverts, _ = _eval_mesh_world_verts(mobj)
            all_zs.extend(v.z for v in mverts)
    if all_zs:
        z_lo, z_hi = min(all_zs), max(all_zs)
        h_all = z_hi - z_lo
        if target_height_m is not None and h_all > 1e-4:
            scale_factor = target_height_m / h_all
        if abs(scale_factor - 1.0) > 1e-4 or abs(z_lo) > 1e-4:
            for mobj in scale_set:
                mmat = mobj.matrix_world
                minv = mmat.inverted()
                mmesh = mobj.data
                if mmesh.shape_keys:
                    for kb in mmesh.shape_keys.key_blocks:
                        for item in kb.data:
                            wp = mmat @ item.co
                            item.co = minv @ Vector((wp.x * scale_factor, wp.y * scale_factor, (wp.z - z_lo) * scale_factor))
                else:
                    for v in mmesh.vertices:
                        wp = mmat @ v.co
                        v.co = minv @ Vector((wp.x * scale_factor, wp.y * scale_factor, (wp.z - z_lo) * scale_factor))
                mmesh.update()

    after_info = inspect_anatomical_regions(body_obj, assign_vertex_groups=True)
    alm = after_info["landmarks"]
    head_h_after = max(0.01, _anat_head_height(body_obj) or (alm["head_top_z"] - alm["neck"][2]))
    height_after = alm["height_m"]
    return {
        "object_name": body_obj.name,
        "validated_controls": validated,
        "profile_m": profile_m,
        "scale_factor": round(scale_factor, 4),
        "before_height_m": round(cur_h, 4),
        "after_height_m": round(height_after, 4),
        "head_height_m": round(head_h_after, 4),
        "heads_tall": round(height_after / head_h_after, 2),
        "companions_updated": companions_updated,
        "landmarks_after": alm,
    }


def extract_garment_from_body(
    body_obj: Any,
    name: str,
    *,
    z_min: float,
    z_max: float,
    x_abs_max: float | None = None,
    x_abs_min: float | None = None,
    side: str | None = None,
    y_min: float | None = None,
    y_max: float | None = None,
    surface_offset_m: float = 0.008,
    thickness_m: float = 0.004,
    bottom_flare: float = 0.0,
    top_collar_flare: float = 0.0,
    add_shrinkwrap: bool = False,
    flatten_z_boundaries: bool = True,
    subsurf: int = 1,
    collection: Any | None = None,
) -> Any:
    """Create body-conforming garment geometry by duplicating body faces + offset/flare + Solidify/Subsurf."""
    _require_blender()
    bt.remove_object_if_exists(name)
    col = collection or (body_obj.users_collection[0] if body_obj.users_collection else None)

    side_u = side.upper() if side else None
    eff_x_abs_max = 0.22 if (side_u in ("L", "R") and x_abs_max is None) else x_abs_max
    verts_w, polys = _eval_mesh_world_verts(body_obj)
    arm_info = _get_arm_vertex_indices(body_obj)
    arm_all = arm_info["arm_L"] | arm_info["arm_R"]
    torso_ys = [verts_w[i].y for i in range(len(verts_w)) if i not in arm_all and z_min <= verts_w[i].z <= z_max]
    torso_cy = (sum(torso_ys) / len(torso_ys)) if torso_ys else 0.0

    selected_poly_indices: set[int] = set()
    used_vert_indices: set[int] = set()
    for pidx, p in enumerate(polys):
        c = p["center"]
        if not (z_min <= c.z <= z_max):
            continue
        if any(vi in arm_all for vi in p["verts"]):
            continue
        if side_u is None and y_min is None and y_max is None and abs(c.y - torso_cy) > 0.17:
            continue
        if eff_x_abs_max is not None and abs(c.x) > eff_x_abs_max:
            continue
        if x_abs_min is not None and abs(c.x) < x_abs_min:
            continue
        if side_u == "L" and c.x < 0.0:
            continue
        if side_u == "R" and c.x > 0.0:
            continue
        if y_min is not None and c.y < y_min:
            continue
        if y_max is not None and c.y > y_max:
            continue
        selected_poly_indices.add(pidx)
        for vi in p["verts"]:
            used_vert_indices.add(vi)

    if not selected_poly_indices:
        raise ValueError(
            f"No body faces matched garment bounds z=[{z_min}, {z_max}], x_abs_max={x_abs_max} on {body_obj.name}."
        )

    # Estimate smooth vertex normals from selected neighborhood
    vert_normals: dict[int, Vector] = {vi: Vector((0.0, 0.0, 0.0)) for vi in used_vert_indices}
    for pidx in selected_poly_indices:
        n = polys[pidx]["normal"]
        for vi in polys[pidx]["verts"]:
            vert_normals[vi] += n
    for vi, n in vert_normals.items():
        if n.length > 1e-6:
            n.normalize()
        else:
            vert_normals[vi] = Vector((0.0, -1.0, 0.0))

    bm = bmesh.new()
    vmap: dict[int, Any] = {}
    z_span = max(z_max - z_min, 1e-4)
    max_disp = abs(float(surface_offset_m)) + abs(float(bottom_flare)) + abs(float(top_collar_flare)) + 0.04
    for vi in sorted(used_vert_indices):
        wp = verts_w[vi].copy()
        wn = vert_normals[vi]
        t_z = max(0.0, min(1.0, (wp.z - z_min) / z_span))
        rad_dir = Vector((wp.x, wp.y, 0.0))
        if rad_dir.length > 1e-5:
            rad_dir.normalize()
        flare = ((1.0 - t_z) ** 1.4) * bottom_flare + (t_z ** 2.2) * top_collar_flare
        disp = wn * surface_offset_m + rad_dir * flare
        if disp.length > max_disp:
            disp = disp.normalized() * max_disp
        vmap[vi] = bm.verts.new(wp + disp)

    bm.verts.ensure_lookup_table()
    for pidx in sorted(selected_poly_indices):
        try:
            bm.faces.new([vmap[vi] for vi in polys[pidx]["verts"]])
        except ValueError:
            pass

    # Clean loose verts & smooth boundary + interior vertices so extracted shells have smooth seamlines
    for v in list(bm.verts):
        if not v.link_faces:
            bm.verts.remove(v)
    if flatten_z_boundaries:
        for v in bm.verts:
            if v.is_boundary:
                if abs(v.co.z - z_max) < 0.025:
                    v.co.z = v.co.z * 0.15 + float(z_max) * 0.85
                elif abs(v.co.z - z_min) < 0.025:
                    v.co.z = v.co.z * 0.15 + float(z_min) * 0.85
    all_bm_verts = list(bm.verts)
    if all_bm_verts:
        for _ in range(4):
            bmesh.ops.smooth_vert(bm, verts=all_bm_verts, factor=0.22, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    obj = bt._finalize_bmesh_object(name, bm, collection=col, smooth=True, subsurf=0)
    if add_shrinkwrap:
        sw = obj.modifiers.new("Shrinkwrap", "SHRINKWRAP")
        sw.target = body_obj
        sw.wrap_method = "NEAREST_SURFACEPOINT"
        sw.wrap_mode = "OUTSIDE_SURFACE"
        sw.offset = max(0.002, float(surface_offset_m) * 0.5)
    bt.add_modifiers(obj, solidify=thickness_m, solidify_offset=1.0, solidify_even_offset=False, subsurf=subsurf)
    bt.smart_uv_unwrap(obj)
    return obj


def create_chest_plastron_panel(
    body_obj: Any,
    name: str = "SM_Undershirt_Front",
    *,
    z_min: float | None = None,
    z_max: float | None = None,
    half_width: float = 0.068,
    surface_offset_m: float = 0.017,
    thickness_m: float = 0.004,
    quilt_rows: int = 5,
    collection: Any | None = None,
) -> Any:
    """Build a crisp torso-projected quilted front chest/corset panel cleanly outside the tunic bodice."""
    _require_blender()
    if body_obj is None or body_obj.type != "MESH" or body_obj.data is None:
        raise ValueError("Expected MESH body_obj")
    col = collection or (body_obj.users_collection[0] if body_obj.users_collection else None)
    bt.remove_object_if_exists(name)

    info = inspect_anatomical_regions(body_obj, assign_vertex_groups=False)
    lm = info["landmarks"]
    wz = float(lm["waist"][2])
    nz = float(lm["neck"][2])
    zlo = float(z_min if z_min is not None else wz - 0.005)
    zhi = float(z_max if z_max is not None else nz - 0.055)
    if zhi <= zlo + 0.04:
        zhi = zlo + 0.18

    verts_w, _ = _eval_mesh_world_verts(body_obj)
    arm_info = _get_arm_vertex_indices(body_obj)
    arm_all = arm_info["arm_L"] | arm_info["arm_R"]
    torso_front = [
        verts_w[i]
        for i in range(len(verts_w))
        if i not in arm_all
        and (zlo - 0.04) <= verts_w[i].z <= (zhi + 0.04)
        and abs(verts_w[i].x) <= half_width + 0.045
        and verts_w[i].y <= 0.02
    ]
    if not torso_front:
        torso_front = [Vector((0.0, -0.09, 0.5 * (zlo + zhi)))]

    nx, nzr = 11, 17
    bm = bmesh.new()
    grid: list[list[Any]] = []
    for r in range(nzr):
        t_z = r / (nzr - 1)
        gz = zlo * (1.0 - t_z) + zhi * t_z
        row_hw = float(half_width) * (0.78 + 0.36 * (t_z ** 0.85))
        quilt_puff = 0.0038 * abs(math.sin(t_z * math.pi * max(2, int(quilt_rows))))
        row_verts: list[Any] = []
        for c_idx in range(nx):
            fx = (2.0 * c_idx / (nx - 1)) - 1.0  # -1..+1
            u_abs = abs(fx)
            corner_round = 1.0 - 0.14 * (t_z ** 3) * (u_abs ** 2)
            gx = fx * row_hw * corner_round
            nearest = sorted(torso_front, key=lambda v: (v.x - gx) ** 2 + 1.4 * ((v.z - gz) ** 2))[:4]
            fy = min(v.y for v in nearest)
            is_welt = u_abs >= 0.85 or t_z <= 0.08 or t_z >= 0.92
            welt_lift = 0.0024 if is_welt else 0.0
            edge_tuck = 0.002 if u_abs > 0.92 else 0.0
            gy = fy - float(surface_offset_m) - quilt_puff - welt_lift + edge_tuck
            row_verts.append(bm.verts.new(Vector((gx, gy, gz))))
        grid.append(row_verts)

    bm.verts.ensure_lookup_table()
    for r in range(nzr - 1):
        for c_idx in range(nx - 1):
            bm.faces.new((grid[r][c_idx], grid[r][c_idx + 1], grid[r + 1][c_idx + 1], grid[r + 1][c_idx]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = bt._finalize_bmesh_object(name, bm, collection=col, smooth=True, subsurf=0)
    bt.add_modifiers(obj, solidify=thickness_m, solidify_offset=1.0, solidify_even_offset=False, subsurf=1)
    bt.smart_uv_unwrap(obj)
    return obj


def _ensure_hair_bevel_profile(name: str = "CURVE_HairStrandProfile_v2") -> Any:
    """Create a reusable sculpted thick crescent/arch bevel profile curve (NOT a thin wire or tube!)."""
    old = bpy.data.objects.get(name)
    if old is not None:
        return old
    cdata = bpy.data.curves.new(name + "_Data", type="CURVE")
    cdata.dimensions = "2D"
    cdata.resolution_u = 8
    sp = cdata.splines.new("POLY")
    pts = [
        (0.0, 0.013),
        (0.025, 0.008),
        (0.036, -0.002),
        (0.018, -0.012),
        (0.0, -0.008),
        (-0.018, -0.012),
        (-0.036, -0.002),
        (-0.025, 0.008),
    ]
    sp.points.add(len(pts) - 1)
    for i, (px, py) in enumerate(pts):
        sp.points[i].co = (px, py, 0.0, 1.0)
    sp.use_cyclic_u = True
    pobj = bpy.data.objects.new(name, cdata)
    scol = bt.get_or_create_collection(bpy.context.scene, "COL_Studio")
    scol.objects.link(pobj)
    pobj.hide_render = True
    pobj.hide_viewport = True
    return pobj


def _clamp_hair_point(pt: Any, head_top_z: float) -> Any:
    """Prevent runaway spike hair curve coordinates above crown or below feet."""
    v = Vector(pt)
    return Vector(
        (
            max(-0.45, min(0.45, float(v.x))),
            max(-0.45, min(0.45, float(v.y))),
            max(0.12, min(float(head_top_z) + 0.14, float(v.z))),
        )
    )


def _make_procedural_anime_eye_material(
    name: str = "MAT_Eyes_Stylized",
    *,
    iris_hex: str = "#2EA87A",
    pupil_hex: str = "#0B1318",
    sclera_hex: str = "#F7F7F5",
) -> Any:
    """Create a procedural multi-zone anime eye shader (sclera + iris + limbal ring + pupil + catchlights)."""
    old = bpy.data.materials.get(name)
    if old is not None:
        bpy.data.materials.remove(old, do_unlink=True)
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (780, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (480, 0)
    if "Roughness" in bsdf.inputs:
        bsdf.inputs["Roughness"].default_value = 0.06
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 1.0
    if "Coat Roughness" in bsdf.inputs:
        bsdf.inputs["Coat Roughness"].default_value = 0.04
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-900, 0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-720, 0)
    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])

    # Compute front-projection planar distance from eye center (0.5, 0.5) in (X, Z)
    comb = nt.nodes.new("ShaderNodeCombineXYZ")
    comb.location = (-540, 120)
    nt.links.new(sep.outputs["X"], comb.inputs["X"])
    nt.links.new(sep.outputs["Z"], comb.inputs["Y"])

    dist_iris = nt.nodes.new("ShaderNodeVectorMath")
    dist_iris.operation = "DISTANCE"
    dist_iris.location = (-360, 140)
    dist_iris.inputs[1].default_value = (0.5, 0.5, 0.0)
    nt.links.new(comb.outputs["Vector"], dist_iris.inputs[0])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-140, 160)
    ramp.color_ramp.interpolation = "LINEAR"
    iris_rgb = bt.hex_to_linear(iris_hex)
    iris_dark = tuple(max(0.0, c * 0.42) for c in iris_rgb)
    iris_bright = tuple(min(1.0, c * 1.38) for c in iris_rgb)
    pupil_rgb = bt.hex_to_linear(pupil_hex)
    sclera_rgb = bt.hex_to_linear(sclera_hex)

    e0 = ramp.color_ramp.elements[0]
    e0.position = 0.100
    e0.color = (*pupil_rgb, 1.0)
    e1 = ramp.color_ramp.elements[1]
    e1.position = 0.282
    e1.color = (*sclera_rgb, 1.0)
    e_in = ramp.color_ramp.elements.new(0.125)
    e_in.color = (*iris_bright, 1.0)
    e_mid = ramp.color_ramp.elements.new(0.215)
    e_mid.color = (*iris_rgb, 1.0)
    e_lim = ramp.color_ramp.elements.new(0.265)
    e_lim.color = (*iris_dark, 1.0)
    e_edge = ramp.color_ramp.elements.new(0.274)
    e_edge.color = (*sclera_rgb, 1.0)
    nt.links.new(dist_iris.outputs["Value"], ramp.inputs["Fac"])

    # Dual crisp white catchlights in upper-left & lower-right iris
    dist_h1 = nt.nodes.new("ShaderNodeVectorMath")
    dist_h1.operation = "DISTANCE"
    dist_h1.location = (-360, -80)
    dist_h1.inputs[1].default_value = (0.41, 0.61, 0.0)
    nt.links.new(comb.outputs["Vector"], dist_h1.inputs[0])

    lt_h1 = nt.nodes.new("ShaderNodeMath")
    lt_h1.operation = "LESS_THAN"
    lt_h1.location = (-160, -80)
    lt_h1.inputs[1].default_value = 0.048
    nt.links.new(dist_h1.outputs["Value"], lt_h1.inputs[0])

    dist_h2 = nt.nodes.new("ShaderNodeVectorMath")
    dist_h2.operation = "DISTANCE"
    dist_h2.location = (-360, -240)
    dist_h2.inputs[1].default_value = (0.57, 0.42, 0.0)
    nt.links.new(comb.outputs["Vector"], dist_h2.inputs[0])

    lt_h2 = nt.nodes.new("ShaderNodeMath")
    lt_h2.operation = "LESS_THAN"
    lt_h2.location = (-160, -240)
    lt_h2.inputs[1].default_value = 0.024
    nt.links.new(dist_h2.outputs["Value"], lt_h2.inputs[0])

    add_h = nt.nodes.new("ShaderNodeMath")
    add_h.operation = "MAXIMUM"
    add_h.location = (40, -140)
    nt.links.new(lt_h1.outputs["Value"], add_h.inputs[0])
    nt.links.new(lt_h2.outputs["Value"], add_h.inputs[1])

    # Only apply iris/catchlight on front hemisphere (Generated Y < 0.56)
    front_mask = nt.nodes.new("ShaderNodeMath")
    front_mask.operation = "LESS_THAN"
    front_mask.location = (-360, -400)
    front_mask.inputs[1].default_value = 0.56
    nt.links.new(sep.outputs["Y"], front_mask.inputs[0])

    mix_front = nt.nodes.new("ShaderNodeMix")
    mix_front.data_type = "RGBA"
    mix_front.location = (80, 120)
    mix_front.inputs["A"].default_value = (*sclera_rgb, 1.0)
    nt.links.new(front_mask.outputs["Value"], mix_front.inputs["Factor"])
    nt.links.new(ramp.outputs["Color"], mix_front.inputs["B"])

    hl_mask = nt.nodes.new("ShaderNodeMath")
    hl_mask.operation = "MULTIPLY"
    hl_mask.location = (180, -140)
    nt.links.new(add_h.outputs["Value"], hl_mask.inputs[0])
    nt.links.new(front_mask.outputs["Value"], hl_mask.inputs[1])

    mix_hl = nt.nodes.new("ShaderNodeMix")
    mix_hl.data_type = "RGBA"
    mix_hl.location = (280, 60)
    mix_hl.inputs["B"].default_value = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(hl_mask.outputs["Value"], mix_hl.inputs["Factor"])
    nt.links.new(mix_front.outputs["Result"], mix_hl.inputs["A"])
    nt.links.new(mix_hl.outputs["Result"], bsdf.inputs["Base Color"])

    if "Emission Color" in bsdf.inputs and "Emission Strength" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (1.0, 1.0, 1.0, 1.0)
        mul_em = nt.nodes.new("ShaderNodeMath")
        mul_em.operation = "MULTIPLY"
        mul_em.location = (300, -160)
        mul_em.inputs[1].default_value = 0.55
        nt.links.new(hl_mask.outputs["Value"], mul_em.inputs[0])
        nt.links.new(mul_em.outputs["Value"], bsdf.inputs["Emission Strength"])

    return mat


def style_face_features(
    body_obj: Any,
    *,
    iris_hex: str = "#2EA87A",
    pupil_hex: str = "#0B1318",
    sclera_hex: str = "#F7F7F5",
    brow_hex: str = "#9A7236",
    lip_hex: str = "#D98B7C",
    lash_hex: str = "#2A1E1A",
    eye_scale: float = 1.0,
    collection: Any | None = None,
) -> dict[str, Any]:
    """Seat stylized anime eyes inside actual orbital sockets and add surface-snapped lashes, brows & lip tint."""
    _require_blender()
    if body_obj is None or body_obj.type != "MESH" or body_obj.data is None:
        raise ValueError("Expected MESH body_obj")
    col = collection or (body_obj.users_collection[0] if body_obj.users_collection else None)

    info = inspect_anatomical_regions(body_obj, assign_vertex_groups=True)
    lm = info["landmarks"]
    verts_w, _ = _eval_mesh_world_verts(body_obj)
    head_cy = float(lm["head_center"][1])
    neck_z = float(lm["neck"][2])
    head_top_z = float(lm["head_top_z"])
    head_pts = [v for v in verts_w if neck_z <= v.z <= head_top_z and v.y <= head_cy + 0.04]

    def _snap_front(tx: float, tz: float, offset_y: float = -0.0025) -> tuple[float, float, float]:
        cands = [v for v in head_pts if abs(v.x - tx) <= 0.016 and abs(v.z - tz) <= 0.014]
        if not cands:
            cands = sorted(head_pts, key=lambda v: (v.x - tx) ** 2 + (v.z - tz) ** 2)[:4]
        if not cands:
            return (tx, head_cy - 0.09, tz)
        cands.sort(key=lambda v: v.y)
        top = cands[: max(1, len(cands) // 2)]
        mx = sum(v.x for v in top) / len(top)
        my = min(v.y for v in top) + offset_y
        mz = sum(v.z for v in top) / len(top)
        return (round(mx, 5), round(my, 5), round(mz, 5))

    eye_mat = _make_procedural_anime_eye_material(
        "MAT_Eyes_Stylized",
        iris_hex=iris_hex,
        pupil_hex=pupil_hex,
        sclera_hex=sclera_hex,
    )
    eye_scale = max(0.8, min(1.25, float(eye_scale)))
    default_rad = float(lm.get("eye_radius_m", 0.018))

    seated_eyes: list[str] = []
    for side_tag, key in (("L", "eye_L"), ("R", "eye_R")):
        ename = f"{body_obj.name}_Eye_{side_tag}"
        eobj = bpy.data.objects.get(ename)
        target_c = Vector(lm[key])
        if eobj is None or eobj.type != "MESH" or not eobj.data or len(eobj.data.vertices) < 16:
            bt.remove_object_if_exists(ename)
            eobj = bt.create_quad_sphere(
                ename,
                (target_c.x, target_c.y, target_c.z),
                (default_rad * eye_scale, default_rad * 0.92 * eye_scale, default_rad * eye_scale),
                subdivisions=3,
                smooth=True,
                collection=col,
            )
            bt.smart_uv_unwrap(eobj)
        else:
            bt.link_to_collection(eobj, col)
            pts = [eobj.matrix_world @ v.co for v in eobj.data.vertices]
            cur_c = sum(pts, Vector((0.0, 0.0, 0.0))) / len(pts)
            # Nudge gently into orbital plane if drifting or off-target
            if abs(cur_c.z - target_c.z) > 0.035 or abs(eye_scale - 1.0) > 1e-3:
                shift = target_c - cur_c if abs(cur_c.z - target_c.z) > 0.035 else Vector((0.0, 0.0, 0.0))
                for v in eobj.data.vertices:
                    v.co = cur_c + shift + (v.co - cur_c) * eye_scale
                eobj.data.update()
        bt.set_smooth(eobj, True)
        bt.assign_material(eobj, eye_mat)
        seated_eyes.append(ename)

    # Remove stale floating GEO_Mouth_Lips / GEO_Brow_* so facial strokes sit cleanly on skin
    for stale_name in ("GEO_Mouth_Lips", "GEO_Brow_L", "GEO_Brow_R", "SM_Eyelashes", "SM_Eyebrows"):
        bt.remove_object_if_exists(stale_name)

    # Upper curved eyelash arcs snapped flush along top orbital rims
    lash_objs: list[Any] = []
    brow_objs: list[Any] = []
    eye_r_approx = max(0.015, min(0.028, default_rad * 0.52))
    for side_tag, side_sign, key in (("L", 1.0, "eye_L"), ("R", -1.0, "eye_R")):
        ec = Vector(lm[key])
        lash_pts = [
            _snap_front(ec.x - side_sign * eye_r_approx * 0.95, ec.z + eye_r_approx * 0.20, -0.0028),
            _snap_front(ec.x - side_sign * eye_r_approx * 0.30, ec.z + eye_r_approx * 0.68, -0.0032),
            _snap_front(ec.x + side_sign * eye_r_approx * 0.45, ec.z + eye_r_approx * 0.64, -0.0030),
            _snap_front(ec.x + side_sign * eye_r_approx * 1.15, ec.z + eye_r_approx * 0.16, -0.0026),
        ]
        lo = bt.create_tube_along_curve(
            f"SM_Eyelash_{side_tag}",
            lash_pts,
            [0.0018, 0.0030, 0.0032, 0.0022],
            segments=8,
            cap_ends=True,
            smooth=True,
            subsurf=1,
            collection=col,
        )
        lash_objs.append(lo)

        brow_pts = [
            _snap_front(ec.x - side_sign * eye_r_approx * 0.85, ec.z + eye_r_approx * 1.55, -0.0026),
            _snap_front(ec.x, ec.z + eye_r_approx * 1.85, -0.0028),
            _snap_front(ec.x + side_sign * eye_r_approx * 1.00, ec.z + eye_r_approx * 1.48, -0.0024),
        ]
        bo = bt.create_tube_along_curve(
            f"SM_Eyebrow_{side_tag}",
            brow_pts,
            [0.0024, 0.0030, 0.0016],
            segments=8,
            cap_ends=True,
            smooth=True,
            subsurf=1,
            collection=col,
        )
        brow_objs.append(bo)

    lash_joined = bt.join_objects(lash_objs, "SM_Eyelashes", collection=col)
    brow_joined = bt.join_objects(brow_objs, "SM_Eyebrows", collection=col)
    mat_lash = bt.make_pbr_material("MAT_Lashes_Dark", lash_hex, roughness=0.45)
    mat_brow = bt.make_pbr_material("MAT_Brows_Stylized", brow_hex, roughness=0.55)
    bt.assign_material(lash_joined, mat_lash)
    bt.assign_material(brow_joined, mat_brow)
    bt.smart_uv_unwrap(lash_joined)
    bt.smart_uv_unwrap(brow_joined)

    # Keep SM_BaseBody uniformly single-material matte skin (never assign jagged low-res polygon patches onto lip/torso quads!)
    if len(body_obj.data.materials) == 0:
        body_obj.data.materials.append(bt.make_pbr_material("MAT_Skin_Base", "#F0C4A0", roughness=0.58, specular=0.35, subsurface=0.06))
    for poly in body_obj.data.polygons:
        poly.material_index = 0
    while len(body_obj.data.materials) > 1:
        body_obj.data.materials.pop()
    body_obj.data.update()

    return {
        "ok": True,
        "eyes_seated": seated_eyes,
        "eyelashes": lash_joined.name,
        "eyebrows": brow_joined.name,
        "lip_faces_tinted": 0,
    }


def create_fitted_boots(
    body_obj: Any,
    name: str = "SM_Boots",
    *,
    shaft_top_z: float = 0.30,
    cuff_height: float = 0.068,
    sole_thickness: float = 0.018,
    clearance_m: float = 0.017,
    integrated_cuff: bool = False,
    foot_fullness: float = 1.0,
    cuff_flare: float = 0.016,
    cuff_front_dip_m: float = 0.012,
    heel_height: float = 0.018,
    ankle_strap: bool = False,
    collection: Any | None = None,
) -> dict[str, Any]:
    """Loft grounded boots with cuffs fitted to the posed body.

    An integrated cuff is a rolled profile on the shaft itself, not a detached mesh;
    in that mode the returned ``cuff`` and ``cuff_name`` are both None.
    """
    _require_blender()
    if body_obj is None or body_obj.type != "MESH" or body_obj.data is None:
        raise ValueError("Expected MESH body_obj")
    for key, value, low, high in (('shaft_top_z', shaft_top_z, .16, 1.6), ('cuff_height', cuff_height, .015, .20),
                                  ('sole_thickness', sole_thickness, .004, .047), ('clearance_m', clearance_m, .002, .05),
                                  ('foot_fullness', foot_fullness, .85, 1.35),
                                  ('cuff_flare', cuff_flare, 0.0, .045), ('cuff_front_dip_m', cuff_front_dip_m, 0.0, .04),
                                  ('heel_height', heel_height, 0.0, .05)):
        if type(value) not in {int, float} or not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f'{key} must be finite and in [{low}, {high}] metres')
    col = collection or (body_obj.users_collection[0] if body_obj.users_collection else None)
    verts_w, _ = _eval_mesh_world_verts(body_obj)
    info = inspect_anatomical_regions(body_obj, assign_vertex_groups=False)
    ankle_z_est = float(info["landmarks"]["ankle_L"][2])
    if shaft_top_z <= ankle_z_est + .04:
        raise ValueError(f'shaft_top_z must clear the measured ankle at {ankle_z_est:.3f} m')
    if integrated_cuff and shaft_top_z - cuff_height <= .5 * (ankle_z_est + shaft_top_z):
        raise ValueError('Integrated cuff height must leave shaft between mid-calf and the cuff')
    bt.remove_object_if_exists(name)
    bt.remove_object_if_exists(f"{name}_Cuff")

    boot_parts: list[Any] = []
    cuff_parts: list[Any] = []
    for side_tag, side_sign in (("L", 1.0), ("R", -1.0)):
        sverts = [v for v in verts_w if v.x * side_sign > 0.005 and v.z <= shaft_top_z + 0.03]
        if not sverts:
            continue

        shaft_clear = min(float(clearance_m), 0.0055)
        foot_clear = min(float(clearance_m), 0.008)

        def _band(
            z_lo: float,
            z_hi: float,
            fallback_rx: float,
            fallback_ry: float,
            *,
            clear: float = shaft_clear,
        ) -> tuple[float, float, float, float]:
            band = [v for v in sverts if z_lo <= v.z <= z_hi] or sverts
            xs = [v.x for v in band]
            ys = [v.y for v in band]
            cx = 0.5 * (min(xs) + max(xs))
            cy = 0.5 * (min(ys) + max(ys))
            rx = max(0.5 * (max(xs) - min(xs)) + clear, fallback_rx)
            ry = max(0.5 * (max(ys) - min(ys)) + clear, fallback_ry)
            return cx, cy, rx, ry

        foot_band = [v for v in sverts if v.z <= ankle_z_est + 0.020]
        toe_front_y = min((v.y for v in foot_band), default=-0.12) - foot_clear - 0.005
        heel_back_y = max((v.y for v in foot_band), default=0.07) + foot_clear + 0.004
        foot_min_x = min((v.x for v in foot_band), default=fcx - 0.04 if 'fcx' in locals() else 0.02) - foot_clear
        foot_max_x = max((v.x for v in foot_band), default=0.14) + foot_clear
        if side_sign > 0:
            foot_min_x = max(foot_min_x, 0.006)
        else:
            foot_max_x = min(foot_max_x, -0.006)

        def _cover_foot_y(cy_val: float, ry_val: float, *, need_front: bool = False, need_back: bool = True) -> tuple[float, float]:
            y_lo = cy_val - ry_val
            y_hi = cy_val + ry_val
            if need_front and y_lo > toe_front_y:
                y_lo = toe_front_y
            if need_back and y_hi < heel_back_y:
                y_hi = heel_back_y
            return 0.5 * (y_lo + y_hi), 0.5 * (y_hi - y_lo)

        fcx, fcy, frx, fry = _band(0.0, 0.068, 0.044, 0.100, clear=foot_clear)
        fcx = 0.5 * (foot_min_x + foot_max_x)
        frx = max(frx, 0.5 * (foot_max_x - foot_min_x)) * foot_fullness
        fry *= foot_fullness
        max_foot_rx = max(0.032, abs(fcx) - 0.005)
        sole_rx = min(max(frx * 1.04, 0.5 * (foot_max_x - foot_min_x)), max_foot_rx)
        fore_rx = min(max(frx * 0.96, 0.5 * (foot_max_x - foot_min_x) * 0.96), max_foot_rx)
        sole_cy, sole_ry = _cover_foot_y(fcy + 0.001, fry * 1.04, need_front=True, need_back=True)
        fore_cy, fore_ry = _cover_foot_y(fcy + 0.001, fry * 0.98, need_front=True, need_back=True)
        upper_cy, upper_ry = _cover_foot_y(fcy + 0.001, fry * 0.92, need_front=True, need_back=True)
        acx, acy, arx, ary = _band(max(0.07, ankle_z_est - 0.025), ankle_z_est + 0.030, 0.024, 0.028)
        arx = min(arx, max(0.024, abs(acx) - 0.006))
        mcx, mcy, mrx, mry = _band(0.5 * (ankle_z_est + shaft_top_z) - 0.025, 0.5 * (ankle_z_est + shaft_top_z) + 0.025, 0.030, 0.036)
        mrx = min(mrx, max(0.030, abs(mcx) - 0.005))
        tcx, tcy, trx, try_ = _band(shaft_top_z - 0.025, shaft_top_z + 0.025, 0.038, 0.044)
        arx = min(arx, max(0.021, trx * 0.54))
        ary = min(ary, max(0.024, try_ * 0.58))
        mrx = min(mrx, max(0.029, trx * 0.84))

        shin_z = ankle_z_est + 0.30 * (shaft_top_z - ankle_z_est)
        calf_z = ankle_z_est + 0.58 * (shaft_top_z - ankle_z_est)
        if integrated_cuff:
            calf_z = min(calf_z, (shaft_top_z - cuff_height) - 0.018)
            calf_z = max(ankle_z_est + 0.030, calf_z)
            shin_z = min(shin_z, 0.5 * (ankle_z_est + 0.010 + calf_z))
        ccx, ccy, crx, cry = _band(calf_z - 0.025, calf_z + 0.025, 0.035, 0.042)
        crx = min(max(crx * 1.03, mrx * 1.04), max(0.038, abs(ccx) - 0.005))
        calf_ry = max(cry * 1.04, try_ * 1.08)

        step_h = max(sole_thickness, sole_thickness * 0.65 + heel_height * 0.5)
        instep_z = max(step_h + 0.016, ankle_z_est * 0.58)
        inst_cy, inst_ry = _cover_foot_y(0.45 * fcy + 0.55 * acy + 0.004, max(ary * 1.06, fry * 0.54), need_front=False, need_back=True)
        ank_cy, ank_ry = acy + 0.002, ary + 0.002
        sections = [
            {"center": (fcx, sole_cy, 0.000), "rx": sole_rx, "ry": sole_ry, "squash_front": 1.00, "squash_back": 1.06},
            {"center": (fcx, sole_cy, max(0.004, sole_thickness * 0.85)), "rx": sole_rx, "ry": sole_ry, "squash_front": 1.00, "squash_back": 1.06},
            {"center": (fcx, fore_cy, step_h), "rx": fore_rx, "ry": fore_ry, "squash_front": 1.00, "squash_back": 1.06},
            {"center": (fcx, upper_cy, step_h + 0.005), "rx": fore_rx * 0.96, "ry": upper_ry, "squash_front": 1.02, "squash_back": 1.06},
            {"center": (0.45 * fcx + 0.55 * acx, inst_cy, instep_z), "rx": min(fore_rx * 0.92, arx * 1.12), "ry": inst_ry, "squash_front": 1.02, "squash_back": 1.06},
            {"center": (acx, ank_cy, ankle_z_est + 0.010), "rx": arx, "ry": ank_ry, "squash_front": 1.0, "squash_back": 1.06},
            {"center": (mcx, mcy, shin_z), "rx": mrx, "ry": mry},
            {"center": (ccx, ccy + 0.008, calf_z), "rx": crx, "ry": calf_ry},
            {"center": (tcx, tcy, shaft_top_z), "rx": trx + 0.004, "ry": try_ + 0.004},
        ]
        if integrated_cuff:
            # Continuous outward-flaring fold-over cuff on the same rings as the shaft. Respect inner-leg gap.
            z = shaft_top_z - cuff_height
            z_below = max(calf_z + 0.006, min(z + 0.01 * cuff_height, z - 0.008))
            shaft_rx = min(trx, abs(tcx) - .002)
            if shaft_rx <= .008:
                raise ValueError('No separated shaft opening at the chosen cuff height')
            abs_inner = max(0.004, abs(tcx) - shaft_rx - cuff_flare * 0.32)
            abs_outer = abs(tcx) + shaft_rx + cuff_flare * 1.12
            lip_cx = side_sign * 0.5 * (abs_inner + abs_outer)
            lip_rx = 0.5 * (abs_outer - abs_inner)
            lip_ry = try_ + cuff_flare * 0.96
            shaft_rx_below = max(0.026, shaft_rx - 0.003)
            tuck_rx = max(0.023, shaft_rx_below - 0.003)
            tuck_ry = max(0.025, try_ - 0.003)
            sections[-1:] = [
                {'center': (tcx, tcy, z_below), 'rx': shaft_rx_below, 'ry': try_},
                {'center': (tcx, tcy, z + .02 * cuff_height), 'rx': tuck_rx, 'ry': tuck_ry},
                {'center': (lip_cx, tcy, z + .06 * cuff_height), 'rx': lip_rx * 0.93, 'ry': lip_ry * 0.94},
                {'center': (lip_cx, tcy, z + .14 * cuff_height), 'rx': lip_rx * 0.99, 'ry': lip_ry * 0.98},
                {'center': (lip_cx, tcy, shaft_top_z - .30 * cuff_height), 'rx': lip_rx * 1.04, 'ry': lip_ry * 1.02},
                {'center': (lip_cx, tcy, shaft_top_z - .07 * cuff_height), 'rx': lip_rx * 1.09, 'ry': lip_ry * 1.05},
                {'center': (lip_cx, tcy, shaft_top_z - .02 * cuff_height), 'rx': lip_rx * 1.07, 'ry': lip_ry * 1.04},
                {'center': (tcx, tcy, shaft_top_z), 'rx': shaft_rx, 'ry': try_ + .002},
            ]
        bobj = bt.loft_sections(
            f"{name}_{side_tag}",
            sections,
            segments=24,
            cap_start=True,
            cap_end=True,
            smooth=True,
            subsurf=1,
            collection=col,
        )
        if heel_height > 0.005 and bobj and bobj.data:
            arch_y0 = fcy - 0.06 * fry
            arch_y1 = heel_back_y - 0.30 * max(0.05, heel_back_y - toe_front_y)
            arch_span = max(arch_y1 - arch_y0, 1e-4)
            arch_lift = min(sole_thickness * 1.05, heel_height * 0.85)
            z_ceil = step_h + 0.010
            for bv in bobj.data.vertices:
                if bv.co.z <= z_ceil:
                    if arch_y0 <= bv.co.y <= arch_y1:
                        t_arch = (bv.co.y - arch_y0) / arch_span
                        bv.co.z += arch_lift * (math.sin(math.pi * t_arch) ** 0.50)
                    elif bv.co.y > arch_y1 and bv.co.z <= step_h * 0.65:
                        bv.co.z = max(0.0, bv.co.z - heel_height * 0.25)
            bobj.data.update()
        if integrated_cuff and cuff_front_dip_m > 0.001 and bobj and bobj.data:
            z_cuff_lo = shaft_top_z - cuff_height * 0.95
            z_tuck_floor = (shaft_top_z - cuff_height) + 0.06 * cuff_height + 0.003
            c_lip_ry = max(lip_ry, 1e-4)
            c_lip_rx = max(lip_rx * 0.95, 1e-4)
            c_h = max(cuff_height, 1e-4)
            for bv in bobj.data.vertices:
                if bv.co.z >= z_cuff_lo and bv.co.y < tcy:
                    ant_w = min(1.0, max(0.0, (tcy - bv.co.y) / (0.80 * c_lip_ry))) ** 1.15
                    ctr_w = max(0.25, 1.0 - min(1.0, (abs(bv.co.x - tcx) / c_lip_rx) ** 2))
                    front_w = ant_w * ctr_w
                    top_w = max(0.0, min(1.0, (bv.co.z - (shaft_top_z - cuff_height)) / c_h))
                    bv.co.z = max(z_tuck_floor, bv.co.z - float(cuff_front_dip_m) * front_w * top_w)
            bobj.data.update()
        boot_parts.append(bobj)
        if ankle_strap:
            strap_rx = min(arx + 0.003, abs(acx) - 0.005)
            strap_ry = ank_ry + 0.003
            strap_z = ankle_z_est + 0.010
            strap_secs = [
                {"center": (acx, ank_cy, strap_z - 0.010), "rx": strap_rx - 0.001, "ry": strap_ry - 0.001},
                {"center": (acx, ank_cy, strap_z), "rx": strap_rx + 0.001, "ry": strap_ry + 0.001},
                {"center": (acx, ank_cy, strap_z + 0.010), "rx": strap_rx - 0.001, "ry": strap_ry - 0.001},
            ]
            sobj = bt.loft_sections(
                f"{name}_AnkleStrap_{side_tag}",
                strap_secs,
                segments=24,
                cap_start=True,
                cap_end=True,
                smooth=True,
                subsurf=1,
                collection=col,
            )
            boot_parts.append(sobj)
        if integrated_cuff:
            continue

        c_bot = max(ankle_z_est + 0.025, shaft_top_z - cuff_height)
        c_top = shaft_top_z + 0.014
        # Clamp X radius so left and right cuffs stay cleanly separated across the inner ankle
        cuff_rx = min(trx + cuff_flare * 0.85, max(0.042, abs(tcx) - 0.006))
        cuff_ry = try_ + cuff_flare * 0.85
        top_rx = min(trx + cuff_flare * 0.45, max(0.040, abs(tcx) - 0.009))
        top_ry = try_ + cuff_flare * 0.45
        cuff_secs = [
            {"center": (tcx, tcy, c_bot), "rx": cuff_rx, "ry": cuff_ry},
            {"center": (tcx, tcy, 0.5 * (c_bot + c_top)), "rx": cuff_rx + 0.003, "ry": cuff_ry + 0.003},
            {"center": (tcx, tcy, c_top), "rx": top_rx, "ry": top_ry},
        ]
        cobj = bt.loft_sections(
            f"{name}_Cuff_{side_tag}",
            cuff_secs,
            segments=24,
            cap_start=False,
            cap_end=False,
            smooth=True,
            subsurf=0,
            collection=col,
        )
        bt.add_modifiers(cobj, solidify=0.004, solidify_offset=1.0, solidify_even_offset=False, subsurf=1)
        cuff_parts.append(cobj)

    boots_obj = bt.join_objects(boot_parts, name, collection=col)
    cuff_obj = bt.join_objects(cuff_parts, f"{name}_Cuff", collection=col) if cuff_parts else None
    # Snap sole strictly to Z = 0.0
    bverts, _ = _eval_mesh_world_verts(boots_obj)
    b_min_z = min((v.z for v in bverts), default=0.0)
    if abs(b_min_z) > 1e-4:
        for v in boots_obj.data.vertices:
            v.co.z -= b_min_z
        boots_obj.data.update()
    bt.smart_uv_unwrap(boots_obj)
    if cuff_obj:
        bt.smart_uv_unwrap(cuff_obj)

    return {
        "boots": boots_obj,
        "boots_name": boots_obj.name,
        "cuff": cuff_obj,
        "cuff_name": cuff_obj.name if cuff_obj else None,
        "shaft_top_z": round(shaft_top_z, 4),
    }


def _collect_torso_surface_points(
    body_obj: Any,
    col: Any | None,
    *,
    arm_all: set[int] | None = None,
    prefixes: tuple[str, ...] = ("SM_Top_", "SM_Bottom_Trouser"),
    exclude_names: tuple[str, ...] = (),
) -> list[Vector]:
    """Collect arm-excluded body vertices plus outer vertices from underlying garment meshes."""
    body_verts_w, _ = _eval_mesh_world_verts(body_obj)
    excluded_arm = (
        arm_all
        if arm_all is not None
        else (_get_arm_vertex_indices(body_obj)["arm_L"] | _get_arm_vertex_indices(body_obj)["arm_R"])
    )
    pts: list[Vector] = [body_verts_w[vi] for vi in range(len(body_verts_w)) if vi not in excluded_arm]
    if col is None:
        return pts
    depsgraph = bpy.context.evaluated_depsgraph_get()
    excluded = set(exclude_names) | {body_obj.name}
    for obj in getattr(col, "objects", ()):
        if getattr(obj, "type", None) != "MESH" or obj.data is None:
            continue
        if obj.name in excluded or not obj.name.startswith(prefixes):
            continue
        eo = obj.evaluated_get(depsgraph)
        mw = eo.matrix_world
        me_eval = eo.to_mesh()
        try:
            pts.extend(mw @ v.co for v in me_eval.vertices)
        finally:
            eo.to_mesh_clear()
    return pts


def create_flared_skirt_from_waist(
    body_obj: Any,
    name: str = "SM_Tunic_Skirt",
    *,
    waist_z: float | None = None,
    hem_z: float = 0.64,
    top_clearance: float = 0.004,
    flare_radius_add: float = 0.035,
    flare_y_scale: float = 0.45,
    front_split_deg: float = 0.0,
    hem_point_m: float = 0.0,
    pleat_count: int = 10,
    pleat_amp: float = 0.008,
    thickness_m: float = 0.004,
    collection: Any | None = None,
) -> Any:
    """Loft a continuous body-conforming A-line waist panel/skirt (optionally front-split and laterally flared)."""
    _require_blender()
    if body_obj is None or body_obj.type != "MESH" or body_obj.data is None:
        raise ValueError("Expected MESH body_obj")
    flare_y_scale = max(0.10, min(1.20, float(flare_y_scale)))
    front_split_deg = max(0.0, min(90.0, float(front_split_deg)))
    hem_point_m = max(-0.04, min(0.05, float(hem_point_m)))
    col = collection or (body_obj.users_collection[0] if body_obj.users_collection else None)
    bt.remove_object_if_exists(name)

    arm_info = _get_arm_vertex_indices(body_obj)
    arm_all = arm_info["arm_L"] | arm_info["arm_R"]
    surface_pts = _collect_torso_surface_points(
        body_obj,
        col,
        arm_all=arm_all,
        prefixes=("SM_Top_", "SM_Bottom_Trouser"),
        exclude_names=(name,),
    )
    info = inspect_anatomical_regions(body_obj, assign_vertex_groups=False)
    lm = info["landmarks"]
    wz = float(waist_z if waist_z is not None else lm["waist"][2])
    hz = float(lm["hips"][2])
    hz = min(hz, wz - 0.05)
    hem_z_val = min(float(hem_z), wz - 0.04)

    # Check if any SM_Belt_* already exists so the upper skirt stays tucked underneath it
    belt_pts: list[Vector] = []
    if col is not None:
        deps = bpy.context.evaluated_depsgraph_get()
        for obj in getattr(col, "objects", ()):
            if getattr(obj, "type", None) == "MESH" and obj.data is not None and obj.name.startswith("SM_Belt_"):
                eo = obj.evaluated_get(deps)
                mw = eo.matrix_world
                me_eval = eo.to_mesh()
                try:
                    belt_pts.extend(mw @ v.co for v in me_eval.vertices)
                finally:
                    eo.to_mesh_clear()

    torso_band_all = [
        p for p in surface_pts
        if abs(p.z - wz) <= 0.05 and abs(p.x) <= 0.20
    ]
    torso_cy = (sum(v.y for v in torso_band_all) / len(torso_band_all)) if torso_band_all else 0.0

    def _torso_ring(z_target: float, fb_rx: float, fb_ry: float) -> tuple[float, float, float, float]:
        band = [
            p for p in surface_pts
            if abs(p.z - z_target) <= 0.035
            and abs(p.x) <= 0.22
            and abs(p.y - torso_cy) <= 0.16
        ]
        if not band:
            return 0.0, torso_cy, fb_rx, fb_ry
        xs = [v.x for v in band]
        ys = [v.y for v in band]
        return (
            0.5 * (min(xs) + max(xs)),
            0.5 * (min(ys) + max(ys)),
            max(0.5 * (max(xs) - min(xs)), fb_rx),
            max(0.5 * (max(ys) - min(ys)), fb_ry),
        )

    wcx, wcy, wrx, wry = _torso_ring(wz, 0.11, 0.085)
    hcx, hcy, hrx, hry = _torso_ring(hz, 0.145, 0.105)
    tcx, tcy, trx, try_ = _torso_ring(hem_z_val, 0.140, 0.095)

    wcx = max(-0.03, min(0.03, wcx))
    hcx = max(-0.03, min(0.03, hcx))
    wrx = max(0.085, min(0.155, wrx))
    wry = max(0.065, min(0.120, wry))
    hrx = max(0.110, min(0.190, hrx))
    hry = max(0.080, min(0.145, hry))
    trx = min(0.190, trx)
    try_ = min(0.145, try_)

    segments = 32
    rings: list[list[tuple[float, float, float]]] = []
    n_rings = 7
    z_top = wz + 0.008
    if belt_pts:
        belt_max_z = max(v.z for v in belt_pts)
        z_top = min(z_top, belt_max_z - 0.008)
        z_top = max(z_top, hem_z_val + 0.03)
    split_half = math.radians(front_split_deg * 0.5)
    for r_idx in range(n_rings):
        t = r_idx / (n_rings - 1)  # 0 at snug waist -> 1 at flared hem
        cz = z_top * (1.0 - t) + hem_z_val * t
        flare_t = t ** 1.15
        lcx, lcy, lrx, lry = _torso_ring(cz, wrx, wry)
        lcx = max(-0.03, min(0.03, lcx))
        lrx = max(wrx * 0.92, min(0.190, lrx))
        lry = max(wry * 0.92, min(0.145, lry))
        cx = wcx * (1.0 - t) + lcx * t
        cy = wcy * (1.0 - t) + lcy * t
        eff_clear = min(float(top_clearance), 0.0025) if (belt_pts and t < 0.45) else float(top_clearance)
        rx = lrx + eff_clear + float(flare_radius_add) * flare_t
        ry = lry + eff_clear + float(flare_radius_add) * flare_y_scale * flare_t
        if belt_pts:
            b_band = [p for p in belt_pts if abs(p.z - cz) <= 0.025]
            if b_band:
                b_rx = 0.5 * (max(p.x for p in b_band) - min(p.x for p in b_band))
                b_ry = 0.5 * (max(p.y for p in b_band) - min(p.y for p in b_band))
                rx = min(rx, max(lrx + 0.001, b_rx - float(thickness_m) - 0.003))
                ry = min(ry, max(lry + 0.001, b_ry - float(thickness_m) - 0.003))
        ring: list[tuple[float, float, float]] = []
        if front_split_deg > 1.0:
            # Open circumference starting on character's front-left (+split) around back to front-right (-split)
            local_split = max(0.015, split_half * (t ** 1.35))
            a_start = -0.5 * math.pi + local_split
            a_span = 2.0 * math.pi - 2.0 * local_split
            for s_idx in range(segments):
                ang = a_start + (a_span * s_idx) / (segments - 1)
                edge_frac = min(s_idx, (segments - 1) - s_idx) / 3.0
                edge_tuck = min(1.0, max(0.0, edge_frac))
                pleat = float(pleat_amp) * math.sin(float(pleat_count) * ang) * flare_t * edge_tuck
                front_hug = 1.0 - 0.35 * (1.0 - edge_tuck) * flare_t
                side_drop = hem_point_m * (abs(math.cos(ang)) ** 1.6) * (t ** 1.2)
                px = cx + math.cos(ang) * (rx * (0.985 + 0.015 * edge_tuck) + pleat)
                py = cy + math.sin(ang) * (lry + eff_clear + (ry - lry - eff_clear) * front_hug + pleat)
                ring.append((px, py, cz - side_drop))
        else:
            for s_idx in range(segments):
                ang = (2.0 * math.pi * s_idx) / segments
                pleat = float(pleat_amp) * math.sin(float(pleat_count) * ang) * flare_t
                side_drop = hem_point_m * (abs(math.cos(ang)) ** 1.6) * (t ** 1.2)
                px = cx + math.cos(ang) * (rx + pleat)
                py = cy + math.sin(ang) * (ry + pleat)
                ring.append((px, py, cz - side_drop))
        rings.append(ring)

    obj = bt.loft_sections(
        name,
        rings,
        segments=segments,
        closed_u=(front_split_deg <= 1.0),
        cap_start=False,
        cap_end=False,
        smooth=True,
        subsurf=0,
        collection=col,
    )
    bt.add_modifiers(obj, solidify=thickness_m, solidify_offset=1.0, solidify_even_offset=False, subsurf=1)
    bt.smart_uv_unwrap(obj)
    return obj


def create_fitted_waist_belt(
    body_obj: Any,
    name: str = "SM_Belt",
    *,
    waist_z: float | None = None,
    belt_height: float = 0.052,
    clearance_m: float = 0.005,
    thickness_m: float = 0.005,
    diagonal_tilt_m: float = 0.0,
    add_buckle: bool = True,
    collection: Any | None = None,
) -> dict[str, Any]:
    """Loft a smooth arm-excluded body-hugging waist belt with optional diagonal wrap tilt and buckle."""
    _require_blender()
    if body_obj is None or body_obj.type != "MESH" or body_obj.data is None:
        raise ValueError("Expected MESH body_obj")
    diagonal_tilt_m = max(-0.08, min(0.08, float(diagonal_tilt_m)))
    col = collection or (body_obj.users_collection[0] if body_obj.users_collection else None)
    bt.remove_object_if_exists(name)
    bt.remove_object_if_exists(f"{name}_Buckle")

    arm_info = _get_arm_vertex_indices(body_obj)
    arm_all = arm_info["arm_L"] | arm_info["arm_R"]
    surface_pts = _collect_torso_surface_points(
        body_obj,
        col,
        arm_all=arm_all,
        prefixes=("SM_Top_", "SM_Bottom_Trouser", "SM_Bottom_Peplum", "SM_Bottom_Skirt", "SM_Tunic_"),
        exclude_names=(name, f"{name}_Buckle"),
    )
    info = inspect_anatomical_regions(body_obj, assign_vertex_groups=False)
    wz = float(waist_z if waist_z is not None else info["landmarks"]["waist"][2])

    waist_pts = [
        p for p in surface_pts
        if abs(p.z - wz) <= 0.05 and abs(p.x) <= 0.20
    ]
    torso_cy = (sum(v.y for v in waist_pts) / len(waist_pts)) if waist_pts else 0.0

    def _ring(z_target: float) -> tuple[float, float, float, float]:
        band = [
            p for p in surface_pts
            if abs(p.z - z_target) <= 0.030
            and abs(p.x) <= 0.22
            and abs(p.y - torso_cy) <= 0.16
        ]
        if not band:
            return 0.0, torso_cy, 0.115, 0.088
        xs = [v.x for v in band]
        ys = [v.y for v in band]
        cx = max(-0.03, min(0.03, 0.5 * (min(xs) + max(xs))))
        cy = 0.5 * (min(ys) + max(ys))
        rx = max(0.085, min(0.185, 0.5 * (max(xs) - min(xs))))
        ry = max(0.065, min(0.145, 0.5 * (max(ys) - min(ys))))
        return cx, cy, rx, ry

    half_h = max(0.015, float(belt_height) * 0.5)
    sections = []
    mid_ring = _ring(wz)
    segments = 32
    for z_t in (wz - half_h, wz, wz + half_h):
        rcx, rcy, rrx, rry = _ring(z_t)
        if abs(diagonal_tilt_m) > 1e-5:
            ring_pts = []
            for s_idx in range(segments):
                ang = (2.0 * math.pi * s_idx) / segments
                dz = diagonal_tilt_m * math.cos(ang)
                ring_pts.append((
                    rcx + math.cos(ang) * (rrx + clearance_m),
                    rcy + math.sin(ang) * (rry + clearance_m),
                    z_t + dz,
                ))
            sections.append(ring_pts)
        else:
            sections.append({"center": (rcx, rcy, z_t), "rx": rrx + clearance_m, "ry": rry + clearance_m})

    belt_obj = bt.loft_sections(
        name,
        sections,
        segments=segments,
        closed_u=True,
        cap_start=False,
        cap_end=False,
        smooth=True,
        subsurf=0,
        collection=col,
    )
    bt.add_modifiers(belt_obj, solidify=thickness_m, solidify_offset=1.0, solidify_even_offset=False, subsurf=1)
    bt.smart_uv_unwrap(belt_obj)

    buckle_obj = None
    if add_buckle:
        wcx, wcy, _, wry = mid_ring
        buckle_y = wcy - wry - clearance_m - thickness_m - 0.004
        buckle_obj = bt.create_beveled_panel(
            f"{name}_Buckle",
            [(-0.026, -0.020), (0.026, -0.020), (0.026, 0.020), (-0.026, 0.020)],
            depth=0.010,
            bevel_width=0.003,
            location=(wcx, buckle_y, wz),
            collection=col,
        )
        bt.smart_uv_unwrap(buckle_obj)

    return {
        "belt": belt_obj,
        "buckle": buckle_obj,
        "belt_name": belt_obj.name,
        "buckle_name": buckle_obj.name if buckle_obj else None,
    }


def create_fitted_hip_pouch(
    body_obj: Any,
    name: str = "SM_Acc_HipPouch",
    *,
    side: str = "L",
    angle_deg: float = 130.0,
    waist_z: float | None = None,
    width_m: float = 0.075,
    height_m: float = 0.088,
    depth_m: float = 0.032,
    clearance_m: float = 0.016,
    collection: Any | None = None,
) -> Any:
    """Place a contoured beveled hip pouch tangentially on arm-excluded hip surface points."""
    _require_blender()
    if body_obj is None or body_obj.type != "MESH" or body_obj.data is None:
        raise ValueError("Expected MESH body_obj")
    col = collection or (body_obj.users_collection[0] if body_obj.users_collection else None)
    bt.remove_object_if_exists(name)

    verts_w, _ = _eval_mesh_world_verts(body_obj)
    arm_info = _get_arm_vertex_indices(body_obj)
    arm_all = arm_info["arm_L"] | arm_info["arm_R"]
    info = inspect_anatomical_regions(body_obj, assign_vertex_groups=False)
    lm = info["landmarks"]
    wz = float(waist_z if waist_z is not None else float(lm["waist"][2]) - 0.02)

    hip_band = [
        verts_w[vi]
        for vi in range(len(verts_w))
        if vi not in arm_all and abs(verts_w[vi].z - wz) <= 0.05 and abs(verts_w[vi].x) <= 0.22
    ]
    if hip_band:
        xs = [v.x for v in hip_band]
        ys = [v.y for v in hip_band]
        cx = max(-0.03, min(0.03, 0.5 * (min(xs) + max(xs))))
        cy = 0.5 * (min(ys) + max(ys))
        rx = max(0.085, min(0.180, 0.5 * (max(xs) - min(xs))))
        ry = max(0.065, min(0.140, 0.5 * (max(ys) - min(ys))))
    else:
        cx, cy, rx, ry = 0.0, 0.0, 0.130, 0.095

    side_sign = 1.0 if str(side).strip().upper() != "R" else -1.0
    ang = math.radians(float(angle_deg))
    ux = side_sign * math.sin(ang)
    uy = -math.cos(ang)
    surf = Vector((cx + ux * rx, cy + uy * ry, wz))
    nrm = Vector((ux / max(rx, 1e-4), uy / max(ry, 1e-4), 0.0))
    nrm = nrm.normalized() if nrm.length > 1e-5 else Vector((side_sign, 0.0, 0.0))
    loc = surf + nrm * (float(clearance_m) + float(depth_m) * 0.45)
    rot = tuple(nrm.to_track_quat("Y", "Z").to_euler())

    hw = max(0.015, float(width_m) * 0.5)
    hh = max(0.020, float(height_m) * 0.5)
    profile = [
        (-hw * 0.88, hh),
        (hw * 0.88, hh),
        (hw, hh * 0.45),
        (hw * 0.92, -hh * 0.78),
        (0.0, -hh),
        (-hw * 0.92, -hh * 0.78),
        (-hw, hh * 0.45),
    ]
    obj = bt.create_beveled_panel(
        name,
        profile,
        depth=float(depth_m),
        location=tuple(loc),
        rotation=rot,
        bevel_width=0.004,
        bevel_segments=2,
        smooth=True,
        collection=col,
    )
    bt.smart_uv_unwrap(obj)
    return obj


def create_fitted_hair_cap(
    body_obj: Any,
    name: str = "SM_Hair_Cap",
    *,
    crown_loft_m: float = 0.024,
    side_loft_m: float = 0.015,
    back_loft_m: float = 0.022,
    collection: Any | None = None,
) -> Any:
    """Build a rounded ear-excluded scalp hair dome fitting the upper cranium cleanly."""
    _require_blender()
    if body_obj is None or body_obj.type != "MESH" or body_obj.data is None:
        raise ValueError("Expected MESH body_obj")
    col = collection or (body_obj.users_collection[0] if body_obj.users_collection else None)
    bt.remove_object_if_exists(name)

    verts_w, polys = _eval_mesh_world_verts(body_obj)
    info = inspect_anatomical_regions(body_obj, assign_vertex_groups=False)
    lm = info["landmarks"]
    hc = Vector(lm["head_center"])
    head_top_z = float(lm["head_top_z"])
    neck_z = float(lm["neck"][2])
    eye_z = 0.5 * (float(lm["eye_L"][2]) + float(lm["eye_R"][2]))
    cranium_rx = float(lm.get("cranium_rx_m", 0.075))

    scalp_faces: set[int] = set()
    used_verts: set[int] = set()
    for pidx, p in enumerate(polys):
        c = p["center"]
        if c.z < neck_z + 0.060 or c.z > head_top_z + 0.01:
            continue
        if abs(c.x - hc.x) > cranium_rx + 0.004 and c.z < eye_z + 0.042:
            continue
        is_front_hairline = c.y < hc.y - 0.02 and (
            (c.z > eye_z + 0.058) if abs(c.x - hc.x) <= 0.052 else (c.z > eye_z + 0.036)
        )
        is_temple = (
            abs(c.x - hc.x) > 0.046
            and abs(c.x - hc.x) <= cranium_rx + 0.004
            and c.z >= eye_z + 0.006
            and c.y > hc.y - 0.055
        )
        is_back_skull = c.y >= hc.y - 0.02 and c.z >= neck_z + 0.070 and abs(c.x - hc.x) <= cranium_rx + 0.004
        if is_front_hairline or is_temple or is_back_skull:
            scalp_faces.add(pidx)
            used_verts.update(p["verts"])
    if not scalp_faces:
        raise ValueError(f"No cranium faces matched hair cap on {body_obj.name}")

    bm = bmesh.new()
    vmap: dict[int, Any] = {}
    verts_info: dict[Any, tuple[Vector, Vector]] = {}
    max_loft = max(float(crown_loft_m), float(back_loft_m), float(side_loft_m)) * 1.15
    for vi in sorted(used_verts):
        p = verts_w[vi]
        rad = p - hc
        n_out = rad.normalized() if rad.length >= 1e-5 else Vector((0.0, 0.0, 1.0))
        top_w = max(0.0, min(1.0, (p.z - (eye_z + 0.025)) / max(0.04, head_top_z - (eye_z + 0.025))))
        back_w = max(0.0, min(1.0, (p.y - (hc.y - 0.01)) / 0.10))
        side_w = max(0.0, min(1.0, (abs(p.x - hc.x) - 0.03) / max(0.03, cranium_rx - 0.02)))
        loft = (
            float(crown_loft_m) * (top_w ** 1.15)
            + float(back_loft_m) * back_w * (0.45 + 0.55 * (1.0 - top_w * 0.4))
            + float(side_loft_m) * side_w * (0.35 + 0.65 * top_w)
        )
        loft = max(0.004, min(max_loft, loft))
        bv = bm.verts.new(p + n_out * loft)
        vmap[vi] = bv
        verts_info[bv] = (p, n_out)

    bm.verts.ensure_lookup_table()
    for pidx in sorted(scalp_faces):
        try:
            bm.faces.new([vmap[vi] for vi in polys[pidx]["verts"]])
        except ValueError:
            pass
    for v in list(bm.verts):
        if not v.link_faces:
            bm.verts.remove(v)
    for v in bm.verts:
        if v.is_boundary and v in verts_info:
            orig_p, n_out = verts_info[v]
            v.co = orig_p + n_out * 0.003
    all_v = list(bm.verts)
    if all_v:
        for _ in range(4):
            bmesh.ops.smooth_vert(bm, verts=all_v, factor=0.25, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    cap_obj = bt._finalize_bmesh_object(name, bm, collection=col, smooth=True, subsurf=0)
    bt.add_modifiers(cap_obj, solidify=0.004, solidify_offset=1.0, solidify_even_offset=False, subsurf=1)
    bt.smart_uv_unwrap(cap_obj)
    return cap_obj


def create_fitted_crown_braid(
    body_obj: Any,
    name: str = "SM_Hair_BraidCrown",
    *,
    radius: float = 0.013,
    elevation_frac: float = 0.68,
    azimuth_span_deg: float = 225.0,
    arch_height_m: float = 0.020,
    clearance_m: float = 0.002,
    twists: float = 8.0,
    collection: Any | None = None,
) -> Any:
    """Build an interwoven crown braid fitted flush onto ear-excluded cranium and hair-cap surface points."""
    _require_blender()
    if body_obj is None or body_obj.type != "MESH" or body_obj.data is None:
        raise ValueError("Expected MESH body_obj")
    col = collection or (body_obj.users_collection[0] if body_obj.users_collection else None)
    bt.remove_object_if_exists(name)

    verts_w, _ = _eval_mesh_world_verts(body_obj)
    info = inspect_anatomical_regions(body_obj, assign_vertex_groups=False)
    lm = info["landmarks"]
    hc = Vector(lm["head_center"])
    head_top_z = float(lm["head_top_z"])
    eye_z = 0.5 * (float(lm["eye_L"][2]) + float(lm["eye_R"][2]))
    cranium_rx = float(lm.get("cranium_rx_m", 0.075))
    cranium_ry = float(lm.get("cranium_ry_m", 0.092))

    # Include any existing scalp hair cap so the crown braid sits proud on top of it instead of sinking inside
    cap_verts: list[Vector] = []
    if col is not None:
        deps = bpy.context.evaluated_depsgraph_get()
        for obj in getattr(col, "objects", ()):
            if getattr(obj, "type", None) == "MESH" and obj.data is not None and obj.name.startswith("SM_Hair_Cap"):
                eo = obj.evaluated_get(deps)
                mw = eo.matrix_world
                me_eval = eo.to_mesh()
                try:
                    cap_verts.extend(mw @ v.co for v in me_eval.vertices)
                finally:
                    eo.to_mesh_clear()

    if cap_verts:
        cap_top_z = max(head_top_z, max(v.z for v in cap_verts))
        cap_rx = max(cranium_rx, max(abs(v.x - hc.x) for v in cap_verts))
        cap_ry = max(cranium_ry, max(abs(v.y - hc.y) for v in cap_verts))
    else:
        cap_top_z, cap_rx, cap_ry = head_top_z, cranium_rx, cranium_ry

    all_head_verts = verts_w + cap_verts
    cranium_verts = [
        v for v in all_head_verts
        if v.z >= eye_z + 0.015 and abs(v.x - hc.x) <= cap_rx + 0.012 and abs(v.y - hc.y) <= 0.17
    ]
    if len(cranium_verts) < 16:
        cranium_verts = [
            v for v in all_head_verts
            if v.z >= eye_z and abs(v.x - hc.x) <= cap_rx + 0.025 and abs(v.y - hc.y) <= 0.19
        ]

    z_target = eye_z + (cap_top_z - eye_z) * max(0.25, min(0.92, float(elevation_frac)))
    span = max(30.0, min(330.0, float(azimuth_span_deg)))
    offset = max(-0.004, float(clearance_m) - max(0.002, float(radius)) * 0.18)
    top_den = max(0.05, cap_top_z - hc.z)
    crown_peak_z = min(cap_top_z - 0.010, z_target + float(arch_height_m) * 0.25)

    spine_pts: list[tuple[float, float, float]] = []
    for i in range(17):
        a_deg = -0.5 * span + span * (i / 16.0)
        rad = math.radians(a_deg)
        dx, dy = math.sin(rad), -math.cos(rad)
        local_z = crown_peak_z - max(0.010, float(arch_height_m)) * (1.0 - max(0.0, math.cos(rad)))
        local_z = max(eye_z + 0.025, min(cap_top_z - 0.008, local_z))
        ell_s = math.sqrt(max(0.15, 1.0 - ((local_z - hc.z) / top_den) ** 2))
        ana = Vector((hc.x + cap_rx * ell_s * dx, hc.y + cap_ry * ell_s * dy, local_z))
        dir_xy = Vector((dx, dy))
        nbrs = [
            v for v in cranium_verts
            if abs(v.z - local_z) <= 0.026
            and Vector((v.x - hc.x, v.y - hc.y)).length > 1e-4
            and Vector((v.x - hc.x, v.y - hc.y)).normalized().dot(dir_xy) >= 0.85
        ]
        if nbrs:
            mean_v = sum(nbrs, Vector((0.0, 0.0, 0.0))) / float(len(nbrs))
            mean_v.x = max(hc.x - cap_rx, min(hc.x + cap_rx, mean_v.x))
            mean_v.y = max(hc.y - cap_ry, min(hc.y + cap_ry, mean_v.y))
            mean_v.z = local_z
            surf = mean_v.lerp(ana, 0.20)
        else:
            surf = ana
        out_dir = (surf - hc).normalized() if (surf - hc).length > 1e-5 else Vector((dx, dy, 0.35)).normalized()
        front_tuck = max(0.0, -dy) * 0.004
        pt = surf + out_dir * (offset - front_tuck)
        spine_pts.append((float(pt.x), float(pt.y), float(pt.z)))

    obj = bt.build_interwoven_braid(
        name,
        spine_pts,
        radius=float(radius),
        twists=float(twists),
        samples=44,
        segments=10,
        collection=col,
    )
    bt.smart_uv_unwrap(obj)
    return obj


def create_draped_back_hair_sheet(
    body_obj: Any,
    name: str = "SM_Hair_Back",
    *,
    width_m: float = 0.30,
    tip_z: float | None = None,
    tip_width_m: float = 0.095,
    clearance_m: float = 0.016,
    lower_swell_m: float = 0.022,
    nape_hug_m: float = 0.008,
    layered_locks: int = 0,
    thickness_m: float = 0.062,
    wave_amp: float = 0.003,
    tip_scallop: float = 0.075,
    collection: Any | None = None,
) -> Any:
    """Build a broad back hair sheet conforming smoothly outside rear body/garment points with optional layered locks."""
    _require_blender()
    if body_obj is None or body_obj.type != "MESH" or body_obj.data is None:
        raise ValueError("Expected MESH body_obj")
    col = collection or (body_obj.users_collection[0] if body_obj.users_collection else None)
    bt.remove_object_if_exists(name)

    arm_info = _get_arm_vertex_indices(body_obj)
    arm_all = arm_info["arm_L"] | arm_info["arm_R"]
    surface_pts = _collect_torso_surface_points(
        body_obj,
        col,
        arm_all=arm_all,
        prefixes=("SM_Top_", "SM_Bottom_Trouser", "SM_Belt_"),
        exclude_names=(name,),
    )
    info = inspect_anatomical_regions(body_obj, assign_vertex_groups=False)
    lm = info["landmarks"]

    hc = Vector(lm["head_center"])
    head_top_z = float(lm["head_top_z"])
    cranium_rx = float(lm.get("cranium_rx_m", 0.075))
    cranium_ry = float(lm.get("cranium_ry_m", 0.092))
    neck_z = float(lm["neck"][2])
    waist_z = float(lm["waist"][2])
    hips_z = float(lm["hips"][2])

    target_tip_z = float(tip_z) if tip_z is not None else max(hips_z + 0.04, waist_z - 0.06)
    mid_z = neck_z * 0.50 + target_tip_z * 0.50

    def _rear_surface_y(x_q: float, z_q: float, fallback_y: float) -> float:
        pts = [
            p for p in surface_pts
            if abs(p.z - z_q) <= 0.055 and abs(p.x - x_q) <= 0.065
        ]
        if not pts:
            pts = [
                p for p in surface_pts
                if abs(p.z - z_q) <= 0.070 and abs(p.x - x_q) <= 0.12
            ]
        return max((v.y for v in pts), default=fallback_y)

    nape_hug = max(0.0, min(0.025, float(nape_hug_m)))
    swell = max(0.0, min(0.06, float(lower_swell_m)))
    eff_wave = min(float(wave_amp), 0.005)
    eff_scallop = min(float(tip_scallop), 0.055)
    n_locks = max(0, min(11, int(layered_locks)))

    rows = 16
    cols = 28
    root_center_z = hc.z + 0.02 + (head_top_z - 0.038 - (hc.z + 0.02)) * 0.85
    half_w_mid = 0.5 * float(width_m)
    half_w_tip = 0.5 * max(0.02, float(tip_width_m))
    half_w_root = 0.92 * cranium_rx

    center_grid: list[list[Vector]] = []
    for ri in range(rows):
        v_raw = ri / float(rows - 1)
        if v_raw <= 0.42:
            s_w = math.sin((v_raw / 0.42) * 0.5 * math.pi)
            hw_row = half_w_root * (1.0 - s_w) + half_w_mid * s_w
        else:
            tip_t = (v_raw - 0.42) / 0.58
            hw_row = half_w_mid * (1.0 - (tip_t ** 1.35)) + half_w_tip * (tip_t ** 1.35)
        z_row_base = root_center_z * (1.0 - v_raw) + target_tip_z * v_raw
        row_pts: list[Vector] = []
        for ci in range(cols):
            u = -1.0 + (2.0 * ci) / float(cols - 1)
            lock_mod = (
                1.0 - 0.05 * abs(math.sin(u * math.pi * max(2, n_locks))) * max(0.0, (v_raw - 0.35) / 0.65)
                if n_locks >= 2
                else 1.0
            )
            px = u * hw_row * lock_mod
            scallop_drop = (
                (eff_scallop * (0.5 + 0.5 * math.cos(u * math.pi * max(2, n_locks))))
                * max(0.0, (v_raw - 0.50) / 0.50)
                if n_locks >= 2
                else (eff_scallop * 0.6 * (0.5 + 0.5 * math.cos(u * math.pi * 6.0)) * max(0.0, (v_raw - 0.65) / 0.35))
            )
            arch_z = (0.036 * (1.0 - v_raw) + 0.028 * v_raw) * (abs(u) ** 1.5)
            pz = z_row_base + arch_z - scallop_drop
            surf_y = _rear_surface_y(px, pz, hc.y + 0.09)
            hug_t = max(0.0, min(1.0, (v_raw - 0.12) / 0.25))
            base_clear = nape_hug * (1.0 - hug_t) + float(clearance_m) * hug_t
            s_curve = (math.sin(math.pi * max(0.0, min(1.0, (v_raw - 0.16) / 0.84))) ** 1.1) if v_raw > 0.16 else 0.0
            tip_taper = (1.0 - 0.45 * max(0.0, (v_raw - 0.80) / 0.20))
            py = surf_y + base_clear + swell * 0.72 * s_curve * tip_taper * (1.0 - 0.50 * (abs(u) ** 1.3))
            row_pts.append(Vector((float(px), float(py), float(pz))))
        center_grid.append(row_pts)

    bm = bmesh.new()
    out_hint_v = Vector((0.0, 1.0, 0.10)).normalized()
    front_grid: list[list[Any]] = []
    back_grid: list[list[Any]] = []
    for ri in range(rows):
        v_raw = ri / float(rows - 1)
        f_row: list[Any] = []
        b_row: list[Any] = []
        for ci in range(cols):
            u_norm = ci / float(cols - 1)
            p = center_grid[ri][ci]
            tan_u = center_grid[ri][min(cols - 1, ci + 1)] - center_grid[ri][max(0, ci - 1)]
            tan_v = center_grid[min(rows - 1, ri + 1)][ci] - center_grid[max(0, ri - 1)][ci]
            nrm = tan_u.cross(tan_v)
            if nrm.length < 1e-6:
                nrm = out_hint_v
            else:
                nrm.normalize()
                if nrm.dot(out_hint_v) < 0:
                    nrm = -nrm
            edge_soft = math.sin(u_norm * math.pi) ** 0.5
            v_fade = min(1.0, v_raw * 2.5) * (1.0 - 0.40 * v_raw)
            ridge = math.sin(u_norm * math.pi * 10.0 + 0.35 * math.sin(v_raw * math.pi)) * eff_wave * 0.55 * v_fade * edge_soft
            lat_taper = 0.25 + 0.75 * (math.sin(u_norm * math.pi) ** 0.45)
            root_taper = 0.35 + 0.65 * min(1.0, v_raw * 3.5)
            v_swell = 0.30 + 0.70 * (math.sin(v_raw * math.pi) ** 0.72)
            out_th = max(0.0025, float(thickness_m) * 0.80 * v_swell * lat_taper * root_taper)
            in_th = min(0.008, max(0.0015, float(thickness_m) * 0.16 * (1.0 - 0.70 * v_raw) * lat_taper))
            f_row.append(bm.verts.new(p + nrm * (out_th + ridge)))
            b_row.append(bm.verts.new(p - nrm * in_th))
        front_grid.append(f_row)
        back_grid.append(b_row)

    for ri in range(rows - 1):
        for ci in range(cols - 1):
            try:
                bm.faces.new((front_grid[ri][ci], front_grid[ri][ci + 1], front_grid[ri + 1][ci + 1], front_grid[ri + 1][ci]))
                bm.faces.new((back_grid[ri][ci + 1], back_grid[ri][ci], back_grid[ri + 1][ci], back_grid[ri + 1][ci + 1]))
            except ValueError:
                pass
    for ci in range(cols - 1):
        try:
            bm.faces.new((front_grid[0][ci + 1], front_grid[0][ci], back_grid[0][ci], back_grid[0][ci + 1]))
            bm.faces.new((front_grid[-1][ci], front_grid[-1][ci + 1], back_grid[-1][ci + 1], back_grid[-1][ci]))
        except ValueError:
            pass
    for ri in range(rows - 1):
        try:
            bm.faces.new((front_grid[ri][0], front_grid[ri + 1][0], back_grid[ri + 1][0], back_grid[ri][0]))
            bm.faces.new((front_grid[ri + 1][-1], front_grid[ri][-1], back_grid[ri][-1], back_grid[ri + 1][-1]))
        except ValueError:
            pass

    sheet_obj = bt._finalize_bmesh_object(name, bm, collection=col, smooth=True, subsurf=1)
    bt.smart_uv_unwrap(sheet_obj)

    if n_locks >= 2:
        parts = [sheet_obj]
        for side_sign, tag in ((1.0, "L"), (-1.0, "R")):
            pts_side = []
            for ri in (1, 5, 10, 14):
                p_ref = center_grid[ri][cols - 3 if side_sign > 0 else 2]
                pts_side.append((float(p_ref.x + side_sign * 0.008), float(p_ref.y + 0.006), float(p_ref.z)))
            lock_obj = bt.sculpt_tapered_ribbon(
                f"{name}_SideLayer_{tag}",
                pts_side,
                [0.030, 0.042, 0.032, 0.008],
                [0.012, 0.016, 0.012, 0.004],
                arch=0.35,
                up_hint=(0.0, 1.0, 0.0),
                smooth=True,
                subsurf=1,
                collection=col,
            )
            parts.append(lock_obj)
        sheet_obj = bt.join_objects(parts, name, collection=col)
        bt.smart_uv_unwrap(sheet_obj)
    return sheet_obj


def create_fitted_collar(
    body_obj: Any,
    name: str = "SM_Collar_Standing",
    *,
    bottom_z: float | None = None,
    top_z: float | None = None,
    height_m: float = 0.045,
    clearance_m: float = 0.005,
    top_flare_m: float = 0.002,
    chin_clearance_m: float = 0.028,
    thickness_m: float = 0.0035,
    front_v_notch_m: float = 0.0,
    segments: int = 32,
    collection: Any | None = None,
) -> Any:
    """Loft a fitted neck-base collar strictly below the chin so it never overlaps the jaw."""
    _require_blender()
    if body_obj is None or body_obj.type != "MESH" or body_obj.data is None:
        raise ValueError("Expected MESH body_obj")
    segments = max(12, int(segments))
    height_m = max(0.018, float(height_m))
    chin_clear = max(0.018, float(chin_clearance_m))
    col = collection or (body_obj.users_collection[0] if body_obj.users_collection else None)
    bt.remove_object_if_exists(name)

    verts_w, _ = _eval_mesh_world_verts(body_obj)
    arm_info = _get_arm_vertex_indices(body_obj)
    arm_all = arm_info["arm_L"] | arm_info["arm_R"]
    info = inspect_anatomical_regions(body_obj, assign_vertex_groups=False)
    lm = info["landmarks"]
    chin_z = float(lm["chin"][2])
    neck_z = float(lm["neck"][2])
    sh_z = 0.5 * (float(lm["shoulder_L"][2]) + float(lm["shoulder_R"][2]))

    max_top_z = chin_z - chin_clear
    if top_z is not None:
        z_top = min(float(top_z), max_top_z)
    else:
        default_bot = min(neck_z - 0.012, sh_z + 0.012)
        z_top = min(default_bot + height_m, max_top_z)
    if bottom_z is not None:
        z_bot = min(float(bottom_z), z_top - 0.018)
    else:
        z_bot = min(z_top - height_m, min(neck_z - 0.012, sh_z + 0.012), z_top - 0.018)

    neck_core = [
        verts_w[vi]
        for vi in range(len(verts_w))
        if vi not in arm_all and abs(verts_w[vi].z - neck_z) <= 0.025 and abs(verts_w[vi].x) <= 0.075
    ]
    if neck_core:
        neck_rx = min(0.054, max(0.036, 0.5 * (max(v.x for v in neck_core) - min(v.x for v in neck_core))))
        neck_ry = min(0.056, max(0.036, 0.5 * (max(v.y for v in neck_core) - min(v.y for v in neck_core))))
    else:
        neck_rx, neck_ry = 0.048, 0.048

    def _neck_ring(z_target: float) -> tuple[float, float, float, float]:
        band = [
            verts_w[vi]
            for vi in range(len(verts_w))
            if vi not in arm_all and abs(verts_w[vi].z - z_target) <= 0.022 and abs(verts_w[vi].x) <= 0.11
        ]
        if len(band) < 4:
            band = [
                verts_w[vi]
                for vi in range(len(verts_w))
                if vi not in arm_all and abs(verts_w[vi].z - neck_z) <= 0.040 and abs(verts_w[vi].x) <= 0.12
            ]
        if not band:
            return 0.0, float(lm["neck"][1]), neck_rx, neck_ry
        xs = [v.x for v in band]
        ys = [v.y for v in band]
        cx = max(-0.02, min(0.02, 0.5 * (min(xs) + max(xs))))
        cy = 0.5 * (min(ys) + max(ys))
        cap_pad = 0.008 if z_target < neck_z - 0.02 else 0.003
        rx = min(max(0.036, 0.5 * (max(xs) - min(xs))), neck_rx + cap_pad)
        ry = min(max(0.036, 0.5 * (max(ys) - min(ys))), neck_ry + cap_pad)
        return cx, cy, rx, ry

    n_rings = 5
    rings: list[list[tuple[float, float, float]]] = []
    notch = max(0.0, min(0.035, float(front_v_notch_m)))
    for r_idx in range(n_rings):
        t = r_idx / (n_rings - 1)
        cz = z_bot * (1.0 - t) + z_top * t
        rcx, rcy, rrx, rry = _neck_ring(cz)
        rad_x = rrx + float(clearance_m) + float(top_flare_m) * t
        rad_y = rry + float(clearance_m) + float(top_flare_m) * t
        ring: list[tuple[float, float, float]] = []
        for s_idx in range(segments):
            ang = (2.0 * math.pi * s_idx) / segments
            front_w = max(0.0, -math.sin(ang)) ** 2
            pz = cz - notch * front_w * (t ** 1.2)
            ring.append((rcx + math.cos(ang) * rad_x, rcy + math.sin(ang) * rad_y, pz))
        rings.append(ring)

    obj = bt.loft_sections(
        name,
        rings,
        segments=segments,
        closed_u=True,
        cap_start=False,
        cap_end=False,
        smooth=True,
        subsurf=0,
        collection=col,
    )
    bt.add_modifiers(obj, solidify=float(thickness_m), solidify_offset=1.0, solidify_even_offset=False, subsurf=1)
    bt.smart_uv_unwrap(obj)
    return obj


def reshape_base_body_ears(
    body_obj: Any,
    *,
    width_scale: float = 0.68,
    thickness_scale: float = 0.72,
    tip_extension_m: float = 0.012,
    upward_shift_m: float = 0.014,
    backward_shift_m: float = 0.016,
    taper_tip: float = 0.45,
) -> dict[str, Any]:
    """Slim, taper, and sweep protruding SM_BaseBody ears cleanly without duplicate ear shells."""
    _require_blender()
    if body_obj is None or body_obj.type != "MESH" or body_obj.data is None:
        raise ValueError("Expected MESH body_obj")

    info = inspect_anatomical_regions(body_obj, assign_vertex_groups=False)
    lm = info["landmarks"]
    neck_z = float(lm["neck"][2])
    head_top_z = float(lm["head_top_z"])
    eye_z = 0.5 * (float(lm["eye_L"][2]) + float(lm["eye_R"][2]))
    ear_l = Vector(lm["ear_L"])
    ear_r = Vector(lm["ear_R"])

    verts_w, _ = _eval_mesh_world_verts(body_obj)
    head_pts = [v for v in verts_w if neck_z <= v.z <= head_top_z and abs(v.x) <= 0.30]
    head_x_span = (max(v.x for v in head_pts) - min(v.x for v in head_pts)) if head_pts else 0.18
    eye_band = sorted(abs(v.x) for v in head_pts if abs(v.z - eye_z) <= 0.025 and abs(v.x) <= 0.14)
    pct_rx = eye_band[int(len(eye_band) * 0.78)] if len(eye_band) >= 8 else (0.5 * head_x_span * 0.62)
    cranium_rx = max(0.048, min(0.085, 0.5 * (pct_rx + 0.5 * head_x_span * 0.62)))

    max_ear_l = max((v.x for v in head_pts if ear_l.z - 0.055 <= v.z <= ear_l.z + 0.055 and ear_l.y - 0.045 <= v.y <= ear_l.y + 0.065), default=abs(ear_l.x))
    max_ear_r = max((-v.x for v in head_pts if ear_r.z - 0.055 <= v.z <= ear_r.z + 0.055 and ear_r.y - 0.045 <= v.y <= ear_r.y + 0.065), default=abs(ear_r.x))
    root_l = min(cranium_rx, 0.80 * max_ear_l) if max_ear_l > 0.02 else cranium_rx
    root_r = min(cranium_rx, 0.80 * max_ear_r) if max_ear_r > 0.02 else cranium_rx

    mmesh = body_obj.data
    mmat = body_obj.matrix_world
    minv = mmat.inverted()

    def _transform_ear_point(wp: Vector) -> Vector | None:
        if wp.x > root_l and max_ear_l > root_l + 1e-4:
            ec, side_sign, root_x, max_x = ear_l, 1.0, root_l, max_ear_l
        elif wp.x < -root_r and max_ear_r > root_r + 1e-4:
            ec, side_sign, root_x, max_x = ear_r, -1.0, root_r, max_ear_r
        else:
            return None
        if not (ec.z - 0.055 <= wp.z <= ec.z + 0.055 and ec.y - 0.045 <= wp.y <= ec.y + 0.065):
            return None
        w = max(0.0, min(1.0, (abs(wp.x) - root_x) / max(0.012, max_x - root_x)))
        if w <= 1e-4:
            return None
        z_off = (wp.z - ec.z) * (1.0 - (1.0 - float(width_scale)) * w) * max(0.25, 1.0 - float(taper_tip) * (w ** 1.5))
        y_off = (wp.y - ec.y) * (1.0 - (1.0 - float(thickness_scale)) * w)
        return Vector((
            wp.x + side_sign * float(tip_extension_m) * (w ** 1.2),
            ec.y + y_off + float(backward_shift_m) * (w ** 1.2),
            ec.z + z_off + float(upward_shift_m) * (w ** 1.2),
        ))

    modified = 0
    if mmesh.shape_keys:
        for kb_idx, kb in enumerate(mmesh.shape_keys.key_blocks):
            for item in kb.data:
                new_wp = _transform_ear_point(mmat @ item.co)
                if new_wp is not None:
                    item.co = minv @ new_wp
                    if kb_idx == 0:
                        modified += 1
    else:
        for v in mmesh.vertices:
            new_wp = _transform_ear_point(mmat @ v.co)
            if new_wp is not None:
                v.co = minv @ new_wp
                modified += 1

    mmesh.update()
    after_lm = inspect_anatomical_regions(body_obj, assign_vertex_groups=True)["landmarks"]
    return {
        "object_name": body_obj.name,
        "vertices_modified": modified,
        "ear_L_after": after_lm["ear_L"],
        "ear_R_after": after_lm["ear_R"],
    }


def extract_sleeve_from_arm(
    body_obj: Any,
    name: str,
    *,
    side: str = "L",
    start_frac: float = 0.04,
    end_frac: float = 0.88,
    surface_offset_m: float = 0.010,
    thickness_m: float = 0.004,
    cuff_flare: float = 0.008,
    rim_flare: float = 0.0,
    end_taper: float = 0.0,
    cuff_angle_m: float = 0.0,
    bell_cinch_frac: float = 0.0,
    subsurf: int = 1,
    collection: Any | None = None,
) -> Any:
    """Extract a pose-following arm sleeve along the current shoulder->elbow->wrist polyline of body_obj."""
    _require_blender()
    if body_obj is None or body_obj.type != "MESH" or body_obj.data is None:
        raise ValueError("Expected MESH body_obj")
    side_u = side.upper()
    if side_u not in ("L", "R"):
        raise ValueError("side must be 'L' or 'R'")
    side_sign = 1.0 if side_u == "L" else -1.0
    rim_flare = max(0.0, min(0.05, float(rim_flare)))
    end_taper = max(0.0, min(0.02, float(end_taper)))
    cuff_angle_m = max(-0.06, min(0.06, float(cuff_angle_m)))
    bell_cinch_frac = max(0.0, min(0.40, float(bell_cinch_frac)))

    bt.remove_object_if_exists(name)
    col = collection or (body_obj.users_collection[0] if body_obj.users_collection else None)
    lm = inspect_anatomical_regions(body_obj, assign_vertex_groups=False)["landmarks"]
    sh = Vector(lm[f"shoulder_{side_u}"])
    el = Vector(lm[f"elbow_{side_u}"])
    wr = Vector(lm[f"wrist_{side_u}"])

    ab = el - sh
    bc = wr - el
    ab_len = max(ab.length, 1e-4)
    bc_len = max(bc.length, 1e-4)
    tot_len = max(ab_len + bc_len, 1e-4)

    def _arm_param(p: Vector) -> tuple[float, float]:
        t1 = max(0.0, min(1.0, (p - sh).dot(ab) / (ab_len * ab_len)))
        d1 = (p - (sh + ab * t1)).length
        t2 = max(0.0, min(1.0, (p - el).dot(bc) / (bc_len * bc_len)))
        d2 = (p - (el + bc * t2)).length
        if d1 <= d2:
            return d1, (t1 * ab_len) / tot_len
        return d2, (ab_len + t2 * bc_len) / tot_len

    verts_w, polys = _eval_mesh_world_verts(body_obj)
    arm_verts_side = _get_arm_vertex_indices(body_obj).get(f"arm_{side_u}") or set()
    selected: set[int] = set()
    used_v: set[int] = set()
    for pidx, poly in enumerate(polys):
        c = poly["center"]
        is_shoulder_cap = (
            start_frac <= 0.05
            and c.x * side_sign >= abs(sh.x) - 0.068
            and (sh.z - 0.065) <= c.z <= (sh.z + 0.085)
            and _pt_seg_dist(c, sh, el) <= 0.118
        )
        if not is_shoulder_cap and arm_verts_side and sum(1 for vi in poly["verts"] if vi in arm_verts_side) < 2:
            continue
        if not is_shoulder_cap and c.x * side_sign < abs(sh.x) - 0.025 and c.y > sh.y - 0.04:
            continue
        dist, u = _arm_param(c)
        if (dist <= 0.095 and start_frac <= u <= end_frac) or is_shoulder_cap:
            selected.add(pidx)
            for vi in poly["verts"]:
                used_v.add(vi)

    if not selected:
        raise ValueError(f"No arm faces matched sleeve {side_u} [{start_frac}..{end_frac}] on {body_obj.name}")

    vnorm: dict[int, Vector] = {vi: Vector((0.0, 0.0, 0.0)) for vi in used_v}
    for pidx in selected:
        for vi in polys[pidx]["verts"]:
            vnorm[vi] += polys[pidx]["normal"]
    for vi, n in vnorm.items():
        vnorm[vi] = n.normalized() if n.length > 1e-6 else Vector((side_sign, -0.3, 0.0)).normalized()

    bm = bmesh.new()
    vmap: dict[int, Any] = {}
    u_span = max(end_frac - start_frac, 1e-4)
    upper_dir = ab / ab_len
    fore_dir = bc / bc_len
    elbow_u = ab_len / tot_len
    bias_dir = Vector((side_sign * 0.72, 0.65, -0.24)).normalized()
    for vi in sorted(used_v):
        wp = verts_w[vi]
        _, u = _arm_param(wp)
        flare_t = max(0.0, min(1.0, (u - start_frac) / u_span))
        base_off = surface_offset_m
        if start_frac <= 0.05 and u < 0.08:
            prox_w = max(0.0, min(1.0, (u + 0.03) / 0.11))
            base_off = min(surface_offset_m, 0.003 + max(0.0, surface_offset_m - 0.003) * prox_w)
        elif start_frac > 0.15 and flare_t < 0.16:
            prox_w = max(0.0, min(1.0, flare_t / 0.16))
            base_off = min(surface_offset_m, 0.0035 + max(0.0, surface_offset_m - 0.0035) * prox_w)
        if bell_cinch_frac > 0.01:
            u_peak = max(0.35, 1.0 - bell_cinch_frac)
            eff_bell_flare = min(float(cuff_flare), 0.024)
            if flare_t <= u_peak:
                bell_w = (flare_t / u_peak) ** 1.6
            else:
                cinch_t = (flare_t - u_peak) / max(1.0 - u_peak, 1e-4)
                bell_w = max(0.0, math.cos(0.5 * math.pi * cinch_t))
            lip = rim_flare * max(0.0, 1.0 - abs(flare_t - u_peak) / max(0.20, bell_cinch_frac))
            tuck = end_taper * max(0.0, (flare_t - u_peak) / max(1.0 - u_peak, 1e-4))
            eff_off = max(0.0015, base_off + bell_w * eff_bell_flare + lip - tuck)
        else:
            lip = rim_flare * max(0.0, (flare_t - 0.82) / 0.18) if flare_t >= 0.82 else 0.0
            tuck = end_taper * max(0.0, (flare_t - 0.78) / 0.22) if flare_t >= 0.78 else 0.0
            eff_off = max(0.0015, base_off + (flare_t ** 2.2) * cuff_flare + lip - tuck)
        disp = vnorm[vi] * eff_off
        if abs(cuff_angle_m) > 1e-4 and flare_t >= 0.62:
            if u <= elbow_u:
                t_seg = max(0.0, min(1.0, (wp - sh).dot(ab) / (ab_len * ab_len)))
                axis_pt = sh + ab * t_seg
                seg_dir = upper_dir
            else:
                t_seg = max(0.0, min(1.0, (wp - el).dot(bc) / (bc_len * bc_len)))
                axis_pt = el + bc * t_seg
                seg_dir = fore_dir
            rad_v = wp - axis_pt
            if rad_v.length > 1e-5:
                ang_w = ((flare_t - 0.62) / 0.38) ** 1.25
                bias = rad_v.normalized().dot(bias_dir)
                disp += seg_dir * (cuff_angle_m * ang_w * bias)
        vmap[vi] = bm.verts.new(wp + disp)

    bm.verts.ensure_lookup_table()
    for pidx in sorted(selected):
        try:
            bm.faces.new([vmap[vi] for vi in polys[pidx]["verts"]])
        except ValueError:
            pass
    for v in list(bm.verts):
        if not v.link_faces:
            bm.verts.remove(v)
    all_verts = list(bm.verts)
    if all_verts:
        for _ in range(3):
            bmesh.ops.smooth_vert(bm, verts=all_verts, factor=0.20, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)

    obj = bt._finalize_bmesh_object(name, bm, collection=col, smooth=True, subsurf=0)
    bt.add_modifiers(obj, solidify=thickness_m, solidify_offset=1.0, solidify_even_offset=False, subsurf=subsurf)
    bt.smart_uv_unwrap(obj)
    return obj


def extract_hem_trim_from_garment(
    garment_obj: Any,
    name: str,
    *,
    edge: str = "bottom",
    band_height_m: float = 0.022,
    surface_offset_m: float = 0.004,
    thickness_m: float = 0.003,
    collection: Any | None = None,
) -> Any:
    """Extract a body/garment-conforming gold trim band directly from the top or bottom edge of an existing garment."""
    _require_blender()
    if garment_obj is None or garment_obj.type != "MESH" or garment_obj.data is None:
        raise ValueError("Expected MESH garment_obj")
    bt.remove_object_if_exists(name)
    col = collection or (garment_obj.users_collection[0] if garment_obj.users_collection else None)

    deps = bpy.context.evaluated_depsgraph_get()
    eo = garment_obj.evaluated_get(deps)
    mw = eo.matrix_world
    me_eval = eo.to_mesh()
    try:
        verts_w = [mw @ v.co for v in me_eval.vertices]
        zs = [v.z for v in verts_w]
        gz_min, gz_max = min(zs), max(zs)
        edge_l = edge.lower()
        selected: list[tuple[list[int], Vector]] = []
        used_v: set[int] = set()
        for poly in me_eval.polygons:
            wc = mw @ poly.center
            keep = (wc.z <= gz_min + band_height_m) if edge_l == "bottom" else (wc.z >= gz_max - band_height_m)
            if keep:
                wn = (mw.to_3x3() @ poly.normal).normalized() if poly.normal.length > 1e-6 else Vector((0.0, -1.0, 0.0))
                vidxs = list(poly.vertices)
                selected.append((vidxs, wn))
                used_v.update(vidxs)
    finally:
        eo.to_mesh_clear()

    if not selected:
        raise ValueError(f"No trim faces matched edge={edge!r} on {garment_obj.name}")

    vnorm: dict[int, Vector] = {vi: Vector((0.0, 0.0, 0.0)) for vi in used_v}
    for vidxs, wn in selected:
        for vi in vidxs:
            vnorm[vi] += wn
    bm = bmesh.new()
    vmap: dict[int, Any] = {}
    for vi in sorted(used_v):
        n = vnorm[vi].normalized() if vnorm[vi].length > 1e-6 else Vector((0.0, -1.0, 0.0))
        vmap[vi] = bm.verts.new(verts_w[vi] + n * surface_offset_m)
    bm.verts.ensure_lookup_table()
    for vidxs, _ in selected:
        try:
            bm.faces.new([vmap[vi] for vi in vidxs])
        except ValueError:
            pass
    for v in list(bm.verts):
        if not v.link_faces:
            bm.verts.remove(v)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    obj = bt._finalize_bmesh_object(name, bm, collection=col, smooth=True, subsurf=0)
    bt.add_modifiers(obj, solidify=thickness_m, solidify_offset=1.0, solidify_even_offset=False, subsurf=1)
    bt.smart_uv_unwrap(obj)
    return obj


def build_layered_curve_hair(
    name_prefix: str,
    body_obj: Any,
    *,
    scalp_offset_m: float = 0.011,
    scalp_thickness_m: float = 0.014,
    primary_locks: list[dict[str, Any]] | None = None,
    secondary_locks: list[dict[str, Any]] | None = None,
    braid_paths: list[dict[str, Any]] | None = None,
    auto_crown_braid: bool | dict[str, Any] = False,
    auto_flowing_back: bool | dict[str, Any] | None = None,
    auto_side_locks: bool | dict[str, Any] | None = None,
    collection: Any | None = None,
) -> dict[str, Any]:
    """Build scalp-conforming base volume + Bezier curve hair locks + ear-to-ear crown braid & flowing locks."""
    _require_blender()
    col = collection or (body_obj.users_collection[0] if body_obj.users_collection else None)
    info = inspect_anatomical_regions(body_obj, assign_vertex_groups=False)
    lm = info["landmarks"]
    head_top_z = lm["head_top_z"]
    eye_z = lm["eye_L"][2]
    neck_z = lm["neck"][2]
    head_cy = lm["head_center"][1]

    # 1. Fitted scalp-conforming primary base cap covering crown + back of skull (prevents bald scalp gaps)
    verts_w, polys = _eval_mesh_world_verts(body_obj)
    head_pts = [v for v in verts_w if v.z >= neck_z]
    head_cx = Vector((float(lm["head_center"][0]), float(head_cy), float(lm["head_center"][2])))
    torso_back_pts = [v for v in verts_w if float(lm["waist"][2]) <= v.z <= neck_z and abs(v.x) <= 0.22]
    torso_back_y = max((v.y for v in torso_back_pts), default=0.11)

    head_crown_pts = [v for v in head_pts if v.z > eye_z + 0.035]
    skull_half_w = max(0.095, min(0.115, 0.5 * (max((v.x for v in head_crown_pts), default=0.19) - min((v.x for v in head_crown_pts), default=-0.19))))

    scalp_faces: set[int] = set()
    used_verts: set[int] = set()
    for pidx, p in enumerate(polys):
        c = p["center"]
        if c.z < neck_z + 0.065 or c.z > head_top_z + 0.01:
            continue
        if abs(c.x) > skull_half_w + 0.004 and c.z < eye_z + 0.042:
            continue
        # Exclude face front below forehead AND pointed ears / lower jaw while covering temples + crown + rear skull
        if abs(c.x) <= 0.050 and c.y < head_cy - 0.02:
            is_crown = c.z > eye_z + 0.068
        else:
            is_crown = c.z > eye_z + 0.044
        is_temple = abs(c.x) > 0.048 and abs(c.x) <= skull_half_w + 0.004 and c.z >= eye_z + 0.004 and c.y > head_cy - 0.052
        is_back_skull = c.y > head_cy + 0.015 and abs(c.x) <= skull_half_w + 0.004
        if is_crown or is_temple or is_back_skull:
            scalp_faces.add(pidx)
            for vi in p["verts"]:
                used_verts.add(vi)

    scalp_thickness_eff = min(float(scalp_thickness_m), 0.008)

    created_objs: list[Any] = []
    if scalp_faces:
        vnorm: dict[int, Vector] = {vi: Vector((0.0, 0.0, 0.0)) for vi in used_verts}
        for pidx in scalp_faces:
            for vi in polys[pidx]["verts"]:
                vnorm[vi] += polys[pidx]["normal"]
        bm = bmesh.new()
        vmap = {}
        for vi in sorted(used_verts):
            n = vnorm[vi].normalized() if vnorm[vi].length > 1e-6 else Vector((0.0, 0.0, 1.0))
            vmap[vi] = bm.verts.new(verts_w[vi] + n * scalp_offset_m)
        bm.verts.ensure_lookup_table()
        for pidx in sorted(scalp_faces):
            try:
                bm.faces.new([vmap[vi] for vi in polys[pidx]["verts"]])
            except ValueError:
                pass
        for v in list(bm.verts):
            if not v.link_faces:
                bm.verts.remove(v)
        # Smooth ALL scalp verts (boundary + interior) and tuck boundary inward for a smooth natural hairline
        all_scalp = list(bm.verts)
        if all_scalp:
            for _ in range(4):
                bmesh.ops.smooth_vert(bm, verts=all_scalp, factor=0.28, use_axis_x=True, use_axis_y=True, use_axis_z=True)
        for v in bm.verts:
            if v.is_boundary:
                radial = head_cx - v.co
                if radial.length > 1e-4:
                    tuck_cap = 0.009 if v.co.y < head_cy - 0.02 else 0.007
                    tuck_scale = 0.85 if v.co.y < head_cy - 0.02 else 0.65
                    v.co += radial.normalized() * min(scalp_offset_m * tuck_scale, tuck_cap)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        scalp_obj = bt._finalize_bmesh_object(f"{name_prefix}_ScalpCap", bm, collection=col, smooth=True, subsurf=0)
        bt.add_modifiers(scalp_obj, solidify=scalp_thickness_eff, solidify_offset=1.0, solidify_even_offset=False, subsurf=1)
        bt.smart_uv_unwrap(scalp_obj)
        created_objs.append(scalp_obj)

    def _snap_head(tx: float, ty_hint: float, tz: float, outward_m: float = 0.016) -> tuple[float, float, float]:
        target = Vector((tx, ty_hint, tz))
        nearest = sorted(head_pts, key=lambda v: (v - target).length)[:4]
        if not nearest:
            return (tx, ty_hint, tz)
        avg = sum(nearest, Vector((0.0, 0.0, 0.0))) / len(nearest)
        rad = avg - head_cx
        rad_dir = rad.normalized() if rad.length > 1e-4 else Vector((0.0, 0.0, 1.0))
        out = avg + rad_dir * outward_m
        return (round(out.x, 4), round(out.y, 4), round(out.z, 4))

    prim_list = list(primary_locks or [])
    sec_list = list(secondary_locks or [])
    braid_list = list(braid_paths or [])

    if auto_flowing_back:
        cfg = auto_flowing_back if isinstance(auto_flowing_back, dict) else {}
        length_m = float(cfg.get("length_m", 0.58))
        lock_count = max(7, min(15, int(cfg.get("lock_count", 13))))
        z_tip_base = max(0.56, head_top_z - length_m)
        y_clear = torso_back_y + 0.032
        for i in range(lock_count):
            frac = (2.0 * i / (lock_count - 1)) - 1.0  # -1..+1 across back width
            x_root = frac * 0.092
            y_root = head_cy + 0.060 + (1.0 - abs(frac)) * 0.028
            z_root = head_top_z - 0.025 - abs(frac) * 0.055
            r_p = _snap_head(x_root, y_root, z_root, -0.004)
            p_emerge = _snap_head(frac * 0.112, y_root + 0.020, z_root - 0.045, 0.014)
            z_upper = z_root * 0.65 + z_tip_base * 0.35 + 0.02 * (1.0 - abs(frac))
            y_upper = max(p_emerge[1] + 0.018, y_clear + 0.014 * (1.0 - abs(frac)))
            x_upper = frac * 0.148
            z_lower = z_root * 0.28 + z_tip_base * 0.72 + 0.03 * (1.0 - abs(frac))
            y_lower = max(y_upper + 0.008, y_clear + 0.024)
            x_lower = frac * 0.178
            z_tip = z_tip_base + (abs(frac) * 0.09) + (0.045 if i % 2 else 0.0)
            x_tip = frac * 0.195
            y_tip = max(y_lower + 0.008, y_clear + 0.036)
            prim_list.append(
                {
                    "points": [r_p, p_emerge, (x_upper, y_upper, z_upper), (x_lower, y_lower, z_lower), (x_tip, y_tip, z_tip)],
                    "radii": [0.26, 1.22, 1.32, 0.92, 0.18],
                    "width_scale": 1.35 if abs(frac) < 0.5 else 1.15,
                    "tilts_deg": [frac * 18.0, frac * 16.0, frac * 15.0, frac * 12.0, frac * 8.0],
                }
            )
        for j in range(8):
            frac = (2.0 * j / 7.0) - 1.0
            x_r = frac * 0.090
            p0 = _snap_head(x_r, head_cy + 0.075, head_top_z - 0.015, -0.003)
            p_em = _snap_head(x_r * 1.15, head_cy + 0.095, head_top_z - 0.055, 0.016)
            p1 = (frac * 0.142, y_clear + 0.030, head_top_z * 0.65 + z_tip_base * 0.35 + 0.04)
            p2 = (frac * 0.172, y_clear + 0.038, head_top_z * 0.30 + z_tip_base * 0.70 + 0.05)
            p3 = (frac * 0.188, y_clear + 0.048, z_tip_base + 0.04 + (j % 3) * 0.045)
            sec_list.append({"points": [p0, p_em, p1, p2, p3], "radii": [0.24, 1.04, 1.12, 0.78, 0.16], "width_scale": 0.98})

    if auto_side_locks:
        scfg = auto_side_locks if isinstance(auto_side_locks, dict) else {}
        s_len = float(scfg.get("length_m", 0.30))
        z_bot = max(float(lm["shoulder_L"][2]) - 0.04, eye_z - s_len)
        brow_z = float(lm.get("eyebrow_L", [0, 0, eye_z + 0.035])[2])
        for sg in (1.0, -1.0):
            # Cheek-framing locks tapered at scalp root & strictly outside eye visibility band (|x| >= 0.092)
            p0 = _snap_head(sg * 0.092, head_cy - 0.042, eye_z + 0.072, 0.002)
            p1 = (sg * 0.112, head_cy - 0.055, eye_z - 0.035)
            p2 = (sg * 0.098, head_cy - 0.045, z_bot)
            prim_list.append(
                {
                    "points": [p0, p1, p2],
                    "radii": [0.25, 0.90, 0.08],
                    "width_scale": 0.85,
                    "tilts_deg": [sg * 32.0, sg * 24.0, sg * 12.0],
                }
            )
            p0_b = _snap_head(sg * 0.084, head_cy - 0.052, eye_z + 0.076, 0.002)
            p1_b = _snap_head(sg * 0.098, head_cy - 0.052, eye_z + 0.012, 0.016)
            p2_b = (sg * 0.096, head_cy - 0.042, eye_z - 0.075)
            sec_list.append({"points": [p0_b, p1_b, p2_b], "radii": [0.24, 0.72, 0.08], "width_scale": 0.68})
            # Temple-bridging lock sweeping softly over upper ear root so temple never reads bald
            tp0 = _snap_head(sg * 0.086, head_cy - 0.025, eye_z + 0.068, 0.002)
            tp1 = _snap_head(sg * 0.095, head_cy - 0.010, eye_z + 0.032, 0.014)
            tp2 = _snap_head(sg * 0.102, head_cy + 0.032, eye_z - 0.025, 0.015)
            sec_list.append({"points": [tp0, tp1, tp2], "radii": [0.25, 0.85, 0.10], "width_scale": 0.76})
            # 3 overlapping center-parted bangs per side sweeping cleanly toward temples strictly ABOVE eyebrows
            for b_k, bx_s, bx_e in ((0, 0.006, 0.055), (1, 0.022, 0.078), (2, 0.045, 0.096)):
                z_bp1 = max(brow_z + 0.018 - b_k * 0.003, brow_z + 0.012, eye_z + 0.052)
                z_bp2 = max(brow_z + 0.011, eye_z + 0.040)
                bp0 = _snap_head(sg * bx_s, head_cy - 0.068, eye_z + 0.088, 0.004)
                bp1 = _snap_head(sg * (0.5 * (bx_s + bx_e)), head_cy - 0.078, z_bp1, 0.013)
                bp2 = _snap_head(sg * bx_e, head_cy - 0.062, z_bp2, 0.011)
                sec_list.append({"points": [bp0, bp1, bp2], "radii": [0.30, 0.90, 0.16], "width_scale": 0.80})

    if auto_crown_braid:
        bcfg = auto_crown_braid if isinstance(auto_crown_braid, dict) else {}
        b_out = float(bcfg.get("outward_m", 0.025))
        b_rad = float(bcfg.get("radius", 0.020))
        b_twists = float(bcfg.get("twists", 14.0))
        for strand_phase in (0.0, math.pi):
            crown_pts = []
            for k in range(13):
                u = k / 12.0  # -X right temple -> top crown -> +X left temple
                ang = math.pi * u
                weave = 0.0055 * math.sin(ang * 6.0 + strand_phase)
                bx = -math.cos(ang) * 0.095
                bz = eye_z + 0.045 + math.sin(ang) * max(0.065, head_top_z - eye_z - 0.032) + weave * 0.65
                by = head_cy - 0.028 - 0.012 * math.sin(ang) + weave * 0.75
                crown_pts.append(_snap_head(bx, by, bz, b_out))
            braid_list.append(
                {
                    "points": crown_pts,
                    "radius": b_rad,
                    "twists": b_twists,
                }
            )

    # 2. Layered directional Bezier curve hair locks with custom sculpted bevel profile & per-point radius taper
    prof_obj = _ensure_hair_bevel_profile()
    deps = bpy.context.evaluated_depsgraph_get()
    lock_meshes: list[Any] = []
    all_locks = [("Primary", l) for l in prim_list] + [("Secondary", l) for l in sec_list]
    for idx, (tier, spec) in enumerate(all_locks):
        pts = spec.get("points") or []
        if len(pts) < 2:
            continue
        radii = spec.get("radii") or [1.0 - 0.72 * (i / max(1, len(pts) - 1)) for i in range(len(pts))]
        tilts = spec.get("tilts_deg") or [0.0] * len(pts)
        bevel_scale = float(spec.get("width_scale", 1.0))

        cdata = bpy.data.curves.new(f"{name_prefix}_{tier}_{idx}_CurveData", type="CURVE")
        cdata.dimensions = "3D"
        cdata.resolution_u = 8
        cdata.bevel_mode = "OBJECT"
        cdata.bevel_object = prof_obj
        cdata.use_fill_caps = True
        sp = cdata.splines.new("BEZIER")
        sp.bezier_points.add(len(pts) - 1)
        for pi, pt in enumerate(pts):
            bp = sp.bezier_points[pi]
            bp.co = _clamp_hair_point(pt, head_top_z)
            bp.radius = max(0.08, float(radii[min(pi, len(radii) - 1)]) * bevel_scale)
            bp.tilt = math.radians(float(tilts[min(pi, len(tilts) - 1)]))
            bp.handle_left_type = "AUTO"
            bp.handle_right_type = "AUTO"

        cobj = bpy.data.objects.new(f"{name_prefix}_{tier}_{idx}_TmpCurve", cdata)
        bpy.context.scene.collection.objects.link(cobj)
        deps.update()
        eval_c = cobj.evaluated_get(deps)
        me_conv = bpy.data.meshes.new_from_object(eval_c, preserve_all_data_layers=False, depsgraph=deps)
        bpy.data.objects.remove(cobj, do_unlink=True)
        bpy.data.curves.remove(cdata)

        mobj = bpy.data.objects.new(f"{name_prefix}_{tier}_{idx}", me_conv)
        bt.link_to_collection(mobj, col)
        bt.set_smooth(mobj, True)
        bt.smart_uv_unwrap(mobj)
        lock_meshes.append(mobj)

    if lock_meshes:
        joined_locks = bt.join_objects(lock_meshes, f"{name_prefix}_LayeredLocks", collection=col)
        created_objs.append(joined_locks)

    braid_meshes: list[Any] = []
    for b_idx, bspec in enumerate(braid_list):
        pts = [_clamp_hair_point(p, head_top_z) for p in (bspec.get("points") or [])]
        if len(pts) >= 2:
            bobj = bt.build_interwoven_braid(
                f"{name_prefix}_Braid_{b_idx}",
                [(float(p.x), float(p.y), float(p.z)) for p in pts],
                radius=float(bspec.get("radius", 0.015)),
                twists=float(bspec.get("twists", 7.0)),
                collection=col,
            )
            braid_meshes.append(bobj)
    if braid_meshes:
        joined_braid = (
            bt.join_objects(braid_meshes, f"{name_prefix}_Braid_0", collection=col)
            if len(braid_meshes) > 1
            else braid_meshes[0]
        )
        created_objs.append(joined_braid)

    return {
        "created_objects": [o.name for o in created_objs],
        "scalp_cap": f"{name_prefix}_ScalpCap" if scalp_faces else None,
        "lock_count": len(all_locks),
        "braid_count": len(braid_list),
    }


def pose_hand_and_attach_prop(
    body_obj: Any,
    side: str = "L",
    *,
    finger_curl: float = 0.58,
    thumb_oppose: float = 0.45,
    prop_obj: Any | None = None,
) -> dict[str, Any]:
    """Pose hand fingers idempotently via SK_HandPose_{side} and attach a handheld prop cleanly in front of torso."""
    _require_blender()
    if body_obj.type != "MESH" or body_obj.data is None:
        raise ValueError("Expected MESH body_obj")
    side_u = side.upper()
    if side_u not in ("L", "R"):
        raise ValueError("side must be 'L' or 'R'")
    side_sign = 1.0 if side_u == "L" else -1.0

    arm_info = _get_arm_vertex_indices(body_obj)
    hand_verts = arm_info.get(f"hand_{side_u}") or set()

    mesh = body_obj.data
    if not mesh.shape_keys:
        body_obj.shape_key_add(name="Basis", from_mix=False)
    basis = mesh.shape_keys.key_blocks["Basis"]
    hsk_name = f"SK_HandPose_{side_u}"
    sk = mesh.shape_keys.key_blocks.get(hsk_name) or body_obj.shape_key_add(name=hsk_name, from_mix=False)
    for i in range(len(basis.data)):
        sk.data[i].co = basis.data[i].co.copy()
    sk.value = 0.0
    mesh.update()

    info = inspect_anatomical_regions(body_obj, assign_vertex_groups=False)
    lm = info["landmarks"]
    wrist = Vector(lm[f"wrist_{side_u}"])
    hand_c = Vector(lm[f"hand_{side_u}"])
    palm_dir = hand_c - wrist
    if palm_dir.length < 1e-4:
        palm_dir = Vector((side_sign, 0.0, -0.3))
    palm_dir.normalize()

    verts_pre, _ = _eval_mesh_world_verts(body_obj)
    mat = body_obj.matrix_world
    inv_mat = mat.inverted()

    curled_count = 0
    for i, wp in enumerate(verts_pre):
        if hand_verts and i not in hand_verts:
            continue
        rel = wp - wrist
        along = rel.dot(palm_dir)
        dist_hand = (wp - hand_c).length
        if 0.02 < along < 0.24 and dist_hand < 0.18:
            is_thumb = (wp.y < hand_c.y - 0.015) and along < 0.12
            tip_t = max(0.0, min(1.0, (along - 0.04) / 0.12))
            if is_thumb:
                delta = Vector((-side_sign * 0.018, 0.016, 0.010)) * (thumb_oppose * tip_t)
            else:
                delta = Vector((-side_sign * 0.022, -0.028, 0.015)) * (finger_curl * (tip_t ** 1.3))
            sk.data[i].co = basis.data[i].co + (inv_mat @ (wp + delta) - inv_mat @ wp)
            curled_count += 1
    sk.value = 1.0
    mesh.update()

    verts_w, _ = _eval_mesh_world_verts(body_obj)
    finger_pts = [verts_w[i] for i in hand_verts if i < len(verts_w)] if hand_verts else [
        v for v in verts_w if (v - hand_c).length < 0.09
    ]
    grip_pocket = (
        sum(finger_pts, Vector((0, 0, 0))) / len(finger_pts)
        if finger_pts
        else hand_c
    ) + Vector((-side_sign * 0.012, -0.025, 0.0))

    if prop_obj is not None:
        neck_z = float(lm["neck"][2])
        waist_z = float(lm["waist"][2])
        pverts_w, _ = _eval_mesh_world_verts(prop_obj)
        if pverts_w:
            min_p = Vector((min(v.x for v in pverts_w), min(v.y for v in pverts_w), min(v.z for v in pverts_w)))
            max_p = Vector((max(v.x for v in pverts_w), max(v.y for v in pverts_w), max(v.z for v in pverts_w)))
            cur_center = 0.5 * (min_p + max_p)
            target_center = grip_pocket + Vector((-side_sign * 0.042, -0.014, 0.005))
            # Never bury the handheld slate inside the head or torso
            target_center.y = min(target_center.y, min(grip_pocket.y - 0.008, -0.14))
            target_center.z = max(waist_z, min(neck_z - 0.03, target_center.z))
            prop_obj.location += (target_center - cur_center)

    return {
        "side": side_u,
        "curled_vertices": curled_count,
        "grip_pocket_world": [round(grip_pocket.x, 4), round(grip_pocket.y, 4), round(grip_pocket.z, 4)],
        "prop_attached": prop_obj.name if prop_obj is not None else None,
    }


def pose_arm_for_prop_hold(
    body_obj: Any,
    side: str = "L",
    *,
    shoulder_pitch_deg: float = 32.0,
    shoulder_inward_deg: float = 18.0,
    elbow_bend_deg: float = 72.0,
) -> dict[str, Any]:
    """Idempotently pose the Base Mesh arm forward and inward around shoulder/elbow via SK_ArmPose_{side}."""
    _require_blender()
    from mathutils import Quaternion

    if body_obj.type != "MESH" or body_obj.data is None:
        raise ValueError("Expected MESH body_obj")
    side_u = side.upper()
    if side_u not in ("L", "R"):
        raise ValueError("side must be 'L' or 'R'")
    side_sign = 1.0 if side_u == "L" else -1.0

    shoulder_pitch_deg = max(-10.0, min(52.0, float(shoulder_pitch_deg)))
    shoulder_inward_deg = max(-10.0, min(32.0, float(shoulder_inward_deg)))
    elbow_bend_deg = max(0.0, min(88.0, float(elbow_bend_deg)))

    arm_info = _get_arm_vertex_indices(body_obj)
    arm_verts = arm_info[f"arm_{side_u}"]
    sh = arm_info[f"sh_{side_u}"]
    el = arm_info[f"el_{side_u}"]
    wr = arm_info[f"wr_{side_u}"]

    arm_dir = el - sh
    if arm_dir.length < 1e-4:
        arm_dir = Vector((side_sign * 0.45, 0.0, -0.88))
    arm_dir.normalize()

    mesh = body_obj.data
    if not mesh.shape_keys:
        body_obj.shape_key_add(name="Basis", from_mix=False)
    basis = mesh.shape_keys.key_blocks["Basis"]
    ask_name = f"SK_ArmPose_{side_u}"
    sk = mesh.shape_keys.key_blocks.get(ask_name) or body_obj.shape_key_add(name=ask_name, from_mix=False)
    hsk = mesh.shape_keys.key_blocks.get(f"SK_HandPose_{side_u}")
    hsk_saved = hsk.value if hsk is not None else 0.0

    for i in range(len(basis.data)):
        sk.data[i].co = basis.data[i].co.copy()
    sk.value = 0.0
    if hsk is not None:
        hsk.value = 0.0
    mesh.update()

    try:
        verts_base, _ = _eval_mesh_world_verts(body_obj)
        mat = body_obj.matrix_world
        inv_mat = mat.inverted()

        q_pitch = Quaternion(Vector((-1.0, 0.0, 0.0)), math.radians(shoulder_pitch_deg))
        q_in = Quaternion(Vector((0.0, 0.0, -side_sign)), math.radians(shoulder_inward_deg))
        q_shoulder = q_in @ q_pitch

        el_rot = sh + (q_shoulder @ (el - sh))
        fore_dir = (sh + (q_shoulder @ (wr - sh))) - el_rot
        if fore_dir.length < 1e-4:
            fore_dir = arm_dir
        fore_dir.normalize()
        bend_axis = Vector((-1.0, 0.0, -0.25 * side_sign)).normalized()
        q_elbow = Quaternion(bend_axis, math.radians(elbow_bend_deg))

        moved_sh = 0
        moved_el = 0
        for i in sorted(arm_verts):
            if i >= len(verts_base):
                continue
            wp = verts_base[i]
            cur_wp = wp
            along = (wp - sh).dot(arm_dir)
            perp = ((wp - sh) - arm_dir * along).length
            if along > -0.04 and perp < 0.28 and wp.z <= sh.z + 0.08:
                t = max(0.0, min(1.0, (along + 0.03) / 0.08))
                w = t * t * (3.0 - 2.0 * t)
                if w > 1e-4:
                    cur_wp = wp.lerp(sh + (q_shoulder @ (wp - sh)), w)
                    moved_sh += 1
            along_f = (cur_wp - el_rot).dot(fore_dir)
            perp_f = ((cur_wp - el_rot) - fore_dir * along_f).length
            if along_f > -0.02 and perp_f < 0.22:
                t_f = max(0.0, min(1.0, (along_f + 0.02) / 0.07))
                w_f = t_f * t_f * (3.0 - 2.0 * t_f)
                if w_f > 1e-4:
                    cur_wp = cur_wp.lerp(el_rot + (q_elbow @ (cur_wp - el_rot)), w_f)
                    moved_el += 1
            if (cur_wp - wp).length > 1e-6:
                sk.data[i].co = basis.data[i].co + (inv_mat @ cur_wp - inv_mat @ wp)
    finally:
        sk.value = 1.0
        if hsk is not None:
            hsk.value = hsk_saved
        mesh.update()

    after_lm = inspect_anatomical_regions(body_obj, assign_vertex_groups=True)["landmarks"]
    return {
        "side": side_u,
        "shoulder_vertices_moved": moved_sh,
        "elbow_vertices_moved": moved_el,
        f"elbow_{side_u}": after_lm[f"elbow_{side_u}"],
        f"wrist_{side_u}": after_lm[f"wrist_{side_u}"],
        f"hand_{side_u}": after_lm[f"hand_{side_u}"],
    }


def audit_base_mesh_integrity(
    scene: Any,
    *,
    body_name: str = "SM_BaseBody",
    expected_height_m: float = 1.65,
    export_collection: str = "COL_Export",
) -> dict[str, Any]:
    """Verify Base Mesh scale, grounding, orbital eye Z alignment, and outlier bounds deterministically."""
    _require_blender()
    issues: list[str] = []
    col = bpy.data.collections.get(export_collection)
    body = bpy.data.objects.get(body_name)
    if body is None or body.type != "MESH":
        issues.append(f"Base mesh object {body_name!r} is missing.")
        return {"ok": False, "issues": issues}

    verts_b, _ = _eval_mesh_world_verts(body)
    if not verts_b:
        issues.append(f"Base mesh {body_name!r} has 0 vertices.")
        return {"ok": False, "issues": issues}

    bz_min = min(v.z for v in verts_b)
    bz_max = max(v.z for v in verts_b)
    bh = bz_max - bz_min
    if not (1.35 <= bh <= 1.95):
        issues.append(f"{body_name} height {bh:.3f}m out of valid range [1.35, 1.95] (never rescale SM_BaseBody!).")
    if not (-0.03 <= bz_min <= 0.05):
        issues.append(f"{body_name} min_z={bz_min:.3f}m is ungrounded (expected ~0.0).")

    # Check companion eyes stay seated in orbital sockets (against both head band and original eye Z)
    head_band_lo = bz_max - 0.30
    head_band_hi = bz_max - 0.06
    orig_l_raw = body.get("_bmo_eye_L_orig")
    orig_eye_z = None
    if orig_l_raw:
        try:
            orig_eye_z = float((json.loads(orig_l_raw) if isinstance(orig_l_raw, str) else orig_l_raw)[2])
        except Exception:
            orig_eye_z = None

    for ename in (f"{body_name}_Eye_L", f"{body_name}_Eye_R"):
        eobj = bpy.data.objects.get(ename)
        if eobj is not None and eobj.type == "MESH":
            if len(eobj.data.materials) > 1:
                issues.append(
                    f"{ename} uses {len(eobj.data.materials)} material slots (must use a single cohesive eye shader via bmo.style_face_features(), never per-polygon multi-material checkerboard splits!)."
                )
            everts, _ = _eval_mesh_world_verts(eobj)
            if everts:
                ez_mid = 0.5 * (min(v.z for v in everts) + max(v.z for v in everts))
                if not (head_band_lo <= ez_mid <= head_band_hi):
                    issues.append(
                        f"{ename} dropped out of head sockets (z_mid={ez_mid:.3f}m, expected [{head_band_lo:.2f}, {head_band_hi:.2f}])."
                    )
                elif orig_eye_z is not None and abs(ez_mid - orig_eye_z) > 0.055:
                    issues.append(
                        f"{ename} drifted vertically from orbital socket (z_mid={ez_mid:.3f}m vs orig={orig_eye_z:.3f}m)."
                    )

    # Check COL_Export for studio object leaks, extreme spikes, chest-lips, eye-occluding hair cards, or floor debris
    eye_ref_y = None
    eye_ref_zs: list[float] = []
    for ename in (f"{body_name}_Eye_L", f"{body_name}_Eye_R"):
        eobj = bpy.data.objects.get(ename)
        if eobj is not None and eobj.type == "MESH":
            everts, _ = _eval_mesh_world_verts(eobj)
            if everts:
                eye_ref_y = min(v.y for v in everts) if eye_ref_y is None else min(eye_ref_y, min(v.y for v in everts))
                eye_ref_zs.append(0.5 * (min(v.z for v in everts) + max(v.z for v in everts)))
    eye_ref_z = (sum(eye_ref_zs) / len(eye_ref_zs)) if eye_ref_zs else orig_eye_z

    splits_body = _find_head_shoulder_splits(verts_b, bz_min, bh)
    body_neck_z = splits_body["neck_z"]
    body_waist_z = splits_body["waist_z"]

    objs = list(col.all_objects) if col else list(scene.objects)
    deps = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        if o.type != "MESH" or o.hide_render:
            continue
        lname = o.name.lower()
        if (
            o.name.startswith("SM_Studio_")
            or getattr(o, "is_shadow_catcher", False)
            or any(tok in lname for tok in ("backdrop", "studio_floor", "studio_wall", "cyclorama", "bg_plane"))
        ):
            issues.append(f"Studio/backdrop object {o.name!r} must NOT be in {export_collection}.")
            continue
        if any(o.name == p or o.name.startswith(p + ".") for p in ("Cube", "Cylinder", "Sphere", "Plane", "Torus", "Cone", "Icosphere")):
            issues.append(f"Unnamed default primitive {o.name!r} must NOT remain in {export_collection}; use proper SM_* objects or painted textures.")
        eo = o.evaluated_get(deps)
        corners = [eo.matrix_world @ Vector(c) for c in eo.bound_box]
        zs = [c.z for c in corners]
        xs = [c.x for c in corners]
        ys = [c.y for c in corners]
        oz_min, oz_max = min(zs), max(zs)
        ox_span = max(xs) - min(xs)
        oy_span = max(ys) - min(ys)
        cx_o = 0.5 * (min(xs) + max(xs))
        cy_o = 0.5 * (min(ys) + max(ys))
        cz_o = 0.5 * (oz_min + oz_max)
        if oz_max > bz_max + 0.35 or oz_max - oz_min > 2.00 or ox_span > 1.75 or oy_span > 1.75:
            issues.append(f"Mesh {o.name!r} has extreme spike/extent bounds z=[{oz_min:.2f}..{oz_max:.2f}].")
        if oz_min < -0.03:
            issues.append(f"Mesh {o.name!r} extends below ground plane (min_z={oz_min:.2f}m).")
        if ("mouth" in lname or "lip" in lname) and cz_o < bz_max - 0.35:
            issues.append(f"Facial lip/mouth mesh {o.name!r} misplaced below head (z={cz_o:.3f}m).")
        if any(k in lname for k in ("hand_l", "hand_r")) and len(o.data.vertices) < 250:
            issues.append(f"Low-poly primitive replacement hand {o.name!r} (verts={len(o.data.vertices)} < 250); keep SM_BaseBody articulated hands.")
        if "skirt" in lname and (oy_span > 0.60 or ox_span > 0.72):
            issues.append(f"Skirt {o.name!r} bounds bloated (x={ox_span:.2f}m, y={oy_span:.2f}m); check arm exclusion.")
        if any(k in lname for k in ("prop", "slate", "tablet")):
            em_p = eo.to_mesh()
            try:
                prop_eval_verts = len(em_p.vertices)
            finally:
                eo.to_mesh_clear()
            if prop_eval_verts < 24:
                issues.append(f"Handheld prop {o.name!r} is a raw low-poly box (verts={prop_eval_verts} < 24); use bt.create_beveled_panel.")
            in_head = body_neck_z <= cz_o <= bz_max and abs(cx_o) < 0.09 and cy_o > -0.10
            in_torso = body_waist_z <= cz_o <= body_neck_z and abs(cx_o) < 0.09 and cy_o > -0.08
            if in_head or in_torso:
                issues.append(f"Handheld prop {o.name!r} is buried inside head/torso at ({cx_o:.2f}, {cy_o:.2f}, {cz_o:.2f}).")
        if any(k in lname for k in ("bodice", "tunic", "skirt")) and len(o.data.materials) > 1:
            issues.append(f"Garment {o.name!r} uses {len(o.data.materials)} material slots (never paint jagged per-polygon cutouts onto tunic/skirt!).")
        if eye_ref_z is not None and eye_ref_y is not None and any(tok in lname for tok in ("hair", "mane", "card")):
            em_eval = eo.to_mesh()
            try:
                mw_o = eo.matrix_world
                occ = 0
                found_occ = False
                for poly in em_eval.polygons:
                    p_pts = [mw_o @ em_eval.vertices[vi].co for vi in poly.vertices]
                    samples = list(p_pts) + [mw_o @ poly.center]
                    for si in range(len(p_pts)):
                        a, b = p_pts[si], p_pts[(si + 1) % len(p_pts)]
                        samples.append(a.lerp(b, 0.25))
                        samples.append(a.lerp(b, 0.50))
                        samples.append(a.lerp(b, 0.75))
                    for wp in samples:
                        if abs(wp.x) <= 0.075 and (eye_ref_z - 0.025) <= wp.z <= (eye_ref_z + 0.020) and wp.y < (eye_ref_y - 0.015):
                            occ += 1
                            if occ >= 4:
                                issues.append(f"Hair mesh {o.name!r} occludes front eyes (geometry crosses front eye box).")
                                found_occ = True
                                break
                    if found_occ:
                        break
            finally:
                eo.to_mesh_clear()

    return {"ok": len(issues) == 0, "issues": issues, "body_height_m": round(bh, 4), "body_min_z_m": round(bz_min, 4)}
