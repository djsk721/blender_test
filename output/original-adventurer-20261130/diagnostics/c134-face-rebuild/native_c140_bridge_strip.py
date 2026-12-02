from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


directory = Path(__file__).resolve().parent
base = directory.parent.parent
root = Path.cwd()
proof = directory / 'saved-c140-collar-rim-validation.json'
atlas_file = directory / 'c140-collar-rim-bridge-controls.json'
gate = directory / 'formal-collar-rim-review/face-gate-report.json'
previous_trial = directory / 'native-c140-midface-surface-refit-validation.json'
previous_review = directory / 'native-c140-midface-surface-refit-blind-review/independent-review.json'
inputs = (proof, atlas_file, gate, previous_trial, previous_review, base / 'design-spec.md')


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


saved = read(proof)['saved_foundation']
source = directory / saved['file']
atlas, prior, blind = (read(p) for p in (atlas_file, previous_trial, previous_review))
assert digest(source) == saved['sha256'] == atlas['candidate_sha256'] == prior['source_sha256']
assert atlas['source_reopen_sha256'] == digest(proof) and atlas['review_sha256'] == digest(gate)
assert read(gate)['candidate_sha256'] == saved['sha256'] and not read(gate)['face_gate_passed']
assert not blind['failure'] and blind['validation_sha256'] == digest(previous_trial)
previous = _extract_json(blind['response']['text'])
assert blind['panels'][previous['preferred_candidate']] == 'source'
neutral, = (v for v in prior['study']['variants'] if v['label'] == 'source')
wanted = {('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'lookdev'),
          ('nose_profile', 'clay'), ('nose_left_quarter', 'clay'), ('nose_right_quarter', 'clay')}
frames = [r for r in neutral['renders'] if (r['view'], r['mode']) in wanted]
assert len(frames) == len(wanted) and all(digest(Path(r['path'])) == r['sha256'] for r in frames)
images = [Path(r['path']) for r in frames] + [root / 'references/zelda/zelda_face_hair.png']
measurements = atlas['measurements']
prompt = (
    'Load the assigned native Blender skills. Sculpt a new lower sagittal bridge strip on original adult '
    'Tarin Vey. The first six images show the current editable head; the last is a form-quality benchmark. '
    'Prior vertex-only attempts pushed the upper nose into far iris sightlines at Z1650.45–1659.4mm. Moving '
    'the bump lower with the old cage restored the iris but steepened the upper edge and gave a squared '
    'profile break. The prior broad cheek attempt also isolated the malar highlight. Keep the current '
    'cheeks and orbital design in this controlled retopology scene. The original narrow side transition is '
    'useful if the new lower ridge can carry light into its sidewalls. The current lower native center '
    'segment has slope .373mm/mm from Z1639.88 to Z1644.76; the following segment reaches the original '
    'maximum .861mm/mm and cannot accept useful extra forward depth if its neighboring endpoints stay '
    'fixed. The lower edge midpoint at Z1642.32mm allows up to .91mm of forward movement while keeping a '
    'positive monotonic nasal silhouette and holding the original max slope. Use these dimensions '
    'sensibly. The broad tip and both alae must preserve the original shape. '
    'Blender will add five new midpoint control vertices. They are placed on existing edges of the '
    'evaluated native triangle structure. The named controls are center (edge 10340–10341), left_rail '
    '(8719–9134), right_rail (9558–9973), left_diagonal (9134–10341) and right_diagonal (9973–10341). '
    'All existing vertices are locked in this test. The split preserves every original triangle surface '
    'before sculpting, plus UV and weights. The diagonal controls sit between the two lower crest '
    'endpoints and should share the crest motion so the face does not form a pointed isolated center. '
    'Create two genuinely shaped alternative treatments. "soft" uses a shallower, broad continuous roll '
    'around center, with roughly .4–.52mm maximum anterior movement. "formed" uses roughly .61–.77mm '
    'center rise with a broad cap carried by the diagonal controls. Use strong transverse taper to the '
    'lateral rail and keep adjacent lower and upper silhouette smooth and monotonic. No XY lateral '
    'offset or Z movement in this trial; along Y only, negative world Y anterior. Limit center move to '
    '.81mm negative Y, diagonal moves to .78mm and rails to .45mm. Some controls can stay unchanged. '
    'Make deliberate variation across each strip instead of sharp new creases. Preserve both visible '
    'eyes, original brows and expression, cheekbone and tip. Do not alter older topology or skin. '
    'Return strict JSON with rationale and operation_code defining '
    'plan_tarin_bridge_strip(points, controls, variant). points maps new and original native IDs to '
    'world Vectors in metres, controls maps the five role names above to {id, parents} and variant is '
    'soft or formed. Return sparse vertex displacements in metres and JSON diagnostics. Use only math '
    'or mathutils. Do not mutate input points. Blender will check actual old and new triangulation, '
    'UVs, shape keys, gaze and side profile. Three-axis coordinates are measured in millimetres '
    'in the following real source atlas. '
    + json.dumps({'segments': measurements['segments'], 'faces': measurements['native_face_details'],
                  'native_coordinates_mm': measurements['native_vertex_positions_mm'],
                  'previous_blind_findings': previous['unresolved_face_defects']}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=310, title='Tarin Vey sculpt new controls below the iris sightlines',
)
failure = response_failure(response, model)
answer = _extract_json(response['text'])
with (directory / 'native-c140-bridge-strip-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': saved['sha256'], 'response': response, 'prompt': prompt,
        'inputs': {str(path.relative_to(base)): digest(path) for path in inputs},
        'images': {str(path.relative_to(root)): digest(path) for path in images},
        'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not answer or not isinstance(answer.get('operation_code'), str):
    raise RuntimeError(failure or 'The native production session returned no bridge sculpt operation')
print(response['session_id'])
