from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
directory = Path(__file__).parent
section_path = directory / 'reopened-orbital-sections.json'
measurements = json.loads(section_path.read_text())
source = base / measurements['source']
assert sha256(source.read_bytes()).hexdigest() == measurements['source_sha256']
repair = base / 'diagnostics/c173-tangent-stitch-repair'
images = [repair / 'unfold_stitch_fans_with_brow_color_face_three_quarter.png',
          root / 'references/zelda/zelda_face_hair.png']
facts = {}
for side, eye in measurements['measurements']['eyes'].items():
    facts[side] = {
        'width_mm': eye['aperture_frontal_width_mm'], 'tilt_degrees': round(eye['canthal_tilt_degrees'], 3),
        'height_at_globe_apex_mm': eye['opening_sections']['anterior_apex_meridian']['height_mm'],
        'medial_and_lateral_columns': {label: v['column'] for label, v in eye['supported_canthal_travel'].items()},
        'rail_neutral_clearances_mm': {
            section: {label: {r: row['rails'][str(r)]['globe_contact']['signed_normal_clearance_mm'] for r in (5, 6, 7, 8, 9)}
                      for label, row in rows.items()}
            for section, rows in eye['mid_and_lateral_cross_sections'].items()
        },
    }
prompt = (
    'Load native character-artist, stylized-style, sculpting and retopology. Author the real Blender vertex field for the planned '
    'connected orbital reshaping of original Tarin Vey. Photo 1 is the latest editable source. Photo 2 is solely a quality benchmark. '
    'Current geometry has verified enclosed mouths, fixed gaze, and three repaired stitches. Keep those, existing scar and other forms. '
    'Current dry lid reads flat at full-head scale and canthi pinch. Improve both as one continuous edit. '
    'Change the wet loop aperture mainly laterally and a little vertically. Move connected support rails along the same field. '
    'Keep the medial point and canthal tilt. Increase the outer upper lid normal volume gently across the center, taper through its fold, '
    'and give lower support a broad cheek turn (2–3 mm from wet margin, taper toward 6–8 mm) without a carved trough. '
    'The four actual eye corner probes confirm support up to +2 mm at same Z. At the outer point, the anterior globe has +1.2 mm Y '
    'recession for +1 mm lateral travel and +1.8 mm Y recession at +1.5 mm travel. Aperture width is 25.509 mm, wider than the preliminary '
    'design estimate. Begin with +1.0 and +1.45 mm lateral, paired with +.5 and +.68 upper and -.30 and -.42 lower at the middle. '
    'The larger change may add around .55 mm upper outer thickness at central span. Maintain local positive front overlap of skin and blink envelope. '
    'Return JSON with operation_code and rationale. Define plan_compound_orbit(points, orbit_ids, locked, project_contact, strength) '
    'returning (dict[int, Vector] world-metre offsets, JSON-friendly diagnostic dict). points maps existing index to evaluated world Vector. '
    'orbit_ids maps L and R to a list of 64 columns of 13 ordered vertex IDs. Rows 7 and 8 are wet and posterior return, '
    '6 is dry roll, 5/4 dry support, 3/2/1 skin falloff, 0 outer seam, 9–12 interior return. '
    'project_contact(side, old_point, dx, dz) receives metre arguments and returns an evaluated target point on its original signed-depth contour '
    'over the original fixed globe or None. Use it for contact rows, damped adjacent field for dry rolls, and smooth fixed return and seam boundaries. '
    'Map medial and lateral taper and upper/lower classification from the real wet-loop points. '
    'Never move locked indices or set non-orbital edits. Keep max 3.1 mm and no changes beyond IDs in the atlas. '
    'Blender MCP will check actual eye contact changes, clear sight and folds in the current cage, stored corrected stitch angles, and matched renders. '
    'Pure Python and mathutils Vector only. Keep under 100 lines. Try 0.7 and 1.0 strength. '
    'Reopened evidence ' + json.dumps(facts, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
skills = ('character-artist', 'stylized-style', 'sculpting', 'retopology')
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills', skill_ids=skills,
    producer_variant='high', timeout_sec=295, title='Tarin Vey connected eyelids and socket transitions',
)
failure = response_failure(response, model)
with (directory / 'native-orbital-author-response.json').open('x') as output:
    json.dump({
        'scope': 'Native GPT compound orbital volume and contact field',
        'source_sha256': measurements['source_sha256'],
        'source_measurements_sha256': sha256(section_path.read_bytes()).hexdigest(),
        'prompt': prompt, 'response': response, 'failure': failure,
        'images': {str(image.relative_to(root)): sha256(image.read_bytes()).hexdigest() for image in images},
    }, output, indent=2)
    output.write('\n')
if failure:
    raise RuntimeError(failure)
print(response['session_id'])
