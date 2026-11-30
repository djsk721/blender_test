"""Compact production work orders.

Rules for this module (enforced by tests): it contains no asset-specific modeling values. No
colours, coordinates, object dimensions, character names or prop designs are written here; those
come from the goal, the references and the producer's own plan. The harness contributes only the
execution contract, the naming contract, generic tool documentation and reviewer feedback.
"""

from __future__ import annotations

import json
import inspect
from typing import Any

EXECUTION_CONTRACT = """\
EXECUTION CONTRACT (harness rules, not design guidance):
- Reply with exactly ONE fenced ```python block and nothing that needs tools. Do not call tools.
- Pre-bound globals: bpy, bmesh, math, json, Vector, Euler, Matrix, bt (toolkit), scene (target scene),
  col_export (link every asset mesh here), col_rig (armatures), PHASE (str).
- Units metres. -Y is the character's FRONT (faces the camera), +X is the character's LEFT, +Z up, ground z=0.
- Name every asset mesh SM_<Region>_<Part> with Region in: Body, Head, Eye, Brow, Lash, Ear, Nose, Mouth,
  Hair, Top, Sleeve, Collar, Bottom, Belt, Glove, Hand, Boot, Acc. A standalone head uses SM_Head.
  A continuous body uses SM_Body with an ANAT_Head vertex group for just the head region.
- Before rebuilding a part, delete the old object first (bt.remove_object_if_exists(name)); duplicate
  `.001` objects, unnamed default primitives, >40 new objects per script or >90 export meshes are rejected.
- Never render, save, open or reset files, never add cameras/lights/scenes, never import or download meshes,
  never use network/subprocess. The harness renders and checkpoints after your script.
- Blender 4.x/5.x API only (no bone.layers, no use_auto_smooth, use Matrix.decompose()).
- Plan source and evaluated triangle counts separately. Unapplied Decimate reduces evaluated count only;
  density in the underlying mesh still counts toward the execution guard. Prefer lean fitted surfaces.
- Use `Vector.angle(other_vector)` for angles. `bpy.ops.object.mode_set(mode='OBJECT')` is an operator, not a Blender Object method.
- A dependency graph update can invalidate a borrowed evaluated mesh or object. For repeated rays after edits,
  copy world-space vertices and polygon indices into an independent BVHTree, then release temporary mesh data.
  `BVHTree.ray_cast(origin, direction, distance)` accepts positional arguments only.
- For spatial queries use `from mathutils.kdtree import KDTree` (never `from mathutils import KDTree`): `kd = KDTree(n); kd.insert(co, idx); kd.balance(); co, idx, dist = kd.find(pt)` (never `kd.insert(co)`, `kd.build()`, or `kd.find_nearest(...)`); `Object.closest_point_on_mesh(origin, distance=...)` takes no `normal_space` kwarg and returns 4 values `(hit, loc, norm, index)`; `VertexGroup` has no `.vertices` attribute (query membership via `[v for v in mesh.vertices if any(g.group == vg.index for g in v.groups)]`); `ShrinkwrapModifier` has no `use_relative_offset` attribute (use `mod.offset` only); prefer supplied Stage API helpers.
- No top-level return. Use normal imports, never __import__. When calling make_pbr_material,
  the color parameter is `base_color`, never `color`. A join invalidates its consumed source objects.
- Optionally define LANDMARKS = {"name": (x, y, z), ...} for the key points you used (reported back to you).
"""

TOOLKIT_REFERENCE = """\
TOOLKIT `bt` (generic geometry helpers; plain bpy/bmesh is equally allowed):
- bt.remove_object_if_exists(name=name); bt.link_to_collection(obj=obj, col=col_export); bt.set_smooth(obj, True)
- bt.evaluated_world_vertices(obj, group_index=None) -> copied world-space Vector list after shape keys and modifiers.
  Measure the visible head and companion eyes with this or bmo.inspect_anatomical_regions; raw Mesh.vertices are source coordinates.
- bt.bake_static_decimation(obj, modifier_name) -> source triangle counts before/after. Applies the sole enabled
  Decimate modifier on an unkeyed and unweighted asset mesh. Use for stable optimized mesh components before rigging.
- bt.join_objects(objects, name, collection=col_export)  # consumes sources; use only the returned object afterward
- bt.loft_sections(name, sections, segments=24, closed_u=True, cap_start=True, cap_end=True, smooth=True, subsurf=1, collection=col_export)
    sections: list of dicts {"center":(x,y,z), "rx":..., "ry":...} (elliptical rings bottom->top) or explicit vertex rings
- bt.create_lathe_mesh(name, profile_rz, center=(0,0,0), rot=(0,0,0), scale_xy=(1,1), segments=28, cap_start=True, cap_end=True, smooth=True, subsurf=1, collection=col_export)
- bt.create_quad_sphere(name, center, radii, rotation=(0,0,0), subdivisions=3, smooth=True, collection=col_export)
- bt.deform_mesh_sculpt(obj, [{"center":(x,y,z), "radius":r, "delta":(dx,dy,dz), "mirror_x":True}, ...])  # Gaussian push/pull sculpt
- bt.sculpt_tapered_ribbon(name, spine_pts, widths, thicknesses, arch=0.35, twist_deg=None, up_hint=(0,-1,0), smooth=True, subsurf=1, collection=col_export)
    flat tapered crescent-section strips (hair locks, ears, sashes) - not round tubes
- bt.build_sculpted_hair_sheet(name, root_curve, tip_curve, mid_curve=None, rows=10, cols=24, thickness=0.024, wave_amp=0.007, wave_freq=6.0, tip_scallop=0.10, outward_hint=(0,1,0.15), subsurf=1, collection=col_export)
    a broad connected hair mass between a root curve and a tip curve
- bt.build_interwoven_braid(name, spine_pts, radius=0.015, twists=7.0, samples=44, segments=10, collection=col_export)
- bt.create_tube_along_curve(name, points, radii, segments=14, cap_ends=True, smooth=True, subsurf=1, collection=col_export)
- bt.create_beveled_panel(name, profile_2d, depth, location=(0,0,0), rotation=(0,0,0), bevel_width=0.003, bevel_segments=2, smooth=True, collection=col_export)
- bt.add_modifiers(obj, solidify=None, solidify_offset=1.0, bevel=None, bevel_segments=2, subsurf=None, mirror_x=False)
- bt.smart_uv_unwrap(obj); bt.make_pbr_material(name, base_color="#RRGGBB", roughness=0.5, metallic=0.0, subsurface=0.0, surface_type="skin|fabric|leather|hair|metal"); bt.assign_material(obj, mat)
- bt.scale_about_world_anchor(obj, anchor, scale_xyz) # keeps a measured world point fixed, no added translation
- bt.sample_meter_profile(samples, z) # rows (z, x, y, radius), safe bounded interpolation
- bt.create_painted_image_texture(name, width, height, ops, base_color=(r,g,b,1.0))  # ops in UV 0..1: rect, ellipse, line, polyline, ring, linear_gradient
OPTIONAL generic humanoid starters (they are templates, not a likeness; reshape them with deform_mesh_sculpt/bmesh
or replace them when the reviewer reports a structural mismatch):
- bt.build_stylized_head_base(name_prefix, center, height=0.22, jaw_taper=0.72, eye_scale=1.0, ear_style='pointed', ear_length=0.055, head_tilt_deg=(0,0,0), collection=col_export) -> dict with landmarks
- bt.build_articulated_arm_chain(name_prefix, shoulder, elbow, wrist, side='R', upper_radii=(0.056,0.042,0.036), forearm_radii=(0.035,0.023), hand_scale=1.0, collection=col_export) -> dict with joints
- bt.build_articulated_hand(name_prefix, wrist_pos, forward_dir, up_dir=(0,0,1), side='R', scale=1.0, collection=col_export)
- bt.create_rig_and_bind(scene, bone_specs, target_meshes=None, armature_name="ARM_Asset") -> dict (then bpy.data.objects["ARM_Asset"])
- bt.create_cycle_animation(armature_obj, {frame: {bone: (rx_deg, ry_deg, rz_deg)}}, action_name="ACT_Cycle", frame_start=1, frame_end=24)
"""

SILHOUETTE_STEPS = {
    'proportions': 'Adjust whole-character proportions (head-to-body ratio, neck length, leg elongation, total height) coherently across SM_BaseBody and fitted meshes via bmo.reproportion_character_assembly without breaking the A-pose or detaching garments.',
    'body': 'Build only the grounded connected anatomical blockout with a rough head and limbs in a neutral A-pose. Match your reference-derived heights and widths. No hair, props or clothing yet; do not add facial detail.',
    'head': 'Shape the head/jaw and ear outline to your plan. Seat the eyes on the anterior surface; do not add a second set or leave imported eye meshes elsewhere. Do not reshape the rest of the body. Do not bisect a full body to create a head if a head outline already exists; refine the existing head or its local vertices.',
    'pose': 'Verify the neutral A-pose and align shoulder, elbow, wrist, knee and ankle joints. If already correct, keep the existing pose. Do not build hair or clothing.',
    'hair': 'Build the reference hair silhouette. Join scalp coverage and the visible front, side and back masses into a coherent volume. Anchor roots to the actual measured skull in world space. No free-floating hair.',
    'clothing': 'Build the outfit silhouette on the existing posed body. Use the actual shoulder, elbow, wrist, knee and ankle anchors to fit the garment transitions and footwear visible in the reference. Avoid floating and overlapping shells.',
}

STEP_APIS = {
    'proportions': ('bmo.reproportion_character_assembly', 'bmo.inspect_anatomical_regions', 'bt.deform_mesh_sculpt'),
    'body': ('bt.loft_sections', 'bt.build_articulated_arm_chain', 'bt.join_objects', 'bt.evaluated_world_vertices', 'bmo.apply_semantic_stylization', 'bmo.reproportion_character_assembly'),
    'head': ('bt.build_stylized_head_base', 'bt.deform_mesh_sculpt', 'bt.evaluated_world_vertices', 'bt.sculpt_tapered_ribbon', 'bmo.style_face_features', 'bmo.reshape_base_body_ears'),
    'pose': ('bt.deform_mesh_sculpt', 'bmo.pose_arm_for_prop_hold'),
    'hair': ('bt.deform_mesh_sculpt', 'bt.taper_mesh_bands', 'bt.build_kdtree', 'bt.bake_static_decimation', 'bt.build_sculpted_hair_sheet', 'bt.sculpt_tapered_ribbon', 'bt.build_interwoven_braid', 'bmo.build_layered_curve_hair', 'bmo.create_fitted_hair_cap', 'bmo.create_fitted_crown_braid', 'bmo.create_draped_back_hair_sheet', 'bmo.reshape_base_body_ears'),
    'clothing': ('bt.deform_mesh_sculpt', 'bt.taper_mesh_bands', 'bt.build_kdtree', 'bt.bake_static_decimation', 'bt.loft_sections', 'bt.create_tube_along_curve', 'bt.sample_meter_profile', 'bt.create_beveled_panel', 'bmo.extract_garment_from_body',
                 'bmo.extract_sleeve_from_arm', 'bmo.create_fitted_collar', 'bmo.create_fitted_boots', 'bmo.create_fitted_waist_belt', 'bmo.create_flared_skirt_from_waist', 'bmo.create_fitted_hip_pouch'),
}
FOCUSED_APIS = {
    'proportions': ('bmo.reproportion_character_assembly', 'bmo.inspect_anatomical_regions',
                    'bt.deform_mesh_sculpt', 'bt.taper_mesh_bands', 'bt.remap_mesh_heights', 'bmo.extract_sleeve_from_arm'),
    'boots': ('bt.deform_mesh_sculpt', 'bt.taper_mesh_bands', 'bt.loft_sections', 'bmo.create_fitted_boots'),
    'collar': ('bt.deform_mesh_sculpt', 'bt.taper_mesh_bands', 'bt.loft_sections',
               'bt.create_beveled_panel', 'bmo.create_fitted_collar', 'bmo.extract_garment_from_body'),
    'sleeves': ('bt.deform_mesh_sculpt', 'bt.taper_mesh_bands', 'bt.build_kdtree', 'bt.create_tube_along_curve',
                'bt.loft_sections', 'bmo.extract_sleeve_from_arm'),
    'waist': ('bt.deform_mesh_sculpt', 'bt.taper_mesh_bands', 'bt.remap_mesh_heights', 'bt.create_beveled_panel',
              'bt.create_tube_along_curve', 'bt.loft_sections', 'bmo.extract_garment_from_body',
              'bmo.create_fitted_waist_belt', 'bmo.create_flared_skirt_from_waist'),
}
API_RETURNS = {
    'bt.remap_mesh_heights': (
        'Apply world-space (source_z, target_z) anchors to each shape key or the unkeyed mesh. '
        'Both heights must increase, and the first and last anchors must have matching source and target heights. '
        'Reuse the same anchors on layers that share a seam. Leaves world X/Y and connectivity intact.'
    ),
    'bt.build_kdtree': (
        'Balanced Blender KDTree with one slot per point yielded by points, in insertion order. '
        'Pass a nonempty iterable of XYZ coordinates from all support meshes in the same space. '
        'find(world_point) returns (co, index, distance) for a tree built from world points.'
    ),
    'bmo.reproportion_character_assembly': (
        'dict: after_height_m, head_height_m, heads_tall, scale_factor, companions_updated. '
        'target_objects=None automatically selects companion meshes from the body collection. Pass an explicit list '
        'of Blender mesh objects to exclude protected layers. An empty list edits the body and its named companion eyes. '
        'shoulder_width, hip_width and waist_taper are signed fractional deltas '
        'in [-0.25,+0.25] with 0.0 unchanged. Signed metre deltas include shoulder_width_delta_m ([-0.04,0.06]), '
        'hip_width_delta_m ([-0.06,0.04], negative slims hips and outer thighs), bust_depth_m and glute_depth_m '
        '([-0.03,0.06]), lumbar_depth_m and waist_cinch_m. Optional anchor_below_z is a world Z height below the shoulders '
        'that fixes all vertices at or below it. It blends deformation up to the shoulders, preserves ground placement '
        'and disables automatic leg elongation from target_heads_tall. Omit target_height_m when using anchor_below_z.'
    ),
    'bt.deform_mesh_sculpt': (
        'Each control dictionary uses center, delta and radius in world metres. Set mirror_x=True inside each '
        'control dictionary that should reflect its center and delta across world X=0. '
        'Applies the field across every shape-key block or the unkeyed vertices. Reuse identical controls on fitted meshes '
        'that should move with the body and verify their evaluated positions. Optional z_falloff=(fixed_z, full_z) pins '
        'all points at or below fixed_z and blends to full strength at full_z in world metres. '
        'Reports moved vertices once across all keys.'
    ),
    'bt.build_articulated_arm_chain': 'dict: objects = list of Blender object names; joints = world coordinate mapping',
    'bt.build_stylized_head_base': 'dict: head = Blender object name; objects = list of names; landmarks_world = coordinate mapping',
    'bt.build_sculpted_hair_sheet': 'Blender mesh object; continuous sheet between root_curve and tip_curve. Anchor the root inside the adjacent scalp or hair mass',
    'bt.sculpt_tapered_ribbon': 'Blender mesh object; crescent-section strip with orientation controlled by up_hint',
    'bmo.apply_semantic_stylization': 'dict: landmarks_after = world coordinate mapping; edits the input object',
    'bmo.create_fitted_boots': (
        'Replaces any existing object named name or name + "_Cuff". Use result["boots"] for the new object '
        'and result["cuff"] for the separate cuff, which is None with integrated_cuff=True. '
        'Pass the posed body and measured shaft_top_z. With trousers, allow the shaft to overlap the actual opening. '
        'cuff_front_dip_m, cuff_flare, and heel_height tune the integrated rim and sole profile.'
    ),
    'bmo.extract_garment_from_body': 'Blender mesh object; body-fitted garment shell',
    'bmo.extract_sleeve_from_arm': 'Blender mesh object; body-hugging arm shell. start_frac and end_frac follow the shoulder-to-wrist chain',
    'bmo.create_fitted_collar': 'Blender mesh object; standing collar lofted around the neck with clearance from the jaw',
    'bmo.create_fitted_hair_cap': 'Blender mesh object; rounded ear-excluded scalp dome using the measured cranium',
    'bmo.create_fitted_crown_braid': ('Blender mesh object; fitted arc centred on the front (-Y) of the cranium or cap. '
                                      'For a different placement, bt.build_interwoven_braid accepts an explicit surface-following spine.'),
    'bt.build_interwoven_braid': 'Blender mesh object; spine_pts are a world-space path. Place that path along the intended supporting surface.',
    'bmo.create_draped_back_hair_sheet': 'Blender mesh object; optional back hair sheet conforming outside torso and clothing. tip_z is a world-space height',
    'bmo.create_fitted_hip_pouch': 'Blender mesh object; contoured hip pouch placed tangentially on the arm-excluded hip surface',
    'bmo.reshape_base_body_ears': 'dict: object_name, vertices_modified, ear_L_after, ear_R_after; slims, tapers, and sweeps existing base-body ears upward/backward cleanly without creating duplicate ear shells',
    'bmo.create_fitted_waist_belt': 'dict: belt and buckle; wraps outside underlying garments/skirts; positive diagonal_tilt_m raises +X (character-left / viewer-right) and lowers -X (character-right / viewer-left), negative reverses while staying flush',
    'bmo.create_flared_skirt_from_waist': 'Blender mesh object; continuous hip-hugging waist panel fitted beneath any existing SM_Belt_*',
    'bt.taper_mesh_bands': (
        'Edits each shape key or the unkeyed mesh in place using '
        '(world_z, x_width_multiplier, y_shift_metres[, y_depth_multiplier]). '
        'Width multiplier .15–1.5, Y shift −.15 to .15 m, and depth multiplier .20–1.5. '
        'Use (z, 1, 0, 1) bands at pinned roots and outside the intended height range. Verify the evaluated mesh.'
    ),
}


def silhouette_api_signatures(steps, *, base_mesh, focus=None):
    from .. import base_mesh_ops, blender_toolkit

    signatures = []
    names = FOCUSED_APIS.get(focus) or dict.fromkeys(api for step in steps for api in STEP_APIS[step])
    for api in names:
        ns, name = api.split('.')
        if ns == 'bmo' and not base_mesh:
            continue
        sig = inspect.signature(getattr(base_mesh_ops if ns == 'bmo' else blender_toolkit, name))
        args = [p.replace(annotation=inspect.Parameter.empty) for p in sig.parameters.values()]
        line = f'{api}{sig.replace(parameters=args, return_annotation=inspect.Signature.empty)}'
        signatures.append(line + (' -> ' + API_RETURNS[api] if api in API_RETURNS else ''))
    return '\n'.join(signatures)


def silhouette_step_order(step, goal, plan, inventory, reference_lines, *, base_mesh, repair=False):
    keys = {'proportions': ['target_proportions', 'structural_geometry'],
            'body': ['structural_geometry'], 'head': ['face_landmarks'], 'pose': [],
            'hair': ['hair_masses'], 'clothing': ['costume_layers', 'accessories']}[step]
    return '\n'.join([
        f'You are the sole asset producer. Silhouette substep: {step}. {SILHOUETTE_STEPS[step]}',
        ('The last attached image is the current reviewed turnaround. Edit only the meshes implicated below. '
         'Retain the approved-looking anatomy, pose, and other resolved volumes; replace the broken outlines instead of covering them with extra shells.' if repair else ''),
        'GOAL:\n' + goal.strip()[:1600], 'YOUR REFERENCE-DERIVED PLAN:\n' + _plan_excerpt(plan, keys, 2200),
        'REFERENCE ATTACHMENTS:\n' + '\n'.join(reference_lines), 'MEASURED SCENE:\n' + inventory[:3000],
        EXECUTION_CONTRACT, 'Stage APIs (exact signatures):\n' + silhouette_api_signatures([step], base_mesh=base_mesh),
        ('Return `LANDMARKS` with your measured world-space anchors used by later passes. Prefer a compact '
         'shoulder_L/R, elbow_L/R, wrist_L/R, hip_L/R, knee_L/R, ankle_L/R and crown/chin mapping.' if step in {'body', 'head', 'pose'} else ''),
        'For lofts use sections=[{"center": (x,y,z), "rx": r, "ry": r}, ...]. All generated meshes go in col_export. '
        'Look up returned names with bpy.data.objects[name]; never pass the result dict to mesh functions. '
        'Use measured centers and bounds, not Vector sum divided by the wrong count. No blanket exception suppression.',
    ])

PHASES: dict[str, dict[str, Any]] = {
    "silhouette": {
        "title": "Phase 1 - Silhouette and proportions",
        "task": "Build the complete full-body base: body with correct head-to-body ratio, shoulder/hip widths, torso and limb lengths, "
                "a neutral rigging-friendly pose (arms slightly away from the body), the head as SM_Head (correct size and shape, features "
                "may be blocked in), and the OUTER silhouettes of hair and costume as simple masses. Proportions first; detail later.",
        "plan_keys": ["target_proportions", "structural_geometry"],
    },
    "face": {
        "title": "Phase 2 - Facial structure",
        "task": "Remodel the head and face: skull and facial silhouette (front and profile), eye sockets with eyes seated in them, eyelids, "
                "brows, nose, mouth, jaw and chin, and the ears. Keep facial parts attached to the head surface (no floating or buried parts). "
                "Do not change the body, hair or costume except where they intersect the head.",
        "plan_keys": ["face_landmarks"],
    },
    "hair": {
        "title": "Phase 3 - Hair geometry",
        "task": "Replace the hair block with modeled hair: scalp coverage, the main masses, front fringe/bangs, side locks, braids, and the "
                "back silhouette, built as layered tapered masses or strand groups (not round ropes or tubes). Keep the face and ears readable.",
        "plan_keys": ["hair_masses"],
    },
    "costume": {
        "title": "Phase 4 - Costume construction",
        "task": "Replace the costume blocks with real garment layers that follow the body: upper garment, sleeves, collar/neckline, "
                "undergarment, belt and attachments, lower garment, boots, gloves and accessories. Layers sit just outside the layer "
                "beneath (no z-fighting, no gaps, no floating parts). Keep hands anatomically sized.",
        "plan_keys": ["costume_layers", "accessories"],
    },
    "modeling_gate": {
        "title": "Modeling gate corrections",
        "task": "Correct the defects below on the complete model. Do not regress approved regions.",
        "plan_keys": [],
    },
    "materials": {
        "title": "Phase 5 - Materials and look development",
        "task": "UV-unwrap every export mesh lacking UVs and assign distinct materials for skin, eyes, hair, each fabric, leather and "
                "metal according to your plan's palette; painted textures for facial details or decoration where useful. Do not change "
                "geometry, cameras or lights.",
        "plan_keys": ["materials"],
    },
    "rigging": {
        "title": "Phase 6a - Rigging and deformation",
        "task": "Create one armature ARM_Asset fitted to the model's actual joint positions, bind all export meshes with automatic weights "
                "or explicit groups. Leave a non-neutral deformation test pose active for review, without creating animation. Do not change mesh shapes.",
        "plan_keys": ["rigging_requirements", "animation_requirements"],
    },
    "animation": {
        "title": "Phase 6b - Animation",
        "task": "On the approved armature, create the requested looping clips (idle, walk, run), using exact action names "
                "ACT_Idle, ACT_Walk and ACT_Run. Keep each clip linked to the armature as a named NLA track so the editable scene "
                "retains it and GLB reimport can verify it. Do not change mesh shapes or the rig.",
        "plan_keys": ["animation_requirements"],
    },
}

PLAN_SCHEMA = """\
{
  "target_proportions": {"height_m": <float>, "heads_tall": <float>, "landmark_z_m": {"ground": 0.0, "ankle": .., "knee": .., "crotch": .., "waist": .., "chest": .., "shoulder": .., "chin": .., "eye_line": .., "crown": ..},
                         "widths_m": {"shoulder": .., "waist": .., "hip": .., "head": ..}, "pose": "<neutral pose description>"},
  "structural_geometry": [{"object": "SM_...", "construction": "<how you will build it>"}],
  "face_landmarks": {"eye_spacing_m": .., "eye_width_m": .., "eye_shape": "..", "nose": "..", "mouth": "..", "jaw_chin": "..", "ears": ".."},
  "hair_masses": [{"object": "SM_Hair_...", "description": "..", "technique": ".."}],
  "costume_layers": [{"object": "SM_...", "layer_order": <int>, "description": "..", "colour_hex": "#.."}],
  "accessories": [{"object": "SM_Acc_...", "description": "..", "attach_to": ".."}],
  "materials": [{"name": "MAT_...", "hex": "#..", "surface_type": "skin|fabric|leather|hair|metal", "roughness": ..}],
  "rigging_requirements": "..", "animation_requirements": ["idle", "walk", "run"],
  "assumptions": ["anything the references do not show and how you decided it"]
}"""


def plan_work_order(goal: str, reference_lines: list[str], reference_notes: str, revision_feedback: str | None = None,
                    *, benchmarks: bool = False) -> str:
    parts = [
        "You are the 3D production artist for this asset. You alone make every modeling decision and later write every Blender script.",
        ('Write your production plan as one JSON object after loading the required skills. Study the attached images.'
         if benchmarks else
         'Task now: write your production plan as ONE JSON object (no code, no tools). Study the attached reference images yourself.'),
        "PRODUCTION GOAL:\n" + goal.strip(),
        "Attached references:\n" + "\n".join(reference_lines),
        "Your earlier reference-analysis handoff (cross-check with the attached pixels):\n" + reference_notes.strip()[:5000],
        ("Plan schema (derive concrete values from the original design specification):\n" if benchmarks else
         "Plan schema (fill every field with concrete values derived from the references):\n") + PLAN_SCHEMA,
    ]
    if revision_feedback:
        parts.append("Revise your previous plan to fix these omissions/inconsistencies found by the reviewer:\n" + revision_feedback[:3000])
    return "\n\n".join(parts)


def _plan_excerpt(plan: dict[str, Any], keys: list[str], limit: int = 4500) -> str:
    subset = {k: plan.get(k) for k in keys if k in plan} if keys else {}
    subset["target_proportions"] = plan.get("target_proportions")
    return json.dumps(subset, indent=1)[:limit]


FACE_SHAPE_KEYS = (
    "FACE DEFORMATION ON AN EXISTING BODY: Sample the evaluated head and the existing facial landmarks. "
    "For an additive relative shape key, initialize all coordinates explicitly from its relative key. "
    "For each vertex, set key.data[i].co = key.relative_key.data[i].co + local_delta, with a zero delta "
    "outside the edited region. Raw mesh coordinates and the relative key can differ after fitting; "
    "using += on a newly created key can undo the accepted body pose and head proportions. "
    "After updating Blender's view layer, compare the evaluated vertex positions outside the face and "
    "upper neck, and fit the eyes using the corrected orbital surface. Shade and inspect the actual "
    "eyelid opening from front, side, and three-quarter before adding finer detail."
)


def build_phase_work_order(*, phase: str, goal: str, plan: dict[str, Any], inventory: str,
                           reference_lines: list[str], automated_findings: list[dict[str, Any]] | None = None) -> str:
    spec = PHASES[phase]
    parts = [
        f"You are the 3D production artist for this asset. {spec['title']}.",
        "TASK: " + spec["task"],
        "GOAL (excerpt):\n" + goal.strip()[:2200],
        "YOUR OWN PLAN (relevant part):\n" + _plan_excerpt(plan, spec["plan_keys"]),
        "Attached: bounded copies of the references and, when available, the latest renders of the current model.\n" + "\n".join(reference_lines),
        "CURRENT SCENE INVENTORY:\n" + inventory[:3500],
    ]
    if automated_findings:
        parts.append("AUTOMATED GEOMETRY FINDINGS (measured in Blender):\n" + json.dumps(automated_findings, indent=1)[:1800])
    if phase == 'face':
        parts.append(FACE_SHAPE_KEYS)
    parts += [EXECUTION_CONTRACT, TOOLKIT_REFERENCE]
    return "\n\n".join(parts)


STRATEGY_TEXT = {
    "ADJUST": "Strategy ADJUST: edit the existing objects of the listed regions (reshape vertices, sculpt, re-proportion, reposition). Keep everything else.",
    "REMODEL": "Strategy REMODEL (required - local tweaks did not fix these defects): delete every object of the listed regions and rebuild "
               "them with a DIFFERENT construction method than your previous code used. Do not merely move, rescale or recolour.",
}


def build_correction_work_order(*, phase: str, goal: str, plan: dict[str, Any], inventory: str, strategy: str,
                                regions: list[str], defects: list[dict[str, Any]], reference_lines: list[str],
                                previous_code: str | None, automated_findings: list[dict[str, Any]] | None = None,
                                attempt: int = 1, budget: int = 1) -> str:
    compact = [{k: d.get(k) for k in ("defect_id", "region", "object", "severity", "observed", "expected_correction",
                                      "verification_criterion", "reference_image", "reference_viewpoint")} for d in defects]
    parts = [
        f"You are the 3D production artist for this asset. Correction {attempt}/{budget} for {PHASES[phase]['title']}.",
        STRATEGY_TEXT[strategy] + f" Regions: {', '.join(regions)}.",
        "DEFECTS FROM THE INDEPENDENT REVIEW OF THE ACTUAL RENDERS (fix these; each lists how it will be verified):\n" + json.dumps(compact, indent=1)[:5000],
        "The attached render sheets show the current model; compare them with the attached references.",
        "GOAL (excerpt):\n" + goal.strip()[:1500],
        "YOUR OWN PLAN (relevant part):\n" + _plan_excerpt(plan, PHASES[phase]["plan_keys"] or ["face_landmarks", "hair_masses", "costume_layers"], 3000),
        "CURRENT SCENE INVENTORY:\n" + inventory[:3500],
        "\n".join(reference_lines),
    ]
    if automated_findings:
        parts.append("AUTOMATED GEOMETRY FINDINGS:\n" + json.dumps(automated_findings, indent=1)[:1500])
    if phase == 'face':
        parts.append(FACE_SHAPE_KEYS)
    if previous_code:
        parts.append("YOUR PREVIOUS SCRIPT FOR THIS PHASE (already applied to the scene; do not re-run it blindly):\n```text\n"
                     + previous_code[:7000] + "\n```")
    parts += [EXECUTION_CONTRACT, TOOLKIT_REFERENCE]
    return "\n\n".join(parts)


def build_retry_work_order(base_prompt: str, error: str, failed_code: str | None) -> str:
    snippet = ""
    if failed_code:
        snippet = "\nFailed script:\n```text\n" + failed_code + "\n```"
    recovery = ""
    if "BMesh data of type" in error and "has been removed" in error:
        recovery = ("\nAdding or verifying a BMesh custom data layer can invalidate stored element references. "
                    "Create all required layers first. Refresh lookup tables and reacquire BMVert, BMEdge and BMFace "
                    "references afterward. For deleted topology, keep only still-valid elements and copied indices or values.\n")
    return ("YOUR PREVIOUS SCRIPT FAILED AND THE SCENE WAS RESTORED TO ITS STATE BEFORE IT.\nError:\n```\n" + error[-1500:]
            + "\n```" + snippet + recovery + "\nFix the exact failing statement first. Preserve the working code and avoid introducing new APIs. "
            "Check the rest of the script for repetitions of the same mistake. Return the complete corrected script "
            "(one ```python block).\n\n" + base_prompt)


def reference_analysis_prompt(goal: str, reference_lines: list[str], overlaps: list[dict[str, Any]],
                              *, benchmarks: bool = False) -> str:
    if benchmarks:
        return '\n'.join([
            'Prepare the reference quality analysis before any Blender work. Study every attached image.',
            'Identify observed quality criteria and concrete ways to apply those criteria to the original design. '
            'Cover silhouette, front/side/rear volume, facial anatomy, hair, clothing, color and materials, '
            'and reproducible cameras. Keep the original character landmarks distinct from the benchmark observations.',
            'Images:\n' + '\n'.join(reference_lines),
            'Return one JSON object under 1800 tokens. List each exact filename once in per_reference.',
            'Schema: {"per_reference": [{"file": "...", "observations": ["..."], '
            '"views": ["..."], "quality_application": ["..."]}], "cross_view_checks": ["..."], '
            '"camera_protocol": {"views": ["..."], "landmarks": ["..."]}}',
        ])
    return "\n\n".join([
        "You are the producer preparing a reference-analysis handoff for your own later Blender modeling sessions.",
        "Describe ONLY what the attached reference images show. Do not write code and do not choose construction methods.",
        "GOAL:\n" + goal.strip()[:2500],
        "References:\n" + "\n".join(reference_lines),
        "Known content overlaps between files: " + json.dumps(overlaps),
        "For each vertical landmark fraction use 0.0 at the soles and 1.0 at the crown. Convert image-space positions before reporting.",
        "Return ONE valid JSON object under 1800 tokens. List each exact attached filename once; keep descriptions brief. "
        "Schema: {\"per_reference\": [{\"file\": .., \"shows\": .., \"views\": [..]}], "
        "\"proportions\": {\"heads_tall_estimate\": .., \"landmarks_as_fraction_of_height\": {\"chin\": .., \"shoulder\": .., \"chest\": .., \"waist\": .., \"crotch\": .., \"knee\": .., \"ankle\": ..}, \"shoulder_to_height\": .., \"hip_to_height\": ..}, "
        "\"face\": .., \"hair\": .., \"costume_layers\": [..], \"accessories\": [..], \"palette\": [{\"part\": .., \"hex\": ..}], "
        "\"conflicts\": [..], \"authority\": {\"identity\": <file>, \"geometry\": <file>, \"costume\": <file>, \"face_hair\": <file>}, \"not_shown\": [..]}",
    ])


def plan_review_prompt(goal: str, plan: dict[str, Any]) -> str:
    return "\n\n".join([
        "You are the independent reviewer. Check the 3D artist's production plan for omissions and inconsistencies against the goal "
        "and the attached references. Do not redesign it and do not write code.",
        "GOAL:\n" + goal.strip()[:2500],
        "PLAN:\n" + json.dumps(plan, indent=1)[:9000],
        "Return ONE JSON object: {\"acceptable\": <bool>, \"omissions\": [..], \"inconsistencies\": [..], \"notes\": \"..\"}",
    ])
