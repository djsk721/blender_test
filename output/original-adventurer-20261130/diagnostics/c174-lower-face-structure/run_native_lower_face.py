from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
directory = Path(__file__).resolve().parent
measurements_path = directory / 'lower-face-structure-measurements.json'
measurement = json.loads(measurements_path.read_text())['checkpoints']['ckpt_174']
audit = json.loads((base / 'production-review-continuation-121.json').read_text())
source = audit['latest_reviewed_face']
assert source['sha256'] == measurement['checkpoint_sha256'] == sha256((base / source['file']).read_bytes()).hexdigest()
views = {v['view']: v for v in json.loads((base / source['render_evidence']).read_text())}
images = []
for key in ('face_three_quarter_material', 'face_side', 'face_front_material'):
    v = views[key]
    image = Path(v['path']).resolve()
    assert sha256(image.read_bytes()).hexdigest() == v['sha256']
    images.append(image)
images.append(root / 'references/zelda/zelda_face_hair.png')
actual = measurement['measurements']
stations = {}
for z in (1540, 1548, 1556, 1564, 1572, 1580, 1588, 1596, 1604):
    strip = actual['side_sections']['L'][str(z)]
    stations[z] = [round(strip[str(y)][0], 2) if strip[str(y)] else None for y in (-64, -55, -46, -37, -28, -19)]
prompt = (
    'Load native character-artist, stylized-style, sculpting and retopology. Author one coherent lower-face sculpt on original '
    'adult fantasy warden Tarin Vey. The first three Blender images are C174 quarter, side and front. The last image is only a '
    'benchmark for deliberate facial plane clarity. The recent eye variants offered no full-head visual gain, so preserve '
    'C174 eyes, scar, ears, nose design, original identity and neutral mouth. Current independent formal reviews also flagged '
    'a largely uninterrupted convex cheek-to-muzzle blend and a diffuse tapered jaw where it meets the neck. '
    'Create a connected distinction between the forward muzzle, side cheek and lower jaw plane. Define the rear mandibular '
    'turn in profile and three-quarter around X 36–55, Y -56 to -25, Z 1548–1575 mm. A slightly clearer side-neck transition '
    'beneath it may help, but keep the short strong neck, collar fit and signature tapered square chin. '
    'Retain the cheekbone already added on C174. Let the cheek turn inward toward the muzzle and outward toward the jaw instead '
    'of carving an isolated hollow. Use well-blended coordinated shapes with local displacement up to around 3–4 mm where '
    'actual vertex support allows, varied by world depth and height. The actual Y-position/width series is below. '
    'Preserve the sealed mouth seam, chin silhouette apex, all nearby collar inequalities and pinned vertices. '
    'Return only JSON with operation_code and rationale. Define plan_lower_face_planes(points, adjacency, visible, locked, strength) '
    'returning (dict[int, Vector offsets in metres], diagnostics dict). points maps int to evaluated world Vector, adjacency maps '
    'int to neighbor IDs, visible is measured front or side skin support, locked pins the collar contact, mouth seam and cheeks '
    'above the new region. Only edit visible unlocked indices. Cap at 4.2 mm with strengths .7 and 1.0. '
    'Use pure Python and mathutils Vector, under 90 lines. No scene access, I/O, topology or material edits. '
    'Blender output measurements of left skin X in mm keyed by Z, with Y stations -64,-55,-46,-37,-28,-19 mm: '
    + json.dumps(stations, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
skills = ('character-artist', 'stylized-style', 'sculpting', 'retopology')
reply = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills', skill_ids=skills,
    producer_variant='high', timeout_sec=350, title='Tarin Vey coherent muzzle, jaw and neck transition',
)
failure = response_failure(reply, model)
operation = _extract_json(reply['text'])
with (directory / 'native-lower-face-author-response.json').open('x') as receipt:
    json.dump({
        'source': source['file'], 'source_sha256': source['sha256'],
        'measurements_sha256': sha256(measurements_path.read_bytes()).hexdigest(),
        'comparison_images': {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in images},
        'prompt': prompt, 'failure': failure, 'response': reply,
    }, receipt, indent=2)
    receipt.write('\n')
if failure or operation is None:
    raise RuntimeError(failure or 'Native author did not return a structured lower-face operation')
print(reply['session_id'])
