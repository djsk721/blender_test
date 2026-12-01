from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
files_by_role = {
    'reblock_reopen': folder / 'saved-c140-facial-reblock-foundation-validation.json',
    'rails': folder / 'c140-facial-reblock-orbital-sections.json',
    'lower_sections': folder / 'c140-facial-reblock-lower-sections.json',
    'formal': folder / 'formal-facial-reblock-review/face-gate-report.json',
    'renders': folder / 'formal-facial-reblock-review/renders/evidence.json',
    'design': base / 'design-spec.md',
    'brow_trial': folder / 'native-c140-brow-transition-validation.json',
    'brow_review': folder / 'native-c140-brow-transition-blind-review/independent-review.json',
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {role: json.loads(path.read_text()) for role, path in files_by_role.items() if role != 'design'}
source = data['reblock_reopen']['saved_foundation']
assert digest(folder / source['file']) == source['sha256']
for role in ('rails', 'lower_sections'):
    assert data[role]['source_sha256'] == source['sha256']
    assert data[role]['source_snapshot_sha256'] == digest(files_by_role['reblock_reopen'])
assert data['formal']['candidate_sha256'] == source['sha256'] and not data['formal']['face_gate_passed']
assert data['formal']['design_spec_sha256'] == digest(files_by_role['design'])
render_names = {'face_face_front.png', 'face_face_side.png', 'face_face_three_quarter.png',
                'face_material_face_three_quarter.png'}
images = [Path(r['path']) for r in data['renders'] if Path(r['path']).name in render_names]
assert len(images) == len(render_names)
assert all(digest(image) == next(row['sha256'] for row in data['renders'] if row['path'] == str(image)) for image in images)
images.append(root / 'references/zelda/zelda_face_hair.png')
prior = _extract_json(data['brow_review']['response']['text'])
assert data['brow_review']['panels'][prior['preferred_candidate']] == 'source'
assert data['brow_review']['validation_sha256'] == digest(files_by_role['brow_trial'])
assert data['brow_trial']['editable_neutral_foundation_sha256'] == source['sha256']
atlas = data['rails']['measurements']
eyes = atlas['eyes']
evidence = {side: {
    'eyeball_front_y_mm': eyes[side]['globe_world_bounds_mm'][0][1],
    'center_xz_mm': eyes[side]['aperture_center_mm'],
    'sample_wet_lid_y_mm': {row['column']: row['anchor_mm'][1] for row in atlas['registered_rails'][side]
                            if row['column'] % 8 == 1},
} for side in ('L', 'R')}
prompt = (
    'Load all requested native Blender skills. From these actual matched portraits of original warden Tarin Vey, design '
    'a technically safe anterior ocular profile variant. The final image is a sculpt-quality benchmark only. Prior lid '
    'cross-section, horizontal warp, pigment and brow framing trials did not improve the full portrait. Reviewers still '
    'see a convex smooth ocular insert. The current optical pole is Y -56.18 mm while the upper and lower central '
    'wet margin is around Y -51.1 mm. The broad dome can read forward of the lower roll. Reduce the dome projection '
    'inside the exposed aperture by moving its center 1.3–2.5 mm toward posterior +Y, easing continuously to zero '
    'well before the physical lid contact band. Keep every actual eyelid body vertex, contact location, projected iris '
    'center, skin and iris color, eye spacing, and eye object transform fixed. The wet edge remains the same ellipse. '
    'The glare/iris on the deformed surface stays on current geometry UVs; no deliberate gaze tilt. Keep a shallow '
    'convex anterior profile, no inverted dish or isolated ring ridge, and no edits at all on the rear hemisphere. '
    'The local Blender harness passes positive in-plane clearance distance from the existing wet aperture boundary '
    'in world metres, negative outside. Use the gradient to preserve a fixed transition strip around lid contact. '
    'Return strict JSON with rationale and operation_code implementing tarin_optic_profile_offset(side, point, '
    'signed_clearance_xz, strength), returning a nonnegative Y-only float delta in world metres, up to .0026. '
    'Input point is world Vector, -Y is anterior, strength is .7 or 1. Please use compact smooth interpolants, '
    'stdlib math only. Do not claim Blender results. Source Blender measurements in mm follow. '
    + json.dumps(evidence, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey reduce anterior eye convexity inside the fixed eyelid opening',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-optic-profile-response.json').open('x') as stream:
    json.dump({'source_file': source['file'], 'source_sha256': source['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the ocular profile operation')
print(response['session_id'])
