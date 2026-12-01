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
checkpoint = CheckpointManager(base / 'production-02').verify('ckpt_140')
section_path = directory / 'c140-orbital-sections.json'
oral_path = directory / 'native-c140-oral-rebuild-validation.json'
blind_path = directory / 'native-c140-oral-blind-review/independent-review.json'
foundation_path = directory.with_name('c134-c175-foundation-comparison') / 'independent-foundation-review.json'
proof = json.loads(section_path.read_text())
oral = json.loads(oral_path.read_text())
blind = json.loads(blind_path.read_text())
foundation = json.loads(foundation_path.read_text())
assert checkpoint.sha256 == proof['source_sha256'] == oral['source_sha256'] == blind['source_sha256']
assert not blind['failure'] and not foundation['failure']
prior_decision = _extract_json(blind['response']['text'])
assert prior_decision['visual_tie'] and not any(prior_decision['visible_regressions_by_candidate'].values())
foundation_decision = _extract_json(foundation['response']['text'])
assert foundation['panels'][foundation_decision['preferred_foundation']][0] == 'ckpt_134'

def digest(file):
    return sha256(file.read_bytes()).hexdigest()

pinned = next(row for row in oral['measurements']['variants'] if row['strength'] == 1.)
assert pinned['technical_pass'] and pinned['oral_aperture']['front']['area_mm2'] == .88
render_records = {(row['view'], row['mode']): row for row in pinned['renders']}
images = []
for view, mode in (('face_front','lookdev'), ('face_three_quarter','lookdev'), ('face_side','clay')):
    image = render_records[view, mode]
    path = Path(image['path'])
    assert digest(path) == image['sha256']
    images.append(path)
images.append(root / 'references/zelda/zelda_face_hair.png')

rows = proof['measurements']['registered_rails']['L']
rail_data = {c: {
    'anchor': rows[c]['anchor_mm'],
    'r0_to_7': [[*(round(v, 3) for v in r['relative_mm']), round(r['signed_globe_clearance_mm'], 3)]
                 for r in rows[c]['rails'][:8]],
} for c in (0, 8, 13, 16, 23, 28, 31, 42, 47, 55, 62)}
prompt = (
    'Load native character-artist, sculpting, retopology and stylized-style. Build a stronger, integrated eyelid sculpt for '
    'original young adult fantasy warden Tarin Vey. The first three Blender renders are the C134 face with recorded C140 earseat '
    'repair and a clean neutral lip contact improvement. The final image is a form clarity benchmark only. An independent blind '
    'foundation comparison preferred C134 for its brow shelf, seated eye socket and legible raised cheekbone. Preserve those '
    'planes, amber eyes and gaze, right-brow scar, broad nose, neutral mouth, original identity and jaw. Build a visible upper '
    'eyelid with a broad pretarsal surface and curved medial and lateral attachments. Keep the existing 25.5 by 9.7 mm aperture; '
    'the dry skin should visibly wrap the globe with readable thickness and taper into the corners instead of looking like a cut '
    'around it. The C140 lower roll already projects 4.2 mm in front of its wet point at the middle while dropping only 1.4 mm. '
    'Allow a better volume distribution into the near cheek and smooth the corner, keeping that brow-to-cheek hierarchy and '
    'avoiding an equal bright rim around the eye. Guide the shape with marked rails, include realistic taper and recovery, and '
    'apply a smoothly connected wider field where the orbital skin meets cheek and brow. Set a meaningful change visible at '
    '480px full-head and retain scar coverage. Move only visible, unlocked dry facial skin. Keep registered rails 7-12, '
    'eyes, brow scar support, nasal silhouette, and all original keys, topology and materials fixed. Allowed changes in X/Y/Z '
    'up to 4.2 mm total, including recovery. +X character left, -Y forward, +Z up. The map orbits[side][column][rail] holds '
    '64 columns of the 13 existing connected vertex IDs per side. Columns and rail order differ by side; use physical anchors '
    'and normalized ellipse angle. points maps vertex id to world position Vector in meters. adjacency is real edges. '
    'Return strict JSON with a rationale and operation_code defining plan_c140_lid_form(points, orbits, visible, locked, '
    'adjacency, strength), returning (dict[int,Vector world-meter deltas], diagnostics dict). Use math/mathutils plus '
    'standard Python with no I/O, Blender scene calls, or magic method calls. Limit to 90 lines and preserve the actual '
    'wet rim and eye shape exactly. Strengths .7 and 1.0. Actual left physical samples below give anchor XYZ in mm and rail 0-7 '
    'XYZ displacement from the wet point plus signed globe clearance in mm. Right is mirrored: ' + json.dumps(rail_data, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist','sculpting','retopology','stylized-style'),
    producer_variant='high', timeout_sec=510, title='Tarin Vey rebuild the tarsal volume and canthi on the stronger orbital foundation',
)
failure = response_failure(response, model)
operation = _extract_json(response['text'])
with (directory / 'native-c140-orbital-rebuild-response.json').open('x') as output:
    json.dump({
        'source_checkpoint': checkpoint.checkpoint_id, 'source_sha256': checkpoint.sha256,
        'inputs': {path.name: digest(path) for path in (section_path, oral_path, blind_path, foundation_path)},
        'attachments': {str(path.relative_to(root)): digest(path) for path in images},
        'prompt': prompt, 'failure': failure, 'response': response,
    }, output, indent=2)
    output.write('\n')
if failure or not operation or not isinstance(operation.get('operation_code'), str):
    raise RuntimeError(failure or 'Native OpenCode author did not return an executable orbital rebuild')
print(response['session_id'])
