from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
proof = folder / 'saved-c140-lid-relief-validation.json'
atlas = folder / 'c140-lid-relief-portrait-plane-atlas.json'
gate = folder / 'formal-lid-relief-review/face-gate-report.json'
renders = gate.parent / 'renders/evidence.json'
recent = folder / 'native-c140-orbital-form-refit-blind-review/independent-review.json'
old_cheek = folder / 'native-c140-malar-jaw-blind-review/independent-review.json'
inputs = (proof, atlas, gate, renders, recent, old_cheek, base / 'design-spec.md')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


saved = read(proof)['saved_foundation']
source = folder / saved['file']
record = read(atlas)
assert digest(source) == saved['sha256'] == record['candidate_sha256'] == read(gate)['candidate_sha256']
assert record['source_reopen_sha256'] == digest(proof) and record['review_sha256'] == digest(gate)
assert read(recent)['source_sha256'] == saved['sha256']
measurements = record['measurements']
names = {'face_face_front.png', 'face_face_side.png', 'face_face_three_quarter.png',
         'face_material_face_front.png', 'face_material_face_three_quarter.png'}
frames = [row for row in read(renders) if Path(row['path']).name in names]
assert len(frames) == len(names) and all(digest(Path(row['path'])) == row['sha256'] for row in frames)
images = [Path(row['path']) for row in frames]
images += [root / 'references/zelda/zelda_face_hair.png', root / 'references/zelda/zelda_official_art.png']
charts = {}
for yaw in ('0','42','88'):
    charts[yaw] = {}
    for key, hit in measurements['charts'][yaw].items():
        u,z = map(int, key.split(','))
        if (u+70)%12 == 0 and (z-1546)%9 == 0:
            charts[yaw][key] = [round(hit['depth_mm'],2), [round(n,2) for n in hit['normal']]]
left = {
    c: [measurements['orbital_markers']['L'][str(c)][str(r)]['point_mm'] for r in (3,5,6,7)]
    for c in (0,4,12,16,24,32,36,44,48,52,56,60)
}
prompt = (
    'Load the four specified Blender skills. Resculpt the primary portrait planes of original young adult Tarin '
    'Vey, keeping the anatomy understandable at full portrait distance. The first five Blender renders show the exact '
    'working source. The last two attachments are quality references only. Carry the admired clarity of plane changes '
    'into a different adult character, without borrowing eye, head, costume or facial features. '
    'The major findings are a diffuse lower orbital-to-cheek transition, a light cheek highlight isolated above a '
    'void, indistinct lower eyelids and corners, and lip and jaw transitions that read as broad lumps. Earlier '
    'micro-adjustments to the eyelid opening and pigment were tied at portrait distance. Broad backward motion of '
    'the upper cheek made its lower shadow worse. Earlier spot manipulation of the nasal bridge made a squared profile step. '
    'Build the eye socket into the cheek as a single shaped volume. Coordinate three-dimensional changes rather '
    'than another isolated smooth pass. Shape the dry lower eyelid and the infraorbital plane, bring the high '
    'lateral malar support anterior/outward about 2.5–4 mm over a broad swath, and distribute the turn into the lower '
    'and side cheek without a crease. Let the upper cheek stay wide while the lower jaw begins to taper higher, '
    'settling its lateral front half inward up to 2–3 mm while retaining a tapered square chin. Bring broad '
    'support along z1618–1636 around x36–55 mm, and make a readable plane change into the lower-mid cheek '
    'around z1593–1611 instead of simply pushing every cheek station back. Reduce the pad under the front jaw so '
    'its underside separates from the collar; avoid moving the neck, contact or the central chin. Shape the philtrum, '
    'lip planes and return into each corner with roughly 1–1.8 mm of relief, preserving the sealed neutral seam '
    'and lower-lip projection. Make the lower rim and both corners visibly joined from the shape of the neighboring '
    'skin; hold the opening, globes and R7–R12 exactly. Keep the forehead, scar, lips at the seam, ears and hair '
    'attached. Preserve broad nose and tip; favor a gradual readable sidewall transition rather than an isolated '
    'bridge peak. Protect the jaw removal of the earlier fold near the rear ear. '
    'Use meaningful gradients and angular change in X, Y and Z, with small enough derivatives for a clean shape. '
    'Do not edit objects, topology, materials, camera, or eyeballs. Blender will verify sealed mouth, dry globe '
    'clearance, geometry and skin attachments, profile iris visibility and measured planes. '
    'Return strict JSON with rationale and operation_code defining plan_tarin_portrait_planes(points, orbits, '
    'adjacency, allowed, pinned, strength) -> (offsets, diagnostics). Points maps native IDs to evaluated world '
    'Vectors in metres. Orbits is column-major, orbits["L"][54][6] is the native ID of lower R6, C54. '
    'Columns C0 outer, C16 upper, C32 inner, C48 lower. Adjacency maps IDs to sets of neighboring IDs. Allowed '
    'and pinned are exact runtime sets; propose only allowed unpinned IDs. Strengths .70 and 1.0. Maximum '
    'vector 7 mm and XZ magnitude 4.3 mm. Negative Y is anterior. Use only math/mathutils, no IO. Include '
    'planned deltas at cheekbone, jaw, lower lid, lower lip, and sublabial break. Charts are depth along a '
    'camera yaw relative to front and the actual triangle world normal; each key is projected horizontal U and Z '
    'in millimetres. The named witness locations are separately measured through the actual mesh. '
    + json.dumps({'named_witnesses': measurements['witnesses'], 'registered_L_sections': left, 'view_sections': charts},
                 separators=(',',':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist','stylized-style','sculpting','retopology'),
    producer_variant='medium', timeout_sec=350, title='Tarin Vey sculpt the connected portrait planes',
)
failure = response_failure(response, model)
answer = _extract_json(response['text'])
with (folder/'native-c140-portrait-planes-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': saved['sha256'],
        'inputs': {str(path.relative_to(base)): digest(path) for path in inputs},
        'images': {str(path.relative_to(root)): digest(path) for path in images},
        'prompt': prompt, 'response': response, 'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not answer or not isinstance(answer.get('operation_code'),str):
    raise RuntimeError(failure or 'The native producer returned no portrait operation')
print(response['session_id'])
