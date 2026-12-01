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
    'lamella_trial': folder / 'native-c140-lamella-validation.json',
    'lamella_review': folder / 'native-c140-lamella-blind-review/independent-review.json',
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
assert data['lamella_trial']['editable_neutral_foundation_sha256'] == source['sha256']
assert data['lamella_review']['validation_sha256'] == digest(files_by_role['lamella_trial'])
last = _extract_json(data['lamella_review']['response']['text'])
assert last['visual_tie'] and last['preferred_candidate'] is None
world_bounds = {side: row['globe_world_bounds_mm']
                for side, row in data['rails']['measurements']['eyes'].items()}
prompt = (
    'Load the requested native Blender skills. Make a real broader-eye shape test for original adult fantasy warden '
    'Tarin Vey. The supplied actual portraits show a technically seated but visually stamped eye opening. A change in '
    'lower lid width from .32 to .96 mm tied at portrait scale. Larger vertically rounded eyes previously made him '
    'look wide-eyed. Design a recognizably different tapered horizontal silhouette with sharper but anatomically '
    'plausible angular returns at both corners, keeping the central eye height, dark amber gaze and adult neutral '
    'expression. Reshape the ocular shell and the lid together with the SAME smooth spatial deformation. Preserve '
    'the exact anterior iris and pupil vertices with an untouched inner support zone (the Blender harness passes a '
    'measured per-eye protection rectangle as X and Z world bounds; the complete rectangle must have zero offset). '
    'No scaling of the whole eyeball object or iris. Outside that zone, use an invertible shape with modest horizontal '
    'expansion growing toward both canthi and a small outward lift or medial taper that retains the upper/lower shape '
    'hierarchy. Target 1.8–3.5 mm added aperture width at full strength, at most .45 mm height change. Existing width '
    '25.74 mm and central height 9.59 mm. Current signed X extremes 19.06 to 44.80 mm. Current in/out Z1654.15/1655.73 '
    'mm. Per-eye starting center is about X±31.93, Z1655 mm. The eye mesh extents are '
    + json.dumps(world_bounds, separators=(',', ':')) +
    '. The last image is a sculpt-quality benchmark only. Return strict JSON with short rationale and operation_code. '
    'Implement tarin_eye_shape_offset(side, point, protected_rect, strength) returning world-metre Vector offset, '
    'where protected_rect gives (x_min,x_max,z_min,z_max) in metres, world signed X, and every point inside that '
    'rectangle stays unchanged at all Y. Function is called on every paired globe vertex and every registered wet '
    'vertex 7–12 with identical parameters, so contacts remain in one shared shape. Use an optional shallow signed '
    'vertical return that is continuous, but hold the iris itself exactly. Max offsets 2.3 mm X, .9 mm Z, zero Y. '
    'The Blender harness will fade your deformation across dry rails 0–6 out to stationary surrounding skin. '
    'Fixed nose, gaze line, scar, cheek, shader and topology. strength is .7 or 1. Use mathutils and math only, '
    'no Blender access or filesystem. Do not claim visual or technical results, which Blender must test.'
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey reshape the eye silhouette with an iris-preserving shared deformation',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-eye-shape-warp-response.json').open('x') as stream:
    json.dump({'source_file': source['file'], 'source_sha256': source['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the shared eye-shape warp')
print(response['session_id'])
