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
    'overlap_test': folder / 'native-c140-canthal-overlap-validation.json',
    'overlap_review': folder / 'native-c140-canthal-overlap-blind-review/independent-review.json',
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
assert data['overlap_review']['validation_sha256'] == digest(files_by_role['overlap_test'])
assert data['overlap_test']['editable_neutral_foundation_sha256'] == source['sha256']
verdict = _extract_json(data['overlap_review']['response']['text'])
assert data['overlap_review']['panels'][verdict['preferred_candidate']] == 'source'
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
    'Load the requested native Blender skills. Repair three actual short surface creases on the original Tarin Vey '
    'from camera-ray verified evaluated mesh geometry. The first two clay close-ups show a short nick below the '
    'positive-x outer eye, another crease in the negative-x temple above the opposite eye, and a small seam beside '
    'the negative-x nasal root. The diagonal scar through the right brow is intentional and must stay. Color portraits '
    'and final form quality benchmark are attached. Real incident triangles have abrupt normal turns of about 38.4, '
    '34.2 and 41.6 degrees; see exact face coordinates below. Fair the evaluated hinge and its local neighborhoods '
    'without changing the expression, topology, any source keys, optical contact, iris, lid shapes, other sculpture '
    'or materials. Use a stable analytical plane fit or constrained minimum-motion smooth shape per patch. Aim to reduce '
    'the actual incident-triangle normal turn at least 30 percent and produce clean fade to stationary neighbors; '
    'avoid simply transferring the crease to an adjacent edge, rounding the broad silhouette, or collapsing a triangle. '
    'Return strict JSON with rationale and operation_code, implementing '
    'plan_tarin_surface_fairing(points, faces, triangles, adjacency, regions, editable, pinned, strength) '
    'returning (dict[int, world-metre Vector displacement], diagnostics dict). faces maps face ID to vertex IDs. '
    'triangles is list of (three indices, owning face ID) as evaluated Blender triangulation. regions maps '
    'labels to {edge: two hinge vertex IDs, faces: two face IDs, neighborhood: editable nearby IDs}. points '
    'maps vertex IDs to world Vectors. strength is .7 or 1. Work in mathutils and math only, no Blender context. '
    'Cap motion 2.2 mm, avoid all pinned vertices, use disjoint regions. At most a few adjacent vertices need '
    'movement per nick; compare all three from the actual pending visual review. Incident source coordinates in mm: '
    + json.dumps(evidence, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey fair three measured facial seam creases',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-surface-fairing-response.json').open('x') as stream:
    json.dump({'source_file': source['file'], 'source_sha256': source['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the localized surface fairing operation')
print(response['session_id'])
