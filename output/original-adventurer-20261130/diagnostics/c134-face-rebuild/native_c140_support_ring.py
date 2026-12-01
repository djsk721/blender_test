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
    'patch_trials': folder / 'native-c140-crease-patch-validation.json',
    'support_rings': folder / 'c140-crease-support-ring-inputs.json',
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
assert data['patch_trials']['source_sha256'] == source['sha256']
assert data['patch_trials']['study']['planned_regions'] == {}
assert data['support_rings']['source_sha256'] == source['sha256']
rings = data['support_rings']['study']['support_rings']
ring_sample = {name: {key: data[key] for key in ('tip_vertex', 'boundary_edges', 'nearby_vertex_coordinates_mm')}
               for name, data in rings.items()}
prompt = (
    'Load the specified native Blender skills. Complete a real local topology repair on Tarin Vey’s existing '
    'editable Blender face. Original portraits and clay close-ups are attached with a finish benchmark last. Each '
    'of three stray creases comes from a thin transition fan with a row-0 support tip; the pupil, globe, wet ring and '
    'intentional diagonal brow scar are outside scope. The five-vertex diagonal trial failed: the best alternate '
    'diagonal already belonged to an untouched neighbor. Expand to the measured disk consisting of all polygons '
    'incident to the specific row-0 tip, dissolve that one vertex and triangulate the unchanged eight-vertex '
    'boundary. The Blender harness independently verifies the source keyed state, surviving IDs, weights, unchanged '
    'boundary and no new overlap. Watch for projected concavity, inverted or degenerate triangles, reuse of an edge '
    'already owned by an untouched polygon, or shifting a 90-degree seam to a nearby edge. Rank proposals with '
    'minimum corner angle, actual internal and perimeter normal turns, and samples of surface distance to the source '
    'patch. This is a constrained local triangulation of only eight visible points, without new coordinates. Use a '
    'small deterministic search across all valid triangulations, total max 132 per patch. If no meaningful and '
    'safe candidate exists for one disk, skip that disk and explain the specific constraint. '
    'Return strict JSON with rationale and operation_code implementing '
    'plan_tarin_support_ring(points, faces, triangles, regions). Return (dict[str, list[tuple[int,int,int]]], '
    'diagnostics dict). points maps ID to Blender world Vector, faces maps face IDs to cyclic existing vertex IDs, '
    'triangles pairs triple and polygon owner. regions maps labels to records with tip_vertex, remove_face_ids, '
    'boundary_edges and neighbor_face_ids; the tip must be absent from results. Return outward winding, matching '
    'the source directed boundary, and preserve all eight boundary vertex IDs. All other topology intact. '
    'No Blender context or filesystem. Use math and mathutils only. Measured XYZ locations in mm follow. '
    + json.dumps(ring_sample, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey rebuild complete stitch support rings without their raised tips',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-support-ring-response.json').open('x') as stream:
    json.dump({'source_file': source['file'], 'source_sha256': source['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the full support ring operation')
print(response['session_id'])
