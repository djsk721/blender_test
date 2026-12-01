from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
directory = Path(__file__).resolve().parent
measurements_path = directory / 'integrated-portrait-measurements.json'
measurement = json.loads(measurements_path.read_text())['checkpoints']['ckpt_175']
audit_path = base / 'production-review-continuation-122.json'
audit = json.loads(audit_path.read_text())
source = audit['latest_reviewed_face']
assert source['sha256'] == measurement['checkpoint_sha256'] == sha256((base / source['file']).read_bytes()).hexdigest()
assert audit['stages']['face'] == 'FAIL'
views = {v['view']: v for v in json.loads((base / source['render_evidence']).read_text())}
images = []
for key in ('face_three_quarter_material', 'face_side', 'face_front_material'):
    v = views[key]
    image = Path(v['path']).resolve()
    assert sha256(image.read_bytes()).hexdigest() == v['sha256']
    images.append(image)
images.append(root / 'references/zelda/zelda_face_hair.png')
rows = measurement['measurements']['nose_and_mouth_profile']
profile = {z: [hit[1] if hit else None for hit in rows[str(z)][::2]]
           for z in (1574, 1578, 1582, 1586, 1590, 1594, 1600, 1628, 1634, 1640, 1646, 1652, 1664)}
prompt = (
    'Load native character-artist, stylized-style, sculpting and retopology. Author a coherent native Blender portrait sculpt on '
    'original adult fantasy warden Tarin Vey. The first three images are actual current C175. The final image is solely a quality '
    'benchmark. Formal reviewers unanimously saw weak lower orbital support and abrupt corners, and also flagged a seam-like mouth, '
    'diffuse cheek-to-muzzle design, and an indistinct shallow bridge bump. A series of isolated lid widenings, reseats and small '
    'orbital rims, and a later isolated jaw build did not pass. Use one balanced portrait-level field spanning the open issues. '
    'Keep the relaxed character and current eye opening/visible upper roll, globe poses, sealed mouth seam, brow scar, collar, '
    'ears, approximate silhouette, and prior valid shapes. Give the orbital wall a controlled broad transition around the inner '
    'and lower dry lid so its surface turns into the cheek without a new narrow raised strip. Coordinate that with a shallow, '
    'separate dorsal plane change above the tip and physically distinct upper/lower lip volumes around a closed seam. Tie the '
    'muzzle into the lateral planes of the same head, avoiding isolated dimples or makeup-like ridges. '
    'Use pure Python and mathutils Vector. Return JSON with operation_code and rationale. Define '
    'plan_integrated_portrait(points, adjacency, visible, orbital_index, locked, strength) returning '
    '(dict[int, world-metre Vector offsets], diagnostics dict). points is int to evaluated Vector, adjacency gives neighbor IDs, '
    'visible is a valid front/side skin set, orbital_index maps existing ids to (side,column,row), and locked includes mouth '
    'contact, orbital rows 7–12 and actual stitches/scar. Only move visible unlocked skin. Max 4 mm, strengths .7 and 1.0. '
    'No material or topology edits or I/O. Use a compact coordinated field around 90 lines. '
    'Actual profile below is world Y in mm (smaller is more anterior) keyed by Z and with X at 0, 3, 7, 12 mm: '
    + json.dumps(profile, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
skills = ('character-artist', 'stylized-style', 'sculpting', 'retopology')
reply = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills', skill_ids=skills,
    producer_variant='high', timeout_sec=350, title='Tarin Vey native coordinated face planes after C175',
)
failure = response_failure(reply, model)
operation = _extract_json(reply['text'])
with (directory / 'native-portrait-author-response.json').open('x') as receipt:
    json.dump({
        'source': source['file'], 'source_sha256': source['sha256'],
        'measurements_sha256': sha256(measurements_path.read_bytes()).hexdigest(),
        'gate_audit_sha256': sha256(audit_path.read_bytes()).hexdigest(),
        'inputs': {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in images},
        'failure': failure, 'response': reply, 'prompt': prompt,
    }, receipt, indent=2)
    receipt.write('\n')
if failure or operation is None:
    raise RuntimeError(failure or 'Native author did not return a structured face operation')
print(reply['session_id'])
