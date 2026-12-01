from hashlib import sha256
import json
from pathlib import Path
import sys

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
    'opening_trial': base / 'diagnostics/c174-eye-proportion/blind-comparison/independent-comparison.json',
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
comparison = _extract_json(data['opening_trial']['response']['text'])
assert data['opening_trial']['choices'][comparison['preferred_candidate']] == 'source'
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
    'Load native character-artist, stylized-style, sculpting and retopology. Design and implement a geometric '
    'aperture revision for original young adult warden Tarin Vey, based on these actual temple-corrected portraits. '
    'The final attachment is only an anatomy/render quality benchmark. A wider and taller oval made him wide-eyed '
    'in independent review, while keeping the opening fixed and moving orbital walls did not resolve the corners. '
    'Test a defined elongated almond at a similar central height and relaxed adult neutral expression. Form the '
    'upper arc, lower arc and both tapered wedges as a coherent parametric curve, choosing modest width gain near '
    'the ends (roughly 0.7–2.0 mm total), modest lateral lift and a believable medial tear-duct shape. Keep central '
    'height within roughly 0.6 mm of the existing 9.7 mm, upper iris overlap forward gaze, and binocular symmetry. '
    'Use upper and lower branch profiles to create a visibly tighter taper over several columns near each corner. '
    'Carry the design into dry rails 0–6 with a continuous canthal fold, asymmetry in upper versus lower skin '
    'profile, and one clear but subtle lower shelf. Prior visual reviews found a soft bare lower edge. Design '
    'one continuous surface free of rail reversals, pinched tips, hard grooves, bulging rings, and dry skin '
    'intrusion into the wet line. Let posterior rails 9–10 taper as needed to avoid an abrupt bend into fixed 11–12. '
    'The globes and iris remain completely unchanged. Do not change face outside the registered orbital rows. '
    'Return STRICT JSON with design rationale and operation_code implementing '
    'plan_c140_tapered_aperture(points, orbits, adjacency, editable, pinned, project_contact, signed_globe, strength), '
    'returning (dict[int, world-metre Vector offset], diagnostics dict). strength is .7 or 1.0. points maps stable '
    'native ids to Vector coordinates. orbits maps L/R to 64 cyclic rows of 13 integer ids each. editable and pinned '
    'are sets. Never move pinned points. project_contact(side, point, dx, dz) returns adjusted point (absolute not '
    'delta), or None where preserving original signed clearance is infeasible. Use it on each moved wet vertex in '
    'rails 7–10 and try smaller steps if necessary. signed_globe(side, point) gives distance in world metres. '
    'Maintain the direction of dry rail transitions and avoid larger forward moves near pinned brow contacts. '
    'Maximum world movement 3.8 mm dry and 1.8 mm wet, max XZ movement 1.65 mm wet. Use mathutils and stdlib only, '
    'zero filesystem or Blender access. Use measured eyes: around 25.7 by 9.7 mm and optical dome in front of '
    'central contact by mere 0.57 mm. Each sampled profile below is [world anchor XYZ mm, relative XYZ of rails 0–8]. '
    'Negative Y is anterior and positive Z is up. Columns reverse when mirrored. '
    + json.dumps(samples, separators=(',', ':'))
)
retry = sys.argv[1:] == ['--retry']
assert not sys.argv[1:] or retry
prior = folder / 'native-c140-tapered-aperture-high-timeout.json'
if retry:
    assert json.loads(prior.read_text())['response']['timed_out']
    prefix, _ = prompt.split('Each sampled profile below', 1)
    compact_samples = {
        side: {column: profile[0] for column, profile in rows.items() if column % 8 == 1}
        for side, rows in samples.items()
    }
    prompt = prefix + (
        'Use explicit compact scalar profiles and simple falloff across the ring. Avoid global optimization. '
        'Provide compilable code in one response. Sampled wet line anchors [X,Y,Z mm] are '
        + json.dumps(compact_samples, separators=(',', ':'))
    )
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium' if retry else 'high', timeout_sec=450 if retry else 530, title='Tarin Vey reshape the almond aperture and canthal junctions',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-tapered-aperture-response.json').open('x') as stream:
    json.dump({'source_file': uv['file'], 'source_sha256': uv['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure,
               'previous_timeout_sha256': digest(prior) if retry else None}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the tapered-aperture operation')
print(response['session_id'])
