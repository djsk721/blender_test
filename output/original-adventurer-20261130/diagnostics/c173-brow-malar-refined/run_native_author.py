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
initial_path = base / 'diagnostics/c173-brow-malar/blender-revision-validation.json'
initial = json.loads(initial_path.read_text())
assert initial['source_sha256'] == observations['source_sha256']
failed = [
    {'label': row['label'], 'stitches': row['stitches'], 'plane_delta': row['portrait_plane_delta_y_mm']}
    for row in initial['form']['variants']
]
images = [images[1], images[3]]
prompt = (
    'Load native character-artist, stylized-style, sculpting and retopology. Author one corrected Blender field for original Tarin Vey. '
    'The first image is his reopened working face and the second is an execution quality benchmark only. '
    'The first operation moved temples back 2.2 mm and midcheek back 2.4 mm, but high malar scarcely moved. '
    'It pinned the entire indexed eye patch, and an outer stitch edge angle still worsened from 48.67 to 53.65 degrees because a facing '
    'neighbor triangle moved. The new Blender harness pins the full adjacent triangle neighborhoods and all existing stitches. '
    'Preserve those locks and use a mesh-edge weighted falloff. The orbital rail numbering is explicitly row 0 outer skin join, '
    'rows 1–3 dry outer transition, 4–6 preserved dry rim, 7 aperture, 8 posterior wet return, 9–12 interior return. '
    'Move rows 0–3 where they belong to the broader skin, with a gradual reduction toward fixed row 4, including at the upper cheek and brow. '
    'Rows 4–12, globes, nose center, lips, scar and stitch neighborhoods remain fixed. The new field should lift the high malar '
    'around |X| 46–54 and Z 1642–1648 mm forward by about 2–3 mm where supported, ease out laterally around X 57–60, '
    'and preserve the measured lower-cheek posterior recovery around |X| 42, Z 1629 and the temple posterior turn near |X| 57, Z 1671. '
    'Avoid a step from moving both sides of a local region coherently around the narrow socket. The change must affect the whole portrait. '
    'Return only JSON with operation_code and rationale. Use plan_brow_malar_form(points, adjacency, visible, orbital_index, locked, strength) '
    'returning (dict[int, Vector metre offsets], JSON-friendly diagnostics). points is dict[int, evaluated world Vector], '
    'adjacency maps each vertex to a set of neighbors, visible is the Blender front-surface ROI, '
    'orbital_index maps int to (side, column, row), locked has scar, repaired triangle neighborhoods, dry rims and wet returns. '
    'Only edit visible unlocked points, with limit 4.5 mm and two strengths .7 and 1.0. Pure Python and mathutils Vector, no scene data or I/O. '
    'Keep the formulation compact, about 100 lines or fewer. Here are the actual before/after Blender facts from the rejected variants, in mm '
    'and degrees: ' + json.dumps(failed, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
skills = ('character-artist', 'stylized-style', 'sculpting', 'retopology')
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills', skill_ids=skills,
    producer_variant='high', timeout_sec=295, title='Tarin Vey cheekbone and temple repair with verified stitch support',
)
failure = response_failure(response, model)
with Path(__file__).with_name('native-author-response.json').open('x') as receipt:
    json.dump({
        'source': observations['source'], 'source_sha256': observations['source_sha256'],
        'measurements_sha256': sha256(section_path.read_bytes()).hexdigest(),
        'visual_direction_sha256': sha256(art_review_path.read_bytes()).hexdigest(),
        'rejected_trial_sha256': sha256(initial_path.read_bytes()).hexdigest(),
        'prompt': prompt, 'failure': failure, 'response': response,
        'images': {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in images},
    }, receipt, indent=2)
    receipt.write('\n')
if failure:
    raise RuntimeError(failure)
print(response['session_id'])
