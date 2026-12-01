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
    'last_round': base / 'production-diagnostic-continuation-c140-eye-framing.json',
    'last_blind': folder / 'native-c140-scleral-gradient-blind-review/independent-review.json',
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
prior = _extract_json(data['last_blind']['response']['text'])
assert prior['visual_tie'] and prior['preferred_candidate'] is None
assert data['last_round']['working_editable_candidate']['sha256'] == source['sha256']
assert data['last_round']['studies']['scleral-gradient']['independent_review']['sha256'] == digest(files_by_role['last_blind'])
atlas = data['rails']['measurements']
notes = {key: value['y_mm'] for key, value in atlas['skin_samples']['L'].items()
         if int(key.split(',')[1]) >= 1663}
prompt = (
    'Load the requested native Blender skills. Re-sculpt the OSTEAL brow-to-upper-socket transition of original '
    'young adult warden Tarin Vey. The neutral, camera-matched Blender portraits are attached with a form-quality '
    'benchmark last. Latest three blind tests of lid cross section, wider opening and scleral pigment all tied. '
    'They point to a dark hard brow overhang and separate upper lid bead. The globe, wet rails and lip closure already '
    'fit the current geometry. This needs a broad light-catching change in orbital framing. Reduce peak overhang '
    'via a broad posterior change in the middle/superior bony brow, open the upper socket by bringing its recessed '
    'skin smoothly forward below that plane, and carry the difference into nasal root and temple as appropriate. '
    'A physical depth change of about 2–4 mm across connected skin should read in the full portrait. Keep central '
    'forehead silhouette, brow expression, scar anchor, glabella character, orbital margins 4–12, eyes, cheek and '
    'rest of face fixed. Keep brow masculine and recognizably Tarin. No raised circular ring, cut or trough beside '
    'the scar. Protected scar region and existing bare-face points are available through pinned IDs; taper '
    'naturally from stationary borders and lower rail 4. Do not change materials. '
    'Return strict JSON with rationale and operation_code implementing '
    'plan_tarin_brow_transition(points, orbits, adjacency, editable, pinned, strength). Return '
    '(dict[int, world-metre Vector offset], diagnostics dict). points are world Vectors. orbits maps L/R to 64 '
    'ordered 13-ID rows. Only move editable IDs and never pinned. Strength is .7 or 1. Use mathutils and math only. '
    'The relevant skin has |X| .006–.064 m, Z 1.658–1.710, Y -.111 to -.02. No coding for Blender context. '
    'Max 5.5mm total, .9mm XZ, taper fixed skin and rails. Negative Y anterior. Actual left surface Y by X,Z '
    'from ray-traced Blender sections in mm follows. '
    + json.dumps(notes, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey reshape the brow bone and upper socket as a connected plane',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-brow-transition-response.json').open('x') as stream:
    json.dump({'source_file': source['file'], 'source_sha256': source['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the connected brow transition operation')
print(response['session_id'])
