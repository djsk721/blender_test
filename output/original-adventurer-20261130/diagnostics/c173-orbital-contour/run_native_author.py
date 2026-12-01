from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
previous = base / 'diagnostics/c173-orbital-volume-design'
sections_path = previous / 'reopened-orbital-sections.json'
measurements = json.loads(sections_path.read_text())
source = base / measurements['source']
assert sha256(source.read_bytes()).hexdigest() == measurements['source_sha256']
review_path = previous / 'blind-comparison/independent-comparison.json'
review = json.loads(review_path.read_text())
assert not review['failure'] and review['source_sha256'] == measurements['source_sha256']
images = [
    previous / 'renders/source_lookdev_face_three_quarter.png',
    previous / 'renders/source_detail_eyes_three_quarter.png',
    root / 'references/zelda/zelda_face_hair.png',
]
facts = {}
for side, eye in measurements['measurements']['eyes'].items():
    facts[side] = {}
    for section, rows in eye['mid_and_lateral_cross_sections'].items():
        facts[side][section] = {
            edge: [tuple(round(n, 2) for n in row['rails'][str(i)]['relative_to_wet_mm'][1:]) for i in range(7)]
            for edge, row in rows.items()
        }
prompt = (
    'Use native character-artist, stylized-style, sculpting and retopology for original Tarin Vey. '
    'Write one Blender vertex field to clarify the rounded upper eyelid and remove the lower protruding ribbon at portrait scale. '
    'The same viewport, gaze, expression and neutral opening are approved as the diagnostic starting point. '
    'Independent comparison preferred the existing corners over both technically clean widenings of +1 mm and +1.45 mm. It saw '
    'a raised lower band, diffuse cheek, and weak upper turn into the temple. Preserve both canthi and the entire wet aperture. '
    'Use the final image solely for readable hierarchy, with no character likeness or color matching. '
    'Measured lower dry rail 5 projects about 4.1–4.24 mm in front of the wet edge with only 1–1.44 mm vertical drop. Lower rail 4 '
    'projects 3.5–3.8 mm at 1.9–2.8 mm below. Lower rail 3 falls back to 2.4–2.65 mm anterior at 3.6–4.5 mm below. '
    'The leading lower ridge, not the exposed aperture or a recessed shelf farther down, needs redistribution. At central and '
    'lateral portions let the lower rail 5 move posterior on the order of 1.2–1.8 mm and lower rail 4 about 0.65–1.1 mm. '
    'Use slight compensating redistribution into the existing lateral cheek support as needed for a clean continuous sampled slope. '
    'Separate the rounded upper tarsal form from the broad brow plane by widening the upper section across approximately 2–6 mm '
    'of existing dry lid, with a soft transition in the lateral third that makes the upper form readable in three-quarter. '
    'Do not add a knife crease or a parallel band. Use stronger than the earlier +0.55 mm upper roll where the source support permits. '
    'Maintain the small right scar and all stitch repairs. Read the photographed result as a young male with a neutral expression. '
    'Keep iris, eye materials, key stack, mesh topology, mouth and costume. No shading changes in this operation. '
    'Return only strict JSON with operation_code, rationale and technical_risks. Define plan_redistributed_orbit(points, orbit_ids, '
    'locked, strength) returning (dict[int, world-metre Vector offsets], JSON-friendly diagnostics). points is dict[int, Vector], '
    'orbit_ids maps L and R to 64 columns of 13 ordered IDs. Use rows 1–6 only, zero on outer row 0 and all wet and interior rows 7–12. '
    'Compute real wet-loop tangent and upper/lower split from geometry, taper at both canthi, strengthen the hierarchy across the '
    'central and lateral thirds with 0.7 and 1.0 strengths. Do not move locked vertices or exceed 2.5 mm per vertex. 90 lines maximum. '
    'Only Python and mathutils Vector, no scene data calls or I/O. The MCP harness applies the field and determines technical validity. '
    'Measured Y and Z of rail 0 through rail 6 relative to the wet edge in mm for two sections per eye: '
    + json.dumps(facts, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
skills = ('character-artist', 'stylized-style', 'sculpting', 'retopology')
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills', skill_ids=skills,
    producer_variant='high', timeout_sec=290, title='Tarin Vey rebuild the eyelid and cheek contour',
)
failure = response_failure(response, model)
with Path(__file__).with_name('native-contour-author-response.json').open('x') as output:
    json.dump({'source_sha256': measurements['source_sha256'],
               'source_measurements_sha256': sha256(sections_path.read_bytes()).hexdigest(),
               'independent_comparison_sha256': sha256(review_path.read_bytes()).hexdigest(),
               'images': {str(path.relative_to(root)): sha256(path.read_bytes()).hexdigest() for path in images},
               'prompt': prompt, 'response': response, 'failure': failure}, output, indent=2)
    output.write('\n')
if failure:
    raise RuntimeError(failure)
print(response['session_id'])
