"""Resolve geometry inputs before starting any agent or Blender session."""
from ..mcp_adapter import verify_approved_base_mesh_manifest

STRATEGIES = ('FROM_SCRATCH', 'BASE_MESH')


def resolve_geometry(strategy, manifest=None, name=None):
    if strategy not in STRATEGIES:
        raise ValueError(f'Unknown geometry strategy: {strategy!r}')
    if strategy == 'FROM_SCRATCH':
        if manifest is not None or name is not None:
            raise ValueError('Base-mesh options require BASE_MESH')
        return {'geometry_strategy': strategy}
    if manifest is None:
        raise ValueError('BASE_MESH requires --base-mesh-manifest')
    if not name or not name.strip():
        raise ValueError('BASE_MESH requires --base-mesh-name (exact Blender object name)')
    return {'geometry_strategy': strategy, 'base_mesh': {
        **verify_approved_base_mesh_manifest(manifest, require_archive=True), 'object_name': name,
    }}


BASE_BRIEF = """
The selected base is a generic starting structure, not the character. Match reference landmarks
(crown/chin, shoulders, chest/waist/hips, elbows/wrists, knees/ankles, feet and weight distribution).
Build a coherent reference-derived silhouette and preserve joint loops and connected surfaces.
Keep the target's face, ear shape, hair, garment construction and accessories grounded in the
references. Fit clothing to the modified body. Check -Y front and Z up.
Preserve the continuous body named SM_BaseBody across stages. Its head is part of the same mesh:
do not add a second SM_Head or detach the head to satisfy the generic naming instructions.
Never include SM_BaseBody in deletion, rebuild, or join lists; Blender invalidates references on deletion.
Preserve the ANAT_Head vertex group for measurement. Do not import other libraries.
"""

BASE_FIRST_EDIT = """
On this empty scene call `loaded = load_approved_body()` exactly once (no arguments).
It returns the already-linked `object`, `landmarks`, companion eye **names**, and source metadata.
Exact keys: `loaded['landmarks']['landmarks']` for the coordinate mapping, and
`loaded['companion_eyes']` for object names. Look up eye names in `bpy.data.objects`.
There are no previous garments or shells to delete here. VertexGroup has no `.vertices`;
if you need membership, iterate mesh vertices and check each vertex's `.groups` by group index.
Transform `loaded['object']`
in this same edit; loading, renaming, or adding clothing alone will not pass. `bmo` is the legacy
toolkit; `bmo.apply_semantic_stylization(obj, controls)` can reshape head, shoulders, waist, hips
and limbs. It takes signed fractional changes around zero, not scale multipliers. It returns
`landmarks_after` as a coordinate mapping. Prefer it to implementing landmark detection manually.
Use your own measured landmark adjustments where needed, including elbow/knee placement
and arm repose; check sockets after moving the head. Block out fitted garments, boots and hair masses
so the body is clothed and the four renders read as the target, not a bare generic T-pose.
"""

BASE_BODY_EDIT = """
Call `loaded = load_approved_body()` once. `body = loaded['object']` is already linked and grounded.
Read `loaded['landmarks']['landmarks']` and apply your reference-derived changes to the body now.
Use the supplied mesh helpers directly and preserve the loaded topology and modifier stack in this substep.
Use bmo.apply_semantic_stylization(body, controls, strict=True); exact keys include head_scale,
shoulder_width, waist_taper, hip_width, torso_length, limb_slenderness, jaw_width, ear_pointedness,
neck_length. Values are signed fractions near zero (ear_pointedness is 0..1). No ad-hoc piecewise
warps or whole-object scaling. Companion eye names are in loaded['companion_eyes']. Resolve names to
Blender objects before passing target_objects to bmo.reproportion_character_assembly. Verify the eyes
remain near the sockets. Do not add anything unrelated in this substep.
"""

GPT_BASE_FACE_EDIT = """
Refine the continuous approved skin using its existing orbital rims, cheek, nose, lips and jaw loops.
Read evaluated world-space vertices and current landmarks. Compare the eye aperture and lower face
in the original front and profile views. Make localized changes while preserving mesh connectivity.
Use bt.deform_mesh_sculpt with a measured z_falloff when a smooth facial displacement fits the edit.
Keep the current body proportion and pose keys active. Re-running whole-body semantic stylization
with only facial controls replaces the prior stylization and can undo the approved figure.
Seat the visible companion eyes behind the actual eyelid rims and check both corners in depth.
Keep the skull, jaw and neck in the same skin surface. Verify eye exposure, the ear profile, and the
jaw transition from three views before adding small features. Keep the fitted clothes and hair shell.
"""
