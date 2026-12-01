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
    'upper_trial': folder / 'native-c140-upper-orbit-blind-review/independent-review.json',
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
comparison = _extract_json(data['upper_trial']['response']['text'])
assert comparison['improvement_at_portrait_scale'] is False
render_rows = next(v['renders'] for v in data['temple_renders']['study']['variants'] if v['label'] == 'mapped')
images = [Path(r['path']) for r in render_rows if r['view'] in ('face_front', 'face_three_quarter', 'face_side')]
assert len(images) == 3
assert all(digest(image) == next(row['sha256'] for row in render_rows if row['path'] == str(image)) for image in images)
images.append(root / 'references/zelda/zelda_face_hair.png')
rails = data['rails']['measurements']['registered_rails']
samples = {
    side: {row['column']: [row['anchor_mm'], [r['relative_mm'] for r in row['rails'][:9]]]
           for row in rows if row['column'] % 4 == 1}
    for side, rows in rails.items()
}
prompt = (
    'Load native character-artist, stylized-style, sculpting and retopology. Art-direct and implement a strong '
    'structural orbital-frame variant for original young adult warden Tarin Vey. The attachments are fresh actual '
    'portraits of his face from the temple-corrected Blender scene plus a quality benchmark. Do not imitate the reference '
    'identity, shapes, or proportions. Narrow independent eyelid displacement, added lashes, simulated lower-only '
    'support and thinner local upper rims have all failed the portrait comparison. Take a coordinated approach '
    'that deliberately tests a distinguishable face at head scale. Turn the upper orbit into one broad bony brow '
    'shelf with a controlled supratarsal return and a thinner actual moving lid. Give the cheek a connected wide '
    'orbital rim with clear change of plane into the malar cheek and temples, not a separate round tube or cutout. '
    'Carry dry surface changes through both junctions into the existing face. Keep Tarin warm, masculine and young, '
    'his gaze forward, eye-opening width and height exact in frontal XZ, mouth closed and cheek silhouette recognizable. '
    'Protect nasal tip, lips, jaw, scar and the temple UV fix. Choose body geometry as the main change. You may move '
    'each globe plus its complete 7–12 contact band together along positive Y by up to 1.6 mm. No separate XYZ rotation. '
    'Use a visibly meaningful 2–5 mm change across both orbital walls and their facial support, with gradual transitions '
    'appropriate to existing anatomy. Prior variants under 4 mm in isolated slopes tied at full portrait. Work '
    'on the current actual widths and sections: opening around 25.7 by 9.7 mm, optical dome ahead of central contact '
    'by around 0.57 mm and old proud upper roll rails 4–5 around 4 mm forward of contact. '
    'Return STRICT JSON with a brief design rationale and operation_code. Implement '
    'plan_c140_orbital_frame(points, orbits, adjacency, editable, pinned, signed_globe, strength), returning '
    '(dict[int, world-metre Vector offset], globe_setback_m, diagnostics dict). strength is either .7 or 1.0. points '
    'maps stable native ids to Vector coordinates. orbits maps L/R to 64 cyclic rows of 13 integer ids each. '
    'editable and pinned are plain sets. signed_globe(side, point) evaluates the original globe distance in metres. '
    'For candidate clearance call it at candidate position minus the globe Y translation. Wet rails 7–12 must move '
    'exactly by the globe translation for both eyes, preserving existing contact and XZ. If a wet vertex is pinned, '
    'keep the globe in place. Upper and lower rounds and inner and outer ends must result from one defined form. '
    'Do not touch points outside editable or in pinned. For dry skin protect .015<abs(X)<.066, Z above 1.613 and '
    'below 1.698, Y between -.104 and -.022. Max total dry movement 7 mm, XZ movement 2.8 mm. Use mathutils and stdlib '
    'only, zero filesystem or Blender access. Do not invalidate the closed eye shell or mutate mesh topology. Current '
    'rail profiles are attached below. Each profile is [world anchor XYZ in mm, relative XYZ for rails 0–8]. '
    'Negative Y is anterior, positive Z is up. Columns reverse when mirrored. '
    + json.dumps(samples, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='high', timeout_sec=530, title='Tarin Vey rebuild the broad orbital frame around his existing gaze',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-orbital-frame-response.json').open('x') as stream:
    json.dump({'source_file': uv['file'], 'source_sha256': uv['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the orbital-frame operation')
print(response['session_id'])
