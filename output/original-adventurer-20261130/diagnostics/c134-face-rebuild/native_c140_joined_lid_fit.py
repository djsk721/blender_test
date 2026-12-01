from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
inputs = {
    'candidate': folder / 'saved-c140-malar-nasal-muzzle-validation.json',
    'validation': folder / 'saved-c140-support-ring-validation.json',
    'atlas': folder / 'c140-facial-reblock-orbital-sections.json',
    'design': base / 'design-spec.md',
    'gate': folder / 'formal-primary-planes-review/face-gate-report.json',
    'renders': folder / 'formal-primary-planes-review/renders/evidence.json',
    'old_reseat': folder / 'native-c140-globe-supported-blind-review/independent-review.json',
    'old_canthus': folder / 'native-c140-canthal-overlap-blind-review/independent-review.json',
    'old_support': folder / 'native-c140-lower-lid-loft-blind-review/independent-review.json',
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {name:json.loads(path.read_text()) for name,path in inputs.items() if name != 'design'}
candidate = data['candidate']['saved_foundation']
origin = data['validation']['saved_foundation']
assert digest(folder / candidate['file']) == candidate['sha256']
assert candidate['orbital_rows_after_patch'] == origin['orbital_rows_after_patch']
assert data['candidate']['source_sha256'] == origin['sha256']
assert origin['orbital_registration_source_sha256'] == digest(inputs['atlas'])
assert data['gate']['candidate_sha256'] == candidate['sha256'] and not data['gate']['face_gate_passed']
assert data['gate']['design_spec_sha256'] == digest(inputs['design'])
render_names = {'face_face_front.png', 'face_face_three_quarter.png', 'face_face_side.png',
                'face_material_face_front.png', 'face_material_face_three_quarter.png'}
renders = [r for r in data['renders'] if Path(r['path']).name in render_names]
assert len(renders) == len(render_names)
images = [Path(row['path']) for row in renders]
assert all(digest(p) == row['sha256'] for p,row in zip(images,renders,strict=True))
images.append(root / 'references/zelda/zelda_face_hair.png')
sections = data['atlas']['measurements']
samples = {
    'left_aperture': sections['eyes']['L'],
    'left_radial_sections': {row['column']:[row['anchor_mm'],[rail['relative_mm'] for rail in row['rails'][1:11]]]
                             for row in sections['registered_rails']['L'] if row['column']%4==0},
}
prompt = (
    'Load all requested native Blender skills. Design a visibly clearer physical eyelid wrap for original young adult '
    'warden Tarin Vey. The attached Blender views show his current actual model; the last image is a quality benchmark. '
    'Every new independent formal reviewer says the eyes read as oval inserts in front or exposed globe slivers in side. '
    'They saw thick separate upper rims, a lower margin disappearing into the cheek and blunt or indistinct corner joins. '
    'Earlier rigid +1.8 or +2.8 mm Y setbacks with supported lower lid tied. A previous near-1-mm dry-only lower change '
    'and a small lower-temporal-only aperture modification tied. Do not repeat those isolated tests. Create one coordinated '
    'shape with a shorter, almond-like outer portion and formed medial join, enough globe recession to eliminate the '
    'profile sliver, a clear thin moving upper rim with less bulky shoulder, and a lower rim rolling physically out of '
    'the cheek over its central to temporal span. Keep gaze, iris, warm umber, scar and the revised lower-face planes. '
    'The medium and full strengths should differ visibly at portrait size. Mild changes in aperture are allowed. '
    'Change one or both corner paths in XZ: pull the lateral convergence medially around 0.8–1.4 mm if appropriate, '
    'shape the nasal-side convergence with an individually tighter tip, lift lower lateral margin roughly 0.6–1.0 mm, '
    'and use coordinated enough upper arch movement to maintain comfortable open height and distinct corner taper. '
    'Use about 1.6–2.6 mm maximum uniform posterior globe setback +Y from this scene. Add a second differential '
    'component: the crests of upper rows 3–5 should lose excess proud mass and thin out into the crease, while the '
    'lower dry rows broaden their rolled frontal width and maintain a gradually blending shoulder. Move the geometry '
    'at both corners, with rail profiles that change continuously around the curve and smoothly fall to zero by outer '
    'row 0. No raised tube, squint, sharp crease spike or detached sclera. Maintain XZ iris center and spacing. '
    'Use approximately 0.3–0.9 mm lift or retraction around dry orbital transitions as needed. No nose, lip, ear, '
    'hair or body edit. Return strict JSON with rationale and operation_code. Implement '
    'plan_tarin_joined_lid_fit(points, orbits, fit_contact, signed_globe, strength) returning '
    '(offsets dict by native ID in world metres, setback float in metres, diagnostics dict). '
    'points maps native vertex IDs to world Vectors. orbits maps L/R to 64 ordered cyclic columns of 13 IDs. '
    'Rows 0 (and the few unspecified None IDs) must remain fixed. Move rows 1–12 only. Setback is independently added '
    'to both globe objects in +Y by the harness. YOU must include baseline setback in every R7–12 offset. '
    'fit_contact(side, original_point, dx, dz) returns an absolute Vector fitted to the original globe at the same '
    'signed clearance as the input, or None. Use it for non-rigid rows 7/8 with smooth reduction if their '
    'requested XZ failed; rows 9–12 may follow falloff on nearby surface if supported by fit_contact, or carry '
    'the exact rigid +Y if genuinely fixed. Always add setback after fit_contact. signed_globe(side, original_space_point) '
    'returns signed clearance in m to original globe. Test new dry skin by calling it at moved position minus '
    'setback. Preserve old contact through the fold, no new intersections or dry skin clipping, no new dropped '
    'far eye. Dry offsets <= 5.5 mm, wet offsets including setback <= 4.5 mm, setback <= 2.8 mm; '
    'strength .65 or 1. Use only math/mathutils. Use distinct, continuous angular and radial profiles, no bpy. '
    'Measured section coordinates below are world XYZ at the opening, with relative XYZ of rails 1–10, in mm; '
    'negative Y is anterior. Both orbits have the same structure with opposite winding. '
    + json.dumps(samples,separators=(',',':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model,prompt,files=images,skill_root=root/'.opencode/skills',
    skill_ids=('character-artist','stylized-style','sculpting','retopology'),
    producer_variant='medium',timeout_sec=450,title='Tarin Vey form a connected lid wrap and two seated corner joins',
)
failure = response_failure(response,model)
recipe = _extract_json(response['text'])
with (folder/'native-c140-joined-lid-fit-response.json').open('x') as stream:
    json.dump({'source_file':candidate['file'],'source_sha256':candidate['sha256'],
               'inputs':{path.name:digest(path) for path in inputs.values()},
               'images':{str(path.relative_to(root)):digest(path) for path in images},
               'prompt':prompt,'response':response,'failure':failure},stream,indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'),str):
    raise RuntimeError(failure or 'Native producer did not return the joined eyelid sculpt')
print(response['session_id'])
