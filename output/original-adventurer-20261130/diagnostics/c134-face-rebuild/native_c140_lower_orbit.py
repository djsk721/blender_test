from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
source_path = folder / 'saved-c140-refined-face-foundation-validation.json'
sections_path = folder / 'c140-refined-lower-orbit-sections.json'
orbits_path = folder / 'c140-refined-orbital-sections.json'
trial_path = folder / 'native-c140-bridge-flanks-validation.json'
review_path = folder / 'native-c140-bridge-flanks-blind-review/independent-review.json'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


saved = json.loads(source_path.read_text())['saved_foundation']
sections = json.loads(sections_path.read_text())
assert sections['source_sha256'] == saved['sha256'] == digest(folder / saved['file'])
assert sections['source_snapshot_sha256'] == digest(source_path)
trial = json.loads(trial_path.read_text())
assert trial['editable_neutral_foundation_sha256'] == saved['sha256']
review = json.loads(review_path.read_text())
assert not review['failure'] and review['validation_sha256'] == digest(trial_path)
assert _extract_json(review['response']['text'])['visual_tie'] is True
source = next(row for row in trial['measurements']['variants'] if row['label'] == 'source')
views = [('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_three_quarter', 'clay'),
         ('eyes_three_quarter', 'clay')]
renders = {(row['view'], row['mode']): row for row in source['renders']}
files = [Path(renders[view]['path']) for view in views]
assert all(digest(img) == renders[view]['sha256'] for img, view in zip(files, views, strict=True))
files.append(root / 'references/zelda/zelda_face_hair.png')
compact = {}
for side, rows in sections['measurements']['surface_sections'].items():
    select = {}
    for data in rows:
        x = data['x_mm']
        if abs(x) not in (23, 27, 31, 35, 39, 43):
            continue
        edge = data['first_visible_globe_z_mm']
        select[x] = [[r['z_mm'], r['surface_y_mm'], round(r['normal'][2], 4),
                      sorted(set(v[1] for v in r['registered_rail_vertices'].values()))]
                     for r in data['profile'] if edge-r['z_mm'] <= 15]
    compact[side] = select
atlas = json.loads(orbits_path.read_text())
assert atlas['source_sha256'] == saved['sha256']
local = {}
for side, rows in atlas['measurements']['registered_rails'].items():
    partial = []
    for row in rows:
        if row['upper'] or len(partial) >= 13:
            continue
        if (row['column'] % 3) == 0:
            partial.append({'c': row['column'], 'anchor': row['anchor_mm'],
                            'rails': [[*r['relative_mm'], r['signed_globe_clearance_mm']] for r in row['rails'][:8]]})
    local[side] = partial

prompt = (
    'Load native character-artist, sculpting, retopology and stylized-style. Sculpt the continuous transition '
    'from the lower eyelid into the upper cheek on the original adult fantasy warden Tarin Vey. The first four images '
    'are actual current Blender views. The final image is a form-quality benchmark only. Reducing upper aperture height '
    'and changing the nasal flank did not improve portraits, so preserve the current apertures, globes, upper lids, '
    'nose, brows, and scar. Blender measured a sharply reversing lower-lid surface slope in Z 1646–1651 mm: '
    'at X 31 mm, the Z-normal goes from positive to negative, then back to positive across dry rails 3–5. The slope '
    'turn is 73–82 degrees at several sites. The recent cheekbone correction already preserved pronounced volume '
    'around Z 1620–1630 mm. Keep that lower cheekbone and natural lid fullness. Remove the disconnected shelf-like '
    'transition by working across the broad dry lower orbit and into its lower support. Fit a genuine continuous S-curve or '
    'controlled continuous tangent turn, and carry it softly through both canthi. Keep a deliberate lower-lid edge '
    'appropriate to an eye socket. Preserve the upper-lid trajectory and neutral mouth exactly. '
    'Return JSON with rationale and operation_code implementing '
    'plan_c140_lower_orbit_flow(points, orbits, adjacency, visible, locked, signed_globe, strength). '
    'Return (dict[int, Vector world-metre offsets], diagnostics dict). points is a map of native IDs to world Vectors. '
    'orbits maps L/R to cyclic 64x13 native orbital IDs. signed_globe(side, position) returns signed nearest-surface '
    'distance in metres, positive outside. Do not introduce new penetration. Use only visible unlocked points around '
    'the lower eye and adjacent cheek, .018 < |X| < .061 m and 1.629 < Z < 1.664 m. All wet rails 7–12 and all upper '
    'dry rails are locked. Keep primary displacement in Y and gentle transverse change if a measured advantage exists. '
    'Max total 4.8 mm, max transverse 1.2 mm. Two strengths .7 and 1.0. Preserve all existing topology and shape keys. '
    'No scene access, I/O, magic methods, or external libraries. Actual radiographs below are world x columns, then '
    '[world Z mm, Y mm, normal Z, registered dry-rail indices]. Register sample rails by c and upper/lower physical arc. '
    'Negative Y is forward. Use the relevant current sections rather than moving the whole face. '
    + json.dumps({'measured_sections': compact, 'lower_rails': local}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=files, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'sculpting', 'retopology', 'stylized-style'),
    producer_variant='high', timeout_sec=530, title='Tarin Vey sculpt the measured lower orbit to cheek transition',
)
failure = response_failure(response, model)
operation = _extract_json(response['text'])
with (folder / 'native-c140-lower-orbit-response.json').open('x') as output:
    json.dump({'source_file': saved['file'], 'source_sha256': saved['sha256'],
               'measurements': {p.name: digest(p) for p in (source_path, sections_path, orbits_path, trial_path, review_path)},
               'attachments': {str(p.relative_to(root)): digest(p) for p in files},
               'prompt': prompt, 'failure': failure, 'response': response}, output, indent=2)
    output.write('\n')
if failure or not operation or not isinstance(operation.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return a structured lower orbit operation')
print(response['session_id'])
