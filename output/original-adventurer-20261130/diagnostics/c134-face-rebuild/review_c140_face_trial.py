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
collar_confirmation = arguments == ['--confirm-collar-rim']
collar_attribution = arguments == ['--attribute-collar-rim']
seam_contact_review = arguments in (['--seam-contact'], ['--seam-contact-outer'])
lip_chin_review = arguments in (['--lip-chin'], ['--lip-chin-refit']) or seam_contact_review
lip_review_name = arguments[0][2:] if lip_chin_review else None
orbital_architecture_review = arguments in (['--orbital-architecture'], ['--orbital-architecture-refit'],
                                           ['--lid-sections'])
architecture_review_name = arguments[0][2:] if orbital_architecture_review else None
cheek_sections_review = arguments == ['--cheek-sections']
midface_surface_review = arguments in (['--midface-surface'], ['--midface-surface-refit']) or cheek_sections_review
midface_review_name = arguments[0][2:] if midface_surface_review else None
bridge_strip_review = arguments in (['--bridge-strip'], ['--bridge-strip-normal-fit'])
bridge_review_name = arguments[0][2:] if bridge_strip_review else None
if collar_confirmation or collar_attribution or lip_chin_review:
    arguments = ['--collar-rim']
if orbital_architecture_review:
    arguments = ['--orbital-form']
if midface_surface_review or bridge_strip_review:
    arguments = ['--nasal-planes']
assert arguments in ([], ['--orbital'], ['--midface'], ['--scalp'], ['--globe-seating'], ['--globe-supported'],
                     ['--ear-cartilage'], ['--ear-exterior'], ['--ear-integration'], ['--muzzle-planes'], ['--muzzle-cheek'],
                     ['--muzzle-profile'], ['--contacting-lids'], ['--nape-taper'], ['--bridge-flanks'],
                     ['--lower-orbit'], ['--upper-orbit'], ['--outer-orbit'], ['--outer-orbit-mirror-guide'],
                     ['--outer-orbit-evaluated-donor'], ['--lash-detail'], ['--temple-uv'], ['--orbital-frame'],
                     ['--orbital-frame-stabilized'], ['--mandibular-turn'], ['--lid-junction'], ['--lid-junction-cheek'],
                     ['--tapered-aperture'], ['--tapered-aperture-contact-refit'], ['--tapered-aperture-limited-contact'],
                     ['--tapered-aperture-assess-taper'], ['--lacrimal-transition'], ['--complexion'], ['--skin-sheen'], ['--facial-reblock'], ['--facial-reblock-faired'], ['--facial-reblock-balanced'], ['--facial-reblock-balanced-faired'], ['--lamella'], ['--eye-shape-warp'], ['--scleral-gradient'], ['--brow-transition'], ['--optic-profile'], ['--canthal-overlap'], ['--surface-fairing'], ['--surface-fairing-expanded'], ['--support-ring'], ['--lower-lid-loft'], ['--malar-nasal-muzzle-refit'], ['--joined-lid-fit-profile'], ['--joined-lid-retune'], ['--orbital-transition'], ['--dorsal-lower-planes'], ['--lid-shell'], ['--lid-shell-profile-fit'], ['--lid-finish'], ['--medial-canthus'], ['--medial-rounding'], ['--socket-cheek'], ['--socket-cheek-side-exposure'], ['--lid-flow-anatomical'], ['--lip-structure-contact-corrected'], ['--malar-jaw'], ['--jaw-fold'], ['--lid-turn-profile'], ['--lid-turn-retain-rim'], ['--palpebral-diagnostic'], ['--iris-edge'], ['--nasal-planes'], ['--nasal-planes-retain-gaze'], ['--nasal-planes-verified-gaze'], ['--lid-relief'], ['--lower-rim-wrap'], ['--lower-rim-wrap-balanced'], ['--lower-rim-wrap-faired'], ['--lid-surface'], ['--orbital-form'], ['--orbital-form-refit'], ['--portrait-planes'], ['--portrait-planes-profile'], ['--chin-collar'], ['--collar-rim'])
kind = (bridge_review_name or midface_review_name or lip_review_name or architecture_review_name
        or (arguments[0][2:] if arguments else 'oral'))
ear_review = kind.startswith('ear-')
aperture_review = kind.startswith('tapered-aperture')
lacrimal_review = kind == 'lacrimal-transition'
lamella_review = kind == 'lamella'
eye_shape_review = kind == 'eye-shape-warp'
brow_transition_review = kind == 'brow-transition'
optic_profile_review = kind == 'optic-profile'
canthal_overlap_review = kind == 'canthal-overlap'
surface_fairing_review = kind.startswith('surface-fairing')
support_ring_review = kind == 'support-ring'
loft_review = kind == 'lower-lid-loft'
dorsal_review = kind == 'dorsal-lower-planes'
portrait_review = kind in ('portrait-planes', 'portrait-planes-profile')
collar_rim_review = kind == 'collar-rim'
chin_collar_review = kind == 'chin-collar' or collar_rim_review or lip_chin_review
nasal_review = (kind in ('nasal-planes', 'nasal-planes-retain-gaze', 'nasal-planes-verified-gaze')
                or midface_surface_review or bridge_strip_review)
lip_structure_review = kind == 'lip-structure-contact-corrected'
jaw_fold_review = kind == 'jaw-fold'
malar_jaw_review = kind == 'malar-jaw' or jaw_fold_review
planes_review = kind == 'malar-nasal-muzzle-refit' or dorsal_review or nasal_review or lip_structure_review or malar_jaw_review or portrait_review or chin_collar_review
orbital_transition_review = kind == 'orbital-transition'
iris_edge_review = kind == 'iris-edge'
lid_relief_review = kind == 'lid-relief'
lid_surface_review = kind == 'lid-surface'
orbital_refit_review = kind == 'orbital-form-refit'
orbital_form_review = kind == 'orbital-form' or orbital_refit_review or orbital_architecture_review
lower_wrap_review = kind in ('lower-rim-wrap', 'lower-rim-wrap-balanced', 'lower-rim-wrap-faired')
palpebral_contour_review = kind == 'palpebral-diagnostic'
lid_turn_review = kind in ('lid-turn-profile', 'lid-turn-retain-rim') or palpebral_contour_review or iris_edge_review or lid_relief_review or lower_wrap_review or lid_surface_review or orbital_form_review
lid_flow_review = kind == 'lid-flow-anatomical'
socket_cheek_review = kind in ('socket-cheek','socket-cheek-side-exposure')
orbital_cheek_views = lid_flow_review or socket_cheek_review
lid_finish_review = kind == 'lid-finish'
rounded_medial_review = kind == 'medial-rounding'
medial_review = kind == 'medial-canthus' or rounded_medial_review
lid_shell_review = kind in ('lid-shell','lid-shell-profile-fit') or lid_finish_review or medial_review
joined_lid_review = kind in ('joined-lid-fit-profile', 'joined-lid-retune') or orbital_transition_review or lid_shell_review or orbital_cheek_views or lid_turn_review
material_review = kind in ('complexion', 'skin-sheen', 'scleral-gradient')
reblock_review = kind.startswith('facial-reblock')
header = 'reconstruction' if kind == 'midface' else 'rebuild'
validation_file = directory / f'native-c140-{kind}-{header}-validation.json'
if kind == 'scalp':
    validation_file = directory / 'scalp-contact-validation.json'
elif ear_review or aperture_review or lacrimal_review or material_review or reblock_review or lamella_review or eye_shape_review or brow_transition_review or optic_profile_review or canthal_overlap_review or surface_fairing_review or support_ring_review or loft_review or planes_review or joined_lid_review or kind in ('globe-seating', 'muzzle-planes', 'contacting-lids', 'nape-taper', 'bridge-flanks',
                            'lower-orbit', 'upper-orbit', 'outer-orbit', 'outer-orbit-mirror-guide',
                            'outer-orbit-evaluated-donor', 'lash-detail', 'temple-uv', 'orbital-frame',
                            'orbital-frame-stabilized', 'mandibular-turn', 'lid-junction', 'lid-junction-cheek'):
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
elif material_review or support_ring_review or loft_review or planes_review or joined_lid_review or kind in ('nape-taper', 'lash-detail', 'temple-uv'):
    source_record = ('saved-c140-collar-rim-validation.json'
                     if orbital_architecture_review or lip_chin_review or midface_surface_review or bridge_strip_review else
                     'study-c140-chin-collar-validation.json' if collar_rim_review else
                     'saved-c140-lid-relief-validation.json' if lower_wrap_review or lid_surface_review or orbital_form_review or portrait_review or chin_collar_review else
                     'saved-c140-iris-edge-validation.json' if nasal_review or lid_relief_review else
                     'saved-c140-jaw-fold-validation.json' if lid_turn_review else
                     'saved-c140-dorsal-lower-planes-validation.json' if lid_shell_review or orbital_cheek_views or lip_structure_review or malar_jaw_review else
                     'saved-c140-malar-nasal-muzzle-validation.json' if joined_lid_review or dorsal_review else
                     'saved-c140-support-ring-validation.json' if loft_review or planes_review else
                     'saved-c140-facial-reblock-foundation-validation.json' if kind == 'scleral-gradient' or support_ring_review else
                     'saved-c140-temple-uv-validation.json' if material_review else
                     'saved-c140-refined-face-foundation-validation.json')
    retained = json.loads((directory / source_record).read_text())['saved_foundation']
    assert retained['sha256'] == validation['source_sha256']
    proof = validation['study']
    assert proof['source_restored']
    approved = {row['label']: row['renders'] for row in proof['variants'] if row['technical_pass']}
    if orbital_refit_review:
        for row in proof['variants']:
            if row.get('diagnostic_only'):
                assert [k for k,v in row['checks'].items() if not v] == ['same_iris_coverage_and_aperture_read']
                approved[row['label']] = row['renders']
    if palpebral_contour_review:
        for row in proof['variants']:
            if row.get('diagnostic_only'):
                assert not row['technical_pass']
                assert [name for name, state in row['checks'].items() if not state] == ['same_orbital_readability']
                assert all(state for name, state in row['visibility_checks'].items() if not name.endswith('/side'))
                approved[row['label']] = row['renders']
    if iris_edge_review:
        contour, = (row for row in proof['variants'] if row['label'] == 'contour')
        assert contour['diagnostic_only'] and not contour['technical_pass']
        approved['contour'] = contour['renders']
    names = {
        'nape-taper': ('full', 'source', 'moderate'),
        'lash-detail': ('moderate', 'source', 'full'),
        'temple-uv': ('mapped', 'source'),
        'complexion': ('moderate', 'source', 'full'),
        'skin-sheen': ('dry', 'balanced', 'source'),
        'scleral-gradient': ('full', 'source', 'moderate'),
        'support-ring': ('patched', 'source'),
        'lower-lid-loft': ('moderate', 'source', 'full'),
        'malar-nasal-muzzle-refit': ('full', 'source', 'moderate'),
        'joined-lid-fit-profile': ('moderate', 'source', 'full'),
        'joined-lid-retune': ('full', 'source', 'moderate'),
        'orbital-transition': ('moderate', 'full', 'source'),
        'dorsal-lower-planes': ('source', 'full', 'moderate'),
        'nasal-planes': ('full', 'source', 'moderate'),
        'nasal-planes-retain-gaze': ('source', 'moderate', 'full'),
        'nasal-planes-verified-gaze': ('moderate', 'source', 'full'),
        'midface-surface': ('sculpted', 'sweep', 'source'),
        'midface-surface-refit': ('balanced_profile', 'source', 'low_sweep'),
        'cheek-sections': ('loft', 'plane', 'source'),
        'bridge-strip': ('formed', 'source', 'neutral', 'soft'),
        'bridge-strip-normal-fit': ('source', 'soft', 'formed', 'neutral'),
        'lip-structure-contact-corrected': ('moderate', 'full', 'source'),
        'malar-jaw': ('full', 'moderate', 'source'),
        'jaw-fold': ('moderate', 'source', 'full'),
        'lid-turn-profile': ('full', 'source', 'moderate'),
        'lid-turn-retain-rim': ('moderate', 'full', 'source'),
        'palpebral-diagnostic': ('moderate', 'source', 'full'),
        'iris-edge': ('minimum', 'source', 'next', 'contour'),
        'lid-relief': ('full', 'source', 'moderate'),
        'portrait-planes': ('full', 'moderate', 'source'),
        'portrait-planes-profile': ('moderate', 'source', 'full'),
        'chin-collar': ('full', 'source', 'moderate'),
        'lip-chin': ('sculpted', 'source', 'flow'),
        'lip-chin-refit': ('source', 'balanced', 'return'),
        'seam-contact': ('paired', 'source', 'focal'),
        'seam-contact-outer': ('soft_wall', 'rounded_wall', 'source'),
        'collar-rim': ('source', 'study', 'fair') if collar_confirmation else ('study', 'fair', 'source', 'broad'),
        'lid-surface': ('defined', 'source', 'soft'),
        'orbital-form': ('alert', 'source', 'taper'),
        'orbital-form-refit': ('taper', 'alert_48', 'source', 'taper_56'),
        'orbital-architecture': ('canthus', 'source', 'cradle'),
        'orbital-architecture-refit': ('cradle', 'canthus', 'source'),
        'lid-sections': ('crease', 'source', 'broad'),
        'lower-rim-wrap': ('wrap', 'release', 'source'),
        'lower-rim-wrap-balanced': ('wrap_74', 'source', 'wrap_62', 'wrap_84', 'wrap'),
        'lower-rim-wrap-faired': ('supported', 'source', 'fair'),
        'lid-shell': ('full', 'source', 'moderate'),
        'lid-shell-profile-fit': ('moderate', 'full', 'source'),
        'lid-finish': ('full', 'source', 'moderate'),
        'medial-canthus': ('source', 'moderate', 'full'),
        'medial-rounding': ('full', 'source', 'angular_witness', 'moderate'),
        'socket-cheek': ('full', 'moderate', 'source'),
        'socket-cheek-side-exposure': ('moderate', 'source', 'full'),
        'lid-flow-anatomical': ('source', 'full', 'moderate'),
    }[kind]
else:
    if ear_review:
        retained = json.loads((directory / 'saved-c140-midface-foundation-validation.json').read_text())['saved_foundation']
        assert retained['sha256'] == validation['source_sha256']
    else:
        assert CheckpointManager(base / 'production-02').verify('ckpt_140').sha256 == validation['source_sha256']
    if kind in ('contacting-lids', 'bridge-flanks', 'lower-orbit', 'upper-orbit') or kind.startswith('outer-orbit'):
        retained = json.loads((directory / 'saved-c140-refined-face-foundation-validation.json').read_text())['saved_foundation']
        assert retained['sha256'] == validation['editable_neutral_foundation_sha256']
    if kind.startswith('orbital-frame') or kind == 'mandibular-turn' or aperture_review or lacrimal_review:
        retained = json.loads((directory / 'saved-c140-temple-uv-validation.json').read_text())['saved_foundation']
        assert retained['sha256'] == validation['editable_neutral_foundation_sha256']
    if lamella_review or eye_shape_review or brow_transition_review or optic_profile_review or canthal_overlap_review or surface_fairing_review:
        retained = json.loads((directory / 'saved-c140-facial-reblock-foundation-validation.json').read_text())['saved_foundation']
        assert retained['sha256'] == validation['editable_neutral_foundation_sha256']
    if reblock_review:
        retained = json.loads((directory / 'saved-c140-skin-sheen-validation.json').read_text())['saved_foundation']
        assert retained['sha256'] == validation['editable_neutral_foundation_sha256']
    if kind.startswith('lid-junction'):
        retained = json.loads((directory / 'saved-c140-orbital-frame-foundation-validation.json').read_text())['saved_foundation']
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
    if kind == 'upper-orbit':
        names = ('full', 'source', 'moderate')
    if kind.startswith('outer-orbit'):
        names = ('moderate', 'source', 'full')
    if kind.startswith('orbital-frame') or reblock_review:
        names = ('full', 'source', 'moderate')
    if kind == 'mandibular-turn' or aperture_review or lamella_review or eye_shape_review or brow_transition_review or optic_profile_review or canthal_overlap_review or surface_fairing_review:
        names = ('moderate', 'full', 'source')
    if kind.startswith('lid-junction'):
        names = ('moderate', 'source', 'full')
if rounded_medial_review:
    earlier = json.loads((directory/'native-c140-medial-canthus-validation.json').read_text())
    assert earlier['source_sha256'] == validation['source_sha256']
    witness = next(v for v in earlier['study']['variants'] if v['label']=='full')
    assert witness['technical_pass']
    approved['angular_witness'] = witness['renders']
if collar_attribution:
    names = ('fair', 'source', 'study')
assert 'source' in approved and len(approved) > 1
mapping = {
    panel: label for panel, label in zip('ABCD', (label for label in names if label in approved))
}
review_name = ('collar-rim-attribution' if collar_attribution else
               'collar-rim-confirmation' if collar_confirmation else kind)
output = directory / f'native-c140-{review_name}-blind-review'
output.mkdir(exist_ok=True)
submissions = {}
inputs = []
views = [('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay')]
if aperture_review or lacrimal_review or reblock_review or lamella_review or eye_shape_review or brow_transition_review or optic_profile_review or canthal_overlap_review or surface_fairing_review or support_ring_review or loft_review or kind in ('orbital', 'midface', 'globe-seating', 'globe-supported', 'contacting-lids',
                               'bridge-flanks', 'lower-orbit', 'upper-orbit') or kind.startswith(('outer-orbit', 'orbital-frame', 'lid-junction')):
    views += [('face_three_quarter', 'clay'), ('eyes_three_quarter', 'clay'), ('eyes_far_quarter', 'clay')]
else:
    views += [('mouth_oblique', 'clay'), ('mouth_profile', 'clay')]
if lamella_review or eye_shape_review or brow_transition_review or optic_profile_review or canthal_overlap_review or surface_fairing_review or loft_review:
    views += [('orbital_profile', 'clay')]
if reblock_review:
    views += [('orbital_profile', 'clay'), ('nose_profile', 'clay'), ('muzzle_three_quarter', 'clay')]
if kind == 'midface':
    views += [('nose_profile', 'clay'), ('muzzle_three_quarter', 'clay')]
if kind == 'bridge-flanks':
    views += [('nose_profile', 'clay')]
if kind.startswith(('orbital-frame', 'lid-junction')):
    views += [('orbital_profile', 'clay')]
if kind == 'mandibular-turn':
    views = [('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay'),
             ('face_three_quarter', 'clay'), ('mandible_three_quarter', 'clay'), ('mandible_profile', 'clay')]
if kind.startswith('muzzle-'):
    views = [('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay'),
             ('face_three_quarter', 'clay'), ('nose_profile', 'clay'), ('muzzle_three_quarter', 'clay'),
             ('muzzle_profile', 'clay')]
if joined_lid_review:
    views = [('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay'),
             ('face_three_quarter', 'clay'), ('eyes_three_quarter', 'clay'), ('eyes_far_quarter', 'clay'),
             ('orbital_profile', 'clay')]
if planes_review:
    views = [('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay'),
             ('face_three_quarter', 'clay'), ('muzzle_frontal', 'clay'), ('muzzle_oblique', 'clay'), ('muzzle_profile', 'clay')]
    if not lip_structure_review:
        views += [('malar_oblique', 'clay')]
if malar_jaw_review:
    views = [
        ('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay'),
        ('face_three_quarter', 'clay'), ('malar_oblique', 'clay'), ('malar_other_quarter', 'clay'),
        ('mandible_three_quarter', 'clay'), ('mandible_profile', 'clay'),
    ]
if jaw_fold_review:
    views = [
        ('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay'),
        ('mandible_three_quarter', 'clay'), ('mandible_profile', 'clay'),
        ('mandible_other_three_quarter', 'clay'), ('mandible_other_profile', 'clay'),
    ]
if lid_shell_review:
    views += [('eye_corners', 'clay')]
if lid_finish_review:
    views = [('face_front','lookdev'), ('face_three_quarter','lookdev'), ('face_side','lookdev'),
             ('face_three_quarter','clay'), ('eye_corners','lookdev'), ('eyes_three_quarter','lookdev'),
             ('eyes_far_quarter','lookdev'), ('eye_corners','clay'), ('orbital_profile','clay')]
if medial_review:
    views += [('eye_corners','lookdev'), ('eyes_three_quarter','lookdev')]
if orbital_cheek_views:
    views = [('face_front','lookdev'), ('face_three_quarter','lookdev'), ('face_side','clay'),
             ('face_three_quarter','clay'), ('eyes_three_quarter','clay'), ('eyes_far_quarter','clay'),
             ('malar_oblique','clay'), ('malar_other_quarter','clay'), ('orbital_profile','clay')]
if lid_turn_review:
    views = [
        ('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay'),
        ('eyes_three_quarter', 'clay'), ('eyes_far_quarter', 'clay'), ('eye_corners', 'clay'),
        ('orbital_profile', 'clay'), ('eyes_three_quarter', 'lookdev'), ('eye_corners', 'lookdev'),
    ]
if iris_edge_review:
    views = [
        ('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'lookdev'),
        ('eyes_three_quarter', 'clay'), ('eye_corners', 'clay'), ('orbital_profile', 'clay'),
        ('eyes_three_quarter', 'lookdev'), ('eye_corners', 'lookdev'),
    ]
if nasal_review:
    views = [
        ('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay'),
        ('nose_front', 'clay'), ('nose_profile', 'clay'),
        ('nose_left_quarter', 'clay'), ('nose_right_quarter', 'clay'),
    ]
    if midface_surface_review or bridge_strip_review:
        views += [('face_side', 'lookdev'), ('face_three_quarter', 'clay'),
                  ('nose_left_quarter', 'lookdev'), ('nose_right_quarter', 'lookdev')]
if chin_collar_review:
    views = [
        ('face_front','lookdev'), ('face_three_quarter','lookdev'), ('face_side','clay'),
        ('face_three_quarter','clay'), ('muzzle_frontal','clay'), ('muzzle_profile','clay'),
        ('muzzle_profile','lookdev'),
    ]
    if lip_chin_review:
        views += [('muzzle_frontal', 'lookdev'), ('face_side', 'lookdev')]
    if seam_contact_review:
        views += [('mouth_seam', 'clay'), ('mouth_seam', 'lookdev')]
if portrait_review:
    views = [
        ('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay'),
        ('face_three_quarter', 'clay'), ('malar_oblique', 'clay'), ('malar_other_quarter', 'clay'),
        ('muzzle_frontal', 'clay'), ('muzzle_profile', 'clay'),
    ]
if dorsal_review:
    views += [('dorsal_profile', 'clay')]
if kind == 'scalp':
    views = [(view, 'lookdev') for view in ('face_front', 'face_side', 'face_rear', 'face_three_quarter')]
if kind == 'nape-taper':
    views = [(view, 'lookdev') for view in ('face_rear', 'face_rear_quarter', 'face_side', 'face_three_quarter')]
if kind == 'lash-detail':
    views = [('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay'),
             ('eyes_three_quarter', 'clay'), ('eyes_three_quarter', 'lookdev'), ('eyes_far_quarter', 'lookdev')]
if material_review:
    views = [(view, 'lookdev') for view in ('face_front', 'face_three_quarter', 'face_side', 'face_color_close')]
if kind == 'temple-uv':
    views = [(view, 'lookdev') for view in ('face_front', 'face_three_quarter', 'face_side', 'temple_detail')]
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
if lip_structure_review:
    prompt = (
        'Independently compare anonymous camera-matched Blender portraits of original adult Tarin Vey. The last '
        'image is a sculpt quality benchmark. Assess the mouth before reading the close-ups. Look for a clear '
        'upper silhouette, a subtle double turn with a neutral expression, fuller central lower volume, a settled '
        'corner on each side, and a believable transition into the philtrum and muzzle. Judge whether the actual '
        'contact appears continuous and whether it reads as closed lips. Check oblique and profile for new gaps, '
        'creases, a hard line, puffiness, stacked ledges, mouth-corner pinching, an unintended smile, or jaw drift. '
        'Check the brow scar, nose and gaze for regressions. Distinguish a portrait-scale improvement from a '
        'close-up-only gain and allow ties. Return strict JSON with preferred_candidate (letter or null), '
        'visual_tie (boolean), improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, '
        'and unresolved_face_defects.'
    )
if aperture_review:
    prompt = (
        'Blindly compare camera-matched Blender portraits of the same original young adult fantasy warden. '
        'The final image is a facial sculpt quality benchmark. Use the front and three-quarter portraits to judge '
        'the shape of the visible eye opening, whether the eye looks naturally seated and alert at neutral expression, '
        'and whether the left and right gazes agree. Compare upper and lower contours and the taper and attachment '
        'of each corner in both eye details. Check for notches, stray sclera, an abrupt tear duct, over-tight or '
        'wide-eyed expression, and an eye rim that still reads bare or disconnected from the cheek. '
        'Rank only visible portrait-scale differences. Ties are allowed. Return strict JSON with preferred_candidate, '
        'visual_tie, improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, '
        'and unresolved_face_defects.'
    )
if kind == 'complexion':
    prompt = (
        'Blindly compare camera-matched Blender renders of original fantasy warden Tarin Vey. The last image is an '
        'art-quality benchmark. In the submitted front, side, three-quarter, and closer color views, judge the quality of '
        'warm umber skin albedo, natural regional hue transitions across lips, brow, cheek and eyelids, the original '
        'complexion, preservation of the small brow scar and amber gaze, and whether the materials improve a full '
        'portrait. Look for makeup-like bands, bright spots, color patches, color bleeding or mismatched complexion. '
        'Assess appearance only. Ties are allowed. Give strict JSON with preferred_candidate, visual_tie, '
        'improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if kind == 'scleral-gradient':
    prompt = (
        'Blindly compare matched Blender color portraits of original young adult Tarin Vey. The final image is a '
        'material and anatomy quality benchmark only. Judge whether the white portion of each eye reads as a natural '
        'continuous globe under the lid or as a bright insert. Compare near and far eyes in front, side and three-quarter '
        'views and examine the close-up. Assess preservation of the original amber iris and coherent gaze, '
        'neutral expression and readability of whites. Look for over-darkening, unnatural gray or pink wash, '
        'visible painted shadow, makeup-like edges, abrupt stripes, or a flattening of ocular form. '
        'Say whether improvement is visible at portrait scale. Ties are allowed. Return JSON with preferred_candidate, '
        'visual_tie, improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if kind == 'skin-sheen':
    prompt = (
        'Blindly compare camera-matched Blender renders of original fantasy warden Tarin Vey. The final image is a '
        'material-quality benchmark. In neutral color views, judge whether the forehead, cheek, nose and upper-lip '
        'highlights read as natural stylized skin without broad waxy sheen, dead chalk, loss of form, excessive '
        'softness or a changed umber complexion. Check preservation of amber eyes and the small brow scar. Say whether '
        'any meaningful material improvement remains visible in full portraits and cite angle-specific evidence. '
        'Ties are allowed. Return JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if kind.startswith('facial-reblock-balanced'):
    prompt = (
        'Blindly compare camera-matched Blender portraits of the same original young adult fantasy warden. '
        'The final image is an anatomy benchmark. Judge whether the cheek has a continuous readable plane without '
        'a lump or hollow and whether the lip corners return softly into the muzzle without a pinched tail. '
        'Preserve the separation of the two lips, upper-lip volume, neutral closure, nose and even gaze. '
        'Check the full portrait before using the crops. Identify angle-specific differences and regressions. Ties '
        'are allowed. Return strict JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
elif reblock_review:
    prompt = (
        'Blindly compare the camera-matched Blender portraits of original young adult Tarin Vey. The last image is '
        'an anatomy and finish benchmark. Evaluate the connected orbital socket, upper and lower wrap, cheek plane, '
        'nasal profile, lip volumes and corners, and preserve the underlying mature look, brow scar and forward gaze. '
        'Look for deep eye holes, detached or obscured globe, raised lid tube, scar overlap, pinching, a sharp nose '
        'step, flat or swollen lip, double seam or an expression change. Prioritize a cleaner overall portrait and '
        'identify what can only be seen in close-up. Report specific per-view evidence and any major remaining defects. '
        'Ties are allowed. Return strict JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if joined_lid_review:
    prompt = (
        'Independently compare anonymized matched Blender portraits of original young adult Tarin Vey. The last '
        'image is a facial modeling benchmark. Judge the physical seating of each globe, the upper crease and '
        'moving rim, how the lower rim curves from eyeball into cheek, and whether its two corners join naturally. '
        'Check that both eyes still read in the portrait, especially the far eye, and that gaze, iris size, '
        'alertness and brow scar hold. Look for a wide or narrow expression, oval insert, floating profile sliver, '
        'squinting, sharp corner hook, tubelike ridge, or abrupt under-eye plane. Identify what is visible at normal '
        'portrait scale separately from details in the crops. Prefer a candidate only for a visible gain. Ties are '
        'allowed. Return strict JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if orbital_transition_review:
    prompt = (
        'Independently compare matched anonymous Blender portraits of original adult Tarin Vey. The last image '
        'is a form and finish benchmark. Examine the surface from the upper moving lid through the upper '
        'crease into the brow, and from the lower lid through the under-eye shelf into the cheek. Judge how '
        'coherent these forms read in the front and three-quarter portraits, and use the side and eye crops '
        'to check where the slopes and both corner joins change. Check for a deeper cave, puffiness, a new '
        'ledge or streak, sunken lower lid, brow scar distortion, loss of far iris and expression drift. Keep '
        'portrait-scale judgments separate from crop-only improvements. Prefer a candidate only for a visible '
        'gain. Ties are allowed. Return strict JSON with preferred_candidate, visual_tie, '
        'improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if planes_review:
    prompt = (
        'Independently compare camera-matched Blender portraits of original young adult Tarin Vey. The last '
        'image is a benchmark for facial planes and finish. Evaluate the connected under-eye, malar, and '
        'cheek-to-jaw turn, the shallow bridge definition of the broad nose, and the upper and lower lip volumes, '
        'commissure, and chin transition. Look for a wedge or mound under the eye, cheek hollow, a dent or point '
        'on the nasal profile, a pinched lip or flattened mouth, an added fold, an expression change, or any '
        'effect on eye or scar. Judge visible effects at portrait size first and use the closer views as evidence. '
        'Evaluate actual visible distinctions only. Ties are allowed. Return strict JSON with preferred_candidate, '
        'visual_tie, improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, and '
        'unresolved_face_defects.'
    )
if lid_shell_review:
    prompt = (
        'Independently compare anonymous Blender portraits of original adult Tarin Vey. The last image is a '
        'form benchmark. Judge whether upper and lower lids form a continuous physical wrap that anchors the '
        'globe at both corners, with a legible lower lid and a restrained upper crease. Check far iris coverage, '
        'alertness, gaze and scar. Look for squint, floating globe, black notch, tube-like rim, puffy roll, thick '
        'tear duct, crease spike or disconnected shoulder. Evaluate visible differences first in full portraits, '
        'then use eye corners and profile to identify close-up changes separately. Ties are allowed. Return '
        'strict JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, evidence_by_view, '
        'visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if lid_finish_review:
    prompt = (
        'Independently compare the anonymous matched Blender portraits of original adult Tarin Vey. The last image '
        'is a form and finish benchmark. Judge whether the lower lid and both canthi read as actual skin wrapping '
        'the globe, and whether the upper crease adds restrained definition. Check that paired eyes, iris read, '
        'skin tone, scar and adult neutral expression hold. Look for makeup-like outlines, a red dot, a bruise, '
        'a pale halo, uneven application, edge aliasing or a diffuse painted shadow. Compare color to clay to '
        'distinguish effects of surface tone and shape. Rank only visible gains at portrait and detail scales. '
        'Ties are allowed. Return strict JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if medial_review:
    prompt = (
        'Independently compare anonymous camera-matched Blender portraits of original adult Tarin Vey. The last '
        'image is a sculpt quality benchmark. Compare how upper and lower lids converge at the nose-side corners '
        'and whether the lower return turns around the globe. Check for a softer, anatomically joined taper and '
        'watch for a needle tip, purse-like dimple, black notch, isolated whites, flat lower edge, lopsided '
        'expression or a change in gaze. Check both sides in front and far-quarter renders and distinguish '
        'portrait changes from crop-only details. Rank actual visible changes only. Ties are allowed. Return '
        'strict JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, evidence_by_view, '
        'visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if socket_cheek_review:
    prompt = (
        'Independently compare anonymous camera-matched Blender portraits of original adult Tarin Vey. The last '
        'image is a sculpt quality benchmark. Evaluate how the lower eyelid, under-eye socket and broad cheekbone '
        'read and join in three dimensions, and how the upper lid and brow frame enter the socket. Inspect whether '
        'the high medial cheek wedge softens into the rest of the face. Look for an isolated cheek line, hollow, '
        'bulb or eye bag, weaker or hidden far eye, altered nose or chin, scar drift, a heavy upper rim, or a visible '
        'globe edge. Judge actual visual differences in portraits and close-ups, keep the two scales separate, '
        'and permit ties. Return strict JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if lid_flow_review:
    prompt = (
        'Independently compare the anonymous camera-matched Blender portraits of original adult Tarin Vey. The last '
        'image is a sculpt quality benchmark. Assess depth and visual weight of the upper eyelid margin and its turn '
        'into the brow-side socket independently from the lower lid and cheek. At the lower eye, look for a separate '
        'roll, a secondary crease, a smooth transition into the cheek, or weakened lid definition. Check both sides, '
        'the eye aperture and gaze, and whether any candidate introduced harsh shadows, cheek puffiness, a pinched '
        'rim, an apparently floating globe, or a change in expression. Check forehead, nose, cheek and scar continuity. '
        'Compare the portraits first, then use the close views to corroborate. Distinguish portrait gains from '
        'close-up changes. Ties are allowed. Return strict JSON with preferred_candidate, visual_tie, '
        'improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if lid_turn_review:
    prompt = (
        'Independently compare anonymous matched Blender portraits of original adult Tarin Vey. The last image '
        'is a quality benchmark. Judge whether upper and lower lids physically wrap the seated eye and read as '
        'distinct skin in the portraits. Evaluate the thickness of the upper lid and whether the lower rim is visible '
        'without a puffy second roll or double edge. Examine both corners, the eye opening, gaze and far eye visibility, '
        'and the profile for an exposed bead. Check for a gap, moisture line looking detached, hard notch, makeup effect, '
        'squint, or alteration to the brow scar, face identity or cheek. Compare changes in full portraits and close-ups '
        'separately. Ties are allowed. Return strict JSON containing preferred_candidate (letter or null), visual_tie '
        '(boolean), improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate (per-candidate arrays '
        'of specific new defects, [] if none), and unresolved_face_defects.'
    )
if palpebral_contour_review:
    prompt = (
        'Independently compare anonymous camera-matched Blender portraits of original adult Tarin Vey. The last '
        'image is a modeling quality benchmark. Compare the shape of the visible openings, upper and lower '
        'contours, gaze and overall expression in the full portraits before using the close-ups. Which candidate '
        'looks like deliberately formed eyelids around a seated globe, with natural eye corner convergence, '
        'rather than an inset oval? Check for closing the near or far eye too much, wide-eyed surprise, a raised '
        'or drooping corner, reduced visible iris, unequal expression, a separate bead in profile, or new '
        'pinched crease. Evaluate the fit of each lower eyelid into the cheek and whether the upper shelf remains '
        'overly blunt or evenly thick. Check the scar and overall identity. State the difference between portrait- '
        'and crop-scale findings. Ties are allowed. Return strict JSON containing preferred_candidate (letter or '
        'null), visual_tie (boolean), improvement_at_portrait_scale, evidence_by_view keyed by submitted image '
        'file, visible_regressions_by_candidate (per-candidate arrays, [] if none), and unresolved_face_defects.'
    )
if seam_contact_review:
    prompt = (
        'Independently compare these blind, camera-matched Blender renders of original adult Tarin Vey. The '
        'last image is a form-quality benchmark. Check that the whole face, mouth shape, and relaxed '
        'expression are consistent between candidates at portrait size. Use the frontal mouth images and '
        'tight contact crops to compare the continuity of the dark seam, including the smaller horizontal '
        'notch to image-left from center. Check for a new pinhole or unnaturally fused appearance, pinched '
        'or missing seam, dark puncture, changed lip volume, asymmetry, or change in profile and expression. '
        'A useful targeted improvement may be visible only in the matching detail renders. Choose a '
        'variant only if there is repeatable visual evidence of a finer, more continuous neutral seam. '
        'Report a tie when there is no visible winner. Distinguish introduced defects from shared details. '
        'Return strict JSON with preferred_candidate (letter or null), visual_tie (boolean), '
        'improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate (object mapping '
        'panel letters to an array), and unresolved_face_defects.'
    )
elif lip_chin_review:
    prompt = (
        'Independently compare the anonymous, camera-matched Blender views of the original adult Tarin Vey. '
        'The final image is a form-quality benchmark. Start with the full portrait at ordinary size. '
        'Compare visible upper lip volume and its soft paired contour in front, the lower lip as a continuous '
        'roll, and the lip-to-chin transition in profile. Inspect clay and material detail for double seams, '
        'a corner pinch, pinhole, exaggerated pout, diminished lip volume, long trough, widened mouth, '
        'or altered chin or expression. The mouth should remain relaxed and closed. Decide whether any '
        'improvement is evident in more than one full view, or only in closeups. Keep new regressions '
        'distinct from defects shared across candidates. Allow a tie. Return strict JSON with '
        'preferred_candidate (letter or null), visual_tie (boolean), improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate (object mapping panel letter to an array of problems), '
        'and unresolved_face_defects.'
    )
elif collar_attribution:
    prompt = (
        'Review these anonymized, camera-matched Blender portraits of original adult Tarin Vey. The last '
        'attachment is a quality benchmark. Rank the collars by jaw clearance and contour at portrait scale. '
        'In side and profile, describe exactly where the outside curve, contrasting trim and inside wall turn '
        'on each candidate. Identify any angular front return or dark pocket and attribute it to the panels '
        'where you actually see it. For the preferred candidate, separate a visibly introduced or worsened '
        'defect from an unresolved defect that is already visible to an equal or greater degree on another '
        'panel. Call a tie if there is no visible preference. Return strict JSON with preferred_candidate '
        '(letter or null), visual_tie (boolean), improvement_at_portrait_scale, evidence_by_view, '
        'new_or_worsened_defects (array for the preferred candidate, empty if none), '
        'profile_front_return_by_panel, and shared_defects (array describing the matching panels).'
    )
elif collar_rim_review:
    prompt = (
        'Independently compare these anonymous, camera-matched Blender portraits of original adult Tarin Vey. '
        'The last image is a quality benchmark. Choose the collar that makes a clean separation from the jaw '
        'in front, three-quarter and profile while following a smooth front contour with no shallow wave, kink, '
        'sudden corner, thinning, collapsed lip, or visible loss of a tall rear. Check the contrasting trim and '
        'apparent neck length at portrait scale. Observe facial proportions, neutral lip seam, gaze and any '
        'hard jaw tangent. A useful gain should be visible without enlarging the head crops. A tie is allowed. '
        'Return strict JSON with preferred_candidate, visual_tie (boolean), improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate (arrays per panel), and unresolved_face_defects.'
    )
elif chin_collar_review:
    prompt = (
        'Independently compare these anonymous, camera-matched Blender renders of original adult Tarin Vey. The '
        'final image is a quality benchmark. Assess at normal portrait size whether the high collar separates '
        'from the jaw cleanly and whether the lower lip becomes a continuous, anatomically shaped transition '
        'into the chin. Check that the collar retains thickness, layered materials and a workable raised rear, '
        'and that the face retains the sealed neutral lip line, chin taper, original gaze, and proportions. '
        'Flag any collapsed or wavy collar edge, neck appearing longer, lower lip losing definition, new trough, '
        'tight angular lip return, changed mouth seam or hard tangent. Use both three-quarter and profile. '
        'Distinguish visible portrait gains from crop-only changes. A tie is allowed. Return strict JSON '
        'with preferred_candidate (letter or null), visual_tie (boolean), improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate (array per panel), and unresolved_face_defects.'
    )
if portrait_review:
    prompt = (
        'Independently compare these anonymous, fixed-camera Blender renders of original Tarin Vey. The last '
        'attachment is a quality benchmark. Assess the whole face first. Which forehead-to-orbit, lower-lid '
        'to cheek, cheek into jaw, and mouth into chin planes read like connected anatomy at portrait distance? '
        'Preserve the broad human nose, tapered square chin, intended alert gaze and neutral closed mouth. '
        'Inspect symmetry, profile and both obliques for a groove, hollow, abrupt corner, isolated lid, changed '
        'eyes or lip contact, deformed nose, broken brow scar, or new collar tangent. Explain visible changes at '
        'portrait and detail scale separately and allow a tie. Return JSON with preferred_candidate (letter or '
        'null), visual_tie (boolean), improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate '
        '(array per panel), and unresolved_face_defects.'
    )
if orbital_architecture_review:
    prompt = (
        'Independently compare the anonymized camera-matched Blender views of original adult Tarin Vey. The last '
        'attachment is a form-quality benchmark. First use the normal-sized full portraits to decide whether any '
        'near or far eye has clearer continuous lower eyelid, legible inner and outer corners, and a natural overlap '
        'of upper and lower skin against the globe. Then assess clay and material closeups, opposite quarters and '
        'profile. Identify any new doubled edge, lower bag, crease, crushed canthus, missing iris, detached globe '
        'sliver, changed gaze, surprised or narrowed expression, brow change, or asymmetry. State where a benign '
        'existing feature differs from a new regression. Choose only a variant with a clear visually useful gain. '
        'If improvement appears only in detail, say so. A tie is allowed. Return strict JSON with '
        'preferred_candidate (letter or null), visual_tie (boolean), improvement_at_portrait_scale, evidence_by_view, '
        'visible_regressions_by_candidate (array per panel), and unresolved_face_defects.'
    )
elif orbital_form_review:
    prompt = (
        'Independently assess anonymous matched Blender views of original adult Tarin Vey. The final attachment is a '
        'style quality benchmark. Which eye shapes read like anatomically seated globes, warm alert neutrality and '
        'clearly modeled eyelids at portrait scale? Check both corners, lids in profile, broad eye-to-cheek transition, '
        'and natural visible sclera. Look for squint, forced brow tension, stray globe, offset gaze, sharp lifted corner, '
        'a separate ridge, pinching, or an aperture designed as a cutout. Cite distinct views and local versus full '
        'portrait changes. Choose only for a visible gain. Ties are allowed. Return JSON with preferred_candidate '
        '(letter or null), visual_tie (boolean), improvement_at_portrait_scale, evidence_by_view, '
        'visible_regressions_by_candidate (array per panel), and unresolved_face_defects.'
    )
if lid_surface_review:
    prompt = (
        'Independently compare anonymous real Blender portraits of original adult Tarin Vey. The last image is a '
        'quality benchmark. Inspect whether either revision makes the lower eyelid feel like shaded skin turning '
        'around the eye at full portrait scale, including the near and far corners. Use clay for anatomy and '
        'matched material for tone, roughness, and eye seating. Flag eyeliner-like marks, too glossy a wet line, '
        'color halo, patch boundaries, artificial lift, asymmetric pigment, weak corner closure, changed gaze or '
        'damaged eyebrow or scar. Say whether any improvement survives portrait scale or is confined to closeups. '
        'Choose only for a visible gain. A tie is allowed. Return strict JSON with preferred_candidate (letter or null), '
        'visual_tie (boolean), improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate '
        '(arrays per panel), and unresolved_face_defects.'
    )
if lower_wrap_review:
    prompt = (
        'Independently judge anonymous camera-matched Blender portraits of original adult Tarin Vey. The last image '
        'is a quality benchmark. Inspect the natural turn of the lower eyelid around both globes and how the lower '
        'edge meets each outer corner. Use the full material and side portraits first. Look for a newly readable '
        'continuous lid, integrated into the cheek with no new lower ledge, groove, protruding rim or cutout. '
        'Then check both near and far eye clay close-ups, profile and material eye views for eye seating, scleral '
        'slivers, asymmetry, odd tension or sharp notches. Confirm gaze, expression, brow scar, and upper lid '
        'appearance. Distinguish portrait-scale changes from changes seen only in close-ups. Ties are allowed. '
        'Return strict JSON with preferred_candidate (letter or null), visual_tie, improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate (arrays by letter), and unresolved_face_defects.'
    )
if lid_relief_review:
    prompt = (
        'Independently compare these anonymous, camera-matched real Blender renders of the original adult adventurer '
        'Tarin Vey. The last attachment is a quality benchmark. Check which panel has a thinner, physically seated upper '
        'lid, with a continuous turn into the brow and lower lid into the cheek. Compare both corners and move between '
        'matched full portraits, clay details, and material eye details. Prefer an anatomical improvement that you can '
        'see beyond the closest crop. Watch for a cutout, a sharp isolated rim, an exaggerated globe, loss of lower '
        'lid relief, broken corner, heavier shadow, unexpected aperture, changed gaze or expression, or a damaged scar. '
        'Report issues visible at portrait scale separately from crop-only effects. Choose on visible anatomy and '
        'allow a tie. Return strict JSON with preferred_candidate (letter or null), visual_tie, '
        'improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate (array per panel), and '
        'unresolved_face_defects.'
    )
if iris_edge_review:
    prompt = (
        'Independently compare anonymous matched Blender portraits of original adult Tarin Vey. The last image '
        'is a modeling quality benchmark only. Compare the full portraits before the close-ups. Evaluate whether the '
        'eye shape keeps a deliberate upper and lower form and smooth corner taper, and whether the amber iris is '
        'legible in profile without crowding the ivory, changing the gaze, enlarging the apparent pupil, or making '
        'Tarin look younger, alarmed, or squinted. Compare globe seating, pupil center, lower rim, upper lid shelf, '
        'and brow scar. Distinguish portrait-scale differences from crop-only ones. If two or more panels have '
        'the same best geometry with a visually harmless optical difference, identify the tied panels explicitly, '
        'which of them you would deploy, and the reason. If all tie, return null preference. Return strict JSON '
        'with preferred_candidate (letter or null), visual_tie (boolean for all panels), improvement_at_portrait_scale, '
        'tied_best_panels (array), evidence_by_view (using submitted filenames), visible_regressions_by_candidate '
        '(arrays of concrete regressions, or []), and unresolved_face_defects.'
    )
if bridge_strip_review:
    prompt = (
        'Independently compare these anonymous camera-matched Blender renders of original adult Tarin Vey. '
        'The last attachment is a form-quality benchmark. Compare the broad nose first in the full profile '
        'and both quarters, then in detail. Look for a more deliberate but shallow continuous bridge rise '
        'and a readable turn into the same broad tip. Compare adjacent sidewall shading for a hard step, '
        'pinch, visible patch, isolated bright stripe, crease, or mismatch between left and right. Check '
        'that the near and far eyes keep readable amber irises and that alar width, tip, lips, cheek, brow '
        'and neutral expression are consistent. Distinguish portrait and detail changes. Prefer a candidate '
        'only when its benefit is repeatable and the earlier form is preserved elsewhere. Allow ties. '
        'Return strict JSON with preferred_candidate (letter or null), visual_tie (boolean), '
        'improvement_at_portrait_scale, evidence_by_view keyed by submitted image, '
        'visible_regressions_by_candidate mapping each panel to an array, and unresolved_face_defects.'
    )
elif cheek_sections_review:
    prompt = (
        'Independently compare anonymized fixed-camera Blender views of original adult Tarin Vey. '
        'The final attachment is a form-quality benchmark. Compare the full portrait scale first, then both '
        'oblique clay and material close-ups. Evaluate whether either cheek has a broader continuous turn from '
        'the lower orbit through the cheekbone into the lateral cheek. Look at the breadth and continuity of '
        'the bright plane and whether the cheek retains an identifiable but softened slope toward the jaw. '
        'Flag a puffy slab, a round mound, a sharp shelf, a new groove, a patch like a second highlight, a deep '
        'hollow, washed-out cheekbone, left-right inconsistency, eye crowding or a shifted facial silhouette. '
        'Check amber gaze, eyelid read, brow scar, nasal proportions and expression for regressions. '
        'Choose only a visible gain with no tradeoff. A tie is allowed. Return strict JSON with '
        'preferred_candidate (letter or null), visual_tie (boolean), improvement_at_portrait_scale, '
        'evidence_by_view keyed by file, visible_regressions_by_candidate mapping each panel to an array, '
        'and unresolved_face_defects.'
    )
elif midface_surface_review:
    prompt = (
        'Independently compare these anonymized camera-matched Blender renders of original adult Tarin Vey. '
        'The last attachment is a form-quality benchmark. Start with the normal-sized portraits. Which '
        'broad nose has a legible shallow bridge rise and smooth turn before the tip? Compare both sides for '
        'the lower-orbit to cheekbone to lateral-cheek transitions. Look for a broad diagonal cheek plane '
        'that carries the light away from the eye and blends into the side face without an isolated highlight, '
        'puffiness, a hollow, abrupt ledge, or flatter cheekbone. Inspect near and far iris readability, '
        'tip and alar width, neutral expression, original proportions, and any pinch or facial silhouette '
        'regression after the formal full views. Distinguish full-portrait changes from closeup-only ones. '
        'Allow a tie. Prefer only a visible benefit with no specific tradeoff. Return strict JSON containing '
        'preferred_candidate (letter or null), visual_tie (boolean), improvement_at_portrait_scale, '
        'evidence_by_view keyed by file, visible_regressions_by_candidate mapping panels to arrays, '
        'and unresolved_face_defects.'
    )
elif nasal_review:
    prompt = (
        'Independently compare anonymized, camera-matched Blender portraits of original adult Tarin Vey. The last '
        'image is a quality benchmark. Compare the broad nose and attached cheek form at full portrait scale first. '
        'Which profile has a shallow readable dorsal rise and supratip break while keeping the original tip and nostril '
        'proportions? Compare both nasal obliques for integrated sidewalls and a natural turn into the upper cheek. '
        'Flag a hooked or pinched bridge, abrupt nasal step, nostril or tip distortion, pinched crease, eye or gaze '
        'regressions, or loss of character. Distinguish portrait and close-up visibility using submitted filenames. '
        'Allow a tie, and only prefer a changed form for a clear visible gain with no specific tradeoff. Return strict '
        'JSON with preferred_candidate (letter or null), visual_tie (boolean), improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate (array per panel), and unresolved_face_defects.'
    )
if dorsal_review:
    prompt = (
        'Blindly compare matched Blender portraits of original adult Tarin Vey. The last image is a form '
        'benchmark. Judge which broad nose has a shallow readable dorsal bridge rise while the alar width, '
        'tip and expression hold. Watch for a new hard ridge, hooked silhouette, pinching or far iris loss. '
        'Evaluate upper lip peaks, lower lip volume, sublabial fold, cheek-to-side-jaw turn, and neutral mouth '
        'closure. Watch for a sharp crease, stacked lip ledges, chin shift or heavy jaw streak. Identify changes '
        'that read in the actual portrait separately from close-up-only differences. Rank visible changes '
        'only and allow ties. Return strict JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if malar_jaw_review:
    prompt = (
        'Independently compare anonymous camera-matched Blender portraits of original adult Tarin Vey. The last '
        'image is a sculpt quality benchmark. Judge full portraits first. Compare whether the under-eye and '
        'malar planes have a distinct readable cheekbone that turns into the lower and lateral cheek. Look for '
        'an isolated narrow highlight, abrupt hollow, lost cheekbone, puffiness, softened bony form, and a '
        'visible line or angular fold at the mandibular turn. Evaluate the chin, jaw and neck silhouettes and '
        'any new collar contact in the three-quarter, side and detail views. Check both cheek angles and '
        'preservation of the seated eyes, scar, broad nose and neutral sealed mouth. Distinguish portrait-scale '
        'and close-up gains, and allow ties. Return strict JSON with preferred_candidate (letter or null), '
        'visual_tie (boolean), improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, '
        'and unresolved_face_defects.'
    )
if jaw_fold_review:
    prompt = (
        'Independently compare these anonymous Blender views of original young adult Tarin Vey. The last image '
        'is a sculpt quality benchmark. Compare the short diagonal notch at the back of the jaw where it turns '
        'into the neck below the ear. Evaluate both profile crops and obliques, then check the full front, profile '
        'and quarter portraits. Does each notch remain a triangular or faceted fold, or does it become a distinct '
        'but continuous bone-to-neck transition? Look for a moved crease, an overfilled or heavier jaw, an uneven '
        'neck or attached collar, an altered profile, or a new face fold. Check the existing expression and chin. '
        'Separate visible close-up gains from what you see at portrait scale. Ties are allowed. Return strict JSON '
        'with preferred_candidate (letter or null), visual_tie (boolean), improvement_at_portrait_scale, evidence_by_view, '
        'visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if loft_review:
    prompt = (
        'Blindly compare the matched Blender portraits of original young adult Tarin Vey. The final image is a '
        'sculpt-quality benchmark. Evaluate whether the lower eyelid reads as a formed rounded wrap over a seated '
        'eyeball, with a naturally thin return and a gradual turn into the cheek. Compare both inner and outer '
        'corners. Check for a horizontal shelf, a swollen eye bag, a second crease, pinching, a dark septum, '
        'visible gap, or any change in the gaze, expression or brow scar. Identify normal portrait-scale '
        'effects separately from anything visible only in close-up or profile. Prefer a candidate only for a '
        'visible anatomical gain. Ties are allowed. Return strict JSON with preferred_candidate, visual_tie, '
        'improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if surface_fairing_review or support_ring_review:
    prompt = (
        'Blindly compare matched Blender portraits of original young adult Tarin Vey. The final image is a form-quality '
        'benchmark. Preserve the intentional diagonal scar in the dark brow. Compare three other short skin creases '
        'visible in close obliques: under the cheek-side outer corner, in the opposite temple at brow height, and '
        'beside the nose. Judge whether these actual marks are visibly cleaned up while the original lid shape, '
        'nose, scar, gaze and facial planes hold. Watch for moved ridge, a filled depression that becomes a bump, '
        'a flat patch, or a new impression. Decide whether the cleaned details would matter in a game close-up, '
        'and distinguish this from any full-portrait gain. Ties are allowed. Return strict JSON with preferred_candidate, '
        'visual_tie, improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if canthal_overlap_review:
    prompt = (
        'Blindly compare matched Blender portraits of original young adult Tarin Vey. The final image is a form-quality '
        'benchmark. Judge if the lower lid overlaps and wraps the globe naturally at the outer corner, if the '
        'upper/lower junctions turn organically into the face, and if a bright sclera wedge remains. Look for '
        'detached stray sclera, a point or pinched crease, reduced lower-rim readability, a squint, uneven amber '
        'gaze or lost expression. Cite differences visible at portrait scale, then close-ups and profile. '
        'Ties are allowed. Return strict JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if optic_profile_review:
    prompt = (
        'Blindly compare matched Blender portraits of original fantasy warden Tarin Vey. The final image is an '
        'anatomy benchmark. Judge if exposed globes read as round and seated behind the lids with convincingly '
        'connected edges. Watch for a flat or concave dish, sunken eye, shiny bead, doubled contact edge, detached '
        'corner, visible scleral bulge, asymmetry or a softened original gaze. Use the side and orbital profile '
        'to judge depth, the close obliques for corner support, and the front and three-quarter at portrait scale '
        'to determine the perceptual effect. Ties are allowed. Return strict JSON with preferred_candidate, '
        'visual_tie, improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if brow_transition_review:
    prompt = (
        'Blindly compare the matched Blender portraits of original young adult Tarin Vey. The final image is a '
        'sculpt quality benchmark. Judge whether the forehead, brow ridge, orbital shelf and lid make a cohesive '
        'physical shape, with a cleaner underside and a readable lower lid, or whether it reads as a dark cave and '
        'a floating eyelid bead. Look for loss of the brow character, a disconnected or creased scar, a new dent, '
        'softened forehead anatomy, a harsh nasion step, altered gaze or expression. Cite front, three-quarter, '
        'profile and close-up evidence and say whether improvement is visible at portrait scale. Ties are allowed. '
        'Return JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, evidence_by_view, '
        'visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if eye_shape_review:
    prompt = (
        'Blindly compare matched Blender renders of original young adult Tarin Vey. Last image is a sculpt-quality '
        'benchmark. Judge whether the eyelid and visible globe read as connected forms, whether both corners '
        'naturally taper and attach, and whether the proportions and amber gaze suit the original adult character. '
        'Check for eyes pulled horizontally, wide or squinting expressions, unequal gaze, crease spikes, unsupported '
        'bright wedges, corner gaps, and any loss of lower lid. Cite specific front, oblique, and profile evidence '
        'and visible differences at normal portrait scale. Ties are allowed. Return strict JSON with preferred_candidate, '
        'visual_tie, improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if lamella_review:
    prompt = (
        'Blindly compare the matched Blender portraits of original young adult Tarin Vey. The final image is a '
        'sculpt-quality benchmark. Look for a believable lower eyelid wrapping the eye and a formed lid width '
        'without an extra ridge, sharp platform, visible gaps, isolated sclera or pinched corners. Assess the upper '
        'margin and both lid corners, plus the transition down into the cheek. Check gaze, stable expression and '
        'brow scar in the portraits and seating in profile. Say what can be distinguished at portrait scale and what '
        'only shows up in a crop. Ties are allowed. Return strict JSON with preferred_candidate, visual_tie, '
        'improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if lacrimal_review:
    prompt = (
        'Blindly compare the matched Blender portraits of this original young adult fantasy warden. '
        'The final image is a facial sculpt benchmark. Judge whether upper and lower lids converge convincingly at the '
        'nose-side corners, with a seated globe, plausible turn into the nasal sidewall, and continuous lower lid into '
        'the cheek. Look for a dark puncture, duplicate creases, a bulb, sharp indentation, or visible loss of the far eye. '
        'Report which changes read in full portraits and which are only seen in the eye crops. Check for side drift or '
        'unbalanced expression. Rank only differences visible in the attached images. Ties are allowed. Return JSON '
        'with preferred_candidate, visual_tie, improvement_at_portrait_scale, evidence_by_view, '
        'visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if kind.startswith('lid-junction'):
    prompt = (
        'Independently compare camera-matched Blender portraits of the same original young adult fantasy warden. '
        'The final image is a sculpt-quality benchmark. Judge whether the upper and lower eyelids convincingly '
        'turn around the eyes, whether inner and outer corners read as joined folds, and whether the lower lid '
        'becomes one connected cheek plane. Look for a raised shelving band, bare looking globe, hollow, notch, '
        'or loss of a clean gaze and neutral expression. Check full face, profile and detail. Report visibility '
        'at portrait scale before making a preference. Ties are allowed. Return JSON with preferred_candidate, '
        'visual_tie, improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, '
        'and unresolved_face_defects.'
    )
if kind.startswith('orbital-frame'):
    prompt = (
        'Independently compare camera-matched Blender portraits of the same original young adult fantasy warden. '
        'The final image is a sculpt-quality benchmark. Judge at portrait scale whether the brow ridge, eyelid, '
        'corner turns, upper cheek and temple read as connected anatomical forms. Use the profile for the relative '
        'projection of the brow, lids, and eye, then use both eye crops to check corners and the lower roll. '
        'Call out a puffy shelf, hollow socket, exposed globe, loss of lower-lid support, uneven gaze, stern or tired '
        'expression, or a new mark. Prefer a candidate only for a visible gain. Ties are allowed. Return JSON with '
        'preferred_candidate, visual_tie, improvement_at_portrait_scale, evidence_by_view, '
        'visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if kind == 'mandibular-turn':
    prompt = (
        'Independently compare camera-matched Blender portraits of the same original young adult fantasy warden. '
        'The final image is a sculpt-quality benchmark. Judge at portrait scale and in profile whether the side '
        'cheek, rear jaw angle, underside of the mandible and neck read as distinct, connected anatomy. Check for a '
        'strong jaw with a square tapered chin, a harsh underjaw groove, hollows, angular steps, ear-root breaks, '
        'or changes in the neutral expression and mouth silhouette. Prefer a candidate only for a visible gain. '
        'Ties are allowed. Return JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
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
if kind == 'upper-orbit':
    prompt = (
        'Independently compare these camera-matched Blender views of the same original fantasy warden. The final image '
        'is a sculpt-quality benchmark. Judge whether the upper lid forms an anatomically continuous, readable turn '
        'from brow to eye and around each corner, and whether the top rim appears like a separate shelf. Check for a '
        'new groove, angular liner, weak lid definition, loss of gaze, or a different expression. Inspect the lower '
        'lids and scar for visual regressions. Compare front and three-quarter at ordinary portrait scale before using '
        'the closeups and distinguish portrait-scale from crop-only differences. Ties are allowed. Return JSON with '
        'preferred_candidate, visual_tie, improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, '
        'and unresolved_face_defects.'
    )
if kind.startswith('outer-orbit'):
    prompt = (
        'Independently compare these camera-matched Blender portraits of the same original fantasy warden. The last '
        'image is a sculpt-quality benchmark. In the two clay eye crops, inspect the skin just below and outward from '
        'the nearer outer eye corner. Judge which panel has the cleanest cheek-to-lid surface and smallest sharp '
        'notch or scratch. Check the opposite side and the larger portraits for a collapsed cheek, changed eye '
        'opening, moved corner, new dimple, or change in expression. Distinguish visible crop changes from '
        'portrait-scale differences and allow ties. Return JSON with preferred_candidate, visual_tie, '
        'improvement_at_portrait_scale, evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if kind == 'lash-detail':
    prompt = (
        'Independently compare these camera-matched Blender portraits of the same original adult fantasy warden. '
        'The last image is a quality benchmark. At portrait scale judge natural readability of the upper eye edge, '
        'separation of eye and brow from the skin, and whether the eyes look anatomically attached. In the closeups, '
        'look for a piece hovering off the lid, thick makeup, visible joins or a scratch silhouette. Check the '
        'opening, apparent gaze, scar, and expression. Judge how the result fits this specific original male face. '
        'Ties are allowed. Return JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, '
        'evidence_by_view, visible_regressions_by_candidate, and unresolved_face_defects.'
    )
if kind == 'temple-uv':
    prompt = (
        'Independently compare the matched Blender portraits of this original adult fantasy warden. The last image '
        'is a quality benchmark. The visible brow scar is intentional. In the closeup and the quarter view inspect '
        'the skin from the eyebrow tail to the hairline on the side facing the camera. Identify an unintended '
        'dark brush-like mark, a new color patch or broken skin shading if present. Check that the intended brows '
        'and scar retain their shape and appearance. Judge the face at portrait scale as well as close-up. Ties '
        'are allowed. Return JSON with preferred_candidate, visual_tie, improvement_at_portrait_scale, '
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
               **({'diagnostic_only': True} if palpebral_contour_review else {}),
               'submitted_images': {p.name: sha256(p.read_bytes()).hexdigest() for p in inputs}}, dest, indent=2)
    dest.write('\n')
if failure or not _extract_json(response['text']):
    raise RuntimeError(failure or 'Blind reviewer did not return a structured oral review')
print(response['session_id'])
