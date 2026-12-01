from hashlib import sha256
import json
from pathlib import Path
import sys

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
directory = Path(__file__).resolve().parent
base = directory.parent.parent
arguments = sys.argv[1:]
assert arguments in ([], ['--retain-rim'])
retain_rim = bool(arguments)
name = 'lid-turn-retain-rim' if retain_rim else 'lid-turn'
inputs = {
    'source': directory / 'saved-c140-jaw-fold-validation.json',
    'atlas': directory / 'c140-jaw-fold-lid-turn-atlas.json',
    'formal': directory / 'formal-jaw-fold-review/face-gate-report.json',
    'formal_views': directory / 'formal-jaw-fold-review/renders/evidence.json',
    'last_section_review': directory / 'native-c140-lid-flow-anatomical-blind-review/independent-review.json',
    'last_shell_review': directory / 'native-c140-lid-shell-profile-fit-blind-review/independent-review.json',
    'design': base / 'design-spec.md',
}
if retain_rim:
    inputs.update({
        'sculpt_profile_proof': directory / 'native-c140-lid-turn-profile-validation.json',
        'sculpt_profile_review': directory / 'native-c140-lid-turn-profile-blind-review/independent-review.json',
    })


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {name: json.loads(path.read_text()) for name, path in inputs.items() if name != 'design'}
saved = data['source']['saved_foundation']
source = directory / saved['file']
assert digest(source) == saved['sha256'] == data['atlas']['source_sha256'] == data['formal']['candidate_sha256']
assert digest(inputs['source']) == data['atlas']['source_snapshot_sha256']
assert digest(inputs['design']) == data['formal']['design_spec_sha256']
assert not data['formal']['face_gate_passed']
measurements = data['atlas']['measurements']
sections = {}
for side, profiles in measurements['profiles'].items():
    sections[side] = {
        int(c): {
            'rim': [round(x, 3) for x in row['rim_xyz_mm']],
            'axis': [round(x, 4) for x in row['axis_xz']],
            'r3_to_r9': [[round(row['rails'][str(i)][name], 3) for name in
                          ('outward_mm', 'anterior_mm', 'signed_clearance_mm')] for i in range(3, 10)],
        }
        for c, row in profiles.items() if int(c) % 4 == 0
    }
selected = {'face_material_face_front.png', 'face_material_face_three_quarter.png', 'face_face_side.png'}
renders = [r for r in data['formal_views'] if Path(r['path']).name in selected] + measurements['render_evidence']
assert len(renders) == 7 and all(digest(Path(r['path'])) == r['sha256'] for r in renders)
images = [Path(r['path']) for r in renders] + [root / 'references/zelda/zelda_face_hair.png']
prompt = (
    'Use the requested native Blender skills. Form the continuous skin wrap around the actual seated eyes for Tarin '
    'Vey, the original adult male Cinder Span Warden. Seven Blender views are from the latest validated jaw checkpoint. '
    'The last image is a quality benchmark only. All three formal reviewers saw a thick rounded upper shelf, lower lid '
    'that vanishes into the cheek, weak canthi, and a small bead profile. Preserve the brow scar, amber gaze, nose, broad '
    'facial planes, jaw repair, adult neutral character and believable eye aperture. Prior shell testing added midpoints '
    'but narrowed the opening and looked squinty; preserving the original opening with a slight R6 width retune gave a '
    'visual tie. A section fill smoothed the cheek but weakened the front lower edge. Use a real cross-section rebuild '
    'of the dry front to solve visible width, anterior relief, and cheek falloff together. '
    'Important: the active lower rim has an abrupt anterior wall to R6 at radial width roughly .3 mm and up to 1.9 mm '
    'anterior Y. It reaches the lower volume lead near R5 at roughly 1.9 mm radial and 2.4 mm anterior, then turns back '
    'into the cheek. Lower R6 should widen into a rounded continuous 1.25–1.50 mm dry reveal in the mid arc, with R5 '
    'at about 2.2–2.6 mm if needed. Set the lower cross-section from the actual geometry: keep a convincing continuous '
    'front rim of thickness with a clear, broad, low convex face; meet the lower orbital plane coherently before the '
    'cheek without rolling the full mass into a bag or crease. Avoid creating a second parallel ledge. On the upper '
    'arc, leave the wet rim apparent and tapered, but reduce the heavy dry tarsal pad and carry the brow-facing shadow '
    'transition into the socket. Make an adult continuous upper arch with a thin wrap, no thick horizontal shelf. '
    'Treat inner and outer canthi as coherent terminal transitions between those different profiles. They need locally '
    'anchored shapes with no spike, pinch, dark notch, bright isolated wedge or changed gaze. Up to .65 mm of local '
    'movement at corners is permitted for wet rails if projected onto signed contact. In the central lid arcs hold R7 '
    'and R8 exact, preserving the central height. The eye objects and UVs stay fixed. A visible difference should '
    'remain in a portrait. Avoid excessive puffy lower lid, mascara-like rim, widening the white in profile or a '
    'squint. Use only the existing connected eyelid rings. Do not create overlapping shell layers. '
    'Return strict JSON with rationale and operation_code defining plan_tarin_lid_turn(points, orbits, profiles, '
    'fit_contact, signed_globe, strength), returning (dict of world metre DISPLACEMENT vectors, diagnostics). '
    'Points by original native IDs. Orbits is L/R list of sixty-four source rows in anatomical order: C0 temporal, '
    'C16 upper, C32 nasal, C48 lower. R has already been reversed to anatomical order. Profile keys are side then '
    'integer anatomical column. This table includes a sampled subset for inspiration, but the runtime profile '
    'includes all columns and their exact measured axes/rails. Native rows 2–8 eligible, 0,1 and 9–12 anchored. '
    'R7/R8 editable only when circumferential distance from C0 or C32 is <=5 and DXZ <=.65 mm. '
    'For a wet vertex, use fit_contact(side, point, dx, dz); it returns an absolute seated point, convert to an '
    'offset. The helper preserves source signed clearance. Other vertex offsets must be smooth angular/radial, no '
    'more than 3.2 mm, avoid globe contact. Use math/mathutils only. Strengths .70 and 1. '
    + json.dumps({'measured_side_sections_mm': sections}, separators=(',', ':'))
)
if retain_rim:
    review = data['sculpt_profile_review']
    trial = data['sculpt_profile_proof']
    assert review['source_sha256'] == trial['source_sha256'] == saved['sha256']
    assert review['validation_sha256'] == digest(inputs['sculpt_profile_proof'])
    findings = _extract_json(review['response']['text'])
    assert review['panels'][findings['preferred_candidate']] == 'source'
    crop_names = ('eyes_three_quarter_clay.png', 'orbital_profile_clay.png', 'eye_corners_lookdev.png')
    extra = [inputs['sculpt_profile_review'].parent / name for name in crop_names]
    assert all(digest(path) == review['submitted_images'][path.name] for path in extra)
    images = images[:3] + extra + images[-1:]
    prompt = (
        'Load the required native Blender sculpting skills. The first three images show original Tarin Vey, an adult male '
        'fantasy bridge warden. In the comparison crops, B is the current source, A/C the two prior rejected fits. The last '
        'image is only a quality benchmark. The prior passes widened the lower dry rail R6 from .32 to 1.12/1.46 mm but '
        'retreated the near edge and upper pad too much. Both passed front/profile visibility after local adjustment but '
        'the independent reviewer saw a weaker skin border and bead-like globe in the crops. Preserve the full seated '
        'skin projection at the skin-to-sclera border. Widen the lower dry reveal to about 1.0–1.25 mm WITHOUT lowering '
        'its existing anterior projection, retaining 1.86–1.92 mm at center and adding .20–.35 mm in the medial/lateral '
        'transition where the roll should visibly wrap. Set lower R5 anterior turn to keep the same lead as source or '
        'tuck it slightly behind R6 for a short formed lip, followed by a continuous shallow return in R4/R3. Avoid a '
        'double contour or dropping the entire lower arc into a broad cheek mound. Preserve anterior R6 projection on '
        'upper rim and upper R5 overlap at center; fair the blunt outer rolled shoulder at R4/R3 selectively with a '
        'modest Y retreat while keeping an actual narrow upper lip. Connect both profiles into a soft supported inner '
        'canthus and tapered lateral corner, no dark notch or hard step. Keep all wet R7–12 anchors exact this time, '
        'especially the eye opening and ocular globe. Use smoothly joined section profiles, physically visible at '
        'portrait depth, and preserve gaze, jaw repair, scar, nose, clothing, and materials. '
        'Return strict JSON with rationale and operation_code defining plan_tarin_lid_turn(points, orbits, profiles, '
        'fit_contact, signed_globe, strength). Return (offsets indexed by native IDs with DISPLACEMENT in world metres, '
        'diagnostics). orbits are 64 anatomical columns each: 0 temporal, 16 upper, 32 nasal, 48 lower for BOTH eyes. '
        'profiles keys: side, int column, then axis_xz and rails[int r]. 2–6 only are editable. Do not read R0 or '
        'allocate a R6-indexed array with only 6 slots. Each dry change must stay less than 3.2mm, outside the globe, '
        'and be angularly blended. No bpy, use only math and mathutils. Strengths .70 and 1. Signed negative Y is '
        'anterior. Runtime planner sees the full measured rails and signed globe. '
        + json.dumps({'measured_side_sections_mm': sections,
                      'specific_review_evidence': findings['unresolved_face_defects']}, separators=(',', ':'))
    )
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450,
    title='Tarin Vey retain the projected eyelid rim' if retain_rim else 'Tarin Vey sculpt distinct connected eyelid turn profiles',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (directory / f'native-c140-{name}-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': saved['sha256'],
        'inputs': {str(path.relative_to(base)): digest(path) for path in inputs.values()},
        'images': {str(path.relative_to(root)): digest(path) for path in images},
        'prompt': prompt, 'response': response, 'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the new lid profiles')
print(response['session_id'])
