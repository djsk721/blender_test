from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json

root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
gate_path = folder / 'formal-midface-review/face-gate-report.json'
plane_path = folder / 'c140-current-face-planes.json'
save_path = folder / 'saved-c140-midface-foundation-validation.json'

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

gate = json.loads(gate_path.read_text())
plane_report = json.loads(plane_path.read_text())
proof = json.loads(save_path.read_text())['saved_foundation']
source = folder / proof['file']
assert plane_report['candidate_sha256'] == gate['candidate_sha256'] == proof['sha256'] == digest(source)
assert plane_report['review_sha256'] == digest(gate_path) and plane_report['source_reopen_sha256'] == digest(save_path)
assert gate['technical_passed'] and not gate['face_gate_passed']
reviews = [json.loads((base / path).read_text()) for path in gate['reviews']]
findings = [item['expected_correction'] for r in reviews for item in r['defects']
            if item['region'] == 'face' and item['severity'] in ('MAJOR', 'MINOR')]
measurements = plane_report['measurements']
evidence = {r['view']: r for r in json.loads((gate_path.parent / 'renders/evidence.json').read_text())}
pictures = []
for row in [evidence['face_three_quarter_material'], *measurements['renders']]:
    p = Path(row['path'])
    assert digest(p) == row['sha256']
    pictures.append(p)
pictures.append(root / 'references/zelda/zelda_face_hair.png')
front = measurements['front_y_by_z_and_x_mm']
xs = (0,4,8,12,18,24,30,36,42,48)
sections = {z: [front[str(z)][str(x)]['mm'] for x in xs] for z in
            (1554,1564,1574,1578,1581,1584,1587,1590,1597,1607,1617,1627,1637,1647,1652,1657)}
prompt = (
    'Load native character-artist, stylized-style, sculpting and retopology. Shape original adult fantasy warden Tarin Vey '
    'using a connected and visibly legible cheek, muzzle and nasal profile. First four Blender images show the current source; '
    'the last is solely a quality benchmark. Three independent judges saw stacked and projecting lip wedges, rounded but '
    'indistinct cheek and jaw planes, and an abrupt dorsal break above the broad nose tip. The other current work on the eyes '
    'and head edge is retained. Model a decisive, cohesive new surface using actual measured section curves. Reform the '
    'malar arc and side plane broadly by 2–4 mm at the most relevant points with a smooth turn into the mouth corner and jaw. '
    'Tuck both front lip peaks 1.5–2.7 mm, with a subtle upper lead or defined lip break; round the lip shape and gently define '
    'the curvature above the chin. Keep the current neutral seam relation and original tapered square chin at Z near 1554 mm. '
    'C140 measured lower lip Y -81.975 at Z1578 and upper Y -81.927 at Z1584, each about 12.5 mm ahead of the chin. '
    'Use a smooth coordinate-driven displacement around the anterior lip volume, including backing where needed, to move both '
    'layers in depth coherently at corresponding XZ without creating a new aperture. Avoid isolating tiny pinned seam vertices '
    'within a change of several mm. Shape a true shallow nasal convexity, with 1–2 mm of forward mid-dorsum relief and a '
    'seamless width transition to the otherwise broad original tip and wings. Preserve the visible eyes, periocular margin, '
    'hair, ears, ear attachments, neck, chin outline, eyebrows, iris gaze and scar, body topology and all inherited data. '
    'The harness supplies visible face skin plus explicitly approved oral backing, and pins eyes, nostril roots, chin landmark '
    'and exterior scope boundary. Return JSON with rationale and operation_code defining plan_c140_muzzle_planes(points, '
    'adjacency, visible, locked, oral, strength) -> (dict[int, world-meter Vector deltas], diagnostics). points are world '
    'meters in Blender, X left, Y negative anterior, Z up. For mouth and nose limit to Y displacement. The oral set is '
    'the closed seal layer and its connected near backing; use a shared XZ function there. Use interpolation on the measured '
    'sections and smooth enough runout that there is no crease between patches. Up to 5.0 mm total. Pure Python and mathutils, '
    'no file, scene or magic-method access. Strengths .7 and 1.0. Below are actual current world-Y rays in mm for X=0,4,8,12,'
    '18,24,30,36,42,48mm in each Z row, and selected independent correction observations. '
    + json.dumps({'sections': sections, 'reviewers': findings}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=pictures, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'sculpting', 'retopology', 'stylized-style'),
    producer_variant='high', timeout_sec=520, title='Tarin Vey integrated cheek and perioral section sculpt',
)
failure = response_failure(response, model)
operation = _extract_json(response['text'])
with (folder / 'native-c140-muzzle-planes-response.json').open('x') as output:
    json.dump({'source_file': source.name, 'source_sha256': digest(source),
               'measurements': {p.name: digest(p) for p in (gate_path, plane_path, save_path)},
               'attachments': {str(p.relative_to(root)): digest(p) for p in pictures},
               'prompt': prompt, 'failure': failure, 'response': response}, output, indent=2)
    output.write('\n')
if failure or not operation or not isinstance(operation.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return an executable face plane sculpt')
print(response['session_id'])
