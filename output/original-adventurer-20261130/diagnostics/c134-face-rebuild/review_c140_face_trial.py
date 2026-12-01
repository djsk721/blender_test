from hashlib import sha256
import json
from pathlib import Path
import sys

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json, compose_sheet


root = Path.cwd()
directory = Path(__file__).resolve().parent
base = directory.parent.parent
kind = 'orbital' if sys.argv[1:] == ['--orbital'] else 'oral'
assert not sys.argv[1:] or kind == 'orbital'
validation_file = directory / f'native-c140-{kind}-rebuild-validation.json'
validation = json.loads(validation_file.read_text())
assert CheckpointManager(base / 'production-02').verify('ckpt_140').sha256 == validation['source_sha256']
proof = validation['measurements']
if kind == 'orbital':
    assert proof['source_restored']
    approved = {row['label']: row['renders'] for row in proof['variants'] if row['technical_pass']}
else:
    assert proof['restored'] and proof['cage_matches_registered_topology']
    approved = {
        'moderate' if row['strength'] < 1. else 'full': row['renders']
        for row in proof['variants'] if row['technical_pass']
    }
    approved['source'] = proof['source_renders']
assert 'source' in approved and len(approved) > 1
mapping = {
    panel: label for panel, label in zip('ABC', (label for label in ('source', 'full', 'moderate') if label in approved))
}
output = directory / f'native-c140-{kind}-blind-review'
output.mkdir(exist_ok=True)
submissions = {}
inputs = []
views = [('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay')]
if kind == 'orbital':
    views += [('face_three_quarter', 'clay'), ('eyes_three_quarter', 'clay'), ('eyes_far_quarter', 'clay')]
else:
    views += [('mouth_oblique', 'clay'), ('mouth_profile', 'clay')]
for view, mode in views:
    selection = []
    for panel, label in mapping.items():
        indexed = {(row['view'], row['mode']): row for row in approved[label]}
        item = indexed[view, mode]
        path = Path(item['path'])
        assert path.stat().st_size == item['bytes']
        assert sha256(path.read_bytes()).hexdigest() == item['sha256']
        selection.append((panel, path))
    name = f'{view}_{mode}'
    sheet = compose_sheet(selection, output / f'{name}.png', tile=600, cols=len(selection))
    assert sheet is not None
    inputs.append(sheet)
    submissions[name] = {p: str(path.relative_to(base)) for p, path in selection}
reference = root / 'references/zelda/zelda_face_hair.png'
inputs.append(reference)
prompt = (
    'Blindly compare the camera-matched Blender images of the same original adult fantasy adventurer. The final image is '
    'a quality benchmark for clean facial form. Judge which mouth has the clearest natural neutral contact, readable upper '
    'and lower lips, and mouth corners that flow into the cheek. Examine the oblique and profile closeups for excessive '
    'overhang, intersecting surfaces, a straight cut line, double seams, a dimple, flattened vermilion, or profile drift. '
    'Then judge whether any difference is meaningful in front and three-quarter at normal portrait scale. Check that the '
    'eyes, cheekbone, nose, jaw and original identity hold. Do not judge unfinished scalp or costume. Ties are allowed. '
    'Return strict JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, evidence_by_view, '
    'visible_regressions_by_candidate, and unresolved_face_defects. Do not infer how a sculpt was authored.'
)
if kind == 'orbital':
    prompt = (
        'Independently compare the anonymized, camera-matched Blender portraits of the same original fantasy warden. '
        'The final image is a quality benchmark for the clarity of the 3D forms. In the front and three-quarter color renders, '
        'judge whether the upper lid looks like a discernible continuous volume that wraps the eye and whether the inner '
        'and outer corners are seated. Judge whether the lower lid rolls into the raised cheekbone and whether the brows '
        'and nasal root still frame the eyes. Check the clay closeups from both sides for pinches, grooves, separate '
        'raised rings, detached visible sclera, floating eyes, or changes in gaze or scar. Judge which differences remain '
        'visible in the full portrait and whether nose, lips, cheek, and original character identity hold. Ties are allowed. '
        'Return strict JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, evidence_by_view, '
        'visible_regressions_by_candidate, and unresolved_face_defects. Do not guess how the geometry was authored.'
    )
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=inputs, timeout_sec=300, title=f'Tarin Vey independent C140 {kind} comparison',
)
failure = response_failure(response, model)
assert response['session_id'] != validation['model_author_session']
with (output / 'independent-review.json').open('x') as dest:
    json.dump({'source_sha256': validation['source_sha256'], 'validation_sha256': sha256(validation_file.read_bytes()).hexdigest(),
               'panels': mapping, 'views': submissions, 'model': model, 'response': response,
               'prompt': prompt, 'failure': failure,
               'submitted_images': {p.name: sha256(p.read_bytes()).hexdigest() for p in inputs}}, dest, indent=2)
    dest.write('\n')
if failure or not _extract_json(response['text']):
    raise RuntimeError(failure or 'Blind reviewer did not return a structured oral review')
print(response['session_id'])
