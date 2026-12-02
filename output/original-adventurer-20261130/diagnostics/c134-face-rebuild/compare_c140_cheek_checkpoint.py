from hashlib import sha256
import json
from pathlib import Path
import sys

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json, compose_sheet


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


folder = Path(__file__).resolve().parent
root = Path.cwd()
panels = {'A': 'collar-rim', 'B': 'cheek-sections'}
comparison = folder / 'formal-cheek-sections-comparison'
verify_recorded = sys.argv[1:] == ['--verify-recorded']
assert not sys.argv[1:] or verify_recorded
if not verify_recorded:
    comparison.mkdir(exist_ok=False)
renders = {}
scenes = {}
for panel, name in panels.items():
    stage = folder / f'formal-{name}-review'
    formal = stage / 'face-gate-report.json'
    evidence = stage / 'renders/evidence.json'
    reopen = folder / f'saved-c140-{name}-validation.json'
    candidate = read(reopen)['saved_foundation']
    scene = folder / candidate['file']
    gate = read(formal)
    assert digest(scene) == candidate['sha256'] == gate['candidate_sha256']
    assert gate['reopen_proof_sha256'] == digest(reopen) and gate['technical_passed']
    assert not gate['face_gate_passed'] and len(set(gate['aggregate']['reviewer_session_ids'])) == 3
    renders[panel] = {row['view']: row for row in read(evidence)}
    assert len(renders[panel]) == 9
    for row in renders[panel].values():
        assert digest(Path(row['path'])) == row['sha256']
    scenes[panel] = {
        'scene': scene.name, 'sha256': candidate['sha256'], 'formal_review_sha256': digest(formal),
        'render_evidence_sha256': digest(evidence),
        'reviewer_sessions': gate['aggregate']['reviewer_session_ids'], 'producer_sessions': gate['producer_sessions'],
    }
assert renders['A'].keys() == renders['B'].keys()
images = []
for view in renders['A']:
    path = comparison / f'{view}.png'
    if not verify_recorded:
        rows = [(panel, Path(renders[panel][view]['path'])) for panel in panels]
        assert compose_sheet(rows, path, tile=560, cols=2) == path
    images.append(path)
images.append(root / 'references/zelda/zelda_face_hair.png')
prompt = (
    'Independently compare candidate A (left) and candidate B (right) in the paired fixed-camera Blender '
    'images of original adult Tarin Vey. They share the same design: a young warden with warm umber skin, '
    'amber eyes, a broad nose with a shallow bridge rise, a tapered square jaw, rounded human ears, a '
    'small scar through the right brow, and a practical climbing silhouette. The final attachment is only '
    'a benchmark for consistent, readable modeling. Identify whether either candidate is the stronger '
    'overall face to continue sculpting. Evaluate the iris and lid read, cheek-to-muzzle and jaw plane definition, '
    'adult character identity, profile, consistency across views, surface quality and silhouette. Determine '
    'whether hair, costume, materials, or posture visibly differ and cite a view if they do. Look for any '
    'tradeoff on the far cheek, an over-smoothed cheekbone, a detached bright patch, an abrupt orbit, a mouth '
    'change, or an awkward silhouette. Use only portrait-scale evidence to break a tie; a shared defect is '
    'not a regression. Both may need more work. Return strict JSON with preferred_candidate (A, B or null), '
    'visual_tie (boolean), material_view_evidence, clay_view_evidence, body_view_evidence, '
    'visible_regressions_by_candidate (array per panel), and unresolved_face_defects.'
)
model = 'openai/gpt-6.2-sol'
receipt = comparison / 'independent-review.json'
image_hashes = {path.name: digest(path) for path in images}
if verify_recorded:
    written = read(receipt)
    assert written['scenes'] == scenes and written['panels'] == panels and written['prompt'] == prompt
    assert written['submitted_images'] == image_hashes
    response, failure = written['response'], written['failure']
    assert failure == response_failure(response, model)
else:
    response = invoke_opencode_gpt(
        model, prompt, files=images, timeout_sec=275,
        title='Tarin Vey compare two exact editable checkpoints in formal views',
    )
    failure = response_failure(response, model)
    written = {
        'scenes': scenes, 'panels': panels, 'prompt': prompt, 'response': response, 'failure': failure,
        'submitted_images': image_hashes,
    }
    with receipt.open('x') as stream:
        json.dump(written, stream, indent=2)
        stream.write('\n')
if failure:
    raise RuntimeError(failure)
answer = _extract_json(response['text'])
assert answer['preferred_candidate'] in (None, *panels)
assert isinstance(answer['visual_tie'], bool) and answer['visual_tie'] == (answer['preferred_candidate'] is None)
regressions = answer['visible_regressions_by_candidate']
if isinstance(regressions, list):
    assert len(regressions) == len(panels)
    regressions = {row['candidate']: row['regressions'] for row in regressions}
assert regressions.keys() == panels.keys() and all(isinstance(items, list) for items in regressions.values())
assert response['session_id'] and all(
    response['session_id'] not in record['reviewer_sessions'] + record['producer_sessions']
    for record in scenes.values()
)
print(response['session_id'], answer['preferred_candidate'])
