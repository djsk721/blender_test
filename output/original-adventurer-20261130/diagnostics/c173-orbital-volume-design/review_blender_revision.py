from hashlib import sha256
import json
from pathlib import Path
import sys

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
directory = Path(__file__).resolve().parent
kind = sys.argv[1] if len(sys.argv) == 2 else 'aperture'
directories = {
    'aperture': 'c173-orbital-volume-design', 'contour': 'c173-orbital-contour', 'brow_malar': 'c173-brow-malar',
    'brow_malar_refined': 'c173-brow-malar-refined',
    'brow_malar_contact': 'c173-brow-malar-contact', 'lid_loft': 'c174-face-structure-audit', 'eye_proportion': 'c174-eye-proportion',
    'connected_rail': 'c174-connected-lid-rail',
    'lower_face': 'c174-lower-face-structure',
    'integrated_portrait': 'c175-integrated-portrait', 'integrated_portrait_contact': 'c175-integrated-portrait-contact',
    'integrated_portrait_continuous': 'c175-continuous-portrait',
    'integrated_portrait_reconstruction': 'c175-face-surface-reconstruction',
    'integrated_portrait_reconstruction_repair': 'c175-face-surface-reconstruction-repair',
}
directory = directory.with_name(directories[kind])
study = json.loads((directory / 'blender-revision-validation.json').read_text())
assert sha256((base / study['source']).read_bytes()).hexdigest() == study['source_sha256']
options = {row['label']: row for row in study['form']['variants'] if row['technical_pass'] and row.get('renders')}
choices = {panel: option for panel, option in [('A','full'), ('B','source'), ('C','moderate')] if option in options}
assert 'B' in choices and len(choices) >= 2
output = directory / 'blind-comparison'
output.mkdir(exist_ok=True)
attachments = []
evidence = {}
detail_views = {
    'lower_face': ('lower_face_three_quarter', 'lower_face_other_quarter'),
    'integrated_portrait': ('eyes_three_quarter', 'portrait_muzzle_three_quarter'),
    'integrated_portrait_contact': ('eyes_three_quarter', 'portrait_muzzle_three_quarter'),
    'integrated_portrait_continuous': ('eyes_three_quarter', 'eyes_far_quarter', 'portrait_muzzle_three_quarter'),
    'integrated_portrait_reconstruction': ('eyes_three_quarter', 'eyes_far_quarter', 'portrait_muzzle_three_quarter'),
    'integrated_portrait_reconstruction_repair': ('eyes_three_quarter', 'eyes_far_quarter', 'portrait_muzzle_three_quarter'),
}.get(kind, ('eyes_three_quarter', 'eyes_far_quarter'))
views = [('face_front','lookdev'), ('face_three_quarter','lookdev'), ('face_side','clay'), ('face_three_quarter','clay')]
for view, mode in views + [(view, 'details') for view in detail_views]:
    label = f'{view}_{mode}'
    panels = []
    for panel, option in choices.items():
        record = next(r for r in options[option]['renders'][mode] if r['view'] == view)
        image = Path(record['path']).resolve()
        assert image.stat().st_size == record['bytes']
        panels.append((panel, image))
    sheet = compose_sheet(panels, output / (label + '.png'), tile=600, cols=len(choices))
    assert sheet is not None
    attachments.append(sheet)
    evidence[label] = [{'panel': panel, 'path': str(image.relative_to(base)), 'sha256': sha256(image.read_bytes()).hexdigest()}
                       for panel, image in panels]
attachments.append(root / 'references/zelda/zelda_face_hair.png')
prompt = (
    'Independently review these anonymized, camera-matched Blender render series of the same original stylized fantasy adventurer. '
    'Use the last image only as a benchmark for anatomy and clarity. Judge the eyelid margins, rounded canthi, continuity of the '
    'outer upper lid, and the lower lid-to-cheek plane. Evaluate whether either face reads with materially better eye structure at full '
    'portrait scale. Verify continuity across front, side and both oblique views. Note signs of a startled or sleepy expression, '
    'unwanted sclera, new creases, breaks, bumps, or shifts in gaze, and whether the existing small brow scar and facial identity remain. '
    'Return only strict JSON with preferred_candidate, second_choice, improvement_at_full_head as a boolean, independent_evidence by '
    'view, regression_concerns, and remaining_face_gate_defects. Keep close-up observations distinct from full-head improvements. '
    'Ties are allowed. Compare what the images show without guessing their construction.'
)
if kind.startswith('brow_malar'):
    prompt = (
        'Independently review these anonymized camera-matched Blender renders of the same original stylized young adult fantasy adventurer. '
        'Use the last image only as an execution quality benchmark for sculpted clarity. Evaluate at normal portrait scale whether the '
        'brow wraps into the temple and whether a raised upper cheekbone supports the lower eye socket before turning into the side cheek. '
        'Assess whether the eyes now appear seated within one connected brow, socket and cheek volume. '
        'Check the front, three quarter and profile. Then check the two close quarters for a new groove, hard seam, tissue bump, '
        'identity change, loss of the scar, altered eyes, changes around mouth or broad nose, or exaggerated gauntness. '
        'Return only strict JSON with preferred_candidate, second_choice, improvement_at_full_head as a boolean, independent_evidence by view, '
        'regression_concerns, and remaining_face_gate_defects. Ties are allowed. Score no formal production gate and infer no mesh operation.'
    )
if kind == 'lid_loft':
    prompt = (
        'Independently compare these anonymized color and clay Blender portrait views of the same original fantasy warden. '
        'Use the final image only as a benchmark for clear stylized eyelid anatomy. At normal portrait scale, judge whether the '
        'upper lid reads as a continuous wrapped form around the fixed globe or as a shallow almond cutout. Judge if the lower rim '
        'turns into the cheek without vanishing or forming a separate strip and if medial and lateral corners are smooth and seated. '
        'Use the close-up views to check for grooves, hard folds, a makeup-like line, detached contact, gaze or identity changes, or any '
        'new trapped sclera. Report if improvement is limited to one angle or close scale. Ties are allowed. '
        'Return only JSON with preferred_candidate, second_choice, improvement_at_full_head as a boolean, independent_evidence by view, '
        'regression_concerns, and remaining_face_gate_defects. Avoid inferring how the geometry was authored.'
    )
if kind == 'eye_proportion':
    prompt = (
        'Independently compare these anonymized Blender renders of the same original adult fantasy warden. The final image is solely '
        'a benchmark for clear stylized facial anatomy. At normal portrait scale in front and three-quarter, judge the eyes as one '
        'unit with the sockets and brow. Determine whether each upper lid clearly wraps its globe, the lower rim remains subordinate '
        'and visible, both canthi are seated, and the eye scale suits an adult with a relaxed alert expression. '
        'Check side and opposite obliques for detached or pinched corners, unwanted sclera, floating pupils, gaze shift, hard grooves, '
        'or a new surprised expression. Assess whether differences are visible at full-head scale. Ties are allowed. '
        'Return only JSON with preferred_candidate, second_choice, improvement_at_full_head as a boolean, independent_evidence by view, '
        'regression_concerns, and remaining_face_gate_defects. Compare what is visible and avoid inferring the construction method.'
    )
if kind == 'connected_rail':
    prompt = (
        'Independently compare these anonymized Blender render series of the same original adult fantasy warden. Use the last '
        'image only as a quality benchmark for clear stylized facial anatomy. At normal portrait scale, assess the lower eyelid '
        'turn and anatomical junction at the inner corner. The upper lid should still wrap the globe naturally. Check whether the '
        'lower lid reads as a soft subordinate volume that continues into the cheek. Look for a thin isolated rim, a hard canthal '
        'step, gaze changes, pinching, or the appearance of floating eyes. Use both close quarters to locate details precisely. '
        'Assess effects in front, three-quarter and profile, in clay and in color. Ties are allowed. '
        'Return only JSON with preferred_candidate, second_choice, improvement_at_full_head as a boolean, independent_evidence by view, '
        'regression_concerns, and remaining_face_gate_defects. Compare the rendered evidence without inferring its construction.'
    )
if kind == 'lower_face':
    prompt = (
        'Independently compare these anonymized Blender portraits of the same original adult fantasy warden. The last image is '
        'only a benchmark for deliberate sculpted facial planes. In front, profile and both three-quarter directions, determine '
        'whether the forward muzzle, lateral cheek, chin, rear jaw turn and short neck read as coherent separate planes. '
        'Assess normal full-head image scale. Check the close-ups for a hollow, isolated ridge, pinched collar, mouth or chin '
        'drift, weaker taper, and asymmetry. Treat eye appearance, scar, expression and original identity as landmarks to '
        'retain. Ties are allowed. Return only JSON with preferred_candidate, second_choice, improvement_at_full_head as a '
        'boolean, independent_evidence by view, regression_concerns, and remaining_face_gate_defects.'
    )
if kind.startswith('integrated_portrait'):
    prompt = (
        'Independently compare anonymized, camera-matched Blender portraits of one original adult fantasy adventurer. The last '
        'image is a quality benchmark only. Assess at portrait scale whether the eyelid-and-cheek transition, nasal silhouette, '
        'and distinct lips now read as a coherent face. Check the eye opening, upper-lid wrap, the thin profile of the nasal bridge '
        'above its tip, mouth closure and lip separation, and muzzle-to-cheek planes. Check close views for pinches, grooves, '
        'floating globes, asymmetry, or a lost scar. Judge the same expression and identity. Ties are allowed. Return only JSON '
        'with preferred_candidate, second_choice, improvement_at_full_head as a boolean, independent_evidence by view, '
        'regression_concerns, and remaining_face_gate_defects.'
    )
model = 'openai/gpt-6.2-sol'
reply = invoke_opencode_gpt(model, prompt, files=attachments, timeout_sec=300, title=f'Tarin Vey {kind.replace(chr(95), chr(32))} blind comparison')
failure = response_failure(reply, model)
assert reply['session_id'] != study['model_author_session']
with (output / 'independent-comparison.json').open('x') as review:
    json.dump({'source_sha256': study['source_sha256'], 'choices': choices, 'evidence': evidence, 'prompt': prompt,
               'reference_sha256': sha256(attachments[-1].read_bytes()).hexdigest(), 'failure': failure, 'response': reply},
              review, indent=2)
    review.write('\n')
if failure:
    raise RuntimeError(failure)
print(reply['session_id'])
