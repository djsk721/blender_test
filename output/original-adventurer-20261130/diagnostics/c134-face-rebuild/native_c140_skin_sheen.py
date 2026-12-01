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
    'complexion_trial': folder / 'native-c140-complexion-validation.json',
    'complexion_review': folder / 'native-c140-complexion-blind-review/independent-review.json',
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
comparison = _extract_json(data['complexion_review']['response']['text'])
assert comparison['visual_tie'] and comparison['preferred_candidate'] is None
assert data['complexion_review']['validation_sha256'] == digest(files_by_role['complexion_trial'])
assert data['complexion_trial']['source_sha256'] == uv['sha256']
rows = next(v['renders'] for v in data['complexion_trial']['study']['variants'] if v['label'] == 'source')
images = [Path(r['path']) for r in rows]
assert len(images) == 4
assert all(digest(image) == next(row['sha256'] for row in rows if row['path'] == str(image)) for image in images)
images.append(root / 'references/zelda/zelda_face_hair.png')
baseline = {'Roughness': .58, 'Specular IOR Level': .5, 'IOR': 1.5, 'Subsurface Weight': 0.,
            'Subsurface Scale': .005, 'Coat Weight': 0.}
prompt = (
    'Load the requested native Blender skills. Fix the waxy broad cheek and upper lip sheen reported in these actual '
    'color portraits of Tarin Vey, an original young adult fantasy warden. Last reference is a material quality benchmark '
    'only. Previous localized albedo changes yielded a tie. Keep the actual warm umber albedo, lighting, geometry, '
    'brow/scar, gaze, head and costume. The tested source facial Principled inputs are '
    + json.dumps(baseline) +
    '. Author two distinctly different plausible stylized skin BRDF settings that reduce the reported waxy reflection '
    'and keep controlled face-volume readability. One balanced finish and one visibly drier finish. Aim for selective '
    'soft reflections with muted upper-lip and cheek hotspots. Preserve some material highlights and avoid chalk, '
    'baked shadows, pore noise, cel wiping and plastic. Choose replacement scalar values for Principled Roughness, '
    'Specular IOR Level, and optionally low SSS Weight and Scale, without any node generation or render changes. '
    'The test runs in real Blender at world-meter human scale. Return only strict JSON with design_rationale and '
    'variants keyed by balanced and dry, each containing exactly the four scalar input names '
    'Roughness, Specular IOR Level, Subsurface Weight, Subsurface Scale. Keep roughness .59–.88, specular .15–.45, '
    'SSS weight 0–.12 and scale .001–.005 m. Do not claim results.'
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'materials', 'texture-workflow'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey soften the facial material sheen while retaining the palette',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-skin-sheen-response.json').open('x') as stream:
    json.dump({'source_file': uv['file'], 'source_sha256': uv['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure, 'baseline': baseline}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('variants'), dict):
    raise RuntimeError(failure or 'Native producer did not return the skin-sheen material design')
print(response['session_id'])
