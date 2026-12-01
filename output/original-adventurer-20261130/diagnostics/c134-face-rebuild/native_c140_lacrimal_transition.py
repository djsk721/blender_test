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
    'taper_trial': folder / 'native-c140-tapered-aperture-assess-taper-validation.json',
    'taper_review': folder / 'native-c140-tapered-aperture-assess-taper-blind-review/independent-review.json',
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
comparison = _extract_json(data['taper_review']['response']['text'])
assert comparison['visual_tie'] and comparison['preferred_candidate'] is None
assert data['taper_review']['validation_sha256'] == digest(files_by_role['taper_trial'])
assert data['taper_trial']['editable_neutral_foundation_sha256'] == uv['sha256']
rows = next(v['renders'] for v in data['taper_trial']['measurements']['variants'] if v['label'] == 'source')
views = {('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('eyes_three_quarter', 'clay'),
         ('eyes_far_quarter', 'clay')}
images = [Path(r['path']) for r in rows if (r['view'], r['mode']) in views]
assert len(images) == 4
assert all(digest(image) == next(row['sha256'] for row in rows if row['path'] == str(image)) for image in images)
images.append(root / 'references/zelda/zelda_face_hair.png')
rails = data['rails']['measurements']['registered_rails']
samples = {}
for side, rows in rails.items():
    medial = min(rows, key=lambda row: abs(row['anchor_mm'][0]))['column']
    samples[side] = {
        step: [row['anchor_mm'], [r['relative_mm'] for r in row['rails'][:8]]]
        for step in (-10, -6, -3, 0, 3, 6, 10)
        for row in [rows[(medial + step) % 64]]
    }
prompt = (
    'Load each requested native Blender skill. Author a concise partial facial sculpt for original warden Tarin Vey. '
    'The rendered source is attached with a sculpt quality benchmark last. Prior geometric taper leave the corner blunt '
    'and lower rim band-like. Existing all-positive volume approaches just round the corner. In one continuous visible skin '
    'surface, create a shallow concave medial lacrimal basin with a short raised inner commissure and coherent folds '
    'from upper and lower lid into adjacent skin. Use a signed depth profile (both recess and crest) plus a gradual '
    'turn into the medial lower cheek so the crease does not become an extra ring or isolated divot. Place the volume '
    'relative to the actual medial rail 7 anchor, upper vs lower and X signed by side. Work at about 0.5–1.6 mm depth, '
    'and enough local width to read in both obliques. Those magnitudes are design guidance. No bulb, seam, harsh notch, '
    'eye rotation, or new objects. Keep all existing contact band rails 7–12 fixed; keep the full neutral eye aperture. '
    'Keep nasal center/top and healed brow scar untouched. You may move registered dry points and adjacent visible '
    'nasal-side skin only in .009<abs(X)<.032, -.091<Y<-.037, 1.638<Z<1.676 in metres; keep mesh with no crossings. '
    'Use no textures, point sets outside editable, or edits to pinned points. Choose minimum topological distortion. '
    'Return JSON with brief design_rationale and operation_code. Implement '
    'plan_c140_lacrimal_transition(points, orbits, adjacency, editable, pinned, signed_globe, strength). Return '
    '(dict[int, world-metre Vector offset], diagnostics dict). points maps stable native ids to Vector positions. '
    'orbits maps L/R to 64 cyclic rows of 13 integer ids. editable and pinned are sets. strength is .7 or 1. '
    'signed_globe(side, point) measures original globe distance in metres. Use mathutils and stdlib only, zero Blender '
    'or filesystem access. Prefer concise formulas and no full solver. Absolute displacement ≤2.9 mm, XZ ≤1 mm. '
    'Profiles below are measured [world XYZ of anchor in mm, relative XYZ for rails 0–7]. Negative Y is anterior, '
    'positive Z is up. The two mappings run in opposite directions. '
    + json.dumps(samples, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey sculpt the medial lacrimal basin and lid junction',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-lacrimal-transition-response.json').open('x') as stream:
    json.dump({'source_file': uv['file'], 'source_sha256': uv['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the lacrimal transition operation')
print(response['session_id'])
