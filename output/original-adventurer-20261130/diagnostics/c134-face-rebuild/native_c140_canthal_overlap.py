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
    'dome_profile': folder / 'c140-facial-reblock-eye-profile.json',
    'dome_test': folder / 'native-c140-optic-profile-validation.json',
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
dome = data['dome_profile']
assert dome['source_sha256'] == source['sha256']
assert dome['source_snapshot_sha256'] == digest(files_by_role['reblock_reopen'])
assert data['dome_test']['editable_neutral_foundation_sha256'] == source['sha256']
assert all(not row['technical_pass'] for row in data['dome_test']['measurements']['variants'][1:])
atlas = data['rails']['measurements']
rails = atlas['registered_rails']['L']
evidence = {
    'dome': {side: row['dome_peak'] for side, row in dome['measurements']['eye_profile'].items()},
    'rail_samples': {row['column']: [row['anchor_mm'], [r['relative_mm'] for r in row['rails'][3:10]]]
                     for row in rails if row['column'] in (2, 10, 17, 25, 29, 33, 39, 46, 53, 60)},
}
prompt = (
    'Load all requested Blender skills. Sculpt the VISIBLE upper/lower eyelid junctions for original young adult '
    'warden Tarin Vey using his actual matched portraits. Last is a quality benchmark only. Multiple fixed-opening '
    'skin, iris pigment and coupled wide-eye changes tied. The true exposed dome peak is Y -51.82 mm, less than '
    '0.75 mm ahead of the central wet contacts at Y -51.1 to -51.23 mm. Keep globe and iris unchanged. Test a different '
    'projected opening shape with a longer and legible lower temporal wrap and gently tapered medial closure. '
    'Raise the lower margin over the bright lateral wedge about 0.8–1.4 mm in one coherent arch about 65–92% of '
    'medial-to-temporal span, taper down near the iris center and blend near corners. Keep central eye height within '
    '0.5 mm, maintain deliberate aperture width, no perceived squint, no lip or eyebrow changes. A more decisive '
    'medial return can slightly reposition the inner turn if safe, keep current rough bilateral spacing. Sculpt the '
    'dry follow-through on rows 1–6 to wrap with the moving edge and taper both corners, with no globular bulge '
    'or spiky crease. Keep surrounding face outside registered rings stationary. '
    'Use projection for wet rails 7 and 8. Rails 9–12 are fixed because their posterior projections can choose '
    'the wrong globe surface. Handle a rejected projected point locally with smaller steps and smooth its transition; '
    'do not zero the whole plan for a single failed projection. '
    'Return strict JSON with rationale and operation_code implementing '
    'plan_tarin_canthal_overlap(points, orbits, adjacency, editable, pinned, project_contact, signed_globe, strength) '
    'returning (dict[int, world-metre Vector offset], diagnostics dict). points are world Vectors. orbits map L/R to '
    '64 cyclic rows of 13 native vertex IDs. Use only editable and never pinned. project_contact(side, point, dx, dz) '
    'returns adjusted absolute point or None, preserves depth to globe. stage strengths .7 and 1. Dry max 3.5 mm '
    'and wet max 1.85 mm total. No bpy access, work with math and mathutils only. Actual mesh samples below use '
    'anchor world XYZ and relative rails 3–9 all in mm. Negative Y is anterior. '
    + json.dumps(evidence, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey sculpt a joined lower temporal wrap and medial eyelid return',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-canthal-overlap-response.json').open('x') as stream:
    json.dump({'source_file': source['file'], 'source_sha256': source['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the eyelid corner overlap operation')
print(response['session_id'])
