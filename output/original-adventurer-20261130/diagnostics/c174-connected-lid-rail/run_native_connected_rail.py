from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
directory = Path(__file__).resolve().parent
probe_path = directory / 'connected-lid-rail-feasibility.json'
probe = json.loads(probe_path.read_text())['checkpoints']['ckpt_174']
facts = probe['measurements']
assert facts['new_vertices'] == facts['new_quads'] == facts['new_vertices_with_four_manifold_edges'] == 128
assert facts['shape_layers_loaded'] == facts['scene_shape_keys'] == 66
assert facts['interpolated_shape_layer_max_error_m'] == 0.
audit = json.loads((base / 'production-review-continuation-121.json').read_text())['latest_reviewed_face']
assert audit['sha256'] == probe['checkpoint_sha256'] == sha256((base / audit['file']).read_bytes()).hexdigest()
review_path = directory.with_name('c174-eye-proportion') / 'blind-comparison/independent-comparison.json'
review = json.loads(review_path.read_text())
observations = _extract_json(review['response']['text'])
assert review['choices'][observations['preferred_candidate']] == 'source'
views = {v['view']: v for v in json.loads((base / audit['render_evidence']).read_text())}
images = []
for name in ('face_three_quarter_material', 'face_three_quarter', 'face_side'):
    row = views[name]
    image = Path(row['path']).resolve()
    assert sha256(image.read_bytes()).hexdigest() == row['sha256']
    images.append(image)
images.append(root / 'references/zelda/zelda_face_hair.png')
prompt = (
    'Load native character-artist, stylized-style, sculpting and retopology. Produce a genuinely connected lower lid and inner '
    'canthal sculpt for original adult fantasy adventurer Tarin Vey. The first three Blender images are current C174. The final '
    'image is only a benchmark for clear stylized facial construction. Independent tests preferred C174 over two rebuilt dry '
    'lofts and two taller recessed apertures. Retain the current aperture, exact globe contact and the upper-lid overlap. The '
    'remaining issue is a faint lower rim at portrait scale and softly pinched innermost lid junctions. '
    'The Blender harness has already tested two explicit native edge splits per source quad, adding a continuous ring of 64 '
    'vertices and 64 manifold quads per eye between rows 6 and 7. The new vertices start at exact midpoint positions with all '
    '66 original shape-key coordinates and skin weights already interpolated. Source aperture remains at row 7, exact return '
    'at row 8, dry rim at row 6, socket support at rows 3–5. New row geometry is part of the body skin. '
    'Design the new sampling curve so the lower rim turns as a thin broad anatomical form into the cheek at portrait scale. '
    'Give the medial third a subtly rounded canthal junction. Fade toward upper apex that C174 already does well and avoid a new '
    'parallel shelf or sharp artificial ring. Preserve the calibrated lid-to-globe overlap. Use a character-specific natural result '
    'with shape and shading entirely from actual geometry and unchanged materials. '
    'Return only JSON with operation_code, rationale, target_predictions and technical_risks. '
    'Define plan_connected_rail(points, orbit_ids, inserted_ids, locked, strength) returning (dict[int, Vector world-metre offsets], '
    'JSON-friendly diagnostics). points is dict[int, evaluated world-space Vector]. orbit_ids is L/R to 64 columns of 13 old IDs; '
    'inserted_ids maps L/R to 64 new IDs in matching column order. locked includes the original seam, aperture and wet return, '
    'plus actual stitched neighborhoods and scar support. Only move the inserted ring and nearby unlocked dry rows 5 and 6. '
    'Keep shifts within 1.2 mm and use 0.7 and 1.0 strengths. No scene mutation, file access or painting. Use pure Python, '
    'math and mathutils Vector. The Blender harness will apply exact validated geometry and check actual collisions, contact, '
    'manifoldness, preserved original shape-key data, eyelid visibility, and fixed-camera portrait clarity.'
)
model = 'openai/gpt-6.2-sol'
skills = ('character-artist', 'stylized-style', 'sculpting', 'retopology')
reply = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills', skill_ids=skills,
    producer_variant='high', timeout_sec=360, title='Tarin Vey integrated extra eyelid rail and canthal sculpt',
)
failure = response_failure(reply, model)
operation = _extract_json(reply['text'])
with (directory / 'native-connected-rail-author-response.json').open('x') as receipt:
    json.dump({
        'source': audit['file'], 'source_sha256': audit['sha256'],
        'subdivision_study_sha256': sha256(probe_path.read_bytes()).hexdigest(),
        'previous_blind_comparison_sha256': sha256(review_path.read_bytes()).hexdigest(),
        'input_sha256': {str(i.relative_to(root)): sha256(i.read_bytes()).hexdigest() for i in images},
        'failure': failure, 'response': reply, 'prompt': prompt,
    }, receipt, indent=2)
    receipt.write('\n')
if failure or operation is None:
    raise RuntimeError(failure or 'Native author did not return structured sculpt operation')
print(reply['session_id'])
