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
    'uv_reopen': folder / 'saved-c140-temple-uv-validation.json',
    'geometry_reopen': folder / 'saved-c140-refined-face-foundation-validation.json',
    'rails': folder / 'c140-refined-orbital-sections.json',
    'eye_profile': folder / 'c140-refined-eye-profile.json',
    'formal_geometry_review': folder / 'formal-refined-review/face-gate-report.json',
    'lacrimal_trial': folder / 'native-c140-lacrimal-transition-validation.json',
    'lacrimal_review': folder / 'native-c140-lacrimal-transition-blind-review/independent-review.json',
    'temple_renders': folder / 'native-c140-temple-uv-validation.json',
}

def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {role: json.loads(path.read_text()) for role, path in files_by_role.items()}
uv = data['uv_reopen']['saved_foundation']
old = data['geometry_reopen']['saved_foundation']
assert uv['sha256'] == digest(folder / uv['file'])
assert data['uv_reopen']['source_sha256'] == old['sha256']
assert uv['reopened']['body_evaluated_geometry'] == old['reopened_geometry']['body_evaluated_geometry']
for role in ('rails', 'eye_profile'):
    assert data[role]['source_sha256'] == old['sha256']
assert data['formal_geometry_review']['candidate_sha256'] == old['sha256']
assert not data['formal_geometry_review']['face_gate_passed']
comparison = _extract_json(data['lacrimal_review']['response']['text'])
assert data['lacrimal_review']['panels'][comparison['preferred_candidate']] == 'source'
assert data['lacrimal_review']['validation_sha256'] == digest(files_by_role['lacrimal_trial'])
assert data['lacrimal_trial']['editable_neutral_foundation_sha256'] == uv['sha256']
rows = next(v['renders'] for v in data['lacrimal_trial']['measurements']['variants'] if v['label'] == 'source')
views = {('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('eyes_three_quarter', 'clay'),
         ('eyes_far_quarter', 'clay')}
images = [Path(r['path']) for r in rows if (r['view'], r['mode']) in views]
assert len(images) == 4
assert all(digest(image) == next(row['sha256'] for row in rows if row['path'] == str(image)) for image in images)
images.append(root / 'references/zelda/zelda_face_hair.png')
prompt = (
    'Call all the requested skills. Design a layered naturalistic skin palette for original fantasy warden Tarin Vey. '
    'The first two images show his existing skin in Blender. The clay images show existing geometry, which is fixed for '
    'this material test. The final reference is a style quality benchmark only. Preserve the specified warm umber '
    'complexion, small pale right brow scar, amber gaze, and neutral expression. The current complexion looks a single '
    'body color with very little separation between brow, malar warm areas, orbital skin, lips, chin and lateral lower '
    'face. Provide subtle circulation and cooler planar variation across the full face, with gentle warmth at the lateral '
    'malar pads and earward nose wings, a calm muted slightly deeper lid, natural discrete lip albedo, and warmer highlight '
    'tones at the brow and tip. Do not draw eye outlines, add makeup, use opaque dark regions, lighten the overall complexion '
    'or imply that albedo solves anatomical defects. Prefer broad restraint plus limited skin pigment structure. '
    'The production Blender material preserves the existing brow texture by multiplying the current untextured skin pigment '
    'with your per-point linear RGB factors beneath the existing brow overlay, or at a compatible Principled input. '
    'Do not change global lighting, eye/hair/ear shaders, or geometry. Author short Python in strict JSON with design_rationale '
    'and operation_code. Implement tarin_complexion_factors(x_mm, y_mm, z_mm, strength) returning (r,g,b) '
    'with linear RGB multipliers in [0.70, 1.22]. Keep area-average pigment close to the actual base complexion; use a smooth '
    'full bypass to (1,1,1) beyond the front face. strength is .65 or 1.0. Coordinates are actual world mm, negative Y '
    'anterior. Nose Y around -98, main lips around X=0..24,Z=1576..1591 and Y<-71. Eyes x=19..45,z=1649..1662; '
    'brow at Z=1676..1689. Mouth seam Z=1583. Cheek x=25..54,Y=-69..-39,Z=1605..1640. No external imports except math. '
    'Design chroma rather than lighting gradients. Provide a clear rationale tied to his original face.'
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'materials', 'texture-workflow'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey controlled warm umber complexion and regional albedo',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-complexion-response.json').open('x') as stream:
    json.dump({'source_file': uv['file'], 'source_sha256': uv['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the complexion operation')
print(response['session_id'])
