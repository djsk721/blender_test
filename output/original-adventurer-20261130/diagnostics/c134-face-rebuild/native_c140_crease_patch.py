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
    'marks': folder / 'c140-facial-reblock-surface-marks.json',
    'fairing_trial': folder / 'native-c140-surface-fairing-expanded-validation.json',
    'fairing_review': folder / 'native-c140-surface-fairing-expanded-blind-review/independent-review.json',
    'overlap_test': folder / 'native-c140-canthal-overlap-validation.json',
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
assert data['marks']['source_sha256'] == source['sha256']
assert data['marks']['source_snapshot_sha256'] == digest(files_by_role['reblock_reopen'])
assert data['fairing_review']['validation_sha256'] == digest(files_by_role['fairing_trial'])
assert data['fairing_trial']['editable_neutral_foundation_sha256'] == source['sha256']
assert data['overlap_test']['editable_neutral_foundation_sha256'] == source['sha256']
verdict = _extract_json(data['fairing_review']['response']['text'])
assert verdict['visual_tie'] and verdict['preferred_candidate'] is None
comp = next(v for v in data['overlap_test']['measurements']['variants'] if v['label'] == 'source')
views = ('eyes_three_quarter', 'eyes_far_quarter', 'face_three_quarter', 'face_front')
images = [Path(row['path']) for row in comp['renders'] if row['view'] in views and (
    row['mode'] == 'clay' if row['view'].startswith('eyes_') else row['mode'] == 'lookdev')]
assert len(images) == 4
assert all(digest(p) == next(r['sha256'] for r in comp['renders'] if r['path'] == str(p)) for p in images)
images.append(root / 'references/zelda/zelda_face_hair.png')
seams = {'outer_lower_left': (10447, 5116), 'outer_upper_right': (11404, 5786), 'nasal_right': (11352, 5772)}
evidence = {name: {f: data['marks']['measurements']['inspected_regions'][name]['body_face_coordinates_mm'][str(f)]
                   for f in faces} for name, faces in seams.items()}
prompt = (
    'Load native Blender skills. Repair three short stray skin creases on original young adult fantasy warden '
    'Tarin Vey by LOCAL TOPOLOGY CHANGE, after positional fairing of these evaluated hinges failed visual review. '
    'Attached Blender renders show the crease below +X outer eye, the crease near the -X temple/brow, and the '
    'short crease beside the -X nasal root. The long diagonal brow scar is intentional and stays. Last image is '
    'only a finish benchmark. Each known bad pair is an annular stitch triangle joined to a skin quad. '
    'Their shared triangle angles are 38.4, 34.2 and 41.6 degrees, with abnormally bent neighbors on the same stitch. '
    'Keep existing vertex IDs and coordinates, the common outer boundary, eye aperture, shape keys, weight data and '
    'both UV maps. Try alternative local triangulations of each five-vertex patch (three triangles instead of '
    'one triangle and one quad), using the actual current evaluated mesh and the adjacent incident triangles to '
    'avoid moving the crease to the boundary. The Blender harness handles UV and shape preservation and actual image '
    'comparison. If a given patch cannot be improved, leave it alone and report why. Evaluate orientation against '
    'the existing exterior, avoid degenerate, outside, upside-down or existing colliding diagonals. '
    'Return strict JSON with rationale and operation_code implementing '
    'plan_tarin_crease_patch(points, faces, triangles, regions). Return (dict[str, list[tuple[int,int,int]]], '
    'diagnostics dict). points maps ID to world Vector. faces maps face ID to cyclic vertex IDs. triangles are '
    '(list of vertex triples, face owner) from Blender evaluation. regions maps region labels to two owning face IDs '
    'forming a pentagon. Retain the patch perimeter and all existing vertices with outward winding. Prefer a noticeable '
    'reduction in actual angular discontinuities and do not create additional very sharp turns. math and mathutils only. '
    'No Blender context. Use the evaluated face coordinates below in mm as a check, not hardcoded new positions. '
    + json.dumps(evidence, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey replace triangulation at three evaluated seam creases',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-crease-patch-response.json').open('x') as stream:
    json.dump({'source_file': source['file'], 'source_sha256': source['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the local crease triangulation operation')
print(response['session_id'])
