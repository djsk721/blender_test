from hashlib import sha256
import json
from pathlib import Path
import sys

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
proof_path = folder / 'saved-c140-refined-face-foundation-validation.json'
ray_path = folder / 'c140-refined-surface-mark-rays.json'
render_path = folder / 'native-c140-contacting-lids-validation.json'
atlas_path = folder / 'c140-refined-orbital-sections.json'
mirror_guide = sys.argv[1:] == ['--mirror-guide']
assert not sys.argv[1:] or mirror_guide
initial_trial = folder / 'native-c140-outer-orbit-validation.json'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


saved = json.loads(proof_path.read_text())['saved_foundation']
report = json.loads(ray_path.read_text())
validation = json.loads(render_path.read_text())
assert saved['sha256'] == report['source_sha256'] == validation['editable_neutral_foundation_sha256']
assert digest(folder / saved['file']) == saved['sha256'] and report['source_snapshot_sha256'] == digest(proof_path)
region = report['measurements']['inspected_regions']['lower_outer_orbit']
peak = region['sharpest_pixel_boundary_turns'][0]
assert {peak[4], peak[6]} == {10447, 5116} and peak[0] > 55
images = next(v['renders'] for v in validation['measurements']['variants'] if v['label'] == 'source')
views = [('eyes_three_quarter', 'clay'), ('eyes_far_quarter', 'clay'), ('face_three_quarter', 'lookdev')]
by_view = {(item['view'], item['mode']): item for item in images}
files = [Path(by_view[view]['path']) for view in views]
assert all(digest(img) == by_view[view]['sha256'] for img, view in zip(files, views, strict=True))
assert files[0] == folder / region['source_image']
files.append(root / 'references/zelda/zelda_face_hair.png')
geometry = region['body_face_coordinates_mm']
near = sorted({f for _, _, _, _, a, _, b in region['sharpest_pixel_boundary_turns'][:9] for f in (a, b)})
evidence = {'core_polygons_world_mm': {n: geometry[str(n)] for n in near}, 'peak_turn': peak}
if mirror_guide:
    diagnostic = json.loads(initial_trial.read_text())
    assert diagnostic['editable_neutral_foundation_sha256'] == saved['sha256']
    source_row, *rejected = diagnostic['measurements']['variants']
    assert source_row['label'] == 'source' and source_row['technical_pass']
    assert all(r['checks']['native_fan_repair_produced_offsets'] is False for r in rejected)
    assert all(r['native_diagnostics']['near']['status'] == 'no_safe_fold_reduction' for r in rejected)
    turns = source_row['outer_orbit_shared_face_turn_degrees']
    assert turns['L']['source']['angle_degrees'] > 55 and turns['R']['source']['angle_degrees'] < 7
    evidence.update({'matched_native_turns': turns, 'healthy_side_match': rejected[0]['native_diagnostics']['mirror']})

prompt = (
    'Load native character-artist, sculpting, retopology and stylized-style. Repair the visibly kinked bit of '
    'skin under the outer eyelid of Tarin Vey, an original fantasy warden. Use the first three actual Blender portraits '
    'and the last image as a sculpt-quality benchmark only. The main mark in image 1 is around pixel (537,390) '
    'at 672 by 624, immediately below and outward from the near eyelid. The real camera ray locations identify '
    'a roughly 56.85 degree turn between native polygons 10447 and 5116, both inside SM_BaseBody. The seam shares '
    'vertices 10226 and 9530, and the skinny triangle has third vertex 11043. Smooth just this fan footprint into '
    'the existing side cheek and lower orbital turn while retaining its lateral volume. Derive a mirror support by '
    'actual near-symmetric world coordinates and adjacency on the other side, and apply a similar local fix only '
    'if the mirror has the same pinched plane. Hold the canthi, remaining lid rails, globe fit, nose, face profile, '
    'mouth, scar and scalp. Do not try to fix the separate small temple mark above. '
    'Return strict JSON with rationale and operation_code defining '
    'plan_c140_outer_orbit(points, faces, adjacency, visible, locked, strength). Return '
    '(dict[int, world-metre Vector offsets], diagnostics dict). points and faces use native IDs and world coordinates. '
    'Use a connected deformation restricted to the exposed lower-outer orbital skin around X ±45 mm, '
    'Y −57 mm, Z 1641 mm. Independent local scopes may extend at most 9 mm from each core and cannot touch any wet '
    'rail or any dry rail except the outer support rails 0–1. Max total vertex movement 2.1 mm, max XZ movement '
    '0.8 mm. Two strengths .65 and 1.0. Aim to erase the hard angular mark while preserving local form. '
    'Use no bpy, scene access, I/O, magic methods or external libraries. Actual evidence follows. '
    + (
        'A prior native solver returned no offsets at either strength because its local acceptance condition '
        'declined all candidates. The actual right-side homologous edge is already clean at 6.01 degrees, '
        'with the same native triangle/quad topology. Preserve it exactly. Use its existing local world shape '
        'as the guide for the left repair, solving against the reflected right fan and its one ring while '
        'keeping the left silhouette and the immediate orbital anchor. A direct change of about 0.3–0.6 mm '
        'forward on the thin left tip can reduce the core turn materially. The useful result is a fair '
        'transition into adjacent triangles, so distribute or constrain the correction if necessary. '
        'The Blender harness independently verifies true evaluated triangle orientation, collision pairs and '
        'protected geometry. Avoid reproducing the prior all-or-nothing comparison to a 0.68 chord on every '
        'neighbor. Apply a light and a full local test and retain normal direction and monotonicity. '
        if mirror_guide else ''
    )
    + json.dumps(evidence, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=files, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'sculpting', 'retopology', 'stylized-style'),
    producer_variant='high', timeout_sec=530, title='Tarin Vey fair the localized outer lower orbital skin fan',
)
failure = response_failure(response, model)
operation = _extract_json(response['text'])
name = 'outer-orbit-mirror-guide' if mirror_guide else 'outer-orbit'
inputs = (proof_path, ray_path, render_path, atlas_path)
if mirror_guide:
    inputs += (initial_trial,)
with (folder / f'native-c140-{name}-response.json').open('x') as output:
    json.dump({'source_file': saved['file'], 'source_sha256': saved['sha256'],
               'measurements': {p.name: digest(p) for p in inputs},
               'attachments': {str(p.relative_to(root)): digest(p) for p in files},
               'prompt': prompt, 'failure': failure, 'response': response}, output, indent=2)
    output.write('\n')
if failure or not operation or not isinstance(operation.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return an outer orbital operation')
print(response['session_id'])
