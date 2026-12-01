from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json

root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
gate_file = folder / 'formal-refined-review/face-gate-report.json'
sections_file = folder / 'c140-refined-orbital-sections.json'
saved_file = folder / 'saved-c140-refined-face-foundation-validation.json'
previous_file = folder / 'native-c140-globe-supported-blind-review/independent-review.json'

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

gate = json.loads(gate_file.read_text())
sections = json.loads(sections_file.read_text())
scene = folder / gate['candidate']
assert gate['candidate_sha256'] == sections['source_sha256'] == digest(scene)
assert sections['source_snapshot_sha256'] == digest(saved_file)
assert gate['technical_passed'] and not gate['face_gate_passed']
previous = json.loads(previous_file.read_text())
assert not previous['failure'] and _extract_json(previous['response']['text'])['visual_tie']
reports = [json.loads((base / path).read_text()) for path in gate['reviews']]
findings = [row['observed'] for report in reports for row in report['defects']
            if row['severity'] == 'MAJOR' and row['region'] == 'eyes']
assert len(findings) == 3

by_view = {v['view']: v for v in json.loads((gate_file.parent / 'renders/evidence.json').read_text())}
files = []
for view in ('face_front_material', 'face_three_quarter_material', 'face_side', 'face_three_quarter'):
    row = by_view[view]
    img = Path(row['path'])
    assert digest(img) == row['sha256']
    files.append(img)
files.append(root / 'references/zelda/zelda_face_hair.png')
measurements = sections['measurements']
rails = measurements['registered_rails']['L']
relevant = {}
for c in (0, 6, 13, 16, 22, 29, 33, 41, 47, 54, 62):
    row = rails[c]
    relevant[c] = {
        'anchor': row['anchor_mm'],
        'relative_xyz_and_globe_clearance_mm': [[*rail['relative_mm'], rail['signed_globe_clearance_mm']]
                                                for rail in row['rails'][:9]],
    }

prompt = (
    'Load native character-artist, sculpting, retopology and stylized-style. Rebuild the upper lid, eye opening and '
    'canthal junctions of Tarin Vey, an original adult fantasy warden. The first four images are actual current Blender '
    'portraits, and the last image is a form benchmark only. Three fresh visual reviews still saw the upper lid as a projecting '
    'rounded shelf and the visible eye as an insert. Both previously tested global globe setbacks lost lower support or tied '
    'with the original after recovering the support. Keep the current globe transforms, actual iris size, gaze and eyes centers. '
    'Instead redesign the shape of the contacting lids and the visible opening itself. Reduce excess depth projection in the upper '
    'dry rails into a continuous curved surface coming from the brow. Ease the upper wet arc down around the globe by about '
    '0.65–1.15 mm at the middle, less at the preserved corners. Give the eye a readable relaxed swept curve, with minimal lower '
    'wet changes, preserved lower lid volume, and genuinely joined inner and outer folds. Keep the existing projected aperture '
    'width within 0.35 mm and the globe free of penetration. Both irises must remain legible and aligned. Keep the right-brow '
    'scar, nose, mouth, ear, scalp and all other anatomy and shape keys. A long nonuniform dry transition can be used when the '
    'actual face planes support it. The present aperture is about 25.7 mm wide and 9.6 mm high. It is acceptable to reduce the '
    'opening height by 0.5–1.45 mm in this trial without changing expression or distances between the eyes. '
    'Return strict JSON with rationale and operation_code defining plan_refined_contacting_lids(points, orbits, adjacency, '
    'visible, locked, project_contact, strength). Return (dict[int, world-metres Vector offset], diagnostics dict). '
    'The supplied project_contact(side, point, dx, dz) returns a proposed world point at the same signed globe clearance or None. '
    'Use it for rows 7–8, maintain the distinction between the wet front and inner return, and lock rows 9–12. Points maps native '
    'vertex indices to world Vector positions. orbits maps side to the 64 rows each with 13 stable vertex IDs. left and right '
    'column sequences can reverse; use physical positions to determine the upper arc. Only use visible unlocked points. '
    'Dry max total 4.8 mm, wet tangential movement max 1.5 mm, two strengths .7 and 1.0. No scene access, magic methods, or I/O. '
    'Use stdlib and mathutils. Current measured left sections below are mm relative to each indicated wet anchor; X is left, Y '
    'negative is forward, Z is up. Right is approximately mirrored. '
    + json.dumps({'review_findings': findings, 'sections': relevant}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=files, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'sculpting', 'retopology', 'stylized-style'),
    producer_variant='high', timeout_sec=530, title='Tarin Vey rebuild the eye openings and continuous contacting lids',
)
failure = response_failure(response, model)
operation = _extract_json(response['text'])
with (folder / 'native-c140-contacting-lids-response.json').open('x') as output:
    json.dump({'source_file': scene.name, 'source_sha256': digest(scene),
               'measurements': {p.name: digest(p) for p in (gate_file, sections_file, saved_file, previous_file)},
               'attachments': {str(p.relative_to(root)): digest(p) for p in files},
               'prompt': prompt, 'failure': failure, 'response': response}, output, indent=2)
    output.write('\n')
if failure or not operation or not isinstance(operation.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return a structured eyelid operation')
print(response['session_id'])
