from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json

root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
directory = Path(__file__).resolve().parent
previous = directory.with_name('c175-integrated-portrait-contact')
measurement_path = previous / 'surface-mark-measurements.json'
blind_path = previous / 'blind-comparison/independent-comparison.json'
trial_path = previous / 'blender-revision-validation.json'
audit_path = base / 'production-review-continuation-122.json'
portrait_path = directory.with_name('c175-integrated-portrait') / 'integrated-portrait-measurements.json'
digest = lambda path: sha256(path.read_bytes()).hexdigest()
measurement = json.loads(measurement_path.read_text())
trial = json.loads(trial_path.read_text())
source = json.loads(audit_path.read_text())['latest_reviewed_face']
assert source['checkpoint_id'] == 'ckpt_175'
assert source['sha256'] == measurement['checkpoint_sha256'] == trial['source_sha256'] == digest(base / source['file'])
assert measurement['trial_report_sha256'] == digest(trial_path)
labels = ('eyes_three_quarter/far_under_eye', 'eyes_three_quarter/near_under_eye',
          'eyes_three_quarter/near_alar', 'eyes_far_quarter/near_alar')
edges = {label: [
    ({k: row[k] for k in ('vertices', 'source_edge_midpoint_mm', 'prior_angle_deg', 'trial_angle_deg')})
    for row in measurement['changes']['full'][label]['largest_edge_sharpening'][:2]
] for label in labels}
images = [previous / 'renders' / name for name in (
    'source_detail_eyes_far_quarter.png', 'full_detail_eyes_far_quarter.png',
    'source_detail_eyes_three_quarter.png', 'full_detail_eyes_three_quarter.png',
)]
assert all(measurement['render_sha256'][p.name] == digest(p) for p in images)
images += [previous / 'renders/source_lookdev_face_three_quarter.png', root / 'references/zelda/zelda_face_hair.png']
prompt = (
    'Use native character-artist, stylized-style, sculpting, retopology skills. Sculpt original adult fantasy adventurer Tarin Vey. '
    'Images in order: C175 and rejected full sculpt from one direction, C175 and rejected full sculpt from the other, C175 in '
    'lookdev, and the final image is a visual quality benchmark only. The paired blind review preferred C175 because the '
    'rejected sculpt created vertical under-eye grooves and pinched nostril wings. Measured exact Blender surface geometry '
    'shows isolated moved strips bordered by stationary vertices, with opposing under-eye face pairs going from 4 degrees to '
    '102 degrees; one alar face pair already 80 degrees became 112 degrees. Design a mesh-connected compact portrait delta '
    'that builds a broad readable lower orbital plane with precisely controlled point-to-point deformation and no abrupt '
    'terminations around locked/unavailable neighborhoods. Lead with a graph-based strain and coverage solution rather than '
    'a visibility-masked pointwise Gaussian. Use physical edge lengths/variation of the proposed Y displacement per edge, and '
    'test all neighboring vertices including immovable ones with Dirichlet zero offsets. Ensure exact lid wet/contact, stitched '
    'shapes, six oral-collision face participants, globe, nostril bridge tip, closed seam and prior silhouettes stay in place. '
    'Aim for a visible, broadly connected lower orbital shelf where feasible and a natural shallow alar-to-cheek transition. '
    'Compose it with distinct upper/lower mouth relief and bridge volumes only where the connected deformation can sustain them. '
    'Protect the authorial geometry in C175; adjacent already-sharp faces must not sharpen further in identified neighborhoods. '
    'Implement pure Python using mathutils Vector and stdlib in function '
    'plan_continuous_portrait(points, adjacency, visible, orbital_index, locked, strength, guarded_edges). Return '
    '(dict[int, world-metre Vector offsets], diagnostics dict). points maps int IDs to Vector evaluated world coordinates, '
    'Y more negative is anterior. adjacency maps index to all vertices sharing real polygon edges. visible is the existing '
    'approved external skin domain with known holes. locked includes wet lid rows 7–12, physical seams, stitches, the '
    'six collision pairs participants and known landmark contact. guarded_edges is a set of the already measured pairs. '
    'Only move visible unlocked skin, depth offsets up to 4 mm, and do not alter topology, materials, gaze, or I/O. '
    'Try strengths .7 and 1. Guarded edges outside the safely deformable patch may stay at baseline. The harness measures '
    'actual evaluated polygon angles after your operation. Limit the function to 75 lines and return code promptly. '
    'JSON with operation_code and rationale. Here are the measured edge neighborhoods and their baseline and trial angles: '
    + json.dumps(edges, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
reply = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='high', timeout_sec=480, title='Tarin Vey short connected portrait operation after measured crease failure',
)
failure = response_failure(reply, model)
operation = _extract_json(reply['text'])
with (directory / 'native-continuous-portrait-response.json').open('x') as handle:
    json.dump({
        'source': source['file'], 'source_sha256': source['sha256'],
        'measurements_sha256': digest(portrait_path), 'surface_marks_sha256': digest(measurement_path),
        'preceding_blind_review_sha256': digest(blind_path), 'trial_receipt_sha256': digest(trial_path),
        'gate_audit_sha256': digest(audit_path), 'inputs': {str(p.relative_to(root)): digest(p) for p in images},
        'failure': failure, 'response': reply, 'prompt': prompt,
    }, handle, indent=2)
    handle.write('\n')
if failure or operation is None:
    raise RuntimeError(failure or 'Native author did not return a structured connected portrait operation')
print(reply['session_id'])
