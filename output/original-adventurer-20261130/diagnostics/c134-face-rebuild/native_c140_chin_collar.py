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
atlas = folder / 'c140-lid-relief-chin-collar-atlas.json'
gate = folder / 'formal-lid-relief-review/face-gate-report.json'
renders = gate.parent / 'renders/evidence.json'
previous = folder / 'native-c140-portrait-planes-profile-blind-review/independent-review.json'
inputs = (proof, atlas, gate, renders, previous, base/'design-spec.md')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


saved = read(proof)['saved_foundation']
source = folder / saved['file']
record = read(atlas)
assert digest(source) == saved['sha256'] == record['candidate_sha256'] == read(gate)['candidate_sha256']
assert record['source_reopen_sha256'] == digest(proof) and record['review_sha256'] == digest(gate)
assert read(previous)['source_sha256'] == saved['sha256']
data = record['measurements']
frames = [row for row in read(renders) if Path(row['path']).name in {
    'face_face_side.png','face_face_three_quarter.png','face_material_face_front.png','face_material_face_three_quarter.png'}]
assert len(frames)==4 and all(digest(Path(r['path']))==r['sha256'] for r in frames)
images = [Path(row['path']) for row in frames]+[root/'references/zelda/zelda_face_hair.png']
profile = {x:{z:q['y_mm'] for z,q in rows.items() if 1562<=int(z)<=1585}
           for x,rows in data['muzzle_projection'].items() if x in ('0','4','8','14','-14')}
collar = data['garments']['SM_Collar_Stand']
assert all(not g['visible_chin_triangle_contacts'] for g in data['garments'].values())
prompt = (
    'Load native Blender skills. Reshape two connected lower-portrait transitions of original adult Tarin Vey. '
    'The exact saved head is in the first four views, followed by one form benchmark. Preserve the neutral closed '
    'mouth, taper of the square chin, high working collar, and existing identity. The independent reviewer saw '
    'a steep lower lip-to-chin step and a tight jaw/collar silhouette. Blender found physical neck clearance; '
    'this is a portrait projection issue, not an intersection. In the saved center profile, anterior depth Y '
    'changes by about 2.1mm per mm of height at z1571–1574, before the lower lip crown at z1575–1578. '
    'Reduce that sharp transition while retaining a distinct lower lip. Use a broad shallow anterior support '
    'around z1568–1572, and a modest posterior return at z1574–1577, about 0.8–1.2mm each rather than '
    'digging the under-lip groove deeper. Blend those fields across X, taper at the corners and leave the upper '
    'lip, actual inner/outer mouth contact, front seam and central chin pad fixed. The stand top is just '
    'below z1535mm at the anterior center. Lower its existing upper front and nearby upper side sector about '
    '4–5.5mm in Z. Give the change a smooth near-anterior angular fade and vertical fade reaching zero above '
    'the lower attachment. Preserve volume and thickness across inner and outer material sides. Keep the '
    'rear high stand, bottom attachment and all garment pieces except SM_Collar_Stand fixed. '
    'The harness tests a small and a full variant with strengths .70 and 1.0. Use existing meshes only. '
    'Return strict JSON with rationale and operation_code defining plan_tarin_chin_collar(points, stand, '
    'allowed_skin, allowed_stand, strength). points and stand map native vertex ID to original evaluated '
    'world Vector in metres, in separate namespaces. Return (skin_offsets, stand_offsets, diagnostics). '
    'Both are dictionaries of world displacement vectors in metres, allowed IDs only. Skin movement max 2.8mm, '
    'XZ magnitude max .8mm. Stand movement max 6mm, only Z. Use only math/mathutils. Negative Y is anterior, '
    'positive Z is up. These are measured native source projections and stand stations in millimetres: '
    +json.dumps({'front_skin_y_by_x_and_z_mm':profile,'stand_front_azimuth':collar['front_upper_edge_by_azimuth_degrees'],
                 'sampled_min_distance_mm':collar['nearest_chin_distance_mm']},separators=(',',':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root/'.opencode/skills',
    skill_ids=('character-artist','stylized-style','sculpting','cloth-sim'),
    producer_variant='medium',timeout_sec=320,title='Tarin Vey shape the lower lip return and front collar',
)
failure = response_failure(response,model)
answer = _extract_json(response['text'])
with (folder/'native-c140-chin-collar-response.json').open('x') as f:
    json.dump({'source_file':source.name,'source_sha256':saved['sha256'],
               'inputs':{str(p.relative_to(base)):digest(p) for p in inputs},
               'images':{str(p.relative_to(root)):digest(p) for p in images},
               'response':response,'prompt':prompt,'failure':failure},f,indent=2)
    f.write('\n')
if failure or not answer or not isinstance(answer.get('operation_code'),str):
    raise RuntimeError(failure or 'No native chin and collar operation')
print(response['session_id'])
