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
    'reopened': folder / 'saved-c140-support-ring-validation.json',
    'atlas': folder / 'c140-facial-reblock-orbital-sections.json',
    'gate': folder / 'formal-support-ring-review/face-gate-report.json',
    'renders': folder / 'formal-support-ring-review/renders/evidence.json',
    'design': base / 'design-spec.md',
    'prior_strip': folder / 'native-c140-lamella-validation.json',
    'prior_review': folder / 'native-c140-lamella-blind-review/independent-review.json',
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {role: json.loads(path.read_text()) for role, path in files_by_role.items() if role != 'design'}
source = data['reopened']['saved_foundation']
assert digest(folder / source['file']) == source['sha256']
assert source['orbital_registration_source_sha256'] == digest(files_by_role['atlas'])
assert data['gate']['candidate_sha256'] == source['sha256'] and not data['gate']['face_gate_passed']
assert data['gate']['design_spec_sha256'] == digest(files_by_role['design'])
assert data['prior_review']['validation_sha256'] == digest(files_by_role['prior_strip'])
assert _extract_json(data['prior_review']['response']['text'])['visual_tie']
render_names = {'face_face_front.png', 'face_face_three_quarter.png', 'face_face_side.png',
                'face_material_face_three_quarter.png'}
images = [Path(r['path']) for r in data['renders'] if Path(r['path']).name in render_names]
assert len(images) == len(render_names)
assert all(digest(image) == next(row['sha256'] for row in data['renders'] if row['path'] == str(image)) for image in images)
images.append(root / 'references/zelda/zelda_face_hair.png')
registered = data['atlas']['measurements']['registered_rails']
observations = {
    side: {row['column']: [row['anchor_mm'], [p['relative_mm'] for p in row['rails'][4:8]]]
           for row in rows if row['column'] % 4 == 2}
    for side, rows in registered.items()
}
prompt = (
    'Load the requested native Blender skills. Design a real new supporting loop in the lower eyelid of original '
    'young adult warden Tarin Vey, on his newly repaired saved Blender face. Four actual portraits are attached. The '
    'final image is a form benchmark only. Prior displacement increased visible lower-lid vertical width from .32 '
    'to .96 mm but tied in blind portraits because a smoothly shaded edge-on ramp still reads stamped into the '
    'face. The current row 6 is approximately .32 mm below and 1.87 mm anterior to the central wet margin (row 7), '
    'with row 5 roughly 2 mm below and 2.4 mm anterior. Stations of both sides are supplied. Introduce one additional '
    'fitted support row between dry skin rail 6 and the exact fixed wet margin rail 7. Give the lower lid a '
    'controlled, convex fleshy width, with a narrow rolling front surface, a much thinner readable wet return, '
    'and a deliberately softened change into the cheek. Avoid a broad eye bag, ledge, separate ring, harsh '
    'highlight, or wider eye opening. Aim for a meaningful change around 1–2 mm at full strength. You may '
    'reposition existing lower rails 4,5,6 plus the new support point. Wet rails, projected aperture, all upper lid '
    'vertices, the actual gaze and brow scar hold. Let both ends transition smoothly into the original crease. '
    'The harness adds a mesh vertex on the 6-7 edge at t=0.50 in each active lower-arc column, transfers every '
    'shape key as a midpoint, and puts your neutral offsets in one editable additional key. A column can be '
    'refitted only if included in eligible_columns, an actual contiguous arc stopping just short of both '
    'canthi. Endpoint cells can be triangulated by the harness. Return STRICT JSON with rationale and '
    'operation_code implementing plan_tarin_lower_lid_loft(points, orbits, eligible_columns, strength), '
    'returning (existing_offsets dict keyed by vertex ID in metres, new_offsets dict keyed by side '
    'then column integer, diagnostics dict). points maps native IDs to world Vectors. orbits maps L/R to 64 '
    'rows of 13 IDs (some row-0 IDs absent and irrelevant). eligible_columns maps side to ordered active columns. '
    'Each new offset is relative to midpoint of the unchanged SOURCE 6-7 edge, not from a shifted row 6, in '
    'world metres. No more than 3 mm on any edited point. Strength .7 or 1. Smooth code, only math and mathutils, '
    'no Blender scene access. The Blender harness verifies actual geometry, clearance, aperture and renders. '
    'Data below show columns [anchor world XYZ, relative rail 4–7 XYZ in mm]. Negative Y is anterior. '
    + json.dumps(observations, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey build a curved lower eyelid support loop',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-lower-lid-loft-response.json').open('x') as stream:
    json.dump({'source_file': source['file'], 'source_sha256': source['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the new lower-lid support-loop operation')
print(response['session_id'])
