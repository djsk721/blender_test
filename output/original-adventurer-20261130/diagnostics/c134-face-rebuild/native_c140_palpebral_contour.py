from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
inputs = {
    'source': folder / 'saved-c140-jaw-fold-validation.json',
    'atlas': folder / 'c140-jaw-fold-lid-turn-atlas.json',
    'gate': folder / 'formal-jaw-fold-review/face-gate-report.json',
    'views': folder / 'formal-jaw-fold-review/renders/evidence.json',
    'previous_lids': folder / 'native-c140-lid-turn-retain-rim-blind-review/independent-review.json',
    'previous_warp': folder / 'native-c140-eye-shape-warp-blind-review/independent-review.json',
    'previous_taper': folder / 'native-c140-tapered-aperture-assess-taper-blind-review/independent-review.json',
    'design': base / 'design-spec.md',
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {role: json.loads(p.read_text()) for role, p in inputs.items() if role != 'design'}
saved = data['source']['saved_foundation']
source = folder / saved['file']
assert digest(source) == saved['sha256'] == data['atlas']['source_sha256'] == data['gate']['candidate_sha256']
assert digest(inputs['source']) == data['atlas']['source_snapshot_sha256']
assert data['gate']['design_spec_sha256'] == digest(inputs['design']) and not data['gate']['face_gate_passed']
for role in ('previous_lids', 'previous_warp', 'previous_taper'):
    assert _extract_json(data[role]['response']['text'])['visual_tie'] is True
wanted = {'face_material_face_front.png', 'face_material_face_three_quarter.png', 'face_face_side.png'}
rows = [r for r in data['views'] if Path(r['path']).name in wanted]
rows += data['atlas']['measurements']['render_evidence']
assert len(rows) == 7 and all(digest(Path(r['path'])) == r['sha256'] for r in rows)
images = [Path(r['path']) for r in rows] + [root / 'references/zelda/zelda_face_hair.png']
anchors = {
    side: {
        c: [round(x, 4) for x in row['rim_xyz_mm']]
        for c, row in table.items() if int(c) % 4 == 0
    } for side, table in data['atlas']['measurements']['profiles'].items()
}
prompt = (
    'Load the native Blender skills. Design a new palpebral outline for Tarin Vey, the original young adult male '
    'bridge warden in the first seven real Blender images. The final image is only a modeling quality benchmark. '
    'All formal reviewers identified a uniformly oval stamped cutout with blunt corners, a heavy rounded upper shelf, '
    'and a lower border that competes with the cheek. Adding lid width without changing the wet opening yielded a tie. '
    'Earlier horizontal expansion or modest taper with virtually unchanged branch heights also tied. Now replan the '
    'entire front outline with independently authored upper and lower curves, still an alert neutral adult eye. '
    'Use a more deliberate upper crest around normalized medial-to-temporal x t=.38–.45 (source upper crest around .60). '
    'Raise the upper branch about .45–.7 mm at t=.30–.43 and bring it down about .8–1.15 mm at t=.63–.77, producing '
    'a clearer upper arc and earlier temporal taper. Retain useful iris overlap. Bring the lower branch a little down '
    'around t=.56–.70, about .45–.7 mm, retaining its sculpted lip and soft support. At t=.15–.30 gently raise it '
    'about .15–.4 mm. Lift the outer canthus around .8–1.15 mm with a soft authentic taper and define a sculpted '
    'rounded medial corner, a slight nasal 0.2–0.5 mm extension if useful. Design coherent C1 curves with matching '
    'corner convergence. A recognizably different outline should survive normal portrait scale. Central height should '
    'stay near current 9.6 mm to avoid a squint or wide-eyed surprise, and width around the current 25.74 mm. '
    'Use the same eye objects and UVs. Each moved wet vertex must be fitted to the exact source signed globe contact '
    'via fit_contact(side, point, dx, dz). Move rails R7–8 together, taper into anchored R9–12. If the fitter returns '
    'None for either, reduce that whole angular point and blend the limitation smoothly in adjacent columns. '
    'Carry the same contour to dry R2–6 with distinct anatomical upper and lower shapes. Keep upper anterior cap at '
    'R5–6, fair the blunt shoulder primarily at R4–3. Maintain a formed lower R6 width around .75–1.15 mm and preserve '
    'or slightly strengthen its anterior lead so the revised edge visibly wraps. Preserve the original warm skin, '
    'eyes, amber gaze, scar, cheekbone, nose, jaw correction, and geometry outside the registered rings. Avoid exposed '
    'globe edges, tiny disconnected white wedges, black inner notches, a bulb, painted liner, fatigue or raised-brow '
    'expression. Use Blender’s signed_globe(side, point) to prevent new dry penetrations. '
    'Return strict JSON with rationale and operation_code defining plan_tarin_palpebral_contour(points, orbits, '
    'profiles, fit_contact, signed_globe, strength). Return (offsets keyed by actual native vertex IDs with world-metre '
    'DISPLACEMENT vectors, diagnostics). points maps IDs to source world Vector; orbits[side] is 64 rows '
    'in anatomical order for BOTH eyes, C0 temporal, C16 upper, C32 nasal, C48 lower. Profiles indexed by integer '
    'column with axis_xz and measured rails. Fixed rails 0–1 and 9–12; R0 may be missing on three columns. '
    'Dry motion up to 3.2 mm, wet motion up to 2.3 mm total and up to 1.45 mm in XZ. Strength .70 or 1. Use only '
    'math and mathutils and omit filesystem and bpy access. Fit helper returns absolute world Vector or None. '
    'Negative Y is anterior. Report expected changes at the medial and temporal arcs separately. Source maximum '
    'thickness occurs around t=.50–.60; these are actual R7 points in world millimetres. '
    + json.dumps({'world_aperture_anchors_mm': anchors}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey design a new upper and lower eyelid aperture',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-palpebral-contour-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': saved['sha256'],
        'inputs': {str(p.relative_to(base)): digest(p) for p in inputs.values()},
        'images': {str(p.relative_to(root)): digest(p) for p in images},
        'prompt': prompt, 'response': response, 'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the revised eye opening')
print(response['session_id'])
