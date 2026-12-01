from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt

root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
repair = base / 'diagnostics/c173-tangent-stitch-repair'
images = [
    repair / 'unfold_stitch_fans_with_brow_color_face_front.png',
    repair / 'unfold_stitch_fans_with_brow_color_face_three_quarter.png',
    repair / 'unfold_stitch_fans_with_brow_face_side.png',
    root / 'references/zelda/zelda_face_hair.png',
]
prompt = (
    'Load native character-artist, stylized-style, sculpting and retopology. Plan one substantial facial modeling revision for '
    'Tarin Vey, an original young adult fantasy bridge warden. The first three attachments are the most recently preferred '
    'diagnostic Blender renders. The fourth attachment is only a quality benchmark for how eye anatomy reads at full portrait size. '
    'The design is broad nose with a slight bridge bump, warm umber skin, dark amber gaze, square tapered jaw, and a small right brow scar. '
    'Recent exact mesh work corrected three tiny folded stitch triangles, and the reviewer saw no change to the larger lid wrap. '
    'Separate historical trials of a lower socket shelf, a tarsal rim roll, and a 2.1-mm globe seating change did not solve the full-head problem. '
    'Current reviewer consensus is pinched canthi, narrow eye openings, weak visible upper-lid thickness at oblique angles, '
    'and an overly smooth lower-lid-to-cheek plane. The aperture width is close to 24.5 mm and is fitted to both original globe surfaces. '
    'Choose a genuinely structural way to make this original face read with stronger eyelid wrapping at full portrait scale. '
    'You may propose moving the aperture and contact rails together around the original globes if physically justified. Favor one '
    'connected anatomical treatment over a minor cleanup. Preserve original character identity and neutral expression, the globe gaze, '
    'the scar and verified closed lips. Preserve current stable edits and editable mesh. '
    'Return JSON with visual_priority, intended_whole_head_difference, Blender_execution_steps, measurable_targets_mm, protections, '
    'rejection_conditions, and first_measurements. Provide concise physically actionable targets and acknowledge where a measurement must '
    'precede an absolute choice. This is native sculpt direction. Do not claim work in Blender has already been performed.'
)
model = 'openai/gpt-6.2-sol'
skills = ('character-artist', 'stylized-style', 'sculpting', 'retopology')
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills', skill_ids=skills,
    producer_variant='high', timeout_sec=280, title='Tarin Vey full-portrait orbital anatomy design',
)
failure = response_failure(response, model)
with Path(__file__).with_name('native-design-response.json').open('x') as stream:
    json.dump({
        'scope': 'Face modeling design', 'source_variant': 'unfold_stitch_fans_with_brow',
        'reference_usage': 'Visual quality benchmark', 'prompt': prompt,
        'images': {str(image.relative_to(root)): sha256(image.read_bytes()).hexdigest() for image in images},
        'response': response, 'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure:
    raise RuntimeError(failure)
print(response['session_id'])
