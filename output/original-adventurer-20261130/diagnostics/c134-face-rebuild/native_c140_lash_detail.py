from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
proof_path = folder / 'saved-c140-refined-face-foundation-validation.json'
profile_path = folder / 'c140-refined-eye-profile.json'
atlas_path = folder / 'c140-refined-orbital-sections.json'
review_path = folder / 'native-c140-upper-orbit-blind-review/independent-review.json'
render_path = folder / 'native-c140-upper-orbit-validation.json'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


proof = json.loads(proof_path.read_text())['saved_foundation']
profile = json.loads(profile_path.read_text())
atlas = json.loads(atlas_path.read_text())
review = json.loads(review_path.read_text())
trial = json.loads(render_path.read_text())
assert proof['sha256'] == atlas['source_sha256'] == profile['source_sha256'] == trial['editable_neutral_foundation_sha256']
assert digest(folder / proof['file']) == proof['sha256']
assert not review['failure'] and digest(render_path) == review['validation_sha256']
decision = _extract_json(review['response']['text'])
assert decision['improvement_at_portrait_scale'] is False
source = next(row for row in trial['measurements']['variants'] if row['label'] == 'source')
views = [('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('eyes_three_quarter', 'clay')]
indexed = {(r['view'], r['mode']): r for r in source['renders']}
files = [Path(indexed[v]['path']) for v in views]
assert all(digest(img) == indexed[v]['sha256'] for img, v in zip(files, views, strict=True))
files.append(root / 'references/zelda/zelda_face_hair.png')
rows = atlas['measurements']['registered_rails']['L']
measured = {
    row['column']: {'anchor_mm': row['anchor_mm'],
                    'rails_5_6_7': [[*r['relative_mm'], r['signed_globe_clearance_mm']] for r in row['rails'][5:8]]}
    for row in rows if row['upper'] and row['column'] % 3 == 1
}

prompt = (
    'Load native character-artist, retopology, stylized-style and sculpting. Design a small fully modeled upper '
    'eyelash root detail for Tarin Vey, an original young adult fantasy warden. The first images are actual '
    'current Blender portraits. The last image is for readable sculpt quality only. Do not imitate its heavy '
    'makeup or shapes. The current upper edge is weak in the portrait and skin alone has no eyelash detail. '
    'Create a low-profile, subtle deep-brown rooted lash edge with a little asymmetric curl toward the temple. '
    'It must read like short natural eyelashes around an adult male eye, following the actual rounded lid. '
    'Plan each eye as one welded lightweight closed mesh. Taper the visible edge before both canthi so the eyelid and '
    'globe are continuous and readable, and keep eye openings, iris scale and gaze intact. No floating pieces, thick '
    'eyeliner, stranded ropes, external hair generators, or added brows. Dark brown is already in the character '
    'palette. Use only this facial detail. Inner anchoring may sit within the eyelid, while the visible surface '
    'sits no more than approximately 0.35 mm above it. The width along the lid can be around 0.6 mm. '
    'Return only JSON with rationale and operation_code defining '
    'plan_c140_lash_detail(points, orbits, nearest_head, signed_globe, strength). Return '
    '(dict[str, dict], diagnostics dict). The side dictionaries have vertices as rows of world-metre XYZ, '
    'faces as triangle or quad indices, and host_ids as one native SM_BaseBody vertex id per new vertex '
    'for later skin weight transfer. Include every face needed to make a closed surface and orient outward consistently. '
    'points maps native IDs to current world Vectors. orbits maps side to 64 registered rows with 13 IDs each. '
    'Use actual XZ arc position, not index order, to find the physical upper lid. Rail 7 is the locked wet contact; '
    'rails 5 and 6 are dry upper lid where the supports can lie. nearest_head(position) returns (nearest world point, '
    'world normal) on actual Blender skin. signed_globe(side, position) returns signed nearest clearance in metres, '
    'positive outside. Avoid globe overlap. Preserve current head, eye, and brow meshes. Candidate strengths .7 and '
    '1.0 should retain visibility, physical contact and natural thickness. No bpy, scene access, I/O, magic methods, '
    'network or external modules. Use stdlib and mathutils. Current sample positions and nearest globe clearances '
    'are millimetres. '
    + json.dumps(measured, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=files, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'sculpting', 'retopology', 'stylized-style'),
    producer_variant='high', timeout_sec=530, title='Tarin Vey fit subtle natural upper eyelashes to the measured lid',
)
failure = response_failure(response, model)
operation = _extract_json(response['text'])
with (folder / 'native-c140-lash-detail-response.json').open('x') as output:
    json.dump({'source_file': proof['file'], 'source_sha256': proof['sha256'],
               'measurements': {p.name: digest(p) for p in
                                (proof_path, profile_path, atlas_path, review_path, render_path)},
               'attachments': {str(p.relative_to(root)): digest(p) for p in files},
               'prompt': prompt, 'failure': failure, 'response': response}, output, indent=2)
    output.write('\n')
if failure or not operation or not isinstance(operation.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return a fitted upper eyelash operation')
print(response['session_id'])
