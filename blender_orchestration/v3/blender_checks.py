"""Blender-side measurement utilities executed by the harness (QA only; never creates asset geometry).

Imported inside Blender. Objects are identified through the naming contract every work order
states: export meshes are named ``SM_<Region>_<Part>`` (e.g. ``SM_Head``, ``SM_Eye_L``,
``SM_Ear_R``, ``SM_Hair_Bangs``).
"""

from __future__ import annotations

import hashlib
import math
import re
import struct
from statistics import median
from typing import Any

from ..blender_toolkit import evaluated_world_vertices as _world_verts

try:  # pragma: no cover - only available inside Blender
    import bpy
    import bmesh
    from mathutils import Matrix, Vector
    from mathutils.bvhtree import BVHTree
except Exception:  # pragma: no cover
    bpy = None

DEFAULT_PRIMITIVE_RE = re.compile(r"^(Cube|Sphere|UVSphere|Icosphere|Cylinder|Cone|Torus|Plane|Circle|Suzanne|Mesh)(\.\d{3})?$")
DUP_SUFFIX_RE = re.compile(r"\.\d{3}$")


def _export_meshes(scene: Any, collection: str = "COL_Export") -> list[Any]:
    col = bpy.data.collections.get(collection)
    if col is None:
        return []
    return [o for o in col.all_objects if o.type == "MESH" and o.name in scene.objects]


def _bvh(obj: Any) -> Any:
    deps = bpy.context.evaluated_depsgraph_get()
    ev = obj.evaluated_get(deps)
    mesh = ev.to_mesh()
    try:
        mw = obj.matrix_world
        verts = [mw @ v.co for v in mesh.vertices]
        polys = [tuple(p.vertices) for p in mesh.polygons]
        return BVHTree.FromPolygons(verts, polys) if polys else None
    finally:
        ev.to_mesh_clear()


def _evaluated_surface(obj, depsgraph):
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        return (
            [evaluated.matrix_world @ vertex.co for vertex in mesh.vertices],
            [tuple(edge.vertices) for edge in mesh.edges],
            [tuple(triangle.vertices) for triangle in mesh.loop_triangles],
        )
    finally:
        evaluated.to_mesh_clear()


def _attachment_samples(vertices, edges, triangles):
    """Label connected islands and sample vertices, edge midpoints and face interiors."""
    parents = list(range(len(vertices)))

    def root(index):
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    for a, b in edges:
        parents[root(b)] = root(a)
    for index, point in enumerate(vertices):
        yield root(index), point
    for a, b in edges:
        yield root(a), (vertices[a] + vertices[b]) / 2
    for a, b, c in triangles:
        yield root(a), (vertices[a] + vertices[b] + vertices[c]) / 3


def attachment_report(scene, pairs):
    """Measure declared joins on evaluated world surfaces inside optional world-space bounds.

    Only islands with samples inside the declared join are expected to attach there.
    Support normals define local inside/outside. Penetration allowance can accommodate
    a buried seam. Triangle intersections are evidence for inspection, regardless of allowance.
    """
    depsgraph = bpy.context.evaluated_depsgraph_get()
    surfaces = {}
    result = []
    for pair in pairs:
        subject, support = (scene.objects.get(pair[key]) for key in ('subject', 'support'))
        report = dict(pair)
        if any(obj is None or obj.type != 'MESH' for obj in (subject, support)):
            result.append(report | {'status': 'MISSING_SURFACE'})
            continue
        for obj in (subject, support):
            if obj.name not in surfaces:
                vertices, edges, triangles = _evaluated_surface(obj, depsgraph)
                tree = BVHTree.FromPolygons(vertices, triangles, all_triangles=True) if triangles else None
                surfaces[obj.name] = vertices, edges, triangles, tree
        vertices, edges, triangles, subject_tree = surfaces[subject.name]
        support_tree = surfaces[support.name][-1]
        if subject_tree is None or support_tree is None:
            result.append(report | {'status': 'EMPTY_SURFACE'})
            continue
        bounds = pair.get('bounds')

        def in_scope(point):
            return bounds is None or all(lo <= value <= hi for value, lo, hi in zip(point, *bounds))

        components = {}
        for island, point in _attachment_samples(vertices, edges, triangles):
            distances = components.setdefault(island, [])
            if not in_scope(point):
                continue
            nearest, normal, _, distance = support_tree.find_nearest(point)
            signed_distance = distance if (point - nearest).dot(normal) >= 0 else -distance
            distances.append(signed_distance)

        clearance = pair['clearance_m']
        penetration = pair['penetration_m']
        islands = []
        for distances in components.values():
            if not distances:
                islands.append({'status': 'OUTSIDE_JOIN', 'samples': 0})
                continue
            gap = max(distances)
            depth = max(0.0, -min(distances))
            contacts = sum(-penetration <= d <= clearance for d in distances)
            islands.append({
                'status': 'SAMPLED',
                'samples': len(distances),
                'within_tolerance': contacts,
                'unattached': contacts == 0 and min(distances) > clearance,
                'gap_samples': sum(d > clearance for d in distances),
                'penetration_samples': sum(d < -penetration for d in distances),
                'max_gap_m': round(max(0.0, gap), 6),
                'max_penetration_m': round(depth, 6),
            })
        triangle_pairs = sum(
            in_scope(sum((vertices[i] for i in triangles[index]), Vector((0, 0, 0))) / 3)
            for index, _ in subject_tree.overlap(support_tree)
        )
        result.append(report | {
            'status': 'MEASURED' if any(i['samples'] for i in islands) else 'NO_JOIN_SAMPLES',
            'subject_world_bounds': _bbox(vertices),
            'islands': islands,
            'intersecting_triangle_pairs': triangle_pairs,
        })
    return result


def snapshot(scene: Any) -> dict[str, Any]:
    meshes = _export_meshes(scene)
    tris = {obj.name: sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons) for obj in meshes}
    return {"objects": sorted(o.name for o in scene.objects), "export_meshes": sorted(o.name for o in meshes),
            "export_triangles_base": sum(tris.values()), "export_triangles_base_by_mesh": tris}


def _hash_mesh_geometry(digest, mesh: Any) -> None:
    digest.update(struct.pack('<III', len(mesh.vertices), len(mesh.edges), len(mesh.polygons)))
    for vertex in mesh.vertices:
        digest.update(struct.pack('<3f', *vertex.co))
    for edge in mesh.edges:
        digest.update(struct.pack('<2I', *edge.vertices))
    for face in mesh.polygons:
        digest.update(struct.pack(f'<{len(face.vertices) + 1}I', len(face.vertices), *face.vertices))


def _hash_evaluated_geometry(digest, obj: Any, depsgraph: Any) -> None:
    evaluated = obj.evaluated_get(depsgraph)
    mesh = evaluated.to_mesh()
    try:
        digest.update(repr([round(x, 7) for row in evaluated.matrix_world for x in row]).encode())
        _hash_mesh_geometry(digest, mesh)
    finally:
        evaluated.to_mesh_clear()


def evaluated_mesh_fingerprint(obj: Any) -> str:
    """Hash evaluated coordinates, connectivity and transform independently of the source mesh."""
    bpy.context.view_layer.update()
    digest = hashlib.sha256()
    _hash_evaluated_geometry(digest, obj, bpy.context.evaluated_depsgraph_get())
    return digest.hexdigest()


def scene_fingerprint(scene: Any, only=None, *, include_evaluated: bool = False) -> str:
    """Hash source mesh state and optionally the active dependency graph's evaluated geometry."""
    bpy.context.view_layer.update()
    depsgraph = bpy.context.evaluated_depsgraph_get() if include_evaluated else None
    digest = hashlib.sha256()
    for obj in sorted(scene.objects, key=lambda o: o.name):
        if only is not None and obj.name not in only:
            continue
        if any(c.name == 'COL_Studio' for c in obj.users_collection):
            continue
        digest.update(repr((obj.name, obj.type, obj.parent.name if obj.parent else None,
                            obj.hide_render, sorted(c.name for c in obj.users_collection),
                            [round(x, 7) for row in obj.matrix_world for x in row])).encode())
        if obj.type != 'MESH':
            continue
        mesh = obj.data
        _hash_mesh_geometry(digest, mesh)
        if mesh.shape_keys:
            for key in mesh.shape_keys.key_blocks:
                digest.update(repr((key.name, round(key.value, 7))).encode())
                for v in key.data:
                    digest.update(struct.pack('<3f', *v.co))
        if depsgraph is not None:
            _hash_evaluated_geometry(digest, obj, depsgraph)
    return digest.hexdigest()


def check_world_boxes(boxes, *, height, previous_height=None):
    """Check finite, grounded, meter-scale geometry and isolated bounds clusters."""
    if not boxes:
        return {'ok': False, 'problems': ['No visible export meshes'], 'height_m': None}
    low = [min(box[0][i] for box in boxes.values()) for i in range(3)]
    high = [max(box[1][i] for box in boxes.values()) for i in range(3)]
    span = [high[i] - low[i] for i in range(3)]
    problems = []
    for name, (a, b) in boxes.items():
        if any(not math.isfinite(t) for t in [*a, *b]):
            problems.append(f'{name} has non-finite world coordinates')
        elif max(abs(t) for t in (a[0], b[0], a[1], b[1])) > 1.25 * height or a[2] < -.12 * height or b[2] > 1.25 * height:
            problems.append(f'{name} out of world bounds: {a} to {b}')
    if not .75 * height <= span[2] <= 1.22 * height or abs(low[2]) > .10 * height:
        problems.append(f'Unnormalized assembly: height {span[2]:.3f} m, floor {low[2]:.3f} m; target {height:.3f} m')
    if previous_height and abs(span[2] - previous_height) > .18 * height:
        problems.append(f'Unexpected height change: {previous_height:.3f} to {span[2]:.3f} m')
    if not problems:
        def near(a, b):
            return sum(max(0, a[0][i]-b[1][i], b[0][i]-a[1][i]) ** 2 for i in range(3)) <= (.045 * height) ** 2
        anchor = max(boxes, key=lambda n: boxes[n][1][2] - boxes[n][0][2])
        unseen = set(boxes) - {anchor}
        todo = [anchor]
        while todo:
            neighbors = {n for n in unseen if near(boxes[todo[-1]], boxes[n])}
            todo.pop()
            todo.extend(neighbors)
            unseen -= neighbors
        if unseen:
            problems.append('Detached mesh bounds: ' + ', '.join(sorted(unseen)[:12]))
    return {'ok': not problems, 'problems': problems, 'height_m': round(span[2], 5), 'bounds': [low, high]}


def world_health(scene, height, previous_height=None):
    bpy.context.view_layer.update()
    boxes, problems = {}, []
    for obj in _export_meshes(scene):
        if obj.hide_render:
            continue
        matrix = obj.matrix_world
        scales = matrix.to_scale()
        if (not all(math.isfinite(x) for row in matrix for x in row)
                or min(scales) < 1e-6 or max(scales) > 1000 or matrix.to_3x3().determinant() <= 0):
            problems.append(f'{obj.name}: invalid world transform')
            continue
        verts = _world_verts(obj)
        if not verts or not obj.data.polygons or any(not math.isfinite(x) for v in verts for x in v):
            problems.append(f'{obj.name}: empty mesh or non-finite evaluated coordinates')
            continue
        boxes[obj.name] = tuple([round(x, 5) for x in b] for b in _bbox(verts))
    result = check_world_boxes(boxes, height=height, previous_height=previous_height)
    result['problems'].extend(problems)
    result['ok'] = not result['problems']
    return result


def topology_defects(scene):
    """Raw connectivity defects; open garment boundaries are not defects by themselves."""
    defects = {}
    for obj in _export_meshes(scene):
        bm = bmesh.new()
        try:
            bm.from_mesh(obj.data)
            defects[obj.name] = {
                'non_manifold': sum(not e.is_manifold and not e.is_boundary and not e.is_wire for e in bm.edges),
                'inconsistent_winding': sum(e.is_manifold and not e.is_contiguous for e in bm.edges),
                'zero_area_faces': sum(face.calc_area() < 1e-12 for face in bm.faces),
            }
        finally:
            bm.free()
    return defects


def topology_regressions(previous, current):
    return [f'{name} {metric}: {previous[name][metric]} → {count}' for name, metrics in current.items()
            if name in previous for metric, count in metrics.items() if count > previous[name][metric]]


def check_head_height(head, target_height):
    if not head.get('found') or head.get('source') == 'top_slice':
        return ['No separately measurable head or continuous-body head group']
    ratio = head['height'] / target_height
    if not .08 <= ratio <= .32:
        return [f'Head region spans {head["height"]:.3f} m ({ratio:.1%} of target height); inspect the head mesh or vertex group']
    return []


def geometry_guard(scene: Any, before: dict[str, Any], *, max_new_objects: int = 40, max_export_meshes: int = 90,
                   max_triangles: int = 220000) -> dict[str, Any]:
    """Detect accumulation after a producer script. Returns problems (fatal) and warnings."""
    after = snapshot(scene)
    new = sorted(set(after["objects"]) - set(before["objects"]))
    problems: list[str] = []
    warnings: list[str] = []
    dups = [n for n in new if DUP_SUFFIX_RE.search(n)]
    if dups:
        problems.append(f"duplicate objects created {dups[:8]} - delete the old object before rebuilding it")
    prims = [n for n in after["export_meshes"] if DEFAULT_PRIMITIVE_RE.match(n)]
    if prims:
        problems.append(f"unnamed default primitives in COL_Export {prims[:8]} - name every mesh SM_<Region>_<Part>")
    if len(new) > max_new_objects:
        problems.append(f"{len(new)} new objects in one script (limit {max_new_objects}) - join repeated details")
    if len(after["export_meshes"]) > max_export_meshes:
        problems.append(f"{len(after['export_meshes'])} export meshes (limit {max_export_meshes})")
    if after["export_triangles_base"] > max_triangles:
        problems.append(f"{after['export_triangles_base']} base triangles (limit {max_triangles})")
    bad_names = [n for n in after["export_meshes"] if not n.startswith("SM_")]
    if bad_names:
        warnings.append(f"meshes not following SM_<Region>_<Part>: {bad_names[:8]}")
    return {"ok": not problems, "problems": problems, "warnings": warnings, "new_objects": new[:60],
            "removed_objects": sorted(set(before["objects"]) - set(after["objects"]))[:60],
            "export_mesh_count": len(after["export_meshes"]), "export_triangles_base": after["export_triangles_base"]}


def relink_stray_meshes(scene: Any, before: dict[str, Any]) -> list[str]:
    """New meshes created outside COL_Export are linked into it so they are audited and exported."""
    col = bpy.data.collections.get("COL_Export")
    moved = []
    if col is None:
        return moved
    managed = {c.name for c in (bpy.data.collections.get("COL_Studio"), bpy.data.collections.get("COL_Rig"), col) if c}
    for name in sorted(set(o.name for o in scene.objects) - set(before["objects"])):
        o = scene.objects.get(name)
        if o is None or o.type != "MESH" or o.name.startswith("SM_Studio"):
            continue
        if not any(c.name in managed for c in o.users_collection):
            col.objects.link(o)
            moved.append(o.name)
    return moved


def _find(meshes: list[Any], *tokens: str) -> list[Any]:
    out = []
    for o in meshes:
        low = o.name.lower()
        if any(t in low for t in tokens):
            out.append(o)
    return out


def _bbox(verts: list[Any]) -> tuple[list[float], list[float]]:
    return ([min(v[i] for v in verts) for i in range(3)], [max(v[i] for v in verts) for i in range(3)])


def _head_group(obj: Any) -> tuple[list[Any], str]:
    for name in ('ANAT_Head', 'Head'):
        group = obj.vertex_groups.get(name)
        if group is not None:
            points = _world_verts(obj, group.index)
            if points:
                return points, f'{obj.name}/{name}'
    return [], ''


def _base_head(meshes: list[Any]) -> tuple[Any, list[Any], str]:
    bodies = sorted((o for o in meshes if o.name == 'SM_BaseBody' or o.name.startswith('SM_Body')),
                    key=lambda obj: obj.name != 'SM_BaseBody')
    for body in bodies:
        points, source = _head_group(body)
        if points:
            return body, points, source
    return None, [], ''


def head_region(scene: Any) -> dict[str, Any]:
    """Use a separate head mesh, the continuous body's landmark group, or a framing fallback."""
    meshes = _export_meshes(scene)
    heads = [o for o in meshes if o.name.lower().startswith("sm_head")]
    verts: list[Any] = []
    source = "SM_Head"
    for obj in heads:
        points, group_source = _head_group(obj)
        verts.extend(points or _world_verts(obj))
        if len(heads) == 1 and group_source:
            source = group_source
    if not verts:
        _, verts, source = _base_head(meshes)
    if not verts:
        source = "top_slice"
        allv: list[Any] = []
        for o in meshes:
            allv.extend(_world_verts(o))
        if not allv:
            return {"found": False}
        zmax = max(v.z for v in allv)
        zmin = min(v.z for v in allv)
        cut = zmax - 0.13 * (zmax - zmin)
        verts = [v for v in allv if v.z >= cut]
    mn, mx = _bbox(verts)
    return {"found": True, "source": source, "min": mn, "max": mx,
            "center": [(mn[i] + mx[i]) / 2 for i in range(3)], "height": mx[2] - mn[2]}


def face_focus_boxes(scene: Any) -> dict[str, dict[str, Any]]:
    hr = head_region(scene)
    if not hr.get("found"):
        return {}
    c = hr["center"]
    h = max(hr["height"], 0.12)
    target = (c[0], c[1], c[2] - 0.05 * h)
    d = h * 4.2
    return {
        "face_front": {"target": target, "offset": (0.0, -d, 0.02 * h), "lens": 85.0},
        "face_three_quarter": {"target": target, "offset": (d * 0.66, -d * 0.74, 0.04 * h), "lens": 85.0},
        "face_side": {"target": target, "offset": (d, 0.0, 0.02 * h), "lens": 85.0},
    }


def _orbital_probe(head_tree, eye, eye_bounds, head_front_y, head_mid_y):
    """Measure anterior eye occlusion and sample the skin around the projected globe."""
    mn, mx = eye_bounds
    x, z = (mn[0] + mx[0]) / 2, (mn[2] + mx[2]) / 2
    rx, rz = (mx[0] - mn[0]) / 2, (mx[2] - mn[2]) / 2
    y = min(mn[1], head_front_y) - .02
    front = Vector((0, 1, 0))
    eye_tree = _bvh(eye)
    if head_tree is None or eye_tree is None:
        return {'head_surface_y': None, 'rim_surface_y': None, 'eye_samples': 0, 'occluded_samples': 0}

    def anterior(px, pz):
        hit, *_ = head_tree.ray_cast(Vector((px, y, pz)), front, head_mid_y - y)
        return hit.y if hit is not None else None

    total = occluded = 0
    for dx in (-.4, 0.0, .4):
        for dz in (-.4, 0.0, .4):
            px, pz = x + rx * dx, z + rz * dz
            eye_hit, *_ = eye_tree.ray_cast(Vector((px, y, pz)), front)
            if eye_hit is None:
                continue
            total += 1
            surface = anterior(px, pz)
            occluded += surface is not None and eye_hit.y > surface + .004
    angles = [math.tau * i / 12 for i in range(12)]
    rim = [anterior(x + 1.1 * rx * math.cos(a), z + 1.1 * rz * math.sin(a)) for a in angles]
    rim = [surface for surface in rim if surface is not None]
    return {'head_surface_y': anterior(x, z), 'rim_surface_y': median(rim) if len(rim) >= 6 else None,
            'eye_samples': total, 'occluded_samples': occluded}


def face_report(scene: Any) -> dict[str, Any]:
    """Automated facial-placement findings: reversed face, embedded/protruding/floating parts."""
    meshes = [obj for obj in _export_meshes(scene) if not obj.hide_render]
    heads = [o for o in meshes if o.name.lower().startswith("sm_head")]
    findings: list[dict[str, Any]] = []
    if heads:
        head = heads[0]
        hv = _head_group(head)[0] or _world_verts(head)
    else:
        head, hv, _ = _base_head(meshes)
    if not hv:
        return {"checked": False, "reason": "no standalone head mesh or designated head vertex group", "findings": findings}
    tree = _bvh(head)
    hmn, hmx = _bbox(hv)
    hc = [(hmn[i] + hmx[i]) / 2 for i in range(3)]
    eyes = [o for o in _find(meshes, "eye") if not any(t in o.name.lower() for t in ("brow", "lash", "lid"))]
    eye_info = []
    for e in eyes:
        ev = _world_verts(e)
        if not ev:
            continue
        mn, mx = _bbox(ev)
        ctr = [(mn[i] + mx[i]) / 2 for i in range(3)]
        probe = _orbital_probe(tree, e, (mn, mx), hmn[1], hc[1])
        rim_y = probe['rim_surface_y']
        eye_info.append({"name": e.name, "center": [round(x, 4) for x in ctr], "front_y": round(mn[1], 4),
                         **{key: round(value, 4) if isinstance(value, float) else value for key, value in probe.items()}})
        if ctr[1] > hc[1]:
            findings.append({"code": "REVERSED_FACE", "object": e.name, "severity": "CRITICAL",
                             "detail": f"eye centre y={ctr[1]:.3f} is behind head centre y={hc[1]:.3f}; front is -Y"})
        if ctr[2] < hmn[2] - 0.02 or ctr[2] > hmx[2] + 0.02:
            findings.append({"code": "EMBEDDED_EYE", "object": e.name, "severity": "CRITICAL",
                             "detail": f"eye centre z={ctr[2]:.3f} lies outside head z=[{hmn[2]:.3f}, {hmx[2]:.3f}]"})
        samples = probe['eye_samples']
        if samples and probe['occluded_samples'] == samples:
            findings.append({"code": "EMBEDDED_EYE", "object": e.name, "severity": "MAJOR",
                             "detail": f"anterior skin occludes all {samples} sampled eye points"})
        elif rim_y is not None and mn[1] < rim_y - .015:
            findings.append({"code": "PROTRUDING_EYE", "object": e.name, "severity": "MAJOR",
                             "detail": f"eye front lies {rim_y - mn[1]:.3f} m ahead of the estimated orbital rim"})
    if len(eye_info) >= 2:
        xs = sorted(eye_info, key=lambda i: i["center"][0])
        l, r = xs[0]["center"], xs[-1]["center"]
        if abs(l[0] + r[0] - 2 * hc[0]) > 0.012 or abs(l[2] - r[2]) > 0.008:
            findings.append({"code": "ASYMMETRIC_EYES", "object": "eyes", "severity": "MINOR",
                             "detail": f"eye centres {l} / {r} not mirrored about x={hc[0]:.3f}"})
    for part in _find(meshes, "eye", "ear", "nose", "brow", "lash", "lid", "mouth", "lip"):
        if part == head or part in heads or tree is None:
            continue
        pv = _world_verts(part)
        if not pv:
            continue
        step = max(1, len(pv) // 400)
        distances = (tree.find_nearest(v)[3] for v in pv[::step])
        dmin = min((distance for distance in distances if distance is not None), default=float('inf'))
        if dmin > 0.006:
            findings.append({"code": "FLOATING_FACIAL_PART", "object": part.name, "severity": "MAJOR",
                             "detail": f"closest point is {dmin:.3f} m from the head surface"})
    return {"checked": True, "head": head.name, "head_bounds": [hmn, hmx], "eyes": eye_info, "findings": findings}


def proportion_report(scene: Any) -> dict[str, Any]:
    meshes = _export_meshes(scene)
    allv: list[Any] = []
    for o in meshes:
        allv.extend(_world_verts(o))
    if not allv:
        return {"measured": False}
    mn, mx = _bbox(allv)
    hr = head_region(scene)
    total = mx[2] - mn[2]
    out = {"measured": True, "height_m": round(total, 4), "min_z": round(mn[2], 4),
           "width_m": round(mx[0] - mn[0], 4), "depth_m": round(mx[1] - mn[1], 4)}
    if hr.get("found") and hr["source"] == "SM_Head" and hr["height"] > 0:
        out["head_height_m"] = round(hr["height"], 4)
        out["heads_tall"] = round(total / hr["height"], 2)
    elif hr.get('found') and hr['source'].endswith(('/ANAT_Head', '/Head')) and hr['height'] > 0:
        out['head_measurement_source'] = hr['source']
        out['estimated_head_height_m'] = round(hr['height'], 4)
        out['estimated_heads_tall'] = round(total / hr['height'], 2)
    return out


def character_export_inventory(objects: Any) -> dict[str, Any]:
    """Collect comparable facts from source meshes or a just-reimported GLB scene."""
    meshes = [o for o in objects if o.type == 'MESH' and not o.hide_render]
    verts = [v for o in meshes for v in _world_verts(o)]
    height = (max(v.z for v in verts) - min(v.z for v in verts)) if verts else 0.0
    materials = {m for o in meshes for m in o.data.materials if m}
    textures = {n.image for m in materials if m.use_nodes and m.node_tree for n in m.node_tree.nodes
                if n.type == 'TEX_IMAGE' and n.image}
    # Imported GLB images may have a packed payload but no decoded buffer until Blender reads the size.
    missing_images = sorted(image.name for image in textures if not all(image.size) or not image.has_data)
    rigs = [o for o in objects if o.type == 'ARMATURE' and len(o.data.bones)]
    actions = set()
    for rig in rigs:
        anim = rig.animation_data
        if anim:
            if anim.action:
                actions.add(anim.action.name)
            actions.update(s.action.name for t in anim.nla_tracks for s in t.strips if s.action)
    return {'mesh_count': len(meshes), 'height_m': height, 'material_count': len(materials),
            'unmaterialed_meshes': [o.name for o in meshes if not any(o.data.materials)],
            'texture_count': len(textures), 'missing_images': missing_images,
            'rig_count': len(rigs), 'skins': sum(any(m.type == 'ARMATURE' and m.object in rigs for m in o.modifiers)
                                                for o in meshes), 'actions': sorted(actions)}


def compare_character_export(source: dict[str, Any], imported: dict[str, Any], mode: str) -> dict[str, Any]:
    import re

    source_actions = {re.sub(r'\.\d{3}$', '', name) for name in source['actions']}
    imported_actions = {re.sub(r'\.\d{3}$', '', name) for name in imported['actions']}
    required_actions = {'ACT_Idle', 'ACT_Walk', 'ACT_Run'}
    checks = {
        'mesh': imported['mesh_count'] >= source['mesh_count'] > 0,
        'scale': source['height_m'] > 0 and abs(imported['height_m'] - source['height_m']) <= 0.05 * source['height_m'],
        'materials': imported['material_count'] > 0 and not imported['unmaterialed_meshes'],
        'textures': imported['texture_count'] >= source['texture_count'] and not imported['missing_images'],
        'rig': mode == 'static' or (source['rig_count'] == imported['rig_count'] == 1
                                    and imported['skins'] >= source['skins'] > 0),
        'animations': mode != 'animated' or required_actions <= source_actions <= imported_actions,
    }
    return {'valid': all(checks.values()), 'checks': checks, 'source': source, 'reimported': imported}


def motion_review(scene: Any, directory: str, *, animation: bool, samples: int) -> dict[str, Any]:
    from .. import blender_toolkit as bt

    rigs = [o for o in scene.objects if o.type == 'ARMATURE']
    if len(rigs) != 1 or not rigs[0].data.bones:
        return {'ok': False, 'reason': 'Expected one non-empty armature'}
    rig = rigs[0]
    deform = {b.name for b in rig.data.bones if b.use_deform}
    for obj in _export_meshes(scene):
        if obj.hide_render or obj.parent == rig and obj.parent_type == 'BONE':
            continue
        groups = {g.index for g in obj.vertex_groups if g.name in deform}
        if (not any(m.type == 'ARMATURE' and m.object == rig for m in obj.modifiers)
                or any(not any(g.group in groups and g.weight > 0 for g in v.groups) for v in obj.data.vertices)):
            return {'ok': False, 'reason': f'Unbound mesh or unweighted vertices: {obj.name}'}
    renders = []

    def capture(label):
        items = bt.render_standard_views(scene, directory, label, views=['three_quarter'], res=(360, 450),
                                         samples=samples, use_gpu=True)['renders']
        renders.extend([item | {'view': label} for item in items])

    if animation:
        anim = rig.animation_data_create()
        actions = []
        for name in ('ACT_Idle', 'ACT_Walk', 'ACT_Run'):
            action = bpy.data.actions.get(name)
            if not action or not action.slots or action.frame_range[1] <= action.frame_range[0]:
                return {'ok': False, 'reason': f'Missing keyed action: {name}'}
            actions.append(action)
        original_action, original_slot, use_nla = anim.action, anim.action_slot, anim.use_nla
        original_pose = rig.data.pose_position
        frame, subframe = scene.frame_current, scene.frame_subframe
        try:
            rig.data.pose_position = 'POSE'
            anim.use_nla = False
            for action in actions:
                anim.action = action
                anim.action_slot = action.slots[0]
                low, high = action.frame_range
                for i, fraction in enumerate((0, .25, .5, 1)):
                    scene.frame_set(round(low + fraction * (high - low)))
                    capture(f'{action.name}_{i}')
        finally:
            anim.action = original_action
            if original_action is not None:
                anim.action_slot = original_slot
            anim.use_nla = use_nla
            rig.data.pose_position = original_pose
            scene.frame_set(frame, subframe=subframe)
    else:
        rig.data.pose_position = 'POSE'
        if not any(b.matrix_basis != Matrix.Identity(4) for b in rig.pose.bones):
            return {'ok': False, 'reason': 'Missing non-neutral deformation test pose'}
        capture('posed')
        rig.data.pose_position = 'REST'
        capture('rest')
    return {'ok': True, 'renders': renders}
