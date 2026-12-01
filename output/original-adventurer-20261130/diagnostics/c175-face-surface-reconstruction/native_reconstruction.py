from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
directory = Path(__file__).resolve().parent
audit_path = base / 'production-review-continuation-122.json'
audit = json.loads(audit_path.read_text())
source = audit['latest_reviewed_face']
assert audit['stages']['face'] == 'FAIL' and source['checkpoint_id'] == 'ckpt_175'
diagnostics = directory.parent
portrait_path = diagnostics / 'c175-integrated-portrait/integrated-portrait-measurements.json'
surface_path = diagnostics / 'c175-integrated-portrait-contact/surface-mark-measurements.json'
trial_path = diagnostics / 'c175-integrated-portrait-contact/blender-revision-validation.json'
blind_path = diagnostics / 'c175-continuous-portrait/blind-comparison/independent-comparison.json'

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

portrait = json.loads(portrait_path.read_text())['checkpoints']['ckpt_175']
assert source['sha256'] == portrait['checkpoint_sha256'] == digest(base / source['file'])
trial = json.loads(trial_path.read_text())
blind = json.loads(blind_path.read_text())
assert not blind['failure'] and blind['source_sha256'] == source['sha256']
decision = _extract_json(blind['response']['text'])
assert decision['improvement_at_full_head'] is False
images = [diagnostics / 'c175-integrated-portrait-contact/renders' / name for name in (
    'source_lookdev_face_three_quarter.png', 'source_clay_face_side.png',
    'source_detail_portrait_muzzle_three_quarter.png', 'source_detail_eyes_far_quarter.png',
)]
images.append(root / 'references/zelda/zelda_face_hair.png')

half = portrait['measurements']['front_sections']['L']
sections = {
    z: [round(half[str(z)][str(x)][1], 2) for x in (0, 6, 10, 14, 18, 22, 26, 30, 34, 38)]
    for z in (1572, 1575, 1578, 1581, 1584, 1587, 1590, 1593, 1596, 1602, 1614, 1635, 1641, 1647, 1653, 1659)
}
prompt = (
    'Load native character-artist, stylized-style, sculpting and retopology. Author an executable replacement facial surface '
    'layout for original young adult fantasy warden Tarin Vey. The first four images are C175, final image a quality benchmark. '
    'Keep the warm young-adult face, amber eyes, broad shallow-bump nose, tapered square jaw, small pale right-brow scar, '
    'neck and existing pose. Latest independent review saw small inner lid pinches, an unclear upper-lip border, and an abrupt hollow '
    'beside the mouth. The previous requested displacement field removed new creases but the measured lower orbital support shifted '
    'only 0.06 mm and the lips did not move at the test stations. Start again from C175. Construct a new anatomical surface for medial '
    'and lower dry orbital skin and the muzzle via absolute cross-sections of skin depth or lofted anatomical cross-sections over '
    'spatially connected patches. Draw the dry lower medial lid and neighboring nose wall as a deliberate pair of curved planes. '
    'Build the mouth as a separate coherent bounded convex upper lip curtain and lower orbicular lobe joined to a gently raised '
    'cheek plane, with a clear return below each. The displacements may exceed 4 mm when well distributed (up to 5.5 mm total). '
    'Aim for 1–3 mm depth change on broad patches, avoid isolated normal breaks and gaunt creases. Existing wet eyelid contact '
    'rails 7–12, all six prior oral collision face participants, exact closed oral contact and brow scar are locked. '
    'Existing quads and shape keys are retained. Moving dry orbital points in X or Z is allowed if aperture does not drift. '
    'C175 is measured in meters, +X is left, more negative Y is anterior, integer ids are stable. Return only JSON with concise '
    'rationale and executable operation_code implementing plan_face_surface(points, adjacency, visible, orbital_index, locked, '
    'strength, guarded_edges), returning (dict of id to world delta Vector, diagnostics dict). Use standard Python and mathutils; '
    'no Blender context, I/O, or imports other than math, mathutils, heapq, collections, statistics, bisect. The harness handles '
    'geometry validation, mesh application, and actual rendered comparison. About 85 lines. Use constants that have a clear anatomical '
    'purpose. If using a graph solve, pin waterline and contacts and let broad new target surfaces drive the interior. Do not simply '
    'pin all dry edges of bad earlier trials, which prevented visible structural movement. The dry domain allows all skin proven by '
    'a front/oblique ray plus registered external dry orbital rails. Current left front-ray Y samples in mm for X at '
    '[0,6,10,14,18,22,26,30,34,38] mm with dict keyed by Z in mm are ' + json.dumps(sections, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
reply = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='high', timeout_sec=510, title='Tarin Vey rebuild the medial orbital and lip-to-cheek surfaces',
)
failure = response_failure(reply, model)
operation = _extract_json(reply['text'])
with (directory / 'native-surface-reconstruction-response.json').open('x') as output:
    json.dump({
        'source': source['file'], 'source_sha256': source['sha256'], 'gate_audit_sha256': digest(audit_path),
        'measurements_sha256': digest(portrait_path), 'surface_marks_sha256': digest(surface_path),
        'trial_receipt_sha256': digest(trial_path), 'preceding_blind_review_sha256': digest(blind_path),
        'inputs': {str(file.relative_to(root)): digest(file) for file in images}, 'prompt': prompt,
        'failure': failure, 'response': reply,
    }, output, indent=2)
    output.write('\n')
if failure or not isinstance(operation, dict) or not isinstance(operation.get('operation_code'), str):
    raise RuntimeError(failure or 'Native author did not return a structured surface operation')
print(reply['session_id'])
