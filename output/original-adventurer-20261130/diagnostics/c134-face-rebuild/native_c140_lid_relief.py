from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


folder = Path(__file__).resolve().parent
base = folder.parent.parent
root = Path.cwd()
proof = folder / 'saved-c140-iris-edge-validation.json'
atlas = folder / 'c140-iris-edge-lid-surface-atlas.json'
gate_folder = folder / 'formal-iris-edge-review'
gate = gate_folder / 'face-gate-report.json'
views = gate_folder / 'renders/evidence.json'
design = base / 'design-spec.md'
inputs = (proof, atlas, gate, views, design)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


saved = json.loads(proof.read_text())['saved_foundation']
source = folder / saved['file']
record = json.loads(atlas.read_text())
assert digest(source) == saved['sha256'] == record['source_sha256']
assert digest(gate) == record['formal_face_gate_sha256']
measure = record['measurements']
view_names = {'face_material_face_front.png', 'face_material_face_three_quarter.png', 'face_face_side.png'}
frames = [r for r in json.loads(views.read_text()) if Path(r['path']).name in view_names]
frames += measure['render_evidence']
assert all(digest(Path(r['path'])) == r['sha256'] for r in frames)
images = [Path(r['path']) for r in frames] + [root / 'references/zelda/zelda_face_hair.png']
sections = {}
for side, columns in measure['profiles'].items():
    sections[side] = {
        c: {
            'rails': [[round(rails['outward_mm'], 2), round(rails['anterior_mm'], 2),
                       round(rails['signed_clearance_mm'], 2)] for r, rails in sample['rails'].items() if 2 <= int(r) <= 7],
            'ray_depth': [round(sample['rim_xyz_mm'][1] - ray['skin_depth_mm'], 2)
                          for ray in sample['projected_samples'] if ray['outward_mm'] in (1., 2., 3., 4., 5., 6., 7.)],
        }
        for c, sample in columns.items() if int(c) in (4, 8, 12, 16, 20, 24, 28, 36, 40, 44, 48, 52, 56, 60)
    }
prompt = (
    'Load the required Blender skills. Sculpt the skin of the existing original adult Tarin Vey. The attached '
    'material portraits and clay close-ups are the exact source; the last image is a quality benchmark. The '
    'independent full face reviews found a padded upper lid tube, weak lower rim into the cheek, and cosmetic-looking '
    'corners. The aperture and its amber gaze are already independently preferred. Keep all openings, wet edges, '
    'contact, eyeballs, materials, brow scar and outside skin fixed. Correct the volume of the dry lid transition. '
    'Use the measured differences: upper C8 to C16 has a broad 1–4 mm plateau and a steep 4–6 mm drop, '
    'but inner C20 to C28 has a shallow or absent hollow and a strong rising brow sidewall. Sculpt them differently. '
    'Shorten the actual proud tarsal cap by giving R6 and R5 a thinner profile in depth with R7 contact exact. '
    'Carry the lateral middle width onto R4 with a gentle R3 blend to remove the broad ledge. Preserve the inner '
    'rising wall and a tapered margin at both canthi. Keep a little relief of a lid, never a blank slope or hollow. '
    'An initial full-strength anatomical target is +0.5–0.9 mm posterior at upper R6, +0.95–1.35 mm at R5, '
    'and a smaller, evidence-dependent change farther out. For the lower lids C40–56 preserve the narrow immediate '
    'rim, soften the bulky R5 without thinning R6, and bring the R4 valley smoothly into R3 only where depth '
    'really reverses, most clearly C44 and C52. The medial cheek and projecting zygoma stay. Do not turn the '
    'whole orbital area back, change XZ, or smooth both lids into the same profile. Use one coherent effect physical '
    'across the two eyes while preserving their modest measured asymmetry. Return an actual Blender geometry recipe '
    'as strict JSON with rationale and operation_code defining plan_tarin_lid_relief(points, orbits, profiles, '
    'allowed, strength) -> (offsets, diagnostics). Points map native IDs to world Vectors in metres. '
    'Each orbits side has 64 indexed lists of native IDs. C0 outer, C16 up, C32 inner, C48 down. Only allowed dry '
    'R3–R6 IDs may get orthogonal world Y-only displacements, maximum 1.8 mm absolute. Negative Y is anterior. '
    'Profiles maps side to integer column, with axis_xz, rails and dense measured samples. Angles must be smoothly '
    'blended and preserve existing expressions. The trial strengths are .72 and 1. Use math or mathutils only, '
    'without bpy or IO. Measurements below list native rails R2–R7 as [outward, anterior, globe clearance] in mm '
    'and frontal-ray anterior leads at 1–7 mm from R7. '
    + json.dumps(sections, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=300, title='Tarin Vey sculpt a thinner lid and attached cheek transition',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-lid-relief-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': saved['sha256'],
        'inputs': {str(p.relative_to(base)): digest(p) for p in inputs},
        'images': {str(p.relative_to(root)): digest(p) for p in images},
        'response': response, 'prompt': prompt, 'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'The native producer returned no lid-relief operation')
print(response['session_id'])
