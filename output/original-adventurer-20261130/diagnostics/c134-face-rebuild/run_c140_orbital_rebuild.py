import ast
from hashlib import sha256
import json
from pathlib import Path
import socket
import sys
import tempfile

from blender_orchestration.sequential_benchmark import BlenderSessionResetter
from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.provenance import GPT_FIRST_PROFILE, ProvenanceLedger, validate_model_roles
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
directory = Path(__file__).resolve().parent
base = directory.parent.parent
manager = CheckpointManager(base / 'production-02')
checkpoint = manager.verify('ckpt_140')
measurement_file = directory / 'c140-orbital-sections.json'
save_reblock = sys.argv[1:2] == ['--save-facial-reblock']
resume_reblock = Path(sys.argv[2]).resolve(strict=True) if save_reblock and len(sys.argv) == 3 else None
assert not save_reblock or len(sys.argv) in (2, 3)
save_trial = save_reblock or sys.argv[1:] in (['--save-preferred'], ['--save-midface'], ['--save-muzzle'],
                             ['--save-contacting-lids'], ['--save-lower-orbit'], ['--save-orbital-frame'])
contacting_lids = sys.argv[1:] in (['--contacting-lids'], ['--save-contacting-lids'])
bridge = sys.argv[1:] == ['--bridge-flanks']
lower_orbit = sys.argv[1:] in (['--lower-orbit'], ['--save-lower-orbit'])
upper_orbit = sys.argv[1:] == ['--upper-orbit']
save_frame = sys.argv[1:] == ['--save-orbital-frame']
stabilize_frame = sys.argv[1:] == ['--orbital-frame-stabilized'] or save_frame
orbital_frame = sys.argv[1:] == ['--orbital-frame'] or stabilize_frame
mandibular_turn = sys.argv[1:] == ['--mandibular-turn']
reprofile_frame_cheek = sys.argv[1:] == ['--lid-junction-cheek']
lid_junction = sys.argv[1:] == ['--lid-junction'] or reprofile_frame_cheek
assess_taper = sys.argv[1:] == ['--tapered-aperture-assess-taper']
limited_contact = sys.argv[1:] == ['--tapered-aperture-limited-contact'] or assess_taper
seated_contact_refit = sys.argv[1:] == ['--tapered-aperture-contact-refit'] or limited_contact
tapered_aperture = sys.argv[1:] == ['--tapered-aperture'] or seated_contact_refit
lacrimal_transition = sys.argv[1:] == ['--lacrimal-transition']
lamella = sys.argv[1:] == ['--lamella']
eye_shape_warp = sys.argv[1:] == ['--eye-shape-warp']
brow_transition = sys.argv[1:] == ['--brow-transition']
optic_profile = sys.argv[1:] == ['--optic-profile']
canthal_overlap = sys.argv[1:] == ['--canthal-overlap']
expanded_fairing = sys.argv[1:] == ['--surface-fairing-expanded']
surface_fairing = sys.argv[1:] == ['--surface-fairing'] or expanded_fairing
reblock_eye_source = lamella or eye_shape_warp or brow_transition or optic_profile or canthal_overlap or surface_fairing
fair_balanced = sys.argv[1:] == ['--facial-reblock-balanced-faired'] or save_reblock
balance_reblock = sys.argv[1:] == ['--facial-reblock-balanced'] or fair_balanced
fair_reblock = sys.argv[1:] == ['--facial-reblock-faired'] or balance_reblock
facial_reblock = sys.argv[1:] == ['--facial-reblock'] or fair_reblock
temple_source_trial = orbital_frame or mandibular_turn or tapered_aperture or lacrimal_transition or facial_reblock
outer_evaluated_donor = sys.argv[1:] == ['--outer-orbit-evaluated-donor']
outer_mirror = sys.argv[1:] == ['--outer-orbit-mirror-guide'] or outer_evaluated_donor
outer_orbit = sys.argv[1:] == ['--outer-orbit'] or outer_mirror
midface = sys.argv[1:] in (['--midface'], ['--save-midface'])
profile_support = sys.argv[1:] in (['--muzzle-profile'], ['--save-muzzle'])
keep_nose = sys.argv[1:] == ['--muzzle-cheek'] or profile_support
muzzle = sys.argv[1:] == ['--muzzle'] or keep_nose
retain_lower_lid = sys.argv[1:] == ['--reseat-supported']
reseat_visibility = sys.argv[1:] == ['--reseat-visual'] or retain_lower_lid
reseat = sys.argv[1:] == ['--reseat'] or reseat_visibility
refined_source = contacting_lids or bridge or lower_orbit or upper_orbit or outer_orbit or temple_source_trial or lid_junction or reblock_eye_source
assert not sys.argv[1:] or save_trial or midface or reseat or muzzle or refined_source
region = ('lid-junction-cheek' if reprofile_frame_cheek else 'lid-junction' if lid_junction else
          'mandibular-turn' if mandibular_turn else
          'facial-reblock-balanced-faired' if fair_balanced else
          'facial-reblock-balanced' if balance_reblock else
          'facial-reblock-faired' if fair_reblock else
          'facial-reblock' if facial_reblock else
          'surface-fairing-expanded' if expanded_fairing else
          'surface-fairing' if surface_fairing else
          'canthal-overlap' if canthal_overlap else
          'optic-profile' if optic_profile else
          'brow-transition' if brow_transition else
          'eye-shape-warp' if eye_shape_warp else
          'lamella' if lamella else
          'lacrimal-transition' if lacrimal_transition else
          'tapered-aperture-assess-taper' if assess_taper else
          'tapered-aperture-limited-contact' if limited_contact else
          'tapered-aperture-contact-refit' if seated_contact_refit else
          'tapered-aperture' if tapered_aperture else
          'orbital-frame-stabilized' if stabilize_frame else
          'orbital-frame' if orbital_frame else
          'outer-orbit-evaluated-donor' if outer_evaluated_donor else
          'outer-orbit-mirror-guide' if outer_mirror else 'outer-orbit' if outer_orbit else
          'upper-orbit' if upper_orbit else
          'lower-orbit' if lower_orbit else 'bridge-flanks' if bridge else
          'contacting-lids' if contacting_lids else 'muzzle-planes' if muzzle else
          'globe-seating' if reseat else 'midface' if midface else 'orbital')
stem = f'native-c140-{region}'
if not (reseat or muzzle or refined_source):
    stem += '-reconstruction' if midface else '-rebuild'
author_file = directory / ('native-c140-surface-fairing-response.json' if expanded_fairing else
                           'native-c140-lid-junction-response.json' if reprofile_frame_cheek else
                           'native-c140-cheek-muzzle-balance-response.json' if balance_reblock else
                           'native-c140-tapered-aperture-response.json' if seated_contact_refit else
                           'native-c140-facial-reblock-response.json' if fair_reblock and not balance_reblock else
                           'native-c140-orbital-frame-response.json' if stabilize_frame else
                           'native-c140-outer-orbit-mirror-guide-response.json' if outer_evaluated_donor else
                           f'{stem}-response.json')
if reblock_eye_source:
    proof_file = directory / 'saved-c140-facial-reblock-foundation-validation.json'
    measurement_file = directory / 'c140-facial-reblock-orbital-sections.json'
elif refined_source:
    proof_file = directory / 'saved-c140-refined-face-foundation-validation.json'
    measurement_file = directory / 'c140-refined-orbital-sections.json'
elif reseat or muzzle:
    proof_file = directory / 'saved-c140-midface-foundation-validation.json'
elif midface:
    proof_file = directory / 'saved-c140-lid-foundation-validation.json'
else:
    proof_file = directory / 'saved-c140-oral-foundation-validation.json'
initial_test = directory / f'{stem}-validation.json'
if retain_lower_lid:
    tested_file = directory / f'{stem}-supported-validation.json'
elif reseat_visibility:
    tested_file = directory / f'{stem}-visual-validation.json'
elif profile_support:
    tested_file = directory / f'{stem}-profile-validation.json'
elif keep_nose:
    tested_file = directory / f'{stem}-cheek-validation.json'
else:
    tested_file = initial_test
saved_kind = ('facial-reblock' if save_reblock else 'orbital-frame' if save_frame else 'lower-orbit' if lower_orbit else
              'contacting-lids' if contacting_lids else
              'refined-face' if muzzle else 'midface' if midface else 'lid')
output = directory / f'saved-c140-{saved_kind}-foundation-validation.json' if save_trial else tested_file
assert not output.exists()
author = json.loads(author_file.read_text())
proof = json.loads(proof_file.read_text())
measurement = json.loads(measurement_file.read_text())
assert not author['failure'] and proof['source_sha256'] == checkpoint.sha256
reopened = proof['saved_foundation']
assert measurement['source_sha256'] == (reopened['sha256'] if refined_source else checkpoint.sha256)
receipts = (author['inputs'] if temple_source_trial or lid_junction or reblock_eye_source else
            author['measurements'] if reseat or muzzle or refined_source else author['inputs'])
if not (muzzle or bridge or mandibular_turn or balance_reblock):
    assert sha256(measurement_file.read_bytes()).hexdigest() == receipts[measurement_file.name]
bridge_trace = {}
lower_sections = {}
previous_donor = None
temple_uv = {}
expected_skin_finish = {}
frame_recovery_sha256 = None
cheek_witness_sha256 = None
contact_witness_sha256 = None
taper_witness_sha256 = None
reblock_witness_sha256 = None
balanced_base = None
balanced_previous_author_session = None
balance_fairing_witness = None
expanded_fairing_witness = None
if reblock_eye_source:
    current = reopened
    assert (current['file'], current['sha256']) == (author['source_file'], author['source_sha256'])
    assert measurement['source_snapshot_sha256'] == sha256(proof_file.read_bytes()).hexdigest()
    temple_uv = current['reopened_geometry']['temple_uv']
    shader = current['reopened_geometry']['skin_finish']
    expected_skin_finish = {'principled': shader['principled'], 'material': shader}
    paths = (proof_file, measurement_file, directory / 'c140-facial-reblock-lower-sections.json',
             directory / 'formal-facial-reblock-review/face-gate-report.json',
             directory / 'formal-facial-reblock-review/renders/evidence.json', base / 'design-spec.md')
    if surface_fairing:
        paths += (directory / 'c140-facial-reblock-surface-marks.json',
                  directory / 'native-c140-canthal-overlap-validation.json',
                  directory / 'native-c140-canthal-overlap-blind-review/independent-review.json')
        assert json.loads(paths[-3].read_text())['source_sha256'] == current['sha256']
        assert json.loads(paths[-2].read_text())['editable_neutral_foundation_sha256'] == current['sha256']
        assert json.loads(paths[-1].read_text())['validation_sha256'] == sha256(paths[-2].read_bytes()).hexdigest()
    if canthal_overlap:
        paths += (directory / 'c140-facial-reblock-eye-profile.json',
                  directory / 'native-c140-optic-profile-validation.json')
        assert json.loads(paths[-2].read_text())['source_sha256'] == current['sha256']
        assert json.loads(paths[-1].read_text())['editable_neutral_foundation_sha256'] == current['sha256']
    if optic_profile:
        paths += (directory / 'native-c140-brow-transition-validation.json',
                  directory / 'native-c140-brow-transition-blind-review/independent-review.json')
        assert json.loads(paths[-2].read_text())['editable_neutral_foundation_sha256'] == current['sha256']
        assert json.loads(paths[-1].read_text())['validation_sha256'] == sha256(paths[-2].read_bytes()).hexdigest()
    if brow_transition:
        paths += (base / 'production-diagnostic-continuation-c140-eye-framing.json',
                  directory / 'native-c140-scleral-gradient-blind-review/independent-review.json')
        transition = json.loads(paths[-2].read_text())
        assert transition['working_editable_candidate']['sha256'] == current['sha256']
        assert transition['studies']['scleral-gradient']['independent_review']['sha256'] == sha256(paths[-1].read_bytes()).hexdigest()
    if eye_shape_warp:
        paths += (directory / 'native-c140-lamella-validation.json',
                  directory / 'native-c140-lamella-blind-review/independent-review.json')
        assert json.loads(paths[-2].read_text())['editable_neutral_foundation_sha256'] == current['sha256']
        assert json.loads(paths[-1].read_text())['validation_sha256'] == sha256(paths[-2].read_bytes()).hexdigest()
    assert {path.name: sha256(path.read_bytes()).hexdigest() for path in paths} == receipts
    assert json.loads(paths[2].read_text())['source_sha256'] == current['sha256']
    assert json.loads(paths[3].read_text())['candidate_sha256'] == current['sha256']
elif lid_junction:
    saved_path = directory / 'saved-c140-orbital-frame-foundation-validation.json'
    current = json.loads(saved_path.read_text())['saved_foundation']
    assert (current['file'], current['sha256']) == (author['source_file'], author['source_sha256'])
    temple_uv = current['reopened_geometry']['temple_uv']
    paths = (saved_path, measurement_file, directory / 'c140-orbital-frame-lower-sections.json',
             directory / 'formal-orbital-frame-review/face-gate-report.json',
             directory / 'native-c140-orbital-frame-stabilized-blind-review/independent-review.json')
    assert {path.name: sha256(path.read_bytes()).hexdigest() for path in paths} == receipts
    if reprofile_frame_cheek:
        witness = directory / 'native-c140-lid-junction-validation.json'
        study = json.loads(witness.read_text())
        assert study['editable_neutral_foundation_sha256'] == current['sha256']
        assert study['author_receipt_sha256'] == sha256(author_file.read_bytes()).hexdigest()
        for variant in study['measurements']['variants'][1:]:
            assert variant['technical_pass']
            assert all(side['cheek']['status'] == 'no_coherent_bump_found'
                       for side in variant['native_diagnostics']['sides'].values())
        samples = json.loads((directory / 'c140-orbital-frame-lower-sections.json').read_text())['measurements']['surface_sections']
        for side, rows in samples.items():
            exterior = [x for x in rows if 33 <= abs(x['x_mm']) <= 41]
            peak = min((s for row in exterior for s in row['profile'] if 1624 <= s['z_mm'] <= 1645),
                       key=lambda s: s['surface_y_mm'])
            assert 1625 <= peak['z_mm'] <= 1631, (side, peak)
        cheek_witness_sha256 = sha256(witness.read_bytes()).hexdigest()
elif temple_source_trial:
    uv_path = directory / 'saved-c140-temple-uv-validation.json'
    current = json.loads(uv_path.read_text())['saved_foundation']
    assert json.loads(uv_path.read_text())['source_sha256'] == reopened['sha256']
    temple_uv = current['reopened']
    assert temple_uv['body_evaluated_geometry'] == reopened['reopened_geometry']['body_evaluated_geometry']
    assert temple_uv['body_shape_keys'] == reopened['reopened_geometry']['shape_keys']
    if facial_reblock:
        skin_path = directory / 'saved-c140-skin-sheen-validation.json'
        skin = json.loads(skin_path.read_text())
        assert skin['source_sha256'] == current['sha256']
        current = skin['saved_foundation']
        expected_skin_finish = current['reopened']
        assert all(expected_skin_finish['material'][name] == value for name, value in temple_uv.items())
        if balance_reblock:
            comparison_path = directory / 'native-c140-facial-reblock-faired-validation.json'
            blind_path = directory / 'native-c140-facial-reblock-faired-blind-review/independent-review.json'
            comparison = json.loads(comparison_path.read_text())
            review = json.loads(blind_path.read_text())
            verdict = _extract_json(review['response']['text'])
            assert not review['failure'] and review['validation_sha256'] == sha256(comparison_path.read_bytes()).hexdigest()
            assert {review['panels'][panel] for panel in verdict['preferred_candidate']} == {'moderate', 'full'}
            assert comparison['editable_neutral_foundation_sha256'] == current['sha256']
            balanced_base = next(row for row in comparison['measurements']['variants'] if row['label'] == 'moderate')
            balanced_previous_author_session = comparison['model_author_session']
            assert balanced_base['technical_pass']
            paths = (skin_path, comparison_path, blind_path, base / 'design-spec.md')
            reblock_witness_sha256 = sha256(comparison_path.read_bytes()).hexdigest()
        else:
            paths = (skin_path, uv_path, measurement_file, directory / 'c140-temple-source-face-planes.json',
                     directory / 'formal-skin-sheen-review/face-gate-report.json',
                     directory / 'formal-skin-sheen-review/renders/evidence.json', base / 'design-spec.md')
    elif lacrimal_transition:
        paths = (uv_path, proof_file, measurement_file, directory / 'c140-refined-eye-profile.json',
                 directory / 'formal-refined-review/face-gate-report.json',
                 directory / 'native-c140-tapered-aperture-assess-taper-validation.json',
                 directory / 'native-c140-tapered-aperture-assess-taper-blind-review/independent-review.json',
                 directory / 'native-c140-temple-uv-validation.json')
    elif tapered_aperture:
        paths = (uv_path, proof_file, measurement_file, directory / 'c140-refined-eye-profile.json',
                 directory / 'formal-refined-review/face-gate-report.json',
                 base / 'diagnostics/c174-eye-proportion/blind-comparison/independent-comparison.json',
                 directory / 'native-c140-temple-uv-validation.json')
    elif mandibular_turn:
        paths = (uv_path, directory / 'c140-temple-source-face-planes.json',
                 directory / 'formal-lower-orbit-review/face-gate-report.json')
    else:
        paths = (uv_path, proof_file, measurement_file, directory / 'c140-refined-eye-profile.json',
                 directory / 'formal-refined-review/face-gate-report.json',
                 directory / 'native-c140-upper-orbit-blind-review/independent-review.json',
                 directory / 'native-c140-temple-uv-validation.json')
    assert (current['file'], current['sha256']) == (author['source_file'], author['source_sha256'])
    assert {path.name: sha256(path.read_bytes()).hexdigest() for path in paths} == receipts
    if fair_balanced:
        rejected_path = directory / 'native-c140-facial-reblock-balanced-validation.json'
        rejected = json.loads(rejected_path.read_text())
        assert rejected['author_receipt_sha256'] == sha256(author_file.read_bytes()).hexdigest()
        assert rejected['reblock_witness_validation_sha256'] == reblock_witness_sha256
        assert all(row['skin_crossings'] and [k for k, v in row['checks'].items() if not v] == ['no_new_exterior_overlap']
                   for row in rejected['measurements']['variants'][1:])
        balance_fairing_witness = sha256(rejected_path.read_bytes()).hexdigest()
    if fair_reblock and not balance_reblock:
        previous = directory / 'native-c140-facial-reblock-validation.json'
        tried = json.loads(previous.read_text())
        assert tried['editable_neutral_foundation_sha256'] == current['sha256']
        assert tried['author_receipt_sha256'] == sha256(author_file.read_bytes()).hexdigest()
        audited = tried['measurements']['variants']
        assert audited[0]['technical_pass']
        for row in audited[1:]:
            assert row['skin_crossings'] and not row['checks']['no_new_exterior_overlap']
            assert row['wet_rigid_contact_mm']['max_coordinate_error_mm'] < .001
            assert all(row['oral_aperture'][name]['area_mm2'] <= source['area_mm2']
                       for name, source in audited[0]['oral_aperture'].items())
        reblock_witness_sha256 = sha256(previous.read_bytes()).hexdigest()
    if seated_contact_refit:
        previous = directory / ('native-c140-tapered-aperture-contact-refit-validation.json' if limited_contact
                                else 'native-c140-tapered-aperture-validation.json')
        tried = json.loads(previous.read_text())
        assert tried['editable_neutral_foundation_sha256'] == current['sha256']
        assert tried['author_receipt_sha256'] == sha256(author_file.read_bytes()).hexdigest()
        unsuccessful = [row for row in tried['measurements']['variants'] if row['strength']]
        assert len(unsuccessful) == 2 and all(
            not row['technical_pass'] and row['native_diagnostics']['rejected_trials'].get('contact_projection')
            for row in unsuccessful
        )
        contact_witness_sha256 = sha256(previous.read_bytes()).hexdigest()
    if assess_taper:
        previous = directory / 'native-c140-tapered-aperture-limited-contact-validation.json'
        tried = json.loads(previous.read_text())
        assert tried['editable_neutral_foundation_sha256'] == current['sha256']
        assert tried['author_receipt_sha256'] == sha256(author_file.read_bytes()).hexdigest()
        for row in tried['measurements']['variants'][1:]:
            assert [name for name, passed in row['checks'].items() if not passed] == ['contact_and_aperture_within_design']
            assert max(row['wet_contact_depth_delta_mm'].values()) < .005
        taper_witness_sha256 = sha256(previous.read_bytes()).hexdigest()
    if stabilize_frame:
        previous = directory / 'native-c140-orbital-frame-validation.json'
        tried = json.loads(previous.read_text())
        assert tried['editable_neutral_foundation_sha256'] == current['sha256']
        assert tried['author_receipt_sha256'] == sha256(author_file.read_bytes()).hexdigest()
        rejected = [v for v in tried['measurements']['variants'] if v['strength']]
        assert all(not v['technical_pass'] and v['triangle_integrity']['reversed'] for v in rejected)
        assert all('SM_Brow_HealedCut_R' in v['component_crossings'] for v in rejected)
        frame_recovery_sha256 = sha256(previous.read_bytes()).hexdigest()
elif outer_orbit:
    assert (reopened['file'], reopened['sha256']) == (author['source_file'], author['source_sha256'])
    paths = (proof_file, measurement_file, directory / 'c140-refined-surface-mark-rays.json',
             directory / 'native-c140-contacting-lids-validation.json')
    if outer_mirror:
        paths += (directory / 'native-c140-outer-orbit-validation.json',)
    assert {path.name: sha256(path.read_bytes()).hexdigest() for path in paths} == receipts
    if outer_evaluated_donor:
        comparison = directory / 'native-c140-outer-orbit-mirror-guide-validation.json'
        prior = json.loads(comparison.read_text())
        assert prior['editable_neutral_foundation_sha256'] == reopened['sha256']
        assert prior['author_receipt_sha256'] == sha256(author_file.read_bytes()).hexdigest()
        assert all(v['native_diagnostics']['status'] == 'donor_hinge_not_clean_or_degenerate'
                   for v in prior['measurements']['variants'] if v['strength'])
        previous_donor = sha256(comparison.read_bytes()).hexdigest()
elif upper_orbit:
    assert (reopened['file'], reopened['sha256']) == (author['source_file'], author['source_sha256'])
    paths = (proof_file, measurement_file, directory / 'c140-refined-eye-profile.json',
             directory / 'formal-lower-orbit-review/face-gate-report.json',
             directory / 'native-c140-contacting-lids-blind-review/independent-review.json')
    assert {path.name: sha256(path.read_bytes()).hexdigest() for path in paths} == receipts
elif lower_orbit:
    assert (reopened['file'], reopened['sha256']) == (author['source_file'], author['source_sha256'])
    section_file = directory / 'c140-refined-lower-orbit-sections.json'
    paths = (proof_file, measurement_file, section_file, directory / 'native-c140-bridge-flanks-validation.json',
             directory / 'native-c140-bridge-flanks-blind-review/independent-review.json')
    assert {path.name: sha256(path.read_bytes()).hexdigest() for path in paths} == receipts
    section = json.loads(section_file.read_text())
    assert section['source_snapshot_sha256'] == receipts[proof_file.name]
    lower_sections = section['measurements']['surface_sections']
elif bridge:
    assert (reopened['file'], reopened['sha256']) == (author['source_file'], author['source_sha256'])
    trace_file = directory / 'c140-refined-canthus-occlusion.json'
    paths = (proof_file, trace_file, directory / 'native-c140-contacting-lids-validation.json',
             directory / 'native-c140-contacting-lids-blind-review/independent-review.json')
    assert {path.name: sha256(path.read_bytes()).hexdigest() for path in paths} == receipts
    assert measurement['source_snapshot_sha256'] == receipts[proof_file.name]
    bridge_trace = json.loads(trace_file.read_text())['measurements']
elif contacting_lids:
    assert (reopened['file'], reopened['sha256']) == (author['source_file'], author['source_sha256'])
    for path in (proof_file, directory / 'formal-refined-review/face-gate-report.json',
                 directory / 'native-c140-globe-supported-blind-review/independent-review.json'):
        assert sha256(path.read_bytes()).hexdigest() == receipts[path.name]
elif reseat or muzzle:
    assert reopened['sha256'] == author['source_sha256'] and reopened['file'] == author['source_file']
    formal_path = directory / 'formal-midface-review/face-gate-report.json'
    assert sha256(proof_file.read_bytes()).hexdigest() == receipts[proof_file.name]
    assert sha256(formal_path.read_bytes()).hexdigest() == receipts[formal_path.name]
    if muzzle:
        planes = directory / 'c140-current-face-planes.json'
        assert sha256(planes.read_bytes()).hexdigest() == receipts[planes.name]
elif midface:
    assert reopened['sha256'] == author['source_sha256'] and reopened['file'] == author['source_scene']
    assert sha256(proof_file.read_bytes()).hexdigest() == author['inputs'][proof_file.name]
    formal_path = directory / 'formal-face-review/face-gate-report.json'
    assert sha256(formal_path.read_bytes()).hexdigest() == author['inputs'][formal_path.name]
else:
    assert author['source_sha256'] == checkpoint.sha256
    assert reopened['validation_sha256'] == author['inputs']['native-c140-oral-rebuild-validation.json']
    assert reopened['blind_review_sha256'] == author['inputs']['independent-review.json']
source_scene_record = current if temple_source_trial or lid_junction else reopened
scene_source = directory / source_scene_record['file']
assert sha256(scene_source.read_bytes()).hexdigest() == source_scene_record['sha256']
foundation_used = current if lid_junction else reopened
previous_visibility = None
previous_reseat_review = None
previous_muzzle_review = None
cheek_review_sha256 = None
if reseat_visibility:
    probe = json.loads(initial_test.read_text())
    assert probe['editable_neutral_foundation_sha256'] == reopened['sha256']
    assert probe['author_receipt_sha256'] == sha256(author_file.read_bytes()).hexdigest()
    rows = [v for v in probe['measurements']['variants'] if v['setback_mm']]
    assert len(rows) == 2
    assert all({n for n, flag in v['checks'].items() if not flag} == {'no_new_detached_or_obscured_globe'} for v in rows)
    assert all(len(view['components']) == 1 for v in rows for view in v['globe_visibility'].values())
    previous_visibility = sha256(initial_test.read_bytes()).hexdigest()
if retain_lower_lid:
    review_path = directory / 'native-c140-globe-seating-blind-review/independent-review.json'
    reviewed = json.loads(review_path.read_text())
    earlier = directory / f'{stem}-visual-validation.json'
    assert not reviewed['failure'] and sha256(earlier.read_bytes()).hexdigest() == reviewed['validation_sha256']
    decision = _extract_json(reviewed['response']['text'])
    assert reviewed['panels'][decision['preferred_candidate']] == 'source' and not decision['visual_tie']
    previous_reseat_review = sha256(review_path.read_bytes()).hexdigest()
if keep_nose:
    review_path = directory / 'native-c140-muzzle-planes-blind-review/independent-review.json'
    reviewed = json.loads(review_path.read_text())
    assert not reviewed['failure'] and sha256(initial_test.read_bytes()).hexdigest() == reviewed['validation_sha256']
    assert _extract_json(reviewed['response']['text'])['visual_tie']
    previous_muzzle_review = sha256(review_path.read_bytes()).hexdigest()
if profile_support:
    cheek_path = directory / 'native-c140-muzzle-cheek-blind-review/independent-review.json'
    cheek = json.loads(cheek_path.read_text())
    cheek_study = directory / f'{stem}-cheek-validation.json'
    assert not cheek['failure'] and sha256(cheek_study.read_bytes()).hexdigest() == cheek['validation_sha256']
    tied = _extract_json(cheek['response']['text'])['visual_tie']
    assert {cheek['panels'][label] for label in tied} == {'moderate', 'full'}
    cheek_review_sha256 = sha256(cheek_path.read_bytes()).hexdigest()
if save_reblock:
    trial_scene = directory / 'Tarin_Vey_C140_facial_reblock.blend'
elif save_frame:
    trial_scene = directory / 'Tarin_Vey_C140_orbital_frame.blend'
elif lower_orbit:
    trial_scene = directory / 'Tarin_Vey_C140_lower_orbit.blend'
elif contacting_lids:
    trial_scene = directory / 'Tarin_Vey_C140_contacting_lids.blend'
elif muzzle:
    trial_scene = directory / 'Tarin_Vey_C140_refined_face.blend'
elif midface:
    trial_scene = directory / 'Tarin_Vey_C140_midface_and_scalp.blend'
else:
    trial_scene = directory / 'Tarin_Vey_C140_lid_and_neutral_contact.blend'
saved_inputs = {}
selected = {}
scalp_offsets = {}
expected_scalp = {}
if save_trial:
    assert trial_scene.exists() == bool(resume_reblock)
    review_region = 'muzzle-profile' if profile_support else 'muzzle-cheek' if keep_nose else region
    reviewed_file = directory / f'native-c140-{review_region}-blind-review/independent-review.json'
    reviewed = json.loads(reviewed_file.read_text())
    expected = sha256(tested_file.read_bytes()).hexdigest()
    assert not reviewed['failure'] and reviewed['validation_sha256'] == expected
    if lower_orbit or save_frame or save_reblock:
        assert reviewed['response']['session_id'] != author['response']['session_id']
    decision = _extract_json(reviewed['response']['text'])
    preferred = 'moderate'
    if save_reblock:
        panel = decision['preferred_candidate']
        better = decision.get('improvement_at_portrait_scale')
        if isinstance(better, dict):
            better = better.get('visible') is True
        elif isinstance(better, str):
            better = isinstance(panel, str) and not decision['visual_tie']
        chosen = reviewed['panels'].get(panel) if isinstance(panel, str) else None
        if chosen in ('moderate', 'full') and not decision['visual_tie'] and better is True:
            preferred = chosen
            selection_reason = 'The independent reviewer preferred this cheek and muzzle refinement at portrait scale.'
        else:
            preferred = 'source'
            selection_reason = ('The earlier independent review preferred the reblock. The second review did not '
                                'identify a portrait-scale improvement over that moderate version.')
    elif save_frame:
        tie = decision['visual_tie']
        assert decision['preferred_candidate'] is None and set(reviewed['panels'][label] for label in tie) == {'moderate', 'full'}
        selection_reason = 'The reviewer tied the revised sculpts and observed less shelf and puffiness than the source. The moderate revision is retained for local comparison.'
    elif lower_orbit or contacting_lids or muzzle:
        preferred = reviewed['panels'].get(decision['preferred_candidate'])
        assert preferred in ('moderate', 'full') and not decision['visual_tie']
        if lower_orbit:
            selection_reason = 'The independent reviewer preferred the revised lower lid and cheek transition.'
        elif contacting_lids:
            selection_reason = 'The independent reviewer preferred the revised opening and continuous upper lid.'
        else:
            selection_reason = 'The independent reviewer preferred the revised cheek and muzzle while the retained nose profile held.'
    elif midface:
        assert decision['improvement_at_portrait_scale']['visible']
        assert not decision['visual_tie'] and reviewed['panels'][decision['preferred_candidate']] == 'moderate'
        selection_reason = 'The independent reviewer preferred the moderate lower lid support and corner taper.'
    else:
        assert decision['improvement_at_portrait_scale']['visible']
        assert decision['visual_tie']
        assert decision['improvement_at_portrait_scale']['assessment'].startswith('B and C tie ahead of A.')
        selection_reason = 'The two revisions tied ahead of the source. The moderate version uses smaller changes.'
    tested = json.loads(tested_file.read_text())
    assert tested['editable_neutral_foundation_sha256'] == source_scene_record['sha256']
    assert tested['author_receipt_sha256'] == sha256(author_file.read_bytes()).hexdigest()
    selected = next(row for row in tested['measurements']['variants'] if row['label'] == preferred)
    assert selected['technical_pass']
    if lower_orbit:
        selected = {name: value for name, value in selected.items() if name not in ('lower_orbit_sections', 'renders')}
    saved_inputs = {
        'comparison_validation_sha256': expected, 'review_sha256': sha256(reviewed_file.read_bytes()).hexdigest(),
        'selected_label': preferred, 'selection_reason': selection_reason,
    }
    if muzzle:
        ears_path = directory / 'saved-c140-ear-integration-validation.json'
        ears = json.loads(ears_path.read_text())
        assert ears['source_sha256'] == reopened['sha256']
        foundation_used = ears['saved_candidate']
        scene_source = directory / foundation_used['file']
        assert sha256(scene_source.read_bytes()).hexdigest() == foundation_used['sha256']
        assert len(foundation_used['reopened_geometry']['shape_keys']) == 43
        saved_inputs.update({'ear_foundation_sha256': foundation_used['sha256'],
                             'ear_foundation_validation_sha256': sha256(ears_path.read_bytes()).hexdigest()})
    if midface:
        scalp_proof = directory / 'scalp-contact-validation.json'
        scalp_review = directory / 'native-c140-scalp-blind-review/independent-review.json'
        proof = json.loads(scalp_proof.read_text())
        review = json.loads(scalp_review.read_text())
        assert proof['source_sha256'] == review['source_sha256'] == reopened['sha256']
        assert sha256(scalp_proof.read_bytes()).hexdigest() == review['validation_sha256']
        verdict = _extract_json(review['response']['text'])
        assert not review['failure'] and review['panels'][verdict['preferred_candidate']] == 'seated'
        controls = base / 'face-native-c140-lip-and-hairline-editable-controls.json'
        assert sha256(controls.read_bytes()).hexdigest() == proof['control_sha256']
        table = json.loads(controls.read_text())['shape_key_tables']
        expected_scalp = {name: data['fingerprint'] for name, data in proof['study']['hair_validation'].items()
                          if data['replays_previous_geometry']}
        assert len(expected_scalp) == 4
        scalp_offsets = {name: next(iter(table[name].values())) for name in expected_scalp}
        saved_inputs['scalp_review_sha256'] = sha256(scalp_review.read_bytes()).hexdigest()
        saved_inputs['scalp_validation_sha256'] = sha256(scalp_proof.read_bytes()).hexdigest()
reply = author['response']
if lacrimal_transition or facial_reblock or reblock_eye_source:
    assert reply['effective_model_id'] == 'openai/gpt-6.2-sol#medium'
elif tapered_aperture and author.get('previous_timeout_sha256'):
    prior = directory / 'native-c140-tapered-aperture-high-timeout.json'
    assert sha256(prior.read_bytes()).hexdigest() == author['previous_timeout_sha256']
    assert json.loads(prior.read_text())['response']['timed_out']
    assert reply['effective_model_id'] == 'openai/gpt-6.2-sol#medium'
else:
    assert reply['effective_model_id'] == 'openai/gpt-6.2-sol#high'
assert set(reply['native_skills_loaded']) == {'character-artist', 'retopology', 'sculpting', 'stylized-style'}
operation = _extract_json(reply['text'])['operation_code']
if expanded_fairing:
    witness = directory / 'native-c140-surface-fairing-validation.json'
    review_witness = directory / 'native-c140-surface-fairing-blind-review/independent-review.json'
    baseline = json.loads(witness.read_text())
    blind = json.loads(review_witness.read_text())
    assert baseline['editable_neutral_foundation_sha256'] == current['sha256']
    assert baseline['author_receipt_sha256'] == sha256(author_file.read_bytes()).hexdigest()
    assert blind['validation_sha256'] == sha256(witness.read_bytes()).hexdigest()
    assert _extract_json(blind['response']['text'])['visual_tie']
    assert all(row['technical_pass'] and all(not mark['target_met'] for mark in row['native_diagnostics'].values())
               for row in baseline['measurements']['variants'][1:])
    expanded_fairing_witness = sha256(review_witness.read_bytes()).hexdigest()
    search_width = '(min((p(v)-p(u)).length for u in core), v))[:4]'
    assert operation.count(search_width) == 1
    operation = operation.replace(search_width, search_width.replace('[:4]', '[:12]'))
if canthal_overlap:
    operation = operation.replace('key=u.__getitem__', 'key=lambda index: u[index]')
if tapered_aperture:
    # Use an indexed callback so the operation respects the attribute guard.
    operation = operation.replace('key=xx.__getitem__', 'key=lambda index: xx[index]')
if limited_contact:
    rejected_projection = "                    if q is None:\n                        return None,'contact_projection'"
    assert operation.count(rejected_projection) == 1
    operation = operation.replace(rejected_projection, '''                    if q is None:
                        failures['locally_reduced_contact_on_rail_' + str(j)] += 1
                        for fraction in (0.75, 0.5, 0.25, 0.125):
                            q = project_contact(s, p.copy(), x*fraction, z*fraction)
                            if q is not None:
                                x, z = x*fraction, z*fraction
                                break
                        if q is None:
                            failures['locally_pinned_contact_on_rail_' + str(j)] += 1
                            continue''')
if reprofile_frame_cheek:
    marker = '        # A Y-only field leaves frontal projection unchanged.'
    measured_cheek = (
        '        if not cheek:\n'
        '            for n in sorted(allowed):\n'
        '                if n in wet or n in registered[side] or n in registered[other] or n in goal:\n'
        '                    continue\n'
        '                x, y, z = pos(n)\n'
        '                if 24.0 < sign*x < 53.0 and -73.0 < y < -49.0 and 1618.0 < z < 1640.0:\n'
        '                    support = smooth((sign*x-24.0)/13.0)*smooth((53.0-sign*x)/14.0)\n'
        '                    support *= smooth((z-1618.0)/10.0)*smooth((1640.0-z)/12.0)\n'
        '                    if support > 0.025:\n'
        '                        goal[n] = -1.68*support\n'
        '                        cheek.add(n)\n'
        '            if cheek:\n'
        '                peak = min(cheek, key=lambda n: (goal[n], n))\n'
        '                candidates = sorted(set(candidates) | cheek)\n\n'
    )
    assert operation.count(marker) == 1
    operation = operation.replace(marker, measured_cheek+marker)
if outer_evaluated_donor:
    approximate = (
        '    opposite = min(cheek, key=lambda v: abs(dot(unit(n0), unit(hinge(original, v)))-0.5468))\n'
        '    q = unit(hinge(original, opposite))\n'
        '    rq_n = unit(hinge(reflected, opposite))'
    )
    # Blender's evaluated quad diagonals differ across the two sides.
    exact = (
        '    opposite = evaluated_hinge_corners[qid]\n'
        '    donor_opposite = next(v for v in cheek if mirror[v] == evaluated_hinge_corners[rq])\n'
        '    q = unit(hinge(original, opposite))\n'
        '    rq_n = unit(hinge(reflected, donor_opposite))'
    )
    assert operation.count(approximate) == 1
    operation = operation.replace(approximate, exact)
if bridge:
    # The Blender harness supplies sets for both masks.
    mask_adapter = (
        "    vis_get = getattr(visible, 'get', None)\n"
        "    lock_get = getattr(locked, 'get', None)\n\n"
        "    def in_mask(mask, getter, i):\n"
        "        return bool(getter(i, False)) if getter is not None else i in mask\n\n"
    )
    assert operation.count(mask_adapter) == 1
    operation = operation.replace(mask_adapter, '')
    operation = operation.replace('in_mask(visible, vis_get, i) and not in_mask(locked, lock_get, i)',
                                  'i in visible and i not in locked')
if midface:
    operation = operation.replace('key=u.__getitem__', 'key=lambda column: u[column]')
if keep_nose:
    assert operation.count('patches = (lip, cheek, nose)') == 1
    operation = operation.replace('patches = (lip, cheek, nose)', 'patches = (lip, cheek)')
if profile_support:
    # Replace the isolated shallow correction above the chin with two
    # measured section targets, keeping the chin and lip-contact stations.
    old = '1564: (-67.561,-67.371,-66.724,-65.965,-64.722),'
    targets = ('1564: (-70.181,-69.801,-68.954,-67.465,-65.212,-62.310),\n'
               '        1569: (-73.450,-73.130,-72.889,-71.160,-67.936,-62.925),')
    planes_path = directory / 'c140-current-face-planes.json'
    measured_row = json.loads(planes_path.read_text())['measurements']['front_y_by_z_and_x_mm']['1569']
    actual_1569 = tuple(measured_row[str(x)]['mm'] for x in (0, 4, 8, 12, 18, 24, 30, 36, 42, 48))
    marker = '        1574: (-80.594,-80.174'
    assert operation.count(marker) == 1
    operation = operation.replace(marker, f'        1569: {actual_1569!r},\n' + marker)
    key_sequence = '(1554,1564,1574,1578,1581,1584,1587,1590,1597,1607,1617)'
    assert operation.count(old) == operation.count(key_sequence) == 1
    operation = operation.replace(old, targets).replace(key_sequence, key_sequence.replace('1564,', '1564,1569,'))
    old_sample = 'total += sample(g, x, z)'
    softened = (
        'delta = sample(g, x, z)\n'
        '                if g is cheek:\n'
        '                    side = min(1.0, max(0.0, (x-22.0)/9.0))\n'
        '                    if 1608.0 < z < 1640.0:\n'
        '                        edge = min(1.0, (z-1608.0)/8.0, (1640.0-z)/8.0)\n'
        '                        blend = edge*edge*(3.0-2.0*edge)\n'
        '                        delta *= 1.0 - blend*(1.0-side*side*(3.0-2.0*side))\n'
        '                total += delta'
    )
    assert operation.count(old_sample) == 1
    operation = operation.replace(old_sample, softened)
parsed = ast.parse(operation)
if lid_junction:
    entry_point = 'plan_c140_lid_junction'
elif balance_reblock:
    entry_point = 'rebalance_tarin_cheek_and_muzzle'
elif facial_reblock:
    entry_point = 'plan_c140_reblock_face'
elif surface_fairing:
    entry_point = 'plan_tarin_surface_fairing'
elif canthal_overlap:
    entry_point = 'plan_tarin_canthal_overlap'
elif optic_profile:
    entry_point = 'tarin_optic_profile_offset'
elif brow_transition:
    entry_point = 'plan_tarin_brow_transition'
elif eye_shape_warp:
    entry_point = 'tarin_eye_shape_offset'
elif lamella:
    entry_point = 'plan_tarin_lamella'
elif lacrimal_transition:
    entry_point = 'plan_c140_lacrimal_transition'
elif tapered_aperture:
    entry_point = 'plan_c140_tapered_aperture'
elif mandibular_turn:
    entry_point = 'plan_c140_mandibular_turn'
elif orbital_frame:
    entry_point = 'plan_c140_orbital_frame'
elif outer_orbit:
    entry_point = 'plan_c140_outer_orbit'
elif upper_orbit:
    entry_point = 'plan_c140_upper_orbit'
elif lower_orbit:
    entry_point = 'plan_c140_lower_orbit_flow'
elif bridge:
    entry_point = 'plan_c140_bridge_flanks'
elif contacting_lids:
    entry_point = 'plan_refined_contacting_lids'
elif muzzle:
    entry_point = 'plan_c140_muzzle_planes'
elif reseat:
    entry_point = 'plan_c140_reseat'
else:
    entry_point = 'plan_c140_midface' if midface else 'plan_c140_lid_form'
assert any(isinstance(n, ast.FunctionDef) and n.name == entry_point for n in parsed.body)
allowed_modules = {'math', 'mathutils', 'collections', 'collections.abc', 'statistics', 'bisect', 'heapq', 'itertools'}
if lacrimal_transition or lamella or canthal_overlap:
    allowed_modules.add('mathutils.bvhtree')
if balance_reblock:
    allowed_modules.update(('numbers', 'mathutils.kdtree'))
for node in ast.walk(parsed):
    if isinstance(node, ast.Import):
        assert all(item.name in allowed_modules for item in node.names)
    if isinstance(node, ast.ImportFrom):
        assert node.level == 0 and node.module in allowed_modules
    if isinstance(node, ast.Name):
        assert not node.id.startswith('__') and node.id not in {
            'bpy', 'eval', 'exec', 'open', 'getattr', 'setattr', 'globals', 'locals',
        }
    if isinstance(node, ast.Attribute):
        assert not node.attr.startswith('__')

def extract(filename, names):
    code = (directory.parent / filename).read_text()
    return '\n\n'.join(ast.get_source_segment(code, node) for node in ast.parse(code).body
                       if isinstance(node, ast.FunctionDef) and node.name in names)

working = Path(tempfile.mkdtemp(prefix='tarin-c140-orbital-rebuild-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=working, checkpoints=manager, rpc_timeout_sec=260,
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
             'BLENDER_MCP_RUNTIME_DIR': str(working / 'runtime'), 'BLENDER_MCP_AUTO_RESTORE': 'false',
             'BLENDER_MCP_MANAGE_EXTERNAL': 'false', 'BLENDER_RENDER_DEVICE': 'CPU',
             'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
try:
    result = executor.util(
        f'bpy.ops.wm.open_mainfile(filepath={str(scene_source)!r}, use_scripts=False, load_ui=False)\n'
        "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
        label='open_the_verified_C140_neutral_contact_foundation',
    )
    assert Path(result['opened']) == scene_source
    report = working / 'lid-trials.json'
    scopes = measurement['measurements']['registered_rails']
    atlas = {side: [[r['id'] for r in row['rails']] for row in rows] for side, rows in scopes.items()}
    prefix = executor._scene_expr() + '\n'.join(
        f'{k}={v!r}' for k, v in {
            'orbits': atlas, 'report_path': str(report),
            'render_dir': str(directory / ('native-muzzle-profile-renders' if profile_support else
                                           'native-muzzle-cheek-renders' if keep_nose else
                                           f'native-{region}-supported-renders' if retain_lower_lid else
                                           f'native-{region}-visual-renders' if reseat_visibility else f'native-{region}-renders')),
            'expected_mouth': foundation_used['reopened_geometry']['mouth_aperture'],
            'expected_body': foundation_used['reopened_geometry']['body_evaluated_geometry'],
            'save_path': str(trial_scene) if save_trial else '',
            'selected': selected,
            'midface': midface,
            'contacting_lids': contacting_lids,
            'tapered_aperture': tapered_aperture,
            'lacrimal_transition': lacrimal_transition,
            'lamella': lamella,
            'eye_shape_warp': eye_shape_warp,
            'brow_transition': brow_transition,
            'optic_profile': optic_profile,
            'canthal_overlap': canthal_overlap,
            'surface_fairing': surface_fairing,
            'expanded_fairing': expanded_fairing,
            'facial_reblock': facial_reblock,
            'fair_reblock': fair_reblock,
            'balance_reblock': balance_reblock,
            'fair_balanced': fair_balanced,
            'balanced_base': ({k: balanced_base[k] for k in ('offsets_world_um', 'setback_mm', 'native_diagnostics')}
                              if balanced_base else None),
            'expected_skin_finish': expected_skin_finish,
            'seated_contact_refit': seated_contact_refit,
            'assess_taper': assess_taper,
            'bridge_flanks': bridge,
            'expected_occlusion': bridge_trace,
            'lower_orbit_flow': lower_orbit,
            'expected_lower_orbit_sections': lower_sections,
            'upper_orbit_form': upper_orbit,
            'structural_orbital_frame': orbital_frame,
            'stabilize_orbital_frame': stabilize_frame,
            'mandibular_turn': mandibular_turn,
            'lid_junction_form': lid_junction,
            'expected_temple_uv': temple_uv,
            'outer_orbit_fan': outer_orbit,
            'outer_mirror_guide': outer_mirror,
            'outer_evaluated_donor': outer_evaluated_donor,
            'muzzle': muzzle,
            'reseat': reseat,
            'reseat_visibility': reseat_visibility,
            'retain_lower_lid': retain_lower_lid,
            'scalp_offsets': scalp_offsets,
            'expected_scalp': expected_scalp,
        }.items()
    ) + '\n'
    geometry = extract('c173-orbital-volume-design/blender_compound_revision.py',
                       {'measure_mesh', 'aperture', 'signed_clearance', 'project_contact'})
    benchmarks = extract('c173-tangent-stitch-repair/blender_repair.py',
                         {'oral_counts', 'orbital_sight', 'triangle_integrity', 'independent_overlaps'})
    snapshot = (directory / 'blender_verify_oral_foundation.py').read_text()
    if temple_source_trial or lid_junction or reblock_eye_source:
        meter = (directory / 'blender_c140_temple_uv.py').read_text()
        uv_function = next(ast.get_source_segment(meter, n) for n in ast.parse(meter).body
                           if isinstance(n, ast.FunctionDef) and n.name == 'temple_uv_snapshot')
        snapshot += '\n\n' + uv_function
    if facial_reblock or reblock_eye_source:
        body_script = (directory / 'blender_c140_orbital_rebuild.py').read_text()
        capture = next(ast.get_source_segment(body_script, n) for n in ast.parse(body_script).body
                       if isinstance(n, ast.FunctionDef) and n.name == 'skin_finish_snapshot')
        snapshot += '\n\n' + capture
    if bridge or lacrimal_transition:
        trace_source = (directory / 'blender_measure_c140_canthus.py').read_text()
        trace_function = next(ast.get_source_segment(trace_source, node) for node in ast.parse(trace_source).body
                              if isinstance(node, ast.FunctionDef) and node.name == 'trace_canthus_occlusion')
        snapshot += '\n\nfrom collections import Counter\n\n' + trace_function
    if lower_orbit:
        lower_source = (directory / 'blender_measure_c140_lower_orbit.py').read_text()
        lower_function = next(ast.get_source_segment(lower_source, node) for node in ast.parse(lower_source).body
                              if isinstance(node, ast.FunctionDef) and node.name == 'lower_orbit_sections')
        snapshot += '\n\n' + lower_function
    if resume_reblock:
        measurements = json.loads(resume_reblock.read_text())
        verified, = measurements['variants']
        assert verified['technical_pass'] and measurements['candidate_snapshot']['skin_finish']
        for field in ('label', 'checks', 'oral_aperture', 'aperture', 'globe_visibility', 'offsets_world_um',
                      'central_arc_deltas_mm', 'wet_rigid_contact_mm', 'optical_transform_proof',
                      'reblocked_regions', 'station_deltas_y_mm'):
            assert verified[field] == selected[field], field
        summary = {'source_restored': measurements['source_restored'], 'resumed_reopen': True}
    else:
        summary = executor.util(
            '\n\n'.join((prefix, geometry, benchmarks, snapshot, operation,
                         (directory / 'blender_c140_orbital_rebuild.py').read_text())),
            label='validate_the_connected_C140_eyelid_and_cheek_sculpt',
        )
        measurements = json.loads(report.read_text())
    assert summary['source_restored'] and measurements['source_restored']
    if balance_reblock and not save_trial:
        actual = measurements['variants'][0]
        for name in ('offsets_world_um', 'aperture', 'globe_visibility', 'oral_aperture', 'setback_mm'):
            assert actual[name] == balanced_base[name], name
    if assess_taper:
        for actual, recorded in zip(measurements['variants'], tried['measurements']['variants'], strict=True):
            for field in ('offsets_world_um', 'aperture', 'inner_to_outer_arc_heights_mm', 'wet_contact_depth_delta_mm'):
                assert actual[field] == recorded[field], (actual['label'], field)
    if save_trial:
        executor.util(
            f'bpy.ops.wm.open_mainfile(filepath={str(trial_scene)!r}, use_scripts=False, load_ui=False)\n'
            "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
            label='reopen_the_C140_lid_and_neutral_contact_scene',
        )
        check = '\n\n'.join((executor._scene_expr(), geometry, benchmarks, snapshot))
        snapshot_name = ('ear_foundation_snapshot' if muzzle or contacting_lids or lower_orbit or save_frame or save_reblock
                         else 'oral_foundation_snapshot')
        check += f'\nreopened={snapshot_name}(scene)\n'
        if save_frame or save_reblock:
            check += 'reopened["temple_uv"]=temple_uv_snapshot(scene)\n'
        if save_reblock:
            check += f'reopened["skin_finish"]=skin_finish_snapshot(scene, {expected_skin_finish!r})\n'
        check += 'print("__ORCH_JSON__:" + json.dumps(reopened))'
        details = executor.util(check, label='verify_the_saved_face_and_inherited_shape_keys')
        assert details == measurements['candidate_snapshot']
        assert len(details['shape_keys']) == (45 if contacting_lids or lower_orbit or save_frame or save_reblock else
                                            44 if muzzle else 42 if midface else 41)
        saved_inputs.update({'file': trial_scene.name, 'sha256': sha256(trial_scene.read_bytes()).hexdigest(),
                             'reopened_geometry': details})
    with output.open('x') as stream:
        json.dump({'source_checkpoint': checkpoint.checkpoint_id, 'source_sha256': checkpoint.sha256,
                   'editable_neutral_foundation_sha256': source_scene_record['sha256'],
                   'author_receipt_sha256': sha256(author_file.read_bytes()).hexdigest(),
                   'operation_sha256': sha256(operation.encode()).hexdigest(),
                   'model_author_session': reply['session_id'], 'measurements': measurements,
                   'saved_foundation': saved_inputs or None,
                   'previous_reseat_review_sha256': previous_reseat_review,
                   'previous_muzzle_review_sha256': previous_muzzle_review,
                   'cheek_review_sha256': cheek_review_sha256,
                   'previous_donor_validation_sha256': previous_donor,
                   'frame_recovery_validation_sha256': frame_recovery_sha256,
                   'cheek_witness_validation_sha256': cheek_witness_sha256,
                   'contact_witness_validation_sha256': contact_witness_sha256,
                   'taper_witness_validation_sha256': taper_witness_sha256,
                   'reblock_witness_validation_sha256': reblock_witness_sha256,
                   'initial_reblock_author_session': balanced_previous_author_session,
                   'balance_fairing_witness_sha256': balance_fairing_witness,
                   'expanded_fairing_witness_sha256': expanded_fairing_witness,
                   'resumed_reblock_measurements_sha256': sha256(resume_reblock.read_bytes()).hexdigest()
                   if resume_reblock else None,
                   'previous_visibility_validation_sha256': previous_visibility}, stream, indent=2)
        stream.write('\n')
    print(summary)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=working / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
