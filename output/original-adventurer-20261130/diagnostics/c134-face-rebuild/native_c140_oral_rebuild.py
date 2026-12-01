from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
directory = Path(__file__).resolve().parent
base = directory.parent.parent
manager = CheckpointManager(base / 'production-02')
source = manager.verify('ckpt_140')
gap_map = directory / 'preserved-oral-gap-map.json'
seed_validation = directory / 'preserved-oral-replay-validation.json'
ear_proof = base / 'face-native-c140-actual-editable-ear-seat-and-lobes-validation.json'
documents = (gap_map, seed_validation, ear_proof)
reopened = json.loads(ear_proof.read_text())
assert reopened['candidate_sha256'] == source.sha256 and reopened['verification']['gate'] == 'PASS'
report = json.loads(gap_map.read_text())
assert report['source_sha256'] == source.sha256
seed, = report['measurements']['variants']
assert seed['strength'] == .85 and seed['oral_aperture']['front']['area_mm2'] == 1.445

p = directory / 'renders/ckpt_134'
q = directory / 'renders/ckpt_175'
files = [p / 'sculpt_mouth_oblique.png', p / 'sculpt_mouth_profile.png',
         q / 'sculpt_mouth_oblique.png', root / 'references/zelda/zelda_face_hair.png']
def digest(path):
    return sha256(path.read_bytes()).hexdigest()

samples = {}
for x, sections in seed['contact_map']['front'].items():
    if abs(float(x) % 1.) > .0001 and float(x) not in (-8.5, -7.5, 4.5):
        continue
    section = max(sections, key=lambda row: row['height_mm'])
    lower = section['backing_surfaces']['lower']
    upper = section['backing_surfaces']['upper']
    samples[x] = {
        'gap_mm': round(section['height_mm'], 3),
        'lower': [lower['polygon'], [round(a, 3) for a in lower['point_mm']], sorted(lower['vertex_xyz_mm'])],
        'upper': [upper['polygon'], [round(a, 3) for a in upper['point_mm']], sorted(upper['vertex_xyz_mm'])],
    }
prompt = (
    'Load native character-artist, retopology and sculpting. Write an executable, narrowly localized neutral lip-contact '
    'rebuild for original adult fantasy warden Tarin Vey. C140 is the verified C134 face with repaired ear seats. First two '
    'images show the unchanged C134/C140 mouth; third shows the later reference C175 mouth; the last is a quality benchmark. '
    'Keep C134 brow, eyes, cheekbone, face contours, nose and distinct upper and lower lip. All 39 existing relative shape keys, '
    'topology, hair, ear seats, optics and other mesh objects remain. A previous native 15-control replay (.85 gain) moved '
    'the mouth gap from 2.145 to 1.445 square mm. It reduced the central vertical gap but left two lateral lobes from '
    'X about -8 to -5 mm and +5 to +8 mm at Z around 1583 mm. The code will run on C140 after applying that exact .85 replay; '
    'points already include it. Full measured maps from front and +/-14 degrees are supplied to the function. Each map is angle '
    'to X in mm string to list of sections with height_mm and backing_surfaces containing lower and upper entries, each the '
    'evaluated actual point_mm, normal, polygon ID and vertex_xyz_mm grouped by vertex ID string. The side views may see the same '
    'polygon. Normalize by physical X to avoid doubling. Solve the remaining gap via correspondence of the opposing lip returns '
    'behind the exterior lip ridge, favoring coupled depth convergence and small vertical backing moves. Preserve clearance '
    'rather than crossing upper and lower skin. Keep the exterior lip profile and natural seam legible, including cupid bow, '
    'upper-lip lead, full lower lip and commissures. Pure Python and mathutils Vector. Return only JSON with operation_code '
    'and rationale. Define plan_c140_oral_contact(points, adjacency, contact_map, strength) returning (dict of index to '
    'world-meter Vector delta, diagnostics). X left, Y negative forward, Z up. points is index to Vector in meters. '
    'adjacency is neighbors from real mesh edges. Limit new movement to <=0.85 mm around the measured mouth region. '
    'The harness tests extra gain .7 and 1.0 and measures projection, new intersection pairs, topology and normals. '
    'Approx. 85 lines. The actual frontal sample subset is ' + json.dumps(samples, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
reply = invoke_opencode_gpt(
    model, prompt, files=files, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'retopology', 'sculpting'), producer_variant='high',
    timeout_sec=480, title='Tarin Vey reconstruct both remaining C140 oral-contact lobes',
)
failure = response_failure(reply, model)
operation = _extract_json(reply['text'])
with (directory / 'native-c140-oral-rebuild-response.json').open('x') as output:
    json.dump({'source_checkpoint': source.checkpoint_id, 'source_sha256': source.sha256,
               'measurements': {file.name: digest(file) for file in documents},
               'attachments': {str(file.relative_to(root)): digest(file) for file in files},
               'prompt': prompt, 'failure': failure, 'response': reply}, output, indent=2)
    output.write('\n')
if failure or not operation or not isinstance(operation.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return an oral-contact operation')
print(reply['session_id'])
