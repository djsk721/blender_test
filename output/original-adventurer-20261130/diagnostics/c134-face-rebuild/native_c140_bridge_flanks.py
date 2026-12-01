from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
source_path = folder / 'saved-c140-refined-face-foundation-validation.json'
trace_path = folder / 'c140-refined-canthus-occlusion.json'
trial_path = folder / 'native-c140-contacting-lids-validation.json'
review_path = folder / 'native-c140-contacting-lids-blind-review/independent-review.json'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


saved = json.loads(source_path.read_text())['saved_foundation']
trace = json.loads(trace_path.read_text())
assert trace['source_sha256'] == saved['sha256'] == digest(folder / saved['file'])
assert trace['source_snapshot_sha256'] == digest(source_path)
review = json.loads(review_path.read_text())
assert not review['failure'] and digest(trial_path) == review['validation_sha256']
decision = _extract_json(review['response']['text'])
assert review['panels'][decision['preferred_candidate']] == 'source' and not decision['visual_tie']
current = json.loads(trial_path.read_text())
assert current['editable_neutral_foundation_sha256'] == saved['sha256']
images = current['measurements']['variants'][0]['renders']
views = [('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay'), ('eyes_far_quarter', 'clay')]
by_view = {(row['view'], row['mode']): row for row in images}
files = [Path(by_view[view]['path']) for view in views]
assert all(digest(img) == by_view[view]['sha256'] for img, view in zip(files, views, strict=True))
files.append(root / 'references/zelda/zelda_face_hair.png')
compact = {}
for side, information in trace['measurements'].items():
    compact[side] = {}
    for angle in ('portrait_far', 'steep_far'):
        data = information['profiles'][angle]
        compact[side][angle] = {
            'camera_world_mm': data['camera_world_mm'],
            'medial_samples': data['samples_by_zone']['medial'],
            'blocking_skin_faces': data['frequent_medial_occluders'][:8],
        }
prompt = (
    'Load native character-artist, sculpting, retopology and stylized-style. Refine the transition from the broad upper '
    'nasal bridge to the medial orbit of Tarin Vey, an original adult fantasy warden. Images 1–4 are current Blender '
    'renders; image 5 is only a sculpt-quality benchmark. The independent reviewer chose the source over both narrowed '
    'eye openings. The source has the better upper arc and lowers are supported. All look stable from the front. '
    'The steep far eye truncates at the bridge, and a fresh ray trace shows the blocker is the nose wall around X ±6 mm '
    'and Z 1652–1659 mm, roughly 27–35 mm in front of the globe. The eyelid folds only blocked one medial sample per eye. '
    'Make the turn from dorsal bridge into the orbital plane clearer and less abrupt by sculpting the upper flank. '
    'Keep the dorsal centerline, broad original tip, nose-wing scale, exact eye openings and gaze, scar and brow. '
    'A natural amount of far eye occlusion remains. Aim for a subtle relief shift that can be seen at portrait scale '
    'without a new groove or pinched nasal root. Use actual supplied positions and rounded asymmetric anatomy. '
    'Return JSON with rationale and operation_code implementing '
    'plan_c140_bridge_flanks(points, adjacency, visible, locked, strength). Return '
    '(dict[int, world-metre Vector offsets], diagnostics dict). points maps stable IDs to world Vector. '
    'All registered eye bands and forehead scar support are locked. Editable vertices have 0.002 < |X| < .019 m, '
    '1.640 < Z < 1.674 m, and Y < -.050 m and are on a front visible skin patch. World −Y is forward. Prefer depth '
    'movement that fades smoothly to zero. Keep the centerline profile exactly. Limit total displacement to 2.8 mm '
    'and lateral or vertical changes to 0.35 mm. Strengths 0.7 and 1.0. Use no Blender scene access, I/O, '
    'external dependencies or magic methods. The diagnostic is paired front-open globe samples traced into oblique '
    'views. It measures occlusion of a fixed reference population; body IDs and exact blocking hits follow. '
    + json.dumps(compact, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=files, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'sculpting', 'retopology', 'stylized-style'),
    producer_variant='high', timeout_sec=530, title='Tarin Vey refine the bridge flank into the medial orbit',
)
failure = response_failure(response, model)
operation = _extract_json(response['text'])
with (folder / 'native-c140-bridge-flanks-response.json').open('x') as output:
    json.dump({'source_file': saved['file'], 'source_sha256': saved['sha256'],
               'measurements': {p.name: digest(p) for p in (source_path, trace_path, trial_path, review_path)},
               'attachments': {str(p.relative_to(root)): digest(p) for p in files},
               'prompt': prompt, 'failure': failure, 'response': response}, output, indent=2)
    output.write('\n')
if failure or not operation or not isinstance(operation.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return a structured bridge operation')
print(response['session_id'])
