from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
directory = Path(__file__).resolve().parent
base = directory.parent.parent
gate = directory / 'formal-face-review/face-gate-report.json'
saved = directory / 'saved-c140-lid-foundation-validation.json'
measurements = directory / 'c140-orbital-sections.json'
mapped = base / 'face-native-c134-c170-registered-surface-mapped-study.json'

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

formal = json.loads(gate.read_text())
source = json.loads(saved.read_text())['saved_foundation']
assert formal['candidate_sha256'] == source['sha256'] == digest(directory / source['file'])
assert formal['technical_passed'] and not formal['face_gate_passed']
reviews = [json.loads((base / path).read_text()) for path in formal['reviews']]
assert len({r['reviewer_session_id'] for r in reviews}) == 3
findings = [[d['observed'], d['expected_correction']] for r in reviews for d in r['defects']
            if d['severity'] == 'MAJOR' and d['region'] in ('eyes', 'face')]
assert len(findings) >= 6
records = {r['view']: r for r in json.loads((gate.parent/'renders/evidence.json').read_text())}
pictures = []
for name in ('face_front_material', 'face_three_quarter_material', 'face_side', 'face_three_quarter'):
    record = records[name]
    path = Path(record['path'])
    assert digest(path) == record['sha256']
    pictures.append(path)
pictures.append(root / 'references/zelda/zelda_face_hair.png')

shape = json.loads(measurements.read_text())['measurements']
rail_offsets = next(r['offsets_world_um'] for r in json.loads(saved.read_text())['measurements']['variants'])
examples = {}
for c in (0, 7, 13, 20, 29, 32, 41, 47, 55, 62):
    row = shape['registered_rails']['L'][c]
    examples[c] = [row['anchor_mm'], [
        [*(round(a+b/1000, 3) for a, b in zip(item['relative_mm'], rail_offsets.get(str(item['id']), [0,0,0])))]
        for item in row['rails'][:9]
    ]]
surface = json.loads(mapped.read_text())['ckpt_134']['form']['external_face_grid_2mm']
nose = {z: [round(surface[f'{x},{z}'][0], 3) for x in (0, 4, 8, 12, 16, 20)]
        for z in (1620, 1626, 1630, 1634, 1640, 1644, 1648, 1652, 1658, 1664)}
prompt = (
    'Load native character-artist, stylized-style, sculpting and retopology. Sculpt original adult fantasy adventurer Tarin Vey '
    'using the first four Blender images and measurements. The last image is solely a quality benchmark for clear form. All three '
    'independent face evaluations held the current editable scene. The independent comparison before that found modest improvement '
    'to upper eyelid volume; maintain that broad upper surface while addressing why the globes still look separate. '
    'Aim for a more deliberate, connected anatomical change visible in the locked portrait views. Design the lower lid waterline '
    'as real supported tissue with defined inner and outer attachments. Slightly reshape the corner anchors and wrap depth with the '
    'supplied contact-projection function. Keep the visible eye size, centered gaze, iris substance and Amber color. Establish a '
    'shallow brow-to-lid recess and a discernible low shelf turning into the raised cheek, without bringing back the old uniform '
    'rim. The nasal profile must read a subtly convex dorsal surface about 1.0 to 2.0 mm more forward than the current shallow '
    'profile at the affected stations, leading into a tip slightly reduced in forward projection, while preserving broad alar width '
    'and recognizable origin. Where feasible use a small rearward tuck around the upper lip peaks and corner through a coherent '
    'muzzle surface, preserving the calibrated oral gap and the lower lip and chin form. Preserve scar, ears, neck, character '
    'height, head silhouette outside these facial targets, connectivity, primary material and original design. No camera or eye mesh '
    'edits. Use the local scalp and forehead landmarks for art direction, no hair modeling in this operation. '
    'Return strict JSON with operation_code defining plan_c140_midface(points, orbits, adjacency, visible, locked, project_contact, '
    'strength), returning dict of int to world-meter Vector deltas and diagnostics dict. You receive real connected 13-point eye '
    'sections orbits[side][column][rail] and world explicit indices. Only move visible unlocked skin. For a sparse set of front '
    'wet anchor vertices on rail 7/8, project_contact(side, points[i], dx, dz) returns a destination retaining the existing '
    'signed globe clearance or None. Return delta with at most 0.75mm combined projected X/Z and actual aperture widths and heights '
    'within 0.45mm of the retained source. Rails 9–12, exact neutral-mouth backing and scar support are locked. Dry displacement '
    'budget 5 mm, two strengths .7 and 1.0. Favor sections and connected field over isolated per-vertex or Gaussian strips. '
    'Do not use file I/O, magic methods or Blender scene calls. Pure Python, stdlib and mathutils. Return executable code in about '
    '100 lines. Current C140 aperture approximately 25.51 by 9.59 mm measured at midpoint. Left orbit section examples in mm '
    'give anchor XYZ and r0–8 XYZ relative to it. Right is mirrored. Nose surface world Y in mm, columns X=[0,4,8,12,16,20] mm '
    'for the listed heights before the new nasal sculpt. X left, negative Y forward and Z up. '
    + json.dumps({'eyelid_sections': examples, 'nasal_sections': nose, 'independent_major_findings': findings},
                 separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
reply = invoke_opencode_gpt(
    model, prompt, files=pictures, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist','stylized-style','sculpting','retopology'),
    producer_variant='high', timeout_sec=540, title='Tarin Vey rebuild the seated eyes and distinctive nasal profile',
)
failure = response_failure(reply, model)
operation = _extract_json(reply['text'])
with (directory / 'native-c140-midface-reconstruction-response.json').open('x') as output:
    json.dump({
        'source_scene': source['file'], 'source_sha256': source['sha256'],
        'inputs': {p.name: digest(p) for p in (saved, gate, measurements, mapped)},
        'attachments': {str(p.relative_to(root)): digest(p) for p in pictures},
        'source_reviewer_sessions': [r['reviewer_session_id'] for r in reviews],
        'prompt': prompt, 'failure': failure, 'response': reply,
    }, output, indent=2)
    output.write('\n')
if failure or not operation or not isinstance(operation.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the anatomical sculpt.')
print(reply['session_id'])
