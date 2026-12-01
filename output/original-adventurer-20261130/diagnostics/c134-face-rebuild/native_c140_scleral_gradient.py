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
    'reblock_reopen': folder / 'saved-c140-facial-reblock-foundation-validation.json',
    'rails': folder / 'c140-facial-reblock-orbital-sections.json',
    'lower_sections': folder / 'c140-facial-reblock-lower-sections.json',
    'formal': folder / 'formal-facial-reblock-review/face-gate-report.json',
    'renders': folder / 'formal-facial-reblock-review/renders/evidence.json',
    'design': base / 'design-spec.md',
    'warp_trial': folder / 'native-c140-eye-shape-warp-validation.json',
    'warp_review': folder / 'native-c140-eye-shape-warp-blind-review/independent-review.json',
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {role: json.loads(path.read_text()) for role, path in files_by_role.items() if role != 'design'}
source = data['reblock_reopen']['saved_foundation']
assert digest(folder / source['file']) == source['sha256']
for role in ('rails', 'lower_sections'):
    assert data[role]['source_sha256'] == source['sha256']
    assert data[role]['source_snapshot_sha256'] == digest(files_by_role['reblock_reopen'])
assert data['formal']['candidate_sha256'] == source['sha256'] and not data['formal']['face_gate_passed']
assert data['formal']['design_spec_sha256'] == digest(files_by_role['design'])
render_names = {'face_face_front.png', 'face_face_side.png', 'face_face_three_quarter.png',
                'face_material_face_three_quarter.png'}
images = [Path(r['path']) for r in data['renders'] if Path(r['path']).name in render_names]
assert len(images) == len(render_names)
assert all(digest(image) == next(row['sha256'] for row in data['renders'] if row['path'] == str(image)) for image in images)
images.append(root / 'references/zelda/zelda_face_hair.png')
assert data['warp_trial']['editable_neutral_foundation_sha256'] == source['sha256']
assert data['warp_review']['validation_sha256'] == digest(files_by_role['warp_trial'])
last = _extract_json(data['warp_review']['response']['text'])
assert last['visual_tie'] and last['preferred_candidate'] is None
prompt = (
    'Load each requested Blender skill. Design a restrained optical-albedo correction for original fantasy warden '
    'Tarin Vey on these actual neutral portraits. Final image is a finish benchmark only. A bright temple-side scleral '
    'wedge currently competes with the lower lid and makes the eye read as an insert in material views. The eye '
    'geometry and iris are fixed. Instead of global darkening or flat beige, restore a natural gradient on the '
    'lateral sclera toward the temple; add a subtle cooler neutral turnover at its brightest outer portion and '
    'retain a soft warm envelope nearer the inner corner. Keep the perceptual eye whites light and alive. '
    'No baked scene shadow, harsh liner, uniform dark bands, eye makeup, painted contact edges or broad red spot. '
    'Keep every texel of the original amber iris and pupil exactly unchanged. Its existing screen-facing texture '
    'has world-like projection scales x=(u-.5)*.036 metres, z=(v-.5)*.020; positive x is templeward on each physical '
    'mirrored eye, color applied equally. The iris and its filter apron are defined at radius <=6.1mm around x=z=0. '
    'In strict JSON include rationale and operation_code implementing tarin_scleral_rgb(x_mm,z_mm,rgb,strength). '
    'rgb is a tuple of current native image pixel R,G,B floats, strength is .7 or 1. Return r,g,b float tuple '
    'with all channels between 0 and 1. Maintain exact RGB at r<=6.1mm and outside the portrait-facing UV region '
    '(abs(x)>17mm or abs(z)>9.9mm) for the rear map. Keep correction under .30 absolute channel delta. '
    'Make the test visibly distinct enough to compare portraits, roughly 10–23% chroma/luma adjustment reaching '
    'the existing temple-side wedge where appropriate. Use only stdlib math, no actual Blender code or calls.'
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'materials', 'texture-workflow'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey integrate the lateral scleral pigment and preserve the iris',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-scleral-gradient-response.json').open('x') as stream:
    json.dump({'source_file': source['file'], 'source_sha256': source['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the scleral gradient operation')
print(response['session_id'])
