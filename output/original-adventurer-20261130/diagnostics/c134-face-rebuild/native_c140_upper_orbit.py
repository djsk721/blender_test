from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
proof_path = folder / 'saved-c140-refined-face-foundation-validation.json'
dome_path = folder / 'c140-refined-eye-profile.json'
orbit_path = folder / 'c140-refined-orbital-sections.json'
lower_path = folder / 'formal-lower-orbit-review/face-gate-report.json'
previous_path = folder / 'native-c140-contacting-lids-blind-review/independent-review.json'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


saved = json.loads(proof_path.read_text())['saved_foundation']
profile = json.loads(dome_path.read_text())
orbits = json.loads(orbit_path.read_text())
assert saved['sha256'] == profile['source_sha256'] == orbits['source_sha256'] == digest(folder / saved['file'])
assert profile['source_snapshot_sha256'] == digest(proof_path)
previous = json.loads(previous_path.read_text())
decision = _extract_json(previous['response']['text'])
assert not previous['failure'] and previous['panels'][decision['preferred_candidate']] == 'source'
gate = json.loads(lower_path.read_text())
assert gate['technical_passed'] and not gate['face_gate_passed']
subjects = [json.loads((base / report).read_text()) for report in gate['reviews']]
assert len({r['reviewer_session_id'] for r in subjects}) == 3
findings = [row['observed'] for r in subjects for row in r['defects']
            if row['severity'] == 'MAJOR' and row['region'] == 'eyes']
assert len(findings) == 3
portrait_dir = folder / 'formal-refined-review'
current_gate = json.loads((portrait_dir / 'face-gate-report.json').read_text())
assert saved['sha256'] == current_gate['candidate_sha256']
records = {r['view']: r for r in json.loads((portrait_dir / 'renders/evidence.json').read_text())}
files = []
for view in ('face_three_quarter_material', 'face_front_material', 'face_three_quarter', 'face_side'):
    row = records[view]
    img = Path(row['path'])
    assert digest(img) == row['sha256']
    files.append(img)
files.append(root / 'references/zelda/zelda_face_hair.png')

data = orbits['measurements']['registered_rails']
samples = {}
for side, rows in data.items():
    samples[side] = {
        row['column']: {'anchor': row['anchor_mm'],
                        'profile': [[*r['relative_mm'], r['signed_globe_clearance_mm']] for r in row['rails'][:8]]}
        for row in rows if row['upper'] and row['column'] % 3 == 1
    }
dome = {side: {k: e[k] for k in ('dome_peak', 'aperture_bounds_mm')}
        for side, e in profile['measurements']['eye_profile'].items()}
prompt = (
    'Load native character-artist, sculpting, retopology and stylized-style. Sculpt the upper orbital surface of Tarin Vey, '
    'an original adult fantasy warden. Read the first four actual Blender images as context. The last image is a sculpt '
    'quality benchmark only. Earlier whole-globe setbacks lost lower-lid support or tied. Reducing the dry shelf while '
    'lowering the upper wet margin narrowed the aperture and was visually rejected. Independent reviewers still see a '
    'raised rim with weak corner attachment. The current true optical dome is only 0.53–0.57 mm anterior to the '
    'nearest central upper and lower wet edges. At the aperture center, however, dry upper rails 4–5 stand about '
    '4.0–4.5 mm forward of the wet edge. Dry rail 3 toward the brow recedes again, causing a projecting shelf. '
    'Preserve the exact globe transforms and geometry, gaze, neutral eye openings, lower lids and cheeks, brow scar, '
    'and nose. Redistribute the upper lid surface across rails 0–6, keeping a precise raised rim immediately above '
    'the opening while removing the isolated shelf and creating a convincing shallow upper fold between lid and brow. '
    'Make a clearly meaningful sculptural test at one strength. At the center target roughly +1.8–2.7 mm of recession '
    'on the proudest dry upper rails, retaining deliberate thickness near rail 6. A fitted smooth change in dry rail '
    'spacing and depth is allowed. Support the medial and lateral corners by blending the dry side transitions into '
    'the face, with no wet change. The source jaw, lower lip, and cheek should remain exactly. '
    'Return strict JSON with rationale and operation_code defining '
    'plan_c140_upper_orbit(points, orbits, adjacency, visible, locked, signed_globe, strength). Return '
    '(dict[int, world-metre Vector offsets], diagnostics dict). points map stable ids to world Vectors. orbits maps '
    'both eye sides to 64x13 registered rows. signed_globe(side, position) returns nearest signed distance in metres, '
    'positive outside. Detect physical arcs by actual XZ positions; row order may be mirror-reversed. Visible is a '
    'set of editable dry upper vertices and eligible adjacent connected skin; locked restricts lower rails, all wet '
    'rails 7–12, brow-scar support and rest of face. Edit only visible and unlocked. Max total movement 4.8 mm, '
    'max lateral/transverse movement 1.8 mm. Two strengths .65 and 1.0. Current upper rows below are mm relative to '
    'the wet anchor. Negative Y is anterior. Do not access bpy, scene, I/O, external modules or magic methods. '
    'Preserve shape keys. The operation will be evaluated using actual Blender geometry and independently reviewed. '
    + json.dumps({'orbital_shelf_sections': samples, 'dome': dome, 'formal_defects': findings}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=files, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'sculpting', 'retopology', 'stylized-style'),
    producer_variant='high', timeout_sec=530, title='Tarin Vey sculpt the upper orbital wall around the fixed eye openings',
)
failure = response_failure(response, model)
operation = _extract_json(response['text'])
with (folder / 'native-c140-upper-orbit-response.json').open('x') as output:
    json.dump({'source_file': saved['file'], 'source_sha256': saved['sha256'],
               'measurements': {p.name: digest(p) for p in
                                (proof_path, dome_path, orbit_path, lower_path, previous_path)},
               'attachments': {str(p.relative_to(root)): digest(p) for p in files},
               'prompt': prompt, 'failure': failure, 'response': response}, output, indent=2)
    output.write('\n')
if failure or not operation or not isinstance(operation.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return an upper-orbit operation')
print(response['session_id'])
