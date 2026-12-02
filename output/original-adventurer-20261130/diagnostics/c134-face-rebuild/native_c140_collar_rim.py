from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
proof = folder / 'study-c140-chin-collar-validation.json'
atlas = folder / 'c140-chin-collar-study-rim-atlas.json'
trial = folder / 'native-c140-chin-collar-validation.json'
review = folder / 'native-c140-chin-collar-blind-review/independent-review.json'
working = folder / 'saved-c140-lid-relief-validation.json'
inputs = (proof,atlas,trial,review,working,base/'design-spec.md')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


previous = read(proof)
saved = previous['saved_foundation']
source = folder / saved['file']
record = read(atlas)
assert digest(source)==saved['sha256']==record['candidate_sha256'] and saved['diagnostic_only']
assert record['source_reopen_sha256']==digest(proof)
assert read(trial)['source_sha256']==previous['source_sha256']==read(working)['saved_foundation']['sha256']
decision = read(review)
assert decision['validation_sha256']==digest(trial)==saved['comparison_validation_sha256']
assert digest(review)==saved['review_sha256']
result = _extract_json(decision['response']['text'])
assert decision['panels'][result['preferred_candidate']]=='full' and saved['visible_regressions']
wanted = {('face_front','lookdev'),('face_three_quarter','lookdev'),('face_side','clay')}
variants = [v for v in read(trial)['study']['variants'] if v['label'] in ('source','full')]
frames = [r for v in variants for r in v['renders'] if (r['view'],r['mode']) in wanted]
assert len(frames)==6 and all(digest(Path(r['path']))==r['sha256'] for r in frames)
images = [Path(r['path']) for r in frames]+[root/'references/zelda/zelda_face_hair.png']
measure = record['measurements']
angles = measure['top_rim_angle_degrees']
front = {
    i: [round(angles[i],2), round(p['source_mm'][2],3), round(p['study_mm'][2],3),
        measure['fixed_portrait_camera_xy_px']['study']['face_front'][i][:2]]
    for i,p in measure['native_controls'].items() if i in angles and abs(angles[i])<=95.
}
prompt = (
    'Load the native Blender skills. Fair the high standing collar of original adult Tarin Vey. The first three '
    'attachments are the current working model, the next three the preferred editable study, and the last a '
    'quality benchmark. The study visibly improved jaw clearance in three-quarter and profile; independent review '
    'flagged a mild wave in the front rim. The lip release and face are complete for this local decision; hold '
    'all skin, eye, pose, other clothes and materials exact. Edit only the existing standing collar shape. '
    'The wave is tied to the previous steep dip. At true collar angles 0, 8, 16.5, 24.9, 33.4, 42.4, 52.3 '
    'the existing top offsets from the undeformed base are approximately -5.35, -5.35, -4.78, -2.80, -.88, '
    '-.07, 0 mm. The projected study rim rises by about 3.6 and 3.5 pixels between the 16.5, 24.9 and 33.4 '
    'stations. Spread the transition through more of the side arc instead of making the wave deeper or copying '
    'the original steep action. Keep useful front clearance, thick trim and the raised rear working collar. '
    'In the true center (the actual ring center Y is near +32mm), design two smooth top cues fair and broad. '
    'For fair use a central lowering around 4.9–5.0 mm relative to the original base and smoothly relax into the '
    'side through 65–74 degrees. For broad keep about 5.1–5.25 mm at center with a wider shallower rise to zero '
    'before 78 degrees. A reasonable target shape starts roughly -5,-4.9,-4.6,-4.05,-3.3,-2.45,-1.55,-.6 '
    'at angles 0,8,16.5,25,33.5,42.5,52.5,64, with variations justified by the two trials. Aim for one smooth '
    'contour in projection and similar lower-to-upper thickness rather than a sharp central sag or a narrow '
    'side-lobe. Three-quarter minimum projected clearance should stay near the valid moderate predecessor '
    '(about 8 px) while the new rim looks natural. Taper to the original anchored bottom using its existing '
    'five control rings. After deforming the controls the Solidify modifier makes the inner side; do not '
    'modify thickness or radial dimensions. All vertices may shift only in world Z. '
    'Return JSON with rationale and operation_code defining plan_tarin_collar_rim(original, current, '
    'columns, angles, allowed, variant) returning (displacements, diagnostics). original and current are '
    'dictionaries native ID -> world Vector in metres, measured at the saved study. columns maps 0..31 to '
    'lists of five IDs ordered bottom to top. angles maps column to signed angle in degrees around the true '
    'center. allowed includes upper rings in the front or near-side arc. Return displacement RELATIVE TO '
    'current, in world metres, only for allowed IDs. Current plus delta should match the new overall taper; '
    'do not apply a new full lowering directly onto the studio shape. Mode fair or broad; max absolute '
    'delta 4 mm. Use only math or mathutils, no Blender calls, filesystem or material changes. '
    'The measured top rim values by native ID are [true angle, original Z mm, current Z mm, current XY px]: '
    +json.dumps(front,separators=(',',':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model,prompt,files=images,skill_root=root/'.opencode/skills',
    skill_ids=('character-artist','stylized-style','sculpting','cloth-sim'),producer_variant='medium',
    timeout_sec=320,title='Tarin Vey fair the front collar rim without losing jaw clearance',
)
failure = response_failure(response,model)
answer = _extract_json(response['text'])
with (folder/'native-c140-collar-rim-response.json').open('x') as stream:
    json.dump({'source_file':source.name,'source_sha256':saved['sha256'],
               'inputs':{str(p.relative_to(base)):digest(p) for p in inputs},
               'images':{str(p.relative_to(root)):digest(p) for p in images},
               'response':response,'prompt':prompt,'failure':failure},stream,indent=2)
    stream.write('\n')
if failure or not answer or not isinstance(answer.get('operation_code'),str):
    raise RuntimeError(failure or 'No native collar rim operation')
print(response['session_id'])
