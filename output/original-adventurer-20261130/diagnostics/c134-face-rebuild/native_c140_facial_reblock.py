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
    'skin_reopen': folder / 'saved-c140-skin-sheen-validation.json',
    'uv_reopen': folder / 'saved-c140-temple-uv-validation.json',
    'rails': folder / 'c140-refined-orbital-sections.json',
    'face_planes': folder / 'c140-temple-source-face-planes.json',
    'formal': folder / 'formal-skin-sheen-review/face-gate-report.json',
    'renders': folder / 'formal-skin-sheen-review/renders/evidence.json',
    'design': base / 'design-spec.md',
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {role: json.loads(path.read_text()) for role, path in files_by_role.items() if role != 'design'}
source = data['skin_reopen']['saved_foundation']
uv = data['uv_reopen']['saved_foundation']
assert digest(folder / source['file']) == source['sha256']
assert source['reopened']['material']['body_evaluated_geometry'] == uv['reopened']['body_evaluated_geometry']
assert data['face_planes']['candidate_sha256'] == uv['sha256'] == data['skin_reopen']['source_sha256']
assert data['formal']['candidate_sha256'] == source['sha256'] and not data['formal']['face_gate_passed']
assert data['formal']['design_spec_sha256'] == digest(files_by_role['design'])
render_names = {'face_face_front.png', 'face_face_side.png', 'face_face_three_quarter.png',
                'face_material_face_front.png', 'face_material_face_three_quarter.png'}
images = [Path(r['path']) for r in data['renders'] if Path(r['path']).name in render_names]
assert len(images) == len(render_names)
assert all(digest(image) == next(row['sha256'] for row in data['renders'] if row['path'] == str(image)) for image in images)
images.append(root / 'references/zelda/zelda_face_hair.png')
measurements = data['face_planes']['measurements']['front_y_by_z_and_x_mm']
stations = {
    z: {x: measurements[z][x]['mm'] for x in ('0', '6', '12', '18', '24', '30', '36', '42')
        if measurements[z].get(x)}
    for z in ('1574', '1578', '1582', '1586', '1590', '1594', '1619', '1625', '1631', '1637',
              '1643', '1649', '1655', '1661', '1667', '1673', '1679') if z in measurements
}
left_rows = data['rails']['measurements']['registered_rails']['L']
samples = {row['column']: [row['anchor_mm'], [r['relative_mm'] for r in row['rails'][:9]]]
           for row in left_rows if row['column'] % 8 == 2}
prompt = (
    'Load each requested native Blender skill. Reblock the primary facial masses for original young adult bridge warden '
    'Tarin Vey. The first five images are actual Blender renders; last is a finish/anatomy benchmark only. The same '
    'major defects keep failing: the upper lid is a protruding tube over an eye insert, lower lid lacks a joined '
    'continuation into the cheek, corners lack transition, broad nose has no distinct shallow dorsal inflection, '
    'and mouth reads as a seam on a flat muzzle. Full portrait improvement is needed. Prior isolated relief under 2 mm '
    'and broad Y-only smoothing tied at portrait size. Define real coordinated 3D planes across all these regions. '
    'Rebuild the orbital frame as a recessed cup: reduce the proud upper roll in rails 2–6 (existing ~4 mm anterior '
    'in central arcs); keep a thinner definite moving margin at rail 6. Shape lower rim into a connected shelf which '
    'rolls back into cheek, taper at both canthi. Use a single rigid globe translation +Y of roughly 2.0 mm full, together '
    'with identical translation of all wet rails 7–12, preserving their contact, iris, gaze, XZ spacing, height and '
    'outline. Evaluate the movement relative to the translated globe. Do not hide a pupil behind a nose wall. '
    'Rebuild visible cheek with a distinct malar plane, remove rounded lower bulge through broad localized retreat, '
    'and join cheek and muzzle coherently. Provide a shallow dorsal inflection in the broad nose while retaining alae '
    'and tip identity. Make the upper/lower lips separate rounded volumes with returning ends; preserve existing seam '
    'and closure. Include controlled X/Z drift (up to a couple mm) where needed rather than Y-only distortion. Keep '
    'warm umber, amber eyes, right brow scar, tapered square jaw silhouette and scalp, hair and ears. '
    'Return STRICT JSON with short rationale and operation_code. Implement '
    'plan_c140_reblock_face(points, orbits, adjacency, editable, pinned, oral, signed_globe, strength) '
    'returning (dict[int, world Vector offset in metres], globe_setback_m, diagnostics dict). '
    'orbits maps L/R to 64 cyclic rows of 13 vertex IDs. points maps IDs to world Vectors. Use only editable and '
    'never pinned points. Case wet ids 7–12 exactly Vector((0,setback,0)) for both globes. If any wet is pinned, choose '
    '0 m setback. Limit globe setback to .0025m. The dry rail band must respect nasal and lip motion and no inherited '
    'existing contact can tear. oral is editable IDs near the lips with exact seam IDs already pinned. Maximum dry '
    'world movement .007 m, dry XZ movement .003 m. Use explicit profiles and compact facial field with a falloff to '
    'fixed neighbors, simple Blender mathutils and math only. Do not edit topology. Negative Y is anterior. Actual '
    'YZ surface samples in mm follow, plus left lid stations [anchor XYZ, relative rail XYZ]. '
    + json.dumps({'front_sections': stations, 'lid_rails': samples}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey reblock the orbit, malar plane, nose and lip volumes',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-facial-reblock-response.json').open('x') as stream:
    json.dump({'source_file': source['file'], 'source_sha256': source['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the full facial reblock operation')
print(response['session_id'])
