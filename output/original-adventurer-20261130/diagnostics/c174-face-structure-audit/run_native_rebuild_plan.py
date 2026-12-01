from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
audit_path = base / 'production-review-continuation-121.json'
audit = json.loads(audit_path.read_text())
latest = audit['latest_reviewed_face']
best = audit['retained_reviewed_face']
assert latest['checkpoint_id'] == 'ckpt_174' and best['checkpoint_id'] == 'ckpt_134'
assert audit['stages']['face'] == 'FAIL'
images = []
for saved in (latest, best):
    assert sha256((base / saved['file']).read_bytes()).hexdigest() == saved['sha256']
    evidence = json.loads((base / saved['render_evidence']).read_text())
    views = {row['view']: row for row in evidence}
    for name in ('face_front_material', 'face_three_quarter_material', 'face_side'):
        row = views[name]
        image = Path(row['path']).resolve()
        assert sha256(image.read_bytes()).hexdigest() == row['sha256']
        images.append(image)
images.append(root / 'references/zelda/zelda_face_hair.png')
brief = (base / 'design-spec.md').read_text().split('## Costume and equipment')[0]
defects = [r['major_defects'] for r in audit['reviews']]
facts = [
    'C174 preserved exact eyelid contact and gaze and integrated the brow and high malar relief in an independently reopened scene.',
    'Two earlier eye width gains of +1 and +1.45 mm passed exact Blender checks but both lost the blind portrait preference.',
    'The recent contour edit reduced the raised lower rim with fixed aperture, and the broad revision raised the high malar.',
    'Repeated small radial offsets, crease enhancement, dry rim changes and cheek recesses have not cleared the formal eye checks.',
    'Other measured form issues include a diffuse cheek-to-muzzle transition, indeterminate upper lip and chin separation and a broad jaw-to-neck transition.',
]
prompt = (
    'Load native blender-director, character-artist, stylized-style, sculpting and retopology. As producer, choose the next concrete '
    'Blender construction for original Tarin Vey. The three first images are C174 front material, three quarter material and side clay. '
    'The next three are the strongest earlier formally reviewed same original character, C134, in comparable views. The last image '
    'is a readability quality benchmark only, not an identity or proportion target. Inspect what the actual earlier geometry does better, '
    'identify what can be carried forward by measurement, and separate that from what must be rebuilt on the latest face. '
    'Current formal C174 scores are 68, 68 and 62. The earlier formal median is 71. '
    'Choose a materially different construction instead of another incremental radial shape-key of the same problematic rims. '
    'A local continuous eyelid and canthus reconstruction anchored to the verified globe, a different support rail layout, or a combined '
    'form intervention is allowed. Choose whichever actually resolves the shared critique in full head. Preserve original character identity, '
    'neutral gaze, rounded human ears, grade of expression, little brow scar, closed mouth where practicable, and current progress elsewhere. '
    'Do not work on hair or costume. State how to keep or rebuild deformation utility, how a fresh Blender implementation could be '
    'falsified, the minimum set of read-only measurements needed, and concrete geometric targets or relative observations only when defensible. '
    'Return only strict JSON with starting_checkpoint, evidence_by_view, retained_landmarks, construction_strategy, '
    'Blender_execution_steps, source_measurements_needed, technical_acceptance, visual_acceptance, and why_this_differs_from_prior_trials. '
    'Give a real construction recipe and bounded first trial. Do not write code yet.\n'
    + brief + '\nVerified iteration facts: ' + json.dumps(facts, separators=(',', ':'))
    + '\nIndependent C174 formal major defects: ' + json.dumps([
        [(r['region'], r['observed']) for r in group] for group in defects
    ], separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
skills = ('blender-director', 'character-artist', 'stylized-style', 'sculpting', 'retopology')
reply = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills', skill_ids=skills,
    producer_variant='high', timeout_sec=320, title='Tarin Vey native facial construction strategy after formal C174',
)
failure = response_failure(reply, model)
planned = _extract_json(reply['text'])
with Path(__file__).with_name('native-rebuild-plan.json').open('x') as receipt:
    json.dump({
        'checkpoint_c174_sha256': latest['sha256'], 'checkpoint_c134_sha256': best['sha256'],
        'audit_sha256': sha256(audit_path.read_bytes()).hexdigest(),
        'input_sha256': {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in images},
        'failure': failure, 'prompt': prompt, 'plan': planned, 'response': reply,
    }, receipt, indent=2)
    receipt.write('\n')
if failure or planned is None:
    raise RuntimeError(failure or 'Native author returned no structured construction plan')
print(reply['session_id'])
