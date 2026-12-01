from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
contour = base / 'diagnostics/c173-orbital-contour'
section_path = contour / 'reopened-head-structure-measurements.json'
observations = json.loads(section_path.read_text())
source = base / observations['source']
assert sha256(source.read_bytes()).hexdigest() == observations['source_sha256']
art_review_path = contour / 'independent-head-structure.json'
review = json.loads(art_review_path.read_text())
assert not review['failure']
assert sha256(art_review_path.read_bytes()).hexdigest() == observations['independent_review_sha256']
images = [contour / 'renders/moderate_lookdev_face_front.png',
          contour / 'renders/moderate_lookdev_face_three_quarter.png',
          contour / 'renders/moderate_clay_face_side.png',
          root / 'references/zelda/zelda_face_hair.png']
samples = {}
at_x = (24, 32, 40, 44, 48, 52, 56, 60)
for side, rows in observations['measurements']['hemisphere_sections'].items():
    samples[side] = {z: [rows[str(z)][str(x)]['y_mm'] if rows[str(z)][str(x)] else None for x in at_x]
                     for z in (1626, 1630, 1638, 1642, 1646, 1650, 1665, 1670, 1675)}
prompt = (
    'Use native character-artist, stylized-style, sculpting and retopology. Author a substantial connected Blender sculpt field '
    'for original Tarin Vey, young adult, warm umber skin, amber eyes, broad bridge and tapered square jaw. '
    'The first three Blender images show the latest verified working head. The fourth image is solely an anatomy and clarity benchmark. '
    'A fresh independent art review identifies the brow, socket and cheekbone as a single structural problem. '
    'Near brow forms a broad flat band, an inner and lower cheek highlight draws attention away from the lateral eye, the side socket '
    'looks like a notch in a smooth wall. Make one coherent brow arch, lateral temple turn, high malar support, and cheek recovery. '
    'Use the fixed eye openings as the deepest central reference. Round the brow arch back into the outer temple and carry the upper cheekbone '
    'up and somewhat forward just below and lateral to the outer eye, then turn the tissue back toward the ear. Retire some of the lower '
    'anterior cheek bulk so its apex rises. Keep the jaw from narrowing. Keep the shallow nose bridge bump and mouth and non-head areas exact. '
    'Use broad, overlapping fields that have actual impact at full portrait scale with no under-eye groove. A useful hypothesis is 2.5–4 mm '
    'local anterior redistribution in the high malar region near |X| 45–53 and Z 1640–1646 mm, 1–2 mm superior in the side support, and a '
    'roughly 2–3 mm broad posterior recovery in the lower side cheek near |X| 42 and Z 1627–1635 mm. '
    'The outer brow can transition into a temple about |X| 52–59 and Z 1664–1680 mm with a broad, gentle posterior spread. '
    'Read the measured sections below and choose coherent field centers, sigmas, and strengths. Use real adjacency to feather into fixed '
    'stitches and the right scar, set no movement beyond the visible, prefiltered supported region. Preserve medial nose, both globes, '
    'wet and return rails, the verified intermediate lid contours close to the aperture, the three local stitch corrections, jaw anchors, '
    'UVs and all shape keys. Points on dry outer rails may follow the broad surrounding surface gently if away from pins. '
    'Return only a JSON object with operation_code, rationale and target_predictions. Define plan_brow_malar_form(points, adjacency, '
    'visible, orbital_index, locked, strength) returning (dict[int, Vector offsets in metres], JSON-friendly diagnostic dict). '
    'points is dict[int, evaluated world-metre Vector]. adjacency maps each int to finite neighboring IDs. visible is a set[int] '
    'filtered by actual Blender surface rays and broad brow/malar bounds. orbital_index maps orbital vertices to (side, column, row). '
    'locked is set[int] of fixed IDs. Demand no movement outside visible or on locked, net offset at most 4.5 mm. '
    'Trial strengths .7 and 1.0. Pure Python, mathutils Vector and math only, no scene mutations or file access, about 100 lines or fewer. '
    'Actual measured world Y in mm (more negative Y is anterior) at z-keys and |X| positions 24, 32, 40, 44, 48, 52, 56, 60 mm: '
    + json.dumps(samples, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
skills = ('character-artist', 'stylized-style', 'sculpting', 'retopology')
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills', skill_ids=skills,
    producer_variant='high', timeout_sec=295, title='Tarin Vey integrated brow socket and cheekbone',
)
failure = response_failure(response, model)
with Path(__file__).with_name('native-author-response.json').open('x') as receipt:
    json.dump({
        'source': observations['source'], 'source_sha256': observations['source_sha256'],
        'measurements_sha256': sha256(section_path.read_bytes()).hexdigest(),
        'visual_direction_sha256': sha256(art_review_path.read_bytes()).hexdigest(),
        'prompt': prompt, 'failure': failure, 'response': response,
        'images': {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in images},
    }, receipt, indent=2)
    receipt.write('\n')
if failure:
    raise RuntimeError(failure)
print(response['session_id'])
