from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
directory = Path(__file__).resolve().parent
comparison = directory / 'measured-orbital-comparison.json'
facts = json.loads(comparison.read_text())
audit = json.loads((base / 'production-review-continuation-121.json').read_text())
source = audit['latest_reviewed_face']
assert source['checkpoint_id'] == 'ckpt_174'
assert sha256((base / source['file']).read_bytes()).hexdigest() == source['sha256']
assert facts['recorded_checkpoints']['ckpt_174'] == source['sha256']
assert all(value['globe_geometry_and_pose_exact_match'] for value in facts['eyes'].values())
views = {v['view']: v for v in json.loads((base / source['render_evidence']).read_text())}
images = []
for key in ('face_three_quarter_material', 'face_three_quarter', 'face_side'):
    v = views[key]
    image = Path(v['path']).resolve()
    assert sha256(image.read_bytes()).hexdigest() == v['sha256']
    images.append(image)
images.append(root / 'references/zelda/zelda_face_hair.png')
profiles = {name: item['sections']['ckpt_174']['profiles'] for name, item in facts['eyes'].items()}
prompt = (
    'Load native character-artist, stylized-style, sculpting and retopology. Author the exact geometric operation for original Tarin '
    'Vey, an adult fantasy warden. The first three images show saved C174 in material quarter, clay quarter, and clay profile. The final '
    'image is only a sculpted clarity benchmark. Three blind C174 reviewers see a shallow cutout and pinched corners instead of '
    'a visible eyelid wrap. The actual registered C134 and C174 eyes and poses are identical. Wet and return rails agree to 0.00024 mm. '
    'Apertures measure 25.509 x 9.715 mm. Widening them was already tested and was visually rejected. '
    'Replace the geometry of the dry eyelid sections by a new smooth, designed loft between the verified wet contact and outer skin, '
    'with a rounded upper-lid mass and quieter but distinct lower-lid turn, then a broad blend through both canthi. '
    'Treat the rails as redistribution of samples from newly authored continuous cross-sections, not small radial shifts of their '
    'existing shape. Use an eyelid-local frame derived from the measured oriented aperture and the columns across each globe. '
    'Choose different cubic or spline sections for the central upper, central lower, medial and lateral transitions, with smooth '
    'longitudinal interpolation. Use connected dry geometry only. Preserve a real deeply seated aperture, avoid a new knife crease '
    'or cosmetic lower rim. Preserve rows 0 and 7–12, the scar and previously repaired faces. The wet contact shape and gaze stay exact. '
    'Protect symmetry without erasing the character. Use the shape-key layer so the rest cage and original deformation data remain editable. '
    'Return only JSON with operation_code, rationale and target_predictions. Define plan_lofted_lid(points, orbit_ids, locked, strength) '
    'returning (dict[int, Vector offsets in world metres], JSON-friendly diagnostics). points is dict[int, evaluated Vector], '
    'orbit_ids maps L/R to 64 columns of 13 ordered ids. Row 0 is outer skin join, rows 1–6 are dry skin. Row 7 is wet margin, row 8 is '
    'posterior return, 9–12 inner return. Do not move locked points or anything outside rows 1–6. Maximum movement 3.5 mm. '
    'Strengths .7 and 1.0. The Blender harness measures new folds, collisions, clearance, shape key fit, visible globe and fixed landmarks. '
    'Use pure Python with math and mathutils Vector only. Keep under 120 lines. Here are actual old central row measurements in mm/degrees: '
    + json.dumps(profiles, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
skills = ('character-artist', 'stylized-style', 'sculpting', 'retopology')
reply = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills', skill_ids=skills,
    producer_variant='high', timeout_sec=390, title='Tarin Vey replacement cross sections for connected eyelids',
)
failure = response_failure(reply, model)
operation = _extract_json(reply['text'])
with (directory / 'native-section-author-response.json').open('x') as receipt:
    json.dump({
        'source': source['file'], 'source_sha256': source['sha256'],
        'measurements_sha256': sha256(comparison.read_bytes()).hexdigest(),
        'input_sha256': {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in images},
        'failure': failure, 'response': reply, 'prompt': prompt,
    }, receipt, indent=2)
    receipt.write('\n')
if failure or operation is None:
    raise RuntimeError(failure or 'Native author returned no structured geometry')
print(reply['session_id'])
