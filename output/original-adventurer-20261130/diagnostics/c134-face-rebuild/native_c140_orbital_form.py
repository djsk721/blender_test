from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


folder = Path(__file__).resolve().parent
base = folder.parent.parent
root = Path.cwd()
proof = folder / 'saved-c140-lid-relief-validation.json'
atlas = folder / 'c140-lid-relief-rim-visibility-atlas.json'
gate = folder / 'formal-lid-relief-review/face-gate-report.json'
skin_trial = folder / 'native-c140-lid-surface-validation.json'
blind = folder / 'native-c140-lid-surface-blind-review/independent-review.json'
inputs = (proof, atlas, gate, skin_trial, blind, base / 'design-spec.md')


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


saved = read(proof)['saved_foundation']
source = folder / saved['file']
measurements = read(atlas)
comparison = read(blind)
assert digest(source) == saved['sha256'] == measurements['source_sha256'] == comparison['source_sha256']
assert digest(gate) == measurements['formal_face_gate_sha256']
assert comparison['validation_sha256'] == digest(skin_trial)
assert _extract_json(comparison['response']['text'])['visual_tie'] is True
baseline, = (v for v in read(skin_trial)['study']['variants'] if v['label']=='source')
wanted = {('face_front','lookdev'), ('face_three_quarter','lookdev'), ('face_side','clay'),
          ('eyes_three_quarter','lookdev'), ('eye_corners','clay'), ('orbital_profile','clay')}
frames = [r for r in baseline['renders'] if (r['view'],r['mode']) in wanted]
assert len(frames) == len(wanted) and all(digest(Path(r['path'])) == r['sha256'] for r in frames)
images = [Path(r['path']) for r in frames] + [root / 'references/zelda/zelda_face_hair.png']
stations = {}
for side,rows in measurements['measurements']['eyelid_strip'].items():
    stations[side] = {
        c: [list(map(lambda p: round(p,3), row['native_vertices'][str(r)]['world_mm'])) for r in (5,6,7,8)]
        for c,row in rows.items() if int(c)%4==0
    }
prompt = (
    'Load the assigned Blender skills. Rebuild the primary eyelid form of original adult Tarin Vey. The '
    'attachments show the exact editable face; last is a quality benchmark for connected forms. Do not copy '
    'the benchmark’s eye size, expression, lashes, or proportions. The preserved sculpt and two rounds '
    'of dry lid/material refinements are visually tied at portrait distance. The source retains a bright oval '
    'scleral cutout, shallow lower roll and poorly anchored tapered corners. The new correction must alter '
    'the physically seated WET opening and surrounding dry folds together, while preserving the neutral '
    'alert adult expression, pupils, original amber gaze, brow/scar, cheekbone, nose and identity. '
    'Author TWO different but coherent trials. Taper draws the lateral aperture tail inward ~0.6–1.0 mm and '
    'redistributes medial and lateral lower contact, with a modest central lower rise ~0.5–0.8 mm and a '
    'defined lower skin roll turning back into the cheek. Alert uses a more decisive authored shape: '
    'an asymmetric upper crest moved somewhat toward the medial mid-arc, tapered lateral tail and a '
    'more visible lower roll, with roughly +0.7–1.0 mm lower rise and compensated upper mid-arc lift in a '
    'proportional region so the eye does not turn into a squint. Use measured points to choose real '
    'landmarks. The aperture still needs ample amber area. Blend R5/R6 sufficiently to keep the contact '
    'edge connected to dry skin, retain a shallow lower shelf and develop the transition into both '
    'canthi. Set back the least useful area or reshape its radial tangent rather than add a second '
    'heavy fold. Keep the established upper thickness, do not approach a mascara-like rim, hook, '
    'dropped corner or sudden faceting. These trials may change the outline in a clearly visible '
    'manner. An exact match to the old oval is undesirable. The globally matched scene and gaze remain. '
    'Use fit_contact(side, point, dx, dz) for the wet R7/R8; it returns an absolute world Vector '
    'preserving signed contact or None. Reduce the angular shift smoothly when it cannot be seated. '
    'Use signed_globe(side, p) for dry placement, with positive outside. Use R3–R8 only. All wet '
    'R9–R12, R0–R2, scar support, globes, texture UVs, and meshes outside the orbital rail are fixed. '
    'Maximum mesh displacement 3.2mm. Wet XZ <=1.70mm, total <=2.35mm, dry XZ <=1.85mm. Typical '
    'wet shifts less than 1.15mm. Return strict JSON with rationale and operation_code defining '
    'plan_tarin_orbital_form(points, orbits, allowed, fit_contact, signed_globe, variant). '
    'EXACT runtime orbits is COLUMN-MAJOR, orbits["L"][54][6] is R6 of column C54. It contains '
    '64 columns for each side, C0 temporal C16 upper C32 nasal C48 lower. Points is native '
    'ID->world Vector in metres. Return sparse offset by native ID and diagnostics. Use math/mathutils only. '
    'Do not alter the positions passed in, and do not paint or add objects. Selected sample world '
    'coordinates in millimetres at rails R5,R6,R7,R8 follow. Negative Y is anterior. '
    +json.dumps(stations,separators=(',',':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist','stylized-style','sculpting','retopology'),
    producer_variant='medium', timeout_sec=320, title='Tarin Vey rebuild the seated eye openings and lower folds',
)
failure = response_failure(response, model)
answer = _extract_json(response['text'])
with (folder/'native-c140-orbital-form-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': saved['sha256'],
        'inputs': {str(p.relative_to(base)): digest(p) for p in inputs},
        'images': {str(p.relative_to(root)): digest(p) for p in images},
        'response': response, 'prompt': prompt, 'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not answer or not isinstance(answer.get('operation_code'),str):
    raise RuntimeError(failure or 'The native producer returned no orbital form operation')
print(response['session_id'])
