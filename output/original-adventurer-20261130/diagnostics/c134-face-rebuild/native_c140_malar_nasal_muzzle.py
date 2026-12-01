from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
files_by_role = {
    'reopened': folder / 'saved-c140-support-ring-validation.json',
    'planes': folder / 'c140-support-ring-face-planes.json',
    'gate': folder / 'formal-support-ring-review/face-gate-report.json',
    'renders': folder / 'formal-support-ring-review/renders/evidence.json',
    'design': base / 'design-spec.md',
    'tie': folder / 'native-c140-lower-lid-loft-blind-review/independent-review.json',
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {role: json.loads(path.read_text()) for role, path in files_by_role.items() if role != 'design'}
source = data['reopened']['saved_foundation']
assert digest(folder / source['file']) == source['sha256']
assert data['planes']['candidate_sha256'] == source['sha256']
assert data['planes']['source_reopen_sha256'] == digest(files_by_role['reopened'])
assert data['planes']['review_sha256'] == digest(files_by_role['gate'])
assert data['gate']['candidate_sha256'] == source['sha256'] and not data['gate']['face_gate_passed']
assert data['gate']['design_spec_sha256'] == digest(files_by_role['design'])
assert _extract_json(data['tie']['response']['text'])['visual_tie'] is True
render_names = {'face_face_front.png', 'face_face_three_quarter.png', 'face_face_side.png',
                'face_material_face_three_quarter.png'}
renders = [r for r in data['renders'] if Path(r['path']).name in render_names]
assert len(renders) == len(render_names)
renders += data['planes']['measurements']['renders']
images = [Path(r['path']) for r in renders]
assert all(digest(p) == r['sha256'] for p, r in zip(images, renders, strict=True))
images.append(root / 'references/zelda/zelda_face_hair.png')
grid = data['planes']['measurements']['front_y_by_z_and_x_mm']
columns = ('0', '4', '8', '12', '18', '24', '30', '36', '42', '48', '55')
stations = {z: [row.get(x, {}).get('mm') for x in columns] for z, row in grid.items()}
prompt = (
    'Load each native Blender skill requested. Sculpt an original young adult warden Tarin Vey from the actual '
    'Blender portraits and measured skin. The last image is a sculpt-quality benchmark only. Formal blind reviews '
    'all noted three connected primary-form problems: the cheek rounds under the eye as a mound instead of '
    'transitioning through an identifiable malar plane into the side face; a continuous convex nasal mound lacks '
    'the shallow dorsal break in the design; the lips stack as ledges above the chin. An editable mesh source '
    'already has a closed lip contact and a scar through the right brow. Retain these, preserve all orbit rails '
    'and visible gaze, retain the broad nose and distinct chin, and respect warm umber/amber identity. '
    'Make a meaningful perceptual change at normal portrait size. Give the malar apex a stable broad plane and '
    'let the cheek below and lateral to it turn to the jaw over a wider falloff. Avoid the prior local hollow '
    'from a narrow cheek divot. Use about 3–4 mm of maximum controlled Y difference and up to 2 mm of X/Z drift '
    'if beneficial. On the dorsal nose sculpt a shallow change in curvature near roughly z 1635–1642 mm; '
    'include a small controlled contrast above and below if required. Preserve the existing alae, feel free to '
    'modify the supratip transition by a small amount. For the lips ease the face back above the lower-lip crest '
    'and toward the commissures and the chin, preserving the mouth contact, recognizable lip volume, and the '
    'distinct chin. Do not add an abrupt nostril, dark mouth notch or crease. '
    'Return STRICT JSON with rationale and operation_code implementing plan_tarin_malar_nasal_muzzle('
    'points, allowed, pinned, strength) returning (offsets dict indexed by native vertex ID in world metres, '
    'diagnostics dict). points maps all native vertex IDs to world Vectors. Only unpinned IDs in allowed may move. '
    'The harness derives allowed from anterior-facing mesh in the primary facial zone and locks all registered '
    'eye rails, mouth-contact vertices and their nearest edges. Smoothly fade at these anatomical boundaries. '
    'Edits across nose underside, nostril openings, orbital contact, chin contour, or jaw silhouette are forbidden. '
    'Keep move magnitude below 5 mm, transverse X,Z magnitude below 2 mm, with no topology operations. '
    'Use only math and mathutils. Strength is 0.7 or 1. Report the intended objective at representative positions. '
    'The table below gives current positive-X anterior Y in mm by z. Negative Y is anterior. '
    + json.dumps({'x_mm': columns, 'y_mm_by_z_mm': stations}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey sculpt the malar, nasal and perioral primary planes',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-malar-nasal-muzzle-response.json').open('x') as stream:
    json.dump({'source_file': source['file'], 'source_sha256': source['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the cheek, nasal and lip plane operation')
print(response['session_id'])
