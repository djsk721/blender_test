from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
directory = Path(__file__).resolve().parent
fit_path = directory / 'projected-proportions-fit.json'
measurements = json.loads(fit_path.read_text())['checkpoints']['ckpt_174']
audit = json.loads((base / 'production-review-continuation-121.json').read_text())['latest_reviewed_face']
source = base / audit['file']
assert sha256(source.read_bytes()).hexdigest() == audit['sha256'] == measurements['checkpoint_sha256']
previous_path = directory.with_name('c174-face-structure-audit') / 'blind-comparison/independent-comparison.json'
previous = json.loads(previous_path.read_text())
preferred = _extract_json(previous['response']['text'])['preferred_candidate']
assert previous['choices'][preferred] == 'source'
views = {row['view']: row for row in json.loads((base / audit['render_evidence']).read_text())}
images = []
for key in ('face_front_material', 'face_three_quarter_material'):
    img = Path(views[key]['path']).resolve()
    assert sha256(img.read_bytes()).hexdigest() == views[key]['sha256']
    images.append(img)
images.append(root / 'references/zelda/zelda_face_hair.png')
facts = {}
for side, item in measurements['measurements']['eyes'].items():
    trials = {}
    for variant in item['results'][1:]:
        assert not variant['failed_column_and_rail'] and variant['feasible_orbital_vertices'] == 128
        trials[variant['name']] = {k: variant[k] for k in ('projected_aperture_width_and_height_mm',
                                                         'largest_contact_translation_mm', 'max_signed_residual_mm',
                                                         'globe_scale', 'posterior_m')}
    facts[side] = trials
prompt = (
    'Load native character-artist, stylized-style, sculpting and retopology. Author actual Blender dry and return skin field for '
    'an original adult Tarin Vey whose technically clean current narrow lids still read as cutouts. '
    'The first two images are current Blender portraits. The third is only a benchmark for readable stylized anatomy. '
    'Two earlier tiny width changes and a complete dry-wall loft were tested and lost independent comparisons. '
    'This trial deliberately changes the original eye proportion vertically with quite small width gain and seats the existing '
    'eyeballs 0.8 or 1.2 mm deeper. The two measured aperture heights are about 11.15 and 11.82 mm versus 9.71 mm. '
    'Blender already solved all 128 paired wet and posterior-return vertices per eye to the scaled original globe with less than '
    '0.0015 mm signed contact drift. The existing packed iris and gaze orientation are preserved. '
    'Keep C174 upper-lid curvature as the starting form and carry its rounded arc into the new fitted aperture. Build a clear '
    'subordinate lower lid, softly seated canthi, and a relaxed alert expression. Avoid sudden compressions where the source outer '
    'skin is fixed. Blend the outer skin toward its pinned r0 seam with both spatial continuity and local anatomy. '
    'Return only JSON with operation_code, rationale, technical_risks and target_predictions. Define '
    'plan_proportion_skin(points, orbit_ids, locked, fitted_offsets, style) returning (dict[int, Vector world-metre offsets], '
    'JSON-friendly diagnostics). points is dict[int, world-space Vector]. orbit_ids contains 64 columns of 13 ids per side. '
    'Rows 0 and 12 are fixed boundaries. Rows 1–6 are external dry skin, 7 is wet margin, 8 is the posterior wet return, and 9–11 '
    'are interior tissue. fitted_offsets provides exact Blender-evaluated offsets in metres for every r7 and r8 vertex, '
    'supply them unchanged. Use the measured orientation and the whole column field to distribute a coherent surface. '
    'You may include a modest anatomical upper/lower section correction on dry rows only if it supports the larger form. '
    'Worst local movement 3.0 mm. Do not move locked vertices, non-orbital anatomy, the repaired stitch neighborhoods or scar. '
    'The actual globe transforms are handled by the Blender harness outside this function. Pure Python, math and mathutils Vector '
    'only, under 110 lines. Two style labels are taller_recessed and strong_taller_recessed. Measured support: '
    + json.dumps(facts, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
skills = ('character-artist', 'stylized-style', 'sculpting', 'retopology')
reply = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills', skill_ids=skills,
    producer_variant='high', timeout_sec=365, title='Tarin Vey measured taller, deeper-set eye construction',
)
failure = response_failure(reply, model)
operation = _extract_json(reply['text'])
with (directory / 'native-eye-proportion-author-response.json').open('x') as receipt:
    json.dump({
        'source': audit['file'], 'source_sha256': audit['sha256'],
        'measurements_sha256': sha256(fit_path.read_bytes()).hexdigest(),
        'previous_review_sha256': sha256(previous_path.read_bytes()).hexdigest(),
        'inputs': {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in images},
        'failure': failure, 'response': reply, 'prompt': prompt,
    }, receipt, indent=2)
    receipt.write('\n')
if failure or operation is None:
    raise RuntimeError(failure or 'Native author returned no structured geometry')
print(reply['session_id'])
