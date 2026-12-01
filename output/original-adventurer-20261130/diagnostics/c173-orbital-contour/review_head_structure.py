from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
directory = Path(__file__).resolve().parent
result = json.loads((directory / 'blender-revision-validation.json').read_text())
row = next(v for v in result['form']['variants'] if v['label'] == 'moderate')
assert row['technical_pass']
views = [('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'),
         ('face_side', 'clay'), ('face_three_quarter', 'clay')]
blind = json.loads((directory / 'blind-comparison/independent-comparison.json').read_text())
blind_images = {entry['path']: entry['sha256'] for group in blind['evidence'].values() for entry in group}
images = []
for view, mode in views:
    render = next(v for v in row['renders'][mode] if v['view'] == view)
    path = Path(render['path']).resolve()
    assert path.stat().st_size == render['bytes']
    assert sha256(path.read_bytes()).hexdigest() == blind_images[str(path.relative_to(base))]
    images.append(path)
images += [root / 'references/zelda/zelda_face_hair.png', root / 'references/zelda/zelda_official_art.png']
brief = (base / 'design-spec.md').read_text().split('## Costume and equipment')[0]
prompt = (
    'You are a fresh independent character art reviewer. Inspect the first four actual Blender images as one original fantasy-adventurer face. '
    'The final two images are execution quality benchmarks for visual clarity and deliberate choices. Judge original-design adherence using '
    'only this abbreviated design brief. ' + brief + '\n'
    'Give the single highest-impact structural revision across the full facial portrait. Anchor it in geometry and check separate front, '
    'three-quarter and side observations. Which existing broad planes, proportions, or turning forms make this face read less deliberately sculpted '
    'than the benchmark quality? Link the local eyes, brow arch, and volume of the cheek or midface if the images show that relationship. '
    'The fix must affect the portrait read rather than require pixel inspection. Do not change the intentional original identity, age, scar, nose '
    'concept or palette. Assess facial anatomy now; costume and hair will have separate stages. '
    'Return only strict JSON with dominant_portrait_defect, evidence_by_view, highest_impact_facelift, '
    'landmarks_to_preserve, measurable_directions_if_visible, and full_head_acceptance. '
    'Use a short text description for the revision instead of code. Mark dimensions as unknown if the images do not support them. '
    'Do not score or approve the candidate in this diagnostic.'
)
model = 'openai/gpt-6.2-sol'
reply = invoke_opencode_gpt(model, prompt, files=images, timeout_sec=250, title='Tarin Vey independent full-portrait structure review')
failure = response_failure(reply, model)
parsed = _extract_json(reply['text'])
assert reply['session_id'] != result['model_author_session']
with (directory / 'independent-head-structure.json').open('x') as report:
    json.dump({
        'candidate_reason': 'Fresh full-head facial review of the technically passing moderate contour.',
        'source_sha256': result['source_sha256'], 'reviewer_id': model, 'failure': failure,
        'input_sha256': {str(image.relative_to(root)): sha256(image.read_bytes()).hexdigest() for image in images},
        'prompt': prompt, 'findings': parsed, 'response': reply,
    }, report, indent=2)
    report.write('\n')
if failure or not parsed:
    raise RuntimeError(failure or 'No parseable independent findings')
print(reply['session_id'])
