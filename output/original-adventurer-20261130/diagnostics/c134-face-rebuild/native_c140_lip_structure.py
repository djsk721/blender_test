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
arguments = sys.argv[1:]
assert arguments in ([], ['--contact-corrected'])
contact_corrected = bool(arguments)
name = 'lip-structure-contact-corrected' if contact_corrected else 'lip-structure'
inputs = {
    'source': folder / 'saved-c140-dorsal-lower-planes-validation.json',
    'atlas': folder / 'c140-closed-lip-structure-atlas.json',
    'gate': folder / 'formal-dorsal-lower-planes-review/face-gate-report.json',
    'renders': folder / 'formal-dorsal-lower-planes-review/renders/evidence.json',
    'design': base / 'design-spec.md',
}
if contact_corrected:
    inputs.update({
        'initial_author': folder / 'native-c140-lip-structure-response.json',
        'initial_trials': folder / 'native-c140-lip-structure-validation.json',
    })


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {name: json.loads(path.read_text()) for name, path in inputs.items() if name != 'design'}
saved = data['source']['saved_foundation']
source = folder / saved['file']
assert digest(source) == saved['sha256'] == data['atlas']['candidate_sha256'] == data['gate']['candidate_sha256']
assert data['atlas']['source_reopen_sha256'] == digest(inputs['source'])
assert data['atlas']['review_sha256'] == digest(inputs['gate'])
assert data['gate']['design_spec_sha256'] == digest(inputs['design']) and not data['gate']['face_gate_passed']
names = {'face_material_face_front.png', 'face_material_face_three_quarter.png', 'face_face_side.png'}
renders = [r for r in data['renders'] if Path(r['path']).name in names] + data['atlas']['measurements']['renders']
assert len(renders) == 6 and all(digest(Path(r['path'])) == r['sha256'] for r in renders)
images = [Path(r['path']) for r in renders] + [root / 'references/zelda/zelda_face_hair.png']
atlas = data['atlas']['measurements']
profiles = atlas['profiles']
columns = [i for i, x in enumerate(profiles['x_mm']) if -26 <= x <= 26 and x % 4 == 0]
rows = [i for i, z in enumerate(profiles['z_mm']) if 1570 <= z <= 1597 and (1577 <= z <= 1587 or z % 2 == 0)]
sections = {
    'z_mm': [profiles['z_mm'][i] for i in rows],
    'y_mm_by_x': {profiles['x_mm'][col]: [profiles['y_mm_by_x'][col][i] for i in rows] for col in columns},
    'lip_contact_anchors_mm': {i: [round(p, 4) for p in v] for i, v in atlas['lip_contact_reference_vertices_mm'].items()},
}
prompt = (
    'Use the required native Blender skills. Sculpt the closed lips of original adult Tarin Vey. The first six '
    'attachments are the current Blender source. The final image is only a benchmark for legible forms. The character '
    'retains broad nose, warm umber skin, mature neutral expression, dark amber eyes and right brow scar. '
    'The current mouth reads like a mostly straight incision. The prior sculpt increased relief outside the closure '
    'while holding all neutral contact vertices, so the straight band remains. This operation must reshape both lip '
    'surfaces and the line of contact together. Give the upper contact contour a shallow central dip, two small '
    'crest turns around x ±4–8 mm, and a soft taper into resolved neutral commissures around x ±19–23 mm as actually '
    'seen in the reference geometry. Make the lower lip carry a distinct continuous central roll, with softer '
    'shoulders that turn into the mouth corners. Support the philtral columns just enough to carry the upper peaks. '
    'Avoid a smile, frown, pinched mouth corners, broad flat front pads, raised cosmetic-looking lips, or projecting '
    'stacked lips in profile. Preserve the alar width and tip, jaw shape and chin. No material or camera changes. '
    'Apply a coherent continuously differentiable world-space deformation F(x,y,z) to ALL affected exterior and '
    'inner lip positions according to the original position. Nearby or coincident lip contact points must travel '
    'together: never independently edit the upper/lower halves, use vertex-ID-dependent closure offsets, or impose '
    'hard masks at the seam. Apply the same local Z modulation across the seam and smoothly fade it through the '
    'upper and lower lip volume. The tabulated Y cross sections show the approximate contact valley and lip peaks. '
    'The 15 authored contact anchors mark the protected seal topology but their XYZ positions may move coherently '
    'with the exterior. Preserve mouth closure, including a tiny shadow at the junction, and avoid new intersections. '
    'Target a visible contour difference in the portraits, with roughly 1.2–1.8 mm of local seam relief and refined '
    '1.0–1.8 mm perioral depth support. Y is anterior when negative. Total displacement limit 3.4 mm, X <=0.7 mm '
    'and Z <=2.7 mm. Fade well inside |X|=32, Z=1565..1602, and Y=−107..−40 mm. '
    'Return strict JSON with rationale and operation_code defining plan_tarin_lip_structure(points, allowed, strength), '
    'with points mapping native IDs to original evaluated world vectors in metres. Return (offsets, diagnostics), '
    'where offsets maps allowed IDs to displacement vectors in metres, and diagnostics is JSON-compatible. Use math '
    'and mathutils only. Python runs through Blender MCP, and Blender independently checks inner closure, shape key '
    'graph, intersections, lip profiles and surrounding face. Full strength 1 and moderate .68. '
    + json.dumps(sections, separators=(',', ':'))
)
if contact_corrected:
    previous = data['initial_trials']
    assert previous['source_sha256'] == saved['sha256']
    assert previous['author_receipt_sha256'] == digest(inputs['initial_author'])
    failure_witnesses = [{
        'strength': row['strength'], 'checks': row['checks'],
        'new_face_pairs': row['new_overlap'], 'original_world_vertices_mm': row['overlap_vertices_mm'],
        'failed_offsets_mm': {i: row['offsets_mm'][i] for i in row['overlap_vertices_mm'] if i in row['offsets_mm']},
        'lip_crest_height_mm': row['median_crest_above_centre_mm'], 'wide_gap_scan': row['wide_scan'],
    } for row in previous['study']['variants'] if row['label'] != 'source']
    assert len(failure_witnesses) == 2 and all(row['new_face_pairs'] for row in failure_witnesses)
    old_recipe = _extract_json(data['initial_author']['response']['text'])['operation_code']
    prompt += (
        '\nREVISED PASS. Blender tested your prior recipe below. Both strengths gave a clear measured contact crest '
        'gain but shifted two near-contact nonadjacent face pairs through each other around x -12 to -18 mm. '
        'The accepted source had small existing seam gap areas of .87 to .885 mm². Moderate kept gap measures within '
        '.05 mm² but produced both crossings; full added .055 mm² in frontal long-range sampling. Preserve the central '
        'double turn achieved here and the lower lip roll. Change the deforming field spatially so near-contact opposing '
        'faces with demonstrated collision stay at the original fit. Use a compact smooth positional fade to exactly zero '
        'at every vertex of the measured colliding faces, or another continuous correction with an equivalent exact '
        'witness. The nearest involved x is -11.99 mm and the central peak is around ±6 mm. Fade between zones, limit '
        'the additional near-seam depth differential where useful, keep both corners neutral, and retain the intended '
        'crest differences rather than reducing the entire sculpt strength. Your new code must stand alone.'
        '\nPrior operation:\n' + old_recipe + '\nBlender correction witnesses:\n' +
        json.dumps(failure_witnesses, separators=(',', ':'))
    )
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey sculpt the closed lip contour and perioral structure',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / f'native-c140-{name}-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': saved['sha256'],
        'inputs': {str(path.relative_to(base)): digest(path) for path in inputs.values()},
        'images': {str(path.relative_to(root)): digest(path) for path in images},
        'prompt': prompt, 'response': response, 'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the closed-lip sculpt operation')
print(response['session_id'])
