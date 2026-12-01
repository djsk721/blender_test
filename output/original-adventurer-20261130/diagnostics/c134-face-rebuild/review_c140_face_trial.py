from hashlib import sha256
import json
from pathlib import Path
import sys

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json, compose_sheet


root = Path.cwd()
directory = Path(__file__).resolve().parent
base = directory.parent.parent
arguments = sys.argv[1:]
assert arguments in ([], ['--orbital'], ['--midface'], ['--scalp'], ['--globe-seating'], ['--globe-supported'],
                     ['--ear-cartilage'], ['--ear-exterior'], ['--ear-integration'], ['--muzzle-planes'], ['--muzzle-cheek'],
                     ['--muzzle-profile'], ['--contacting-lids'], ['--nape-taper'], ['--bridge-flanks'], ['--lower-orbit'])
kind = arguments[0][2:] if arguments else 'oral'
ear_review = kind.startswith('ear-')
header = 'reconstruction' if kind == 'midface' else 'rebuild'
validation_file = directory / f'native-c140-{kind}-{header}-validation.json'
if kind == 'scalp':
    validation_file = directory / 'scalp-contact-validation.json'
elif ear_review or kind in ('globe-seating', 'muzzle-planes', 'contacting-lids', 'nape-taper', 'bridge-flanks', 'lower-orbit'):
    validation_file = directory / f'native-c140-{kind}-validation.json'
if kind == 'globe-seating':
    validation_file = directory / 'native-c140-globe-seating-visual-validation.json'
if kind == 'globe-supported':
    validation_file = directory / 'native-c140-globe-seating-supported-validation.json'
if kind == 'muzzle-cheek':
    validation_file = directory / 'native-c140-muzzle-planes-cheek-validation.json'
if kind == 'muzzle-profile':
    validation_file = directory / 'native-c140-muzzle-planes-profile-validation.json'
validation = json.loads(validation_file.read_text())
if kind == 'scalp':
    retained = json.loads((directory / 'saved-c140-lid-foundation-validation.json').read_text())['saved_foundation']
    assert retained['sha256'] == validation['source_sha256']
    proof = validation['study']
    assert proof['source_restored'] and all(row['replays_previous_geometry'] for row in proof['hair_validation'].values())
    approved = proof['variants']
    names = ('source', 'seated')
elif kind == 'nape-taper':
    retained = json.loads((directory / 'saved-c140-refined-face-foundation-validation.json').read_text())['saved_foundation']
    assert retained['sha256'] == validation['source_sha256']
    proof = validation['study']
    assert proof['source_restored']
    approved = {row['label']: row['renders'] for row in proof['variants'] if row['technical_pass']}
    names = ('full', 'source', 'moderate')
else:
    if ear_review:
        retained = json.loads((directory / 'saved-c140-midface-foundation-validation.json').read_text())['saved_foundation']
        assert retained['sha256'] == validation['source_sha256']
    else:
        assert CheckpointManager(base / 'production-02').verify('ckpt_140').sha256 == validation['source_sha256']
    if kind in ('contacting-lids', 'bridge-flanks', 'lower-orbit'):
        retained = json.loads((directory / 'saved-c140-refined-face-foundation-validation.json').read_text())['saved_foundation']
        assert retained['sha256'] == validation['editable_neutral_foundation_sha256']
    proof = validation['measurements']
    if kind != 'oral':
        assert proof['source_restored']
        approved = {row['label']: row['renders'] for row in proof['variants'] if row['technical_pass']}
    else:
        assert proof['restored'] and proof['cage_matches_registered_topology']
        approved = {
            'moderate' if row['strength'] < 1. else 'full': row['renders']
            for row in proof['variants'] if row['technical_pass']
        }
        approved['source'] = proof['source_renders']
    names = ('source', 'full', 'moderate')
    if kind == 'lower-orbit':
        names = ('moderate', 'full', 'source')
assert 'source' in approved and len(approved) > 1
mapping = {
    panel: label for panel, label in zip('ABC', (label for label in names if label in approved))
}
output = directory / f'native-c140-{kind}-blind-review'
output.mkdir(exist_ok=True)
submissions = {}
inputs = []
views = [('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay')]
if kind in ('orbital', 'midface', 'globe-seating', 'globe-supported', 'contacting-lids', 'bridge-flanks', 'lower-orbit'):
    views += [('face_three_quarter', 'clay'), ('eyes_three_quarter', 'clay'), ('eyes_far_quarter', 'clay')]
else:
    views += [('mouth_oblique', 'clay'), ('mouth_profile', 'clay')]
if kind == 'midface':
    views += [('nose_profile', 'clay'), ('muzzle_three_quarter', 'clay')]
if kind == 'bridge-flanks':
    views += [('nose_profile', 'clay')]
if kind.startswith('muzzle-'):
    views = [('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay'),
             ('face_three_quarter', 'clay'), ('nose_profile', 'clay'), ('muzzle_three_quarter', 'clay'),
             ('muzzle_profile', 'clay')]
if kind == 'scalp':
    views = [(view, 'lookdev') for view in ('face_front', 'face_side', 'face_rear', 'face_three_quarter')]
if kind == 'nape-taper':
    views = [(view, 'lookdev') for view in ('face_rear', 'face_rear_quarter', 'face_side', 'face_three_quarter')]
if ear_review:
    views = [('face_side', 'lookdev'), ('face_three_quarter', 'lookdev')]
    views += [(f'ear_{view}_{side}', 'clay') for side in ('L', 'R') for view in ('profile', 'oblique')]
for view, mode in views:
    selection = []
    for panel, label in mapping.items():
        indexed = {(row['view'], row['mode']): row for row in approved[label]}
        item = indexed[view, mode]
        path = Path(item['path'])
        assert path.stat().st_size == item['bytes']
        assert sha256(path.read_bytes()).hexdigest() == item['sha256']
        selection.append((panel, path))
    name = f'{view}_{mode}'
    sheet = compose_sheet(selection, output / f'{name}.png', tile=600, cols=len(selection))
    assert sheet is not None
    inputs.append(sheet)
    submissions[name] = {p: str(path.relative_to(base)) for p, path in selection}
reference = root / 'references/zelda/zelda_face_hair.png'
inputs.append(reference)
prompt = (
    'Blindly compare the camera-matched Blender images of the same original adult fantasy adventurer. The final image is '
    'a quality benchmark for clean facial form. Judge which mouth has the clearest natural neutral contact, readable upper '
    'and lower lips, and mouth corners that flow into the cheek. Examine the oblique and profile closeups for excessive '
    'overhang, intersecting surfaces, a straight cut line, double seams, a dimple, flattened vermilion, or profile drift. '
    'Then judge whether any difference is meaningful in front and three-quarter at normal portrait scale. Check that the '
    'eyes, cheekbone, nose, jaw and original identity hold. Do not judge unfinished scalp or costume. Ties are allowed. '
    'Return strict JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, evidence_by_view, '
    'visible_regressions_by_candidate, and unresolved_face_defects. Do not infer how a sculpt was authored.'
)
if kind == 'orbital':
    prompt = (
        'Independently compare the anonymized, camera-matched Blender portraits of the same original fantasy warden. '
        'The final image is a quality benchmark for the clarity of the 3D forms. In the front and three-quarter color renders, '
        'judge whether the upper lid looks like a discernible continuous volume that wraps the eye and whether the inner '
        'and outer corners are seated. Judge whether the lower lid rolls into the raised cheekbone and whether the brows '
        'and nasal root still frame the eyes. Check the clay closeups from both sides for pinches, grooves, separate '
        'raised rings, detached visible sclera, floating eyes, or changes in gaze or scar. Judge which differences remain '
        'visible in the full portrait and whether nose, lips, cheek, and original character identity hold. Ties are allowed. '
        'Return strict JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, evidence_by_view, '
        'visible_regressions_by_candidate, and unresolved_face_defects. Do not guess how the geometry was authored.'
    )
if kind == 'lower-orbit':
    prompt = (
        'Independently compare these camera-matched Blender views of the same original fantasy warden. The last image '
        'is a form-quality benchmark. Judge the lower eyelid and whether the adjoining surface turns cleanly into the '
        'cheekbone and side plane. Look for separate rounded rims, a trough, angular notches, excessive flatness, '
        'or an eye that reads as a surface insert. Check both eye corners, gaze, contour of the upper lids, brow scar, '
        'and expression. Distinguish changes visible at portrait scale from changes visible only in a tight crop. '
        'Ties are allowed. Return JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if kind == 'bridge-flanks':
    prompt = (
        'Independently compare these camera-matched Blender portraits of the same original fantasy warden. '
        'The final image is a sculpt-quality benchmark. Inspect the turn from the upper nasal bridge into the '
        'inner eye, the natural legibility of the far eye, and coherence of the frontal profile. Look for a new '
        'groove, hollow, pinch or broken plane near the nasal root. Confirm that the tip and nasal silhouette, '
        'scarring, lid arc and expression remain recognizable. Determine whether any difference is visible and '
        'preferable in ordinary three-quarter portrait framing. Ties are allowed. Return JSON with preferred_candidate, '
        'visual_tie, improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, '
        'and unresolved_face_defects.'
    )
if kind == 'midface':
    prompt = (
        'Independently compare the anonymized, identical-camera Blender images of the same original fantasy adventurer. '
        'The final image is a quality benchmark for facial plane clarity. Inspect the whole portrait in front, side and '
        'three-quarter. Choose which eye openings look physically seated inside the head and whether the lower lid has a '
        'distinct supported roll tapering through both corners into the cheek. Check full portrait scale independently of '
        'the clay closeups. In profile look for a shallow convex bridge above the clearly separate broad tip and an '
        'attached nose wing. Judge whether any change improves mouth-to-cheek transition, lip definition, and near cheek '
        'without a deep crease, warped lips, altered gaze, lost scar, or lower rim that looks like a separate ring. Ties '
        'are allowed. Return strict JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects. Base judgments on what is visible.'
    )
if kind == 'scalp':
    prompt = (
        'Independently compare these matched Blender head renders of an original fantasy warden. The final image is only '
        'a quality benchmark for readable directional hair and clean scalp coverage. Evaluate small visible spikes and stepped joins '
        'near the temple, attachment of each broad curl at the underlayer, side continuity, and the oval shape at the nape. '
        'Specify which differences are clearly visible at portrait scale and which head/hair boundary defects remain in the preferred '
        'panel. Look for a silhouette or brow scar change. The final hairstyle is still provisional. Ties are allowed. '
        'Return strict JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, evidence_by_view, '
        'visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if kind in ('globe-seating', 'globe-supported'):
    prompt = (
        'Independently compare the anonymized front, profile and three-quarter Blender portraits of the same original male '
        'fantasy warden. The final image is strictly a quality benchmark. Evaluate whether the eyes sit inside one connected '
        'brow, socket, lower lid and cheek. Choose the clearest volume at portrait scale. Check whether either model loses '
        'air around the eye, shows floating sclera, deep eye holes, changed gaze or iris scale, a sharp upper shelf, flat lower '
        'lid or sudden pinch at either corner. Inspect both close-up angles and check that the brow scar and intended eyes remain. '
        'Return JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, evidence_by_view, '
        'visible_regressions_by_candidate, and unresolved_face_defects. Ties are allowed.'
    )
if kind == 'contacting-lids':
    prompt = (
        'Independently compare these anonymized camera-matched Blender images of Tarin Vey, an original fantasy warden. '
        'The final image is a form-quality benchmark. Compare the eyes at portrait scale before examining the closeups. '
        'Judge whether upper lids form a continuous curve out of the brow and over the eyes, whether the lower rolls hold '
        'their volume, and whether the inner and outer corners join the face. Compare lid heaviness, iris readability, '
        'apparent gaze and expression. Inspect the far eye for gaps, pinched corners, an abrupt cutoff or reduced legibility. '
        'Compare which differences matter at portrait scale and whether the scar and surrounding facial planes hold. Ties '
        'are allowed. Return JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, evidence_by_view, '
        'visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if kind == 'nape-taper':
    prompt = (
        'Independently compare these matching Blender portraits of an original fantasy warden. The last image is '
        'a quality benchmark for readable hair form. Judge the short hair at the nape in both rear views. Look for '
        'natural taper, full coverage, a clean boundary around the ears, and convincing attachment under the broad '
        'curl. Identify gaps, pinches, jagged outlines or an exposed insert effect. Compare the side and front-quarter '
        'silhouettes and choose which panel reads best at portrait scale. Ties are allowed. Return JSON with '
        'preferred_candidate, visual_tie, improvement_at_portrait_scale, evidence_by_view, '
        'visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if ear_review:
    prompt = (
        'Independently compare the anonymized, camera-matched actual Blender ears of this original fantasy warden. Inspect '
        'both sides in profile and tilted front oblique. Evaluate whether the rounded helix, inner antihelix, tragus and lobe '
        'read as connected anatomy instead of a shallow cup. Check the skin attachment, ear silhouette and hair clearance, '
        'and look for ridges that appear pasted on, abrupt dents, gaps or asymmetry. In the side and three-quarter portraits '
        'decide whether an improvement is visible at ordinary scale. The final image is only a form-quality benchmark. '
        'Return JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, evidence_by_view, '
        'visible_regressions_by_candidate, and unresolved_face_defects. Ties are allowed.'
    )
if kind.startswith('muzzle-'):
    prompt = (
        'Independently compare the anonymized, matching Blender portraits of the same original fantasy warden. The last '
        'image is solely a quality benchmark for strong and connected planes. Examine front, profile and three-quarter '
        'at page scale. Judge whether the cheekbone turns clearly into the side face and jaw, the mouth corner sits '
        'naturally in the cheek, and the lips and chin are distinct without a stacked wedge profile. Check the nose side '
        'for a shallow bridge inflection, broad tip and naturally attached ala. Inspect close crops for pinches, double '
        'seams, a hard groove, a changed jaw outline, or a lumpy nose. Confirm preservation of original expression, gaze '
        'and scar. Ties are allowed. Return strict JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=inputs, timeout_sec=300, title=f'Tarin Vey independent C140 {kind} comparison',
)
failure = response_failure(response, model)
assert response['session_id'] and response['session_id'] != validation.get('model_author_session')
with (output / 'independent-review.json').open('x') as dest:
    json.dump({'source_sha256': validation['source_sha256'], 'validation_sha256': sha256(validation_file.read_bytes()).hexdigest(),
               'panels': mapping, 'views': submissions, 'model': model, 'response': response,
               'prompt': prompt, 'failure': failure,
               'submitted_images': {p.name: sha256(p.read_bytes()).hexdigest() for p in inputs}}, dest, indent=2)
    dest.write('\n')
if failure or not _extract_json(response['text']):
    raise RuntimeError(failure or 'Blind reviewer did not return a structured oral review')
print(response['session_id'])
