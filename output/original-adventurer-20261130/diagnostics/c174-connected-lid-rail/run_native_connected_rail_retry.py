from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
directory = Path(__file__).resolve().parent
probe_path = directory / 'connected-lid-rail-feasibility.json'
probe = json.loads(probe_path.read_text())['checkpoints']['ckpt_174']
facts = probe['measurements']
assert facts['new_vertices'] == facts['new_quads'] == facts['new_vertices_with_four_manifold_edges'] == 128
assert facts['shape_layers_loaded'] == facts['scene_shape_keys'] == 66
assert facts['interpolated_shape_layer_max_error_m'] == 0.
audit = json.loads((base / 'production-review-continuation-121.json').read_text())['latest_reviewed_face']
assert audit['sha256'] == probe['checkpoint_sha256'] == sha256((base / audit['file']).read_bytes()).hexdigest()
review_path = directory.with_name('c174-eye-proportion') / 'blind-comparison/independent-comparison.json'
review = json.loads(review_path.read_text())
observations = _extract_json(review['response']['text'])
assert review['choices'][observations['preferred_candidate']] == 'source'
views = {v['view']: v for v in json.loads((base / audit['render_evidence']).read_text())}
images = []
for name in ('face_three_quarter_material',):
    row = views[name]
    image = Path(row['path']).resolve()
    assert sha256(image.read_bytes()).hexdigest() == row['sha256']
    images.append(image)
images.append(root / 'references/zelda/zelda_face_hair.png')
prompt = (
    'Load native character-artist, stylized-style, sculpting and retopology. Sculpt the connected lower lids and inner corners '
    'of adult original Tarin Vey. Image one is the existing Blender model. Image two is only for quality. '
    'Each eye now has a 64-point strip inserted halfway from row 6 dry rim to row 7 wet margin. C174 eye aperture and globe are '
    'fixed. Shape the strip into a subordinate lower-lid turn with a small medial rounding. Taper to zero at the upper apex. '
    'Aim for a broad natural transition, with no ridge or eye contact loss. '
    'Return only JSON with operation_code and rationale. Define plan_connected_rail(points, orbit_ids, inserted_ids, locked, strength) '
    'returning (dict[int, world-metre Vector offsets], diagnostics dict). points is dict[int, Vector], orbit_ids is L/R to 64x13 '
    'vertex IDs, inserted_ids is L/R to 64 matching new IDs. Row 7 is the fixed wet aperture. Move only new IDs and optional dry '
    'rows 5 and 6. Never edit locked IDs. Max movement 1.2 mm. Strength .7 or 1.0. '
    'Use a direct compact field of around 50 Python lines and mathutils Vector only. No I/O or Blender scene access.'
)
model = 'openai/gpt-6.2-sol'
skills = ('character-artist', 'stylized-style', 'sculpting', 'retopology')
reply = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills', skill_ids=skills,
    producer_variant='high', timeout_sec=290, title='Tarin Vey integrated extra eyelid rail and canthal sculpt',
)
failure = response_failure(reply, model)
operation = _extract_json(reply['text'])
with (directory / 'native-connected-rail-retry-response.json').open('x') as receipt:
    json.dump({
        'source': audit['file'], 'source_sha256': audit['sha256'],
        'subdivision_study_sha256': sha256(probe_path.read_bytes()).hexdigest(),
        'previous_blind_comparison_sha256': sha256(review_path.read_bytes()).hexdigest(),
        'input_sha256': {str(i.relative_to(root)): sha256(i.read_bytes()).hexdigest() for i in images},
        'failure': failure, 'response': reply, 'prompt': prompt,
    }, receipt, indent=2)
    receipt.write('\n')
if failure or operation is None:
    raise RuntimeError(failure or 'Native author did not return structured sculpt operation')
print(reply['session_id'])
