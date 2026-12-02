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
folder = Path(__file__).resolve().parent
base = folder.parent.parent
arguments = sys.argv[1:]
resume_refit = None
if arguments[:2] == ['--orbital-form-refit', '--recover-from'] and len(arguments) == 3:
    resume_refit = Path(arguments[2]).resolve()
    assert resume_refit.parent == Path(tempfile.gettempdir()) and resume_refit.name.startswith('tarin-c140-orbital-form-')
    arguments = arguments[:1]
lid_relief = arguments in (['--lid-relief'], ['--save-lid-relief'])
chin_study = arguments == ['--save-chin-collar-study']
chin_collar = arguments in (['--chin-collar'], ['--save-chin-collar']) or chin_study
collar_rim = arguments in (['--collar-rim'], ['--save-collar-rim'])
lip_refit = arguments in (['--lip-chin-refit'], ['--save-lip-chin-refit'])
lip_chin = arguments in (['--lip-chin'], ['--save-lip-chin']) or lip_refit
seam_outer = arguments in (['--seam-contact-outer'], ['--save-seam-contact-outer'])
seam_study = arguments == ['--save-seam-contact-study']
seam_contact = arguments in (['--seam-contact'], ['--save-seam-contact']) or seam_outer or seam_study
lower_mouth = lip_chin or seam_contact
midface_trace = arguments == ['--midface-surface-occlusion']
midface_refit = arguments in (['--midface-surface-refit'], ['--save-midface-surface-refit'])
cheek_sections = arguments in (['--cheek-sections'], ['--save-cheek-sections'])
midface_surface = (arguments in (['--midface-surface'], ['--save-midface-surface'])
                   or midface_trace or midface_refit or cheek_sections)
portrait_profile = arguments in (['--portrait-planes-profile'], ['--save-portrait-planes-profile'])
portrait = arguments in (['--portrait-planes'], ['--save-portrait-planes']) or portrait_profile
orbital_refit = arguments in (['--orbital-form-refit'], ['--save-orbital-form-refit'])
architecture_refit = arguments in (['--orbital-architecture-refit'], ['--save-orbital-architecture-refit'])
lid_sections_study = arguments == ['--save-lid-sections-study']
lid_sections = arguments in (['--lid-sections'], ['--save-lid-sections']) or lid_sections_study
orbital_architecture = (arguments in (['--orbital-architecture'], ['--save-orbital-architecture'])
                        or architecture_refit or lid_sections)
orbital_form = arguments in (['--orbital-form'], ['--save-orbital-form']) or orbital_refit or orbital_architecture
balanced_wrap = arguments in (['--lower-rim-wrap-balanced'], ['--save-lower-rim-wrap-balanced'])
faired_wrap = arguments in (['--lower-rim-wrap-faired'], ['--save-lower-rim-wrap-faired'])
lower_wrap = arguments in (['--lower-rim-wrap'], ['--save-lower-rim-wrap']) or balanced_wrap or faired_wrap
ocular_trial = lid_relief or lower_wrap or orbital_form
feature = ('cheek-sections' if cheek_sections else 'midface-surface' if midface_surface else
           'seam-contact' if seam_contact else 'lip-chin' if lip_chin else
           'collar-rim' if collar_rim else 'chin-collar' if chin_collar else 'portrait-planes' if portrait else
           'lid-sections' if lid_sections else 'orbital-architecture' if orbital_architecture else
           'orbital-form' if orbital_form else 'lower-rim-wrap' if lower_wrap
           else 'lid-relief' if lid_relief else 'nasal-planes')
latest_face = lower_wrap or orbital_form or portrait or chin_collar or collar_rim
newer_checkpoint = orbital_architecture or lower_mouth or midface_surface
proof = folder / ('saved-c140-collar-rim-validation.json' if newer_checkpoint else
                  'study-c140-chin-collar-validation.json' if collar_rim else
                  'saved-c140-lid-relief-validation.json' if latest_face else 'saved-c140-iris-edge-validation.json')
atlas = folder / ('c140-collar-rim-midface-surface.json' if midface_surface else
                  'c140-collar-rim-mouth-seam.json' if seam_contact else
                  'c140-collar-rim-mouth-topology.json' if lip_chin else
                  'c140-collar-rim-orbital-visibility.json' if orbital_architecture else
                  'c140-chin-collar-study-rim-atlas.json' if collar_rim else
                  'c140-lid-relief-chin-collar-atlas.json' if chin_collar else
                  'c140-lid-relief-portrait-plane-atlas.json' if portrait else
                  'c140-lid-relief-rim-visibility-atlas.json' if latest_face else
                  'c140-iris-edge-lid-surface-atlas.json' if lid_relief else 'c140-iris-edge-nasal-planes-atlas.json')
gate = folder / ('formal-collar-rim-review' if newer_checkpoint else
                 'formal-lid-relief-review' if latest_face else 'formal-iris-edge-review') / 'face-gate-report.json'
rim_summary = folder / 'c140-lid-relief-rim-visibility-summary.json'
verify_gaze = arguments in (['--verify-gaze'], ['--save-verified-gaze'])
retain_gaze = arguments in (['--retain-gaze'], ['--save-retain-gaze']) or verify_gaze
save = arguments in (['--save-selected'], ['--save-retain-gaze'], ['--save-verified-gaze'],
                     ['--save-lid-relief'], ['--save-lower-rim-wrap'], ['--save-lower-rim-wrap-balanced'],
                     ['--save-lower-rim-wrap-faired'], ['--save-orbital-form'], ['--save-orbital-form-refit'],
                     ['--save-portrait-planes'], ['--save-portrait-planes-profile'],
                     ['--save-chin-collar'], ['--save-chin-collar-study'], ['--save-collar-rim'],
                     ['--save-orbital-architecture'], ['--save-orbital-architecture-refit'],
                     ['--save-lid-sections'], ['--save-lid-sections-study'], ['--save-lip-chin'],
                     ['--save-lip-chin-refit'], ['--save-seam-contact'], ['--save-seam-contact-outer'],
                     ['--save-seam-contact-study'], ['--save-midface-surface'], ['--save-midface-surface-refit'],
                     ['--save-cheek-sections'])
trace_gaze = arguments == ['--trace-gaze']
assert not arguments or save or trace_gaze or retain_gaze or ocular_trial or portrait or chin_collar or collar_rim or lower_mouth or midface_surface
author_name = ('native-c140-nasal-planes-retain-gaze' if retain_gaze else
               'native-c140-midface-surface-refit' if midface_refit else
               'native-c140-lip-chin-refit' if lip_refit else
               'native-c140-seam-contact-outer' if seam_outer else
               'native-c140-orbital-architecture-refit' if architecture_refit else
               'native-c140-lower-rim-wrap-faired' if faired_wrap else f'native-c140-{feature}')
trial_name = ('native-c140-portrait-planes-profile' if portrait_profile else
              'native-c140-orbital-form-refit' if orbital_refit else
              'native-c140-lower-rim-wrap-balanced' if balanced_wrap else
              'native-c140-nasal-planes-verified-gaze' if verify_gaze else author_name)
author_path = folder / f'{author_name}-response.json'
study_path = folder / f'{trial_name}-validation.json'
review_name = 'native-c140-collar-rim-confirmation' if collar_rim else trial_name
review_path = folder / f'{review_name}-blind-review/independent-review.json'
suffix = '_study' if chin_study or seam_study or lid_sections_study else ''
saved_path = folder / f'Tarin_Vey_C140_{feature.replace("-", "_")}{suffix}.blend'
report_path = (folder / 'study-c140-lid-sections-validation.json' if lid_sections_study else
               folder / 'study-c140-chin-collar-validation.json' if chin_study else
               folder / 'study-c140-seam-contact-validation.json' if seam_study else
               folder / 'c140-midface-surface-occlusion-atlas.json' if midface_trace else
               folder / f'saved-c140-{feature}-validation.json' if save else
               folder / 'c140-nasal-far-gaze-ray-attribution.json' if trace_gaze else study_path)
assert not report_path.exists()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def code_parts(file, names):
    text = (folder / file).read_text()
    nodes = ast.parse(text).body
    parts = [ast.get_source_segment(text, n) for n in nodes
             if (isinstance(n, ast.FunctionDef) and n.name in names)
             or (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in n.targets))]
    assert len(parts) == len(names)
    return parts


def lid_profile(row):
    return {
        'native_column': row['native_column'], 'axis_xz': row['axis_xz'],
        'rails': {int(r): [v['outward_mm'], v['anterior_mm'], v['signed_clearance_mm']]
                  for r, v in row['rails'].items()},
        'ray_depth': [row['rim_xyz_mm'][1] - ray['skin_depth_mm'] for ray in row['projected_samples']
                      if ray['outward_mm'] in (1., 2., 3., 4., 5., 6., 7.)],
    }


def rim_blockers(arcs):
    result = {}
    for side, rows in arcs.items():
        registry = {v['id']: (int(c), int(r)) for c, row in rows.items() for r,v in row['native_vertices'].items()}
        result[side] = {}
        for c in (*range(38, 64), *range(4)):
            for view in ('near_quarter', 'side'):
                for polygon in rows[str(c)]['views'][view]['blocking_polygons'].values():
                    for i in polygon:
                        if i in registry:
                            col, rail = registry[i]
                            counts = result[side].setdefault(col, {})
                            counts[rail] = counts.get(rail, 0) + 1
    return result


before = read(proof)['saved_foundation']
source = folder / before['file']
author = read(author_path)
source_hash = digest(source)
measurements = read(atlas)
assert source_hash == before['sha256'] == author['source_sha256']
assert source_hash == measurements['source_sha256' if ocular_trial else 'candidate_sha256']
assert author['source_file'] == source.name and not author['failure']
inputs = [proof, atlas, gate, base / 'design-spec.md']
if midface_surface:
    assert source_hash == read(gate)['candidate_sha256'] and not read(gate)['face_gate_passed']
    assert measurements['source_reopen_sha256'] == digest(proof) and measurements['review_sha256'] == digest(gate)
    if cheek_sections:
        earlier_cheek_trial = folder / 'native-c140-midface-surface-refit-validation.json'
        earlier_cheek_review = folder / 'native-c140-midface-surface-refit-blind-review/independent-review.json'
        prior_cheek = read(earlier_cheek_trial)
        assert prior_cheek['source_sha256'] == source_hash
        assert read(earlier_cheek_review)['validation_sha256'] == digest(earlier_cheek_trial)
        inputs.extend((earlier_cheek_trial, earlier_cheek_review))
    else:
        inputs.extend((gate.parent / 'renders/evidence.json',
                       folder / 'native-c140-nasal-planes-verified-gaze-blind-review/independent-review.json',
                       folder / 'native-c140-portrait-planes-profile-blind-review/independent-review.json'))
    if midface_trace:
        initial_midface = read(study_path)
        assert initial_midface['source_sha256'] == source_hash
        assert initial_midface['author_receipt_sha256'] == digest(author_path)
    if midface_refit:
        initial_midface_author = folder / 'native-c140-midface-surface-response.json'
        initial_midface_trial = folder / 'native-c140-midface-surface-validation.json'
        midface_occlusion = folder / 'c140-midface-surface-occlusion-atlas.json'
        inputs.extend((initial_midface_author, initial_midface_trial, midface_occlusion))
        initial_midface = read(initial_midface_trial)
        assert initial_midface['source_sha256'] == read(midface_occlusion)['source_sha256'] == source_hash
        assert initial_midface['author_receipt_sha256'] == digest(initial_midface_author)
        assert read(midface_occlusion)['initial_midface_validation_sha256'] == digest(initial_midface_trial)
if seam_contact:
    baseline_trial = folder / 'native-c140-lip-chin-refit-validation.json'
    seam_review = folder / 'native-c140-lip-chin-refit-blind-review/independent-review.json'
    assert read(gate)['candidate_sha256'] == read(baseline_trial)['source_sha256'] == source_hash
    assert not read(gate)['face_gate_passed'] and measurements['source_reopen_sha256'] == digest(proof)
    assert measurements['review_sha256'] == digest(seam_review)
    assert read(seam_review)['validation_sha256'] == digest(baseline_trial)
    inputs.extend((seam_review, baseline_trial))
    if seam_outer:
        initial_seam_author = folder / 'native-c140-seam-contact-response.json'
        initial_seam_trial = folder / 'native-c140-seam-contact-validation.json'
        initial_seam_review = folder / 'native-c140-seam-contact-blind-review/independent-review.json'
        seam_pixels = folder / 'c140-collar-rim-seam-render-attribution.json'
        seam_topology = folder / 'c140-collar-rim-mouth-topology.json'
        inputs.extend((initial_seam_author, initial_seam_trial, initial_seam_review, seam_pixels, seam_topology))
        inner_trial = read(initial_seam_trial)
        assert inner_trial['author_receipt_sha256'] == digest(initial_seam_author)
        assert inner_trial['source_sha256'] == read(seam_pixels)['candidate_sha256'] == source_hash
        assert read(seam_pixels)['validation_sha256'] == read(initial_seam_review)['validation_sha256'] == digest(initial_seam_trial)
if lip_chin:
    baseline_trial = folder / 'native-c140-collar-rim-validation.json'
    assert digest(baseline_trial) == before['comparison_validation_sha256']
    assert source_hash == read(gate)['candidate_sha256'] and not read(gate)['face_gate_passed']
    assert measurements['source_reopen_sha256'] == digest(proof)
    inputs.extend((gate.parent / 'renders/evidence.json', baseline_trial,
                   folder / 'native-c140-lip-structure-contact-corrected-blind-review/independent-review.json'))
    if lip_refit:
        initial_lip_author = folder / 'native-c140-lip-chin-response.json'
        initial_lip_trial = folder / 'native-c140-lip-chin-validation.json'
        initial_lip_review = folder / 'native-c140-lip-chin-blind-review/independent-review.json'
        inputs.extend((initial_lip_author, initial_lip_trial, initial_lip_review))
        initial_lip = read(initial_lip_trial)
        assert initial_lip['author_receipt_sha256'] == digest(initial_lip_author)
        assert initial_lip['source_sha256'] == source_hash
        assert read(initial_lip_review)['validation_sha256'] == digest(initial_lip_trial)
if collar_rim:
    lower_trial = folder / 'native-c140-chin-collar-validation.json'
    lower_review = folder / 'native-c140-chin-collar-blind-review/independent-review.json'
    working_face_proof = folder / 'saved-c140-lid-relief-validation.json'
    working = read(working_face_proof)['saved_foundation']
    assert before['diagnostic_only'] and digest(lower_trial) == before['comparison_validation_sha256']
    assert read(lower_trial)['source_sha256'] == working['sha256'] == read(proof)['source_sha256']
    assert digest(lower_review) == before['review_sha256']
    assert measurements['source_reopen_sha256'] == digest(proof) and measurements['review_sha256'] == digest(gate)
    inputs = [proof, atlas, lower_trial, lower_review, working_face_proof, base / 'design-spec.md']
if lid_relief:
    inputs.append(gate.parent / 'renders/evidence.json')
if lower_wrap:
    inputs.extend((rim_summary, folder / 'native-c140-lid-relief-validation.json'))
if orbital_architecture:
    assert source_hash == read(gate)['candidate_sha256'] and not read(gate)['face_gate_passed']
    assert digest(gate) == measurements['formal_face_gate_sha256']
    if lid_sections:
        prior_sections_file = folder / 'native-c140-orbital-architecture-refit-validation.json'
        prior_sections_review = folder / 'native-c140-orbital-architecture-refit-blind-review/independent-review.json'
        prior_sections = read(prior_sections_file)
        assert prior_sections['source_sha256'] == source_hash
        assert read(prior_sections_review)['validation_sha256'] == digest(prior_sections_file)
        inputs.extend((prior_sections_file, prior_sections_review))
    else:
        inputs.extend((gate.parent / 'renders/evidence.json',
                       folder / 'native-c140-lower-rim-wrap-faired-blind-review/independent-review.json'))
    if architecture_refit:
        original_author = folder / 'native-c140-orbital-architecture-response.json'
        original_trial = folder / 'native-c140-orbital-architecture-validation.json'
        inputs.extend((original_author, original_trial))
        initial_architecture = read(original_trial)
        assert initial_architecture['source_sha256'] == source_hash
        assert initial_architecture['author_receipt_sha256'] == digest(original_author)
        assert initial_architecture['model_author_session'] != author['response']['session_id']
elif orbital_form:
    inputs.extend((folder / 'native-c140-lid-surface-validation.json',
                   folder / 'native-c140-lid-surface-blind-review/independent-review.json'))
if portrait:
    inputs.extend((gate.parent / 'renders/evidence.json',
                   folder / 'native-c140-orbital-form-refit-blind-review/independent-review.json',
                   folder / 'native-c140-malar-jaw-blind-review/independent-review.json'))
if chin_collar:
    inputs.extend((gate.parent / 'renders/evidence.json',
                   folder / 'native-c140-portrait-planes-profile-blind-review/independent-review.json'))
if faired_wrap:
    earlier = folder / 'native-c140-lower-rim-wrap-balanced-validation.json'
    earlier_review = folder / 'native-c140-lower-rim-wrap-balanced-blind-review/independent-review.json'
    inputs.extend((earlier, earlier_review))
    earlier_trials = read(earlier)
    reference, = (v for v in earlier_trials['study']['variants'] if v['label'] == 'wrap_74')
    assert earlier_trials['source_sha256'] == source_hash and reference['technical_pass']
if retain_gaze:
    inputs.extend(folder / p for p in ('native-c140-nasal-planes-validation.json',
                                       'c140-nasal-far-gaze-ray-attribution.json',
                                       'native-c140-nasal-planes-response.json'))
assert author['inputs'] == {str(p.relative_to(base)): digest(p) for p in inputs}
assert all(digest(root / p) == expected for p, expected in author['images'].items())
if portrait_profile:
    original_portrait = folder / 'native-c140-portrait-planes-validation.json'
    original = read(original_portrait)
    assert original['source_sha256'] == source_hash and original['author_receipt_sha256'] == digest(author_path)
    assert all([k for k,v in trial['checks'].items() if not v] == ['preserved_readable_iris']
               for trial in original['study']['variants'][1:])
if orbital_refit:
    form_study = folder / 'native-c140-orbital-form-validation.json'
    initial_form = read(form_study)
    assert initial_form['source_sha256'] == source_hash and initial_form['author_receipt_sha256'] == digest(author_path)
    assert all([k for k,value in v['checks'].items() if not value] == ['same_iris_coverage_and_aperture_read']
               for v in initial_form['study']['variants'][1:])
if balanced_wrap:
    initial_trial = folder / 'native-c140-lower-rim-wrap-validation.json'
    original = read(initial_trial)
    rejected, = (v for v in original['study']['variants'] if v['label'] == 'wrap')
    assert original['source_sha256'] == source_hash and original['author_receipt_sha256'] == digest(author_path)
    assert [k for k,v in rejected['checks'].items() if not v] == ['no_new_overlaps_folds_or_globe_contacts']
model = 'openai/gpt-6.2-sol'
response = author['response']
assert response['effective_model_id'] == model + '#medium'
assert set(response['native_skills_loaded']) == {
    'character-artist','stylized-style','sculpting','cloth-sim' if chin_collar or collar_rim else 'retopology',
}
operation = _extract_json(response['text'])['operation_code']
supplied_operation_sha256 = sha256(operation.encode()).hexdigest()
if midface_refit:
    # This runner always passes profile records as dictionaries.
    generic_record_read = (
        "        if hasattr(w, 'get'):\n"
        "            xyz = w.get('xyz_mm')\n"
        "            edge = w.get('edge', w.get('edge_ids', w.get('native_edge')))\n"
        "        else:\n"
        "            xyz = getattr(w, 'xyz_mm', None)\n"
        "            edge = getattr(w, 'edge', getattr(w, 'edge_ids', None))"
    )
    assert operation.count(generic_record_read) == 1
    operation = operation.replace(generic_record_read, "        xyz, edge = w['xyz_mm'], w['edge']")
if architecture_refit:
    # The registered mesh omits three R0 sites, so their indexed quads do not exist.
    for original, available in (
        ('for r, i in enumerate(col[:10])}', 'for r, i in enumerate(col[:10]) if i is not None}'),
        ('                    u,v,w = (src[k] for k in tt)',
         '                    if any(k not in src for k in tt):\n                        continue\n'
         '                    u,v,w = (src[k] for k in tt)'),
    ):
        assert operation.count(original) == 1
        operation = operation.replace(original, available)
tree = ast.parse(operation)
planner = ('refine' if seam_outer else 'refit' if architecture_refit or lip_refit or midface_refit else 'plan'
           ) + f'_tarin_{feature.replace("-", "_")}'
assert any(isinstance(n, ast.FunctionDef) and n.name == planner for n in tree.body)
planner_modules = {'math', 'mathutils'}
if faired_wrap or seam_outer:
    planner_modules.add('mathutils.bvhtree')
if cheek_sections:
    planner_modules.add('mathutils.kdtree')
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        assert all(k.name in planner_modules for k in node.names)
    if isinstance(node, ast.ImportFrom):
        assert node.level == 0 and node.module in planner_modules
    if isinstance(node, ast.Name):
        assert not node.id.startswith('__') and node.id not in {
            'bpy', 'open', 'eval', 'exec', 'getattr', 'setattr', 'globals', 'locals',
        }
    if isinstance(node, ast.Attribute):
        assert not node.attr.startswith('__')

selection = {}
if save:
    study = read(study_path)
    compared = read(review_path)
    verdict = _extract_json(compared['response']['text'])
    assert not compared['failure'] and compared['validation_sha256'] == digest(study_path)
    assert compared['source_sha256'] == source_hash
    assert compared['response']['session_id'] != response['session_id']
    if architecture_refit:
        assert compared['response']['session_id'] != initial_architecture['model_author_session']
    if lip_refit:
        assert compared['response']['session_id'] != initial_lip['model_author_session']
    if seam_outer:
        assert compared['response']['session_id'] != inner_trial['model_author_session']
    if midface_refit:
        assert compared['response']['session_id'] != initial_midface['model_author_session']
    if seam_study:
        assert verdict['visual_tie'] is True and verdict['preferred_candidate'] is None
        chosen = 'paired'
        panel, = (p for p, label in compared['panels'].items() if label == chosen)
    elif lid_sections_study:
        assert verdict['visual_tie'] is True and verdict['preferred_candidate'] is None
        chosen = 'crease'
        panel, = (p for p, label in compared['panels'].items() if label == chosen)
    else:
        panel = verdict['preferred_candidate']
        chosen = compared['panels'][panel]
        assert verdict['visual_tie'] is False and chosen != 'source'
    if collar_rim:
        assert chosen == 'fair' and set(compared['panels'].values()) == {'fair', 'study', 'source'}
        rim_comparison_path = folder / f'{trial_name}-blind-review/independent-review.json'
        rim_comparison = read(rim_comparison_path)
        attribution_path = folder / f'{trial_name}-attribution-blind-review/independent-review.json'
        attribution = read(attribution_path)
        assert not rim_comparison['failure'] and rim_comparison['validation_sha256'] == digest(study_path)
        assert not attribution['failure'] and attribution['validation_sha256'] == digest(study_path)
        attribution_verdict = _extract_json(attribution['response']['text'])
        assert attribution_verdict['visual_tie'] is False
        assert attribution['panels'][attribution_verdict['preferred_candidate']] == chosen
        assert attribution_verdict['new_or_worsened_defects'] == []
        assert set(attribution_verdict['profile_front_return_by_panel']) == set(attribution['panels'])
        assert len({response['session_id'], read(proof)['model_author_session'],
                    rim_comparison['response']['session_id'], compared['response']['session_id'],
                    attribution['response']['session_id']}) == 5
    elif not chin_study:
        regressions = verdict['visible_regressions_by_candidate']
        if (lower_mouth or midface_surface) and isinstance(regressions, list):
            regressions = {row['panel']: row['regressions'] for row in regressions}
        assert regressions[panel] == []
    selection = next(row for row in study['study']['variants'] if row['label'] == chosen)
    assert selection['technical_pass'] and not saved_path.exists()
    if seam_study:
        original, = (row for row in study['study']['variants'] if row['label'] == 'source')
        assert all(measure['gap_samples'] <= .55 * original['seam'][view]['gap_samples']
                   for view, measure in selection['seam'].items())
    if lid_sections_study:
        reference, = (row for row in study['study']['variants'] if row['label'] == 'source')
        assert selection['checks']['unchanged_aperture_projection']
        assert selection['checks']['same_topology_and_protected_wet_margins']
        for side in ('L', 'R'):
            prior_rim = reference['witnesses']['dry_band_visibility'][side]['lower']['near_quarter']
            study_rim = selection['witnesses']['dry_band_visibility'][side]['lower']['near_quarter']
            assert study_rim['visible_samples'] > prior_rim['visible_samples']

temporary = Path(tempfile.mkdtemp(prefix=f'tarin-c140-{feature}-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
runtime = temporary / 'runtime'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=temporary, rpc_timeout_sec=420,
    checkpoints=CheckpointManager(base / 'production-02'),
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port), 'BLENDER_MCP_RUNTIME_DIR': str(runtime),
             'BLENDER_MCP_AUTO_RESTORE': 'false', 'BLENDER_MCP_MANAGE_EXTERNAL': 'false',
             'BLENDER_RENDER_DEVICE': 'CPU', 'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
try:
    def open_scene(path):
        result = executor.util(
            f'bpy.ops.wm.open_mainfile(filepath={str(path)!r}, use_scripts=False, load_ui=False)\n'
            "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
            label=f'open_the_exact_{feature.replace("-", "_")}_checkpoint',
        )
        assert Path(result['opened']) == path

    open_scene(source)
    geometry = before['reopened_geometry']
    raw = temporary / f'{feature}.json'
    config = {
        'expected_geometry': geometry, 'expected_skin': geometry['skin_finish'], 'expected_uv': geometry['temple_uv'],
        'expected_optics': before['optics'], 'original_mesh_names': set(geometry['other_meshes']),
        'orbits': before['orbital_rows_after_patch'], 'report_path': str(raw),
        'render_dir': str(folder / f'{trial_name}-renders'), 'selection': selection,
        'save_path': str(saved_path) if save else '', 'trace_gaze': trace_gaze, 'verify_gaze': verify_gaze,
        'lower_wrap': lower_wrap, 'balanced_wrap': balanced_wrap, 'faired_wrap': faired_wrap,
        'orbital_form': orbital_form, 'orbital_refit': orbital_refit, 'orbital_architecture': orbital_architecture,
        'architecture_refit': architecture_refit, 'lid_sections': lid_sections,
    }
    if architecture_refit:
        config['prior_architecture_offsets'] = {
            row['label']: {int(i): [value * .001 for value in move] for i, move in row['offsets_mm'].items()}
            for row in initial_architecture['study']['variants'] if row['label'] != 'source'
        }
    if lid_sections:
        source_row, = (row for row in prior_sections['study']['variants'] if row['label'] == 'source')
        assert source_row['technical_pass']
        assert all(digest(Path(row['path'])) == row['sha256'] for row in source_row['renders'])
        config['verified_source_renders'] = source_row['renders']
    if lid_relief:
        config['profiles'] = {
            side: {int(c): lid_profile(row) for c, row in cols.items()}
            for side, cols in measurements['measurements']['profiles'].items()
        }
    if lower_wrap:
        config['blocked'] = rim_blockers(measurements['measurements']['eyelid_strip'])
        config['expected_rim_baseline'] = read(rim_summary)['arcs']
    if faired_wrap:
        config['prior_offsets'] = {int(i): tuple(q*.001 for q in v) for i,v in reference['offsets_mm'].items()}
    if portrait:
        config['oral_landmarks'] = {int(i): q for i,q in measurements['measurements']['oral_contact'].items()}
        config['expected_witnesses'] = measurements['measurements']['witnesses']
        config['portrait_profile'] = portrait_profile
    if chin_collar:
        config['expected_chin_gap_mm'] = measurements['measurements']['garments']['SM_Collar_Stand']['nearest_chin_distance_mm']
    if collar_rim:
        m = measurements['measurements']
        prior_variants = {v['label']:v for v in read(lower_trial)['study']['variants']}
        config.update({
            'expected_stand': before['collar_editability'],
            'expected_study_clearance': prior_variants['full']['witnesses']['chin_collar_gap_mm'],
            'controls': {int(i): row for i,row in m['native_controls'].items()},
            'top_rim': m['base_and_top_rim']['upper'],
            'top_angles': {int(i): theta for i,theta in m['top_rim_angle_degrees'].items()},
        })
    if lip_chin:
        mouth = measurements['measurements']
        config.update({'mouth_patch': {int(i): row for i, row in mouth['patch'].items()},
                       'mouth_seal': mouth['protected_contact_vertices'],
                       'expected_return_slope': mouth['steepest_sagittal_steps']['lower_return_mm']['slope_abs_mm_per_mm'],
                       'lip_refit': lip_refit})
        if lip_refit:
            flow, = (row for row in initial_lip['study']['variants'] if row['label'] == 'flow')
            assert flow['technical_pass']
            config['previous_lip_offsets'] = {int(i): [v * .001 for v in move] for i, move in flow['moves_mm'].items()}
            config['upper_lip_front_mm'] = {
                float(z): row['xyz_mm'][1] for z, row in mouth['sagittal_envelope_by_z_mm'].items()
                if 1582.5 <= float(z) <= 1598
            }
    if seam_contact:
        config['seam_outer'] = seam_outer
        config['seam_witness_points'] = {
            int(i): xyz for i, xyz in measurements['measurements']['witness_vertices_mm'].items()
        }
        if seam_outer:
            paired, = (row for row in inner_trial['study']['variants'] if row['label'] == 'paired')
            assert paired['technical_pass']
            config['verified_inner_seam_offsets'] = {
                int(i): [value * .001 for value in move] for i, move in paired['verified_offsets_mm'].items()
            }
    if midface_surface:
        surface_atlas = measurements['measurements']
        config['measured_midface_vertices'] = {int(i): row for i, row in surface_atlas['native_vertices'].items()}
        config['measured_nasal_profile'] = surface_atlas['nasal_sagittal_profile_by_z_mm']
        config['midface_trace'] = midface_trace
        config['midface_refit'] = midface_refit
        config['cheek_sections'] = cheek_sections
        if cheek_sections:
            source_row, = (row for row in prior_cheek['study']['variants'] if row['label'] == 'source')
            assert source_row['technical_pass']
            assert all(digest(Path(row['path'])) == row['sha256'] for row in source_row['renders'])
            config['verified_source_renders'] = source_row['renders']
        if midface_refit:
            prior = {row['label']: row for row in initial_midface['study']['variants']}
            config['previous_midface_offsets'] = {
                label: {int(i): [value * .001 for value in vec] for i, vec in prior[original]['moves_mm'].items()}
                for label, original in (('low_sweep', 'sweep'), ('balanced_profile', 'sculpted'))
            }
    prefix = executor._scene_expr() + '\n'.join(f'{k}={v!r}' for k,v in config.items())
    snapshots = (folder / 'blender_verify_oral_foundation.py').read_text()
    shared = [
        *code_parts('blender_c140_iris_edge.py', ('candidate_receipt',)),
        *code_parts('blender_c140_joined_lid_fit.py', ('local_eye_snapshot', 'triangle_texture_coordinates',
                                                     'connected_samples', 'sight')),
        *code_parts('blender_c140_temple_uv.py', ('temple_uv_snapshot',)),
        *code_parts('blender_c140_orbital_rebuild.py', ('skin_finish_snapshot', 'component_pairs')),
        *code_parts('blender_c140_lower_lid_loft.py', ('geometrical_overlap',)),
        *code_parts('blender_c140_malar_nasal_muzzle.py', ('normal_alignment', 'render_views')),
        *code_parts('../c173-orbital-volume-design/blender_compound_revision.py', ('measure_mesh',)),
        *code_parts('../c173-tangent-stitch-repair/blender_repair.py', ('oral_counts',)),
    ]
    if midface_surface:
        shared.extend(code_parts('blender_measure_c140_midface_surface.py', ('MIDFACE_CAMERAS', 'midface_profile')))
        shared.extend(code_parts('blender_c140_chin_collar.py', ('build_shape',)))
        shared.extend(code_parts('blender_c140_lid_finish.py', ('render_finish',)))
    elif lower_mouth:
        if seam_contact:
            shared.extend(code_parts('blender_measure_c140_mouth_seam.py', ('trace_mouth_seam', 'ray_witness')))
            if seam_outer:
                shared.extend(code_parts('blender_c140_lip_structure.py', ('wide_contact_scan',)))
        else:
            shared.extend(code_parts('blender_measure_c140_mouth_topology.py', ('cross_at_height', 'millimetres')))
            shared.extend(code_parts('blender_c140_lip_structure.py', ('wide_contact_scan',)))
        shared.extend(code_parts('blender_measure_c140_lip_structure.py', ('MOUTH_DETAIL_CAMERAS',)))
        shared.extend(code_parts('blender_c140_chin_collar.py', ('build_shape',)))
        shared.extend(code_parts('blender_c140_lid_finish.py', ('render_finish',)))
    elif chin_collar or collar_rim:
        shared.extend(code_parts('blender_measure_c140_chin_collar.py', ('profile_depths','projected_clearance')))
        shared.extend(code_parts('blender_measure_c140_lip_structure.py', ('MOUTH_DETAIL_CAMERAS',)))
        shared.extend(code_parts('blender_c140_lid_finish.py', ('render_finish',)))
        if collar_rim:
            shared.extend(code_parts('blender_measure_c140_collar_rim.py', ('project_rim',)))
            shared.extend(code_parts('blender_c140_chin_collar.py', (
                'chin_world_samples','build_shape','collar_controls','collar_receipt','show_lower_face',
            )))
    elif portrait:
        shared.extend(code_parts('blender_measure_c140_malar_jaw.py', ('MALAR_JAW_CAMERAS',)))
        shared.extend(code_parts('blender_measure_c140_lip_structure.py', ('MOUTH_DETAIL_CAMERAS',)))
        shared.extend(code_parts('blender_measure_c140_portrait_planes.py', ('portrait_witnesses',)))
        shared.extend(code_parts('blender_c140_lid_finish.py', ('render_finish',)))
        shared.extend(code_parts('../c173-orbital-volume-design/blender_compound_revision.py', ('signed_clearance',)))
    elif ocular_trial:
        shared.extend(code_parts('blender_measure_c140_lid_turn.py', ('LID_TURN_DETAIL_CAMERAS',)))
        shared.extend(code_parts('blender_c140_lid_turn.py', ('render_lid_turn', 'lid_visibility')))
        shared.extend(code_parts('../c173-orbital-volume-design/blender_compound_revision.py', ('signed_clearance',)))
        if lower_wrap or orbital_architecture:
            shared.extend(code_parts('blender_measure_c140_rim_visibility.py',
                                     ('camera_surface_visibility', 'project_width', 'measure_rim_visibility')))
        if orbital_form:
            shared.extend(code_parts('blender_c140_joined_lid_fit.py', ('fit_contact', 'signed_globe')))
    else:
        shared.extend(code_parts('blender_measure_c140_nasal_planes.py', ('nasal_focus',)))
    script_name = ('blender_c140_midface_surface.py' if midface_surface else
                   'blender_c140_seam_contact.py' if seam_contact else
                   'blender_c140_lip_chin.py' if lip_chin else 'blender_c140_collar_rim.py' if collar_rim else
                   'blender_c140_chin_collar.py' if chin_collar else
                   'blender_c140_portrait_planes.py' if portrait else
                   'blender_c140_lid_relief.py' if ocular_trial else 'blender_c140_nasal_planes.py')
    script = (folder / script_name).read_text()
    if orbital_form or portrait or chin_collar or collar_rim or lower_mouth or midface_surface:
        study = {'source_restored': True, 'candidate_snapshot': None, 'variants': []}
        labels = ('source', 'taper_56', 'alert_48', 'taper') if orbital_refit else ('source', 'taper', 'alert')
        if orbital_architecture:
            labels = ('source', 'cradle', 'canthus')
        if lid_sections:
            labels = ('source', 'broad', 'crease')
        if lip_chin:
            labels = ('source', 'return', 'balanced') if lip_refit else ('source', 'flow', 'sculpted')
        if seam_contact:
            labels = ('source', 'soft_wall', 'rounded_wall') if seam_outer else ('source', 'focal', 'paired')
        if midface_surface:
            if cheek_sections:
                labels = ('source', 'loft', 'plane')
            elif midface_refit:
                labels = ('source', 'low_sweep', 'balanced_profile')
            else:
                labels = ('sweep', 'sculpted') if midface_trace else ('source', 'sweep', 'sculpted')
        if portrait or chin_collar:
            labels = ('source', 'moderate', 'full')
        if collar_rim:
            labels = ('fair','broad')
            if not selection:
                for old, tag in (('source','source'), ('full','study')):
                    prior_row = prior_variants[old]
                    assert all(digest(Path(r['path'])) == r['sha256'] for r in prior_row['renders'])
                    study['variants'].append(prior_row | {'label':tag})
        for label in ((selection['label'],) if selection else labels):
            if midface_refit and label == 'source':
                source_row, = (row for row in initial_midface['study']['variants'] if row['label'] == 'source')
                assert all(digest(Path(row['path'])) == row['sha256'] for row in source_row['renders'])
                study['variants'].append(source_row)
                continue
            if seam_outer and label == 'source':
                source_row, = (row for row in inner_trial['study']['variants'] if row['label'] == 'source')
                assert all(digest(Path(row['path'])) == row['sha256'] for row in source_row['renders'])
                study['variants'].append(source_row)
                continue
            if lip_refit and label == 'source':
                source_row, = (row for row in initial_lip['study']['variants'] if row['label'] == 'source')
                assert all(digest(Path(row['path'])) == row['sha256'] for row in source_row['renders'])
                study['variants'].append(source_row)
                continue
            if architecture_refit and label == 'source':
                source_row, = (v for v in initial_architecture['study']['variants'] if v['label'] == 'source')
                assert source_row['technical_pass']
                assert all(digest(Path(row['path'])) == row['sha256'] for row in source_row['renders'])
                study['variants'].append(source_row)
                continue
            if portrait_profile and label == 'source':
                source_row, = (v for v in original['study']['variants'] if v['label'] == 'source')
                assert all(digest(Path(r['path'])) == r['sha256'] for r in source_row['renders'])
                study['variants'].append(source_row)
                continue
            if resume_refit and label in ('source','taper_56'):
                recovered = read(resume_refit / f'{label}.json')
                item, = recovered['variants']
                assert recovered['source_restored'] and item['technical_pass'] and item['label'] == label
                assert all(digest(Path(r['path'])) == r['sha256'] and Path(r['path']).stat().st_size == r['bytes']
                           for r in item['renders'])
                study['variants'].append(item)
                continue
            slot = f'form_label={label!r}\nreport_path={str(temporary / (label + ".json"))!r}'
            result = executor.util('\n\n'.join((prefix, slot, snapshots, *shared, operation, script)),
                                   label=f'sculpt_{feature.replace("-", "_")}_{label}')
            variant = read(temporary / (label + '.json'))
            assert result['source_restored'] and variant['source_restored'] and digest(source) == source_hash
            assert [v['label'] for v in variant['variants']] == [label]
            if midface_trace:
                previous, = (row for row in initial_midface['study']['variants'] if row['label'] == label)
                traced, = variant['variants']
                assert all(traced[key] == value for key, value in previous.items())
            if lip_chin and label == 'source':
                fair, = (row for row in read(baseline_trial)['study']['variants'] if row['label'] == 'fair')
                assert fair['technical_pass'] and all(digest(Path(r['path'])) == r['sha256'] for r in fair['renders'])
                variant['variants'][0]['renders'] = fair['renders']
            if seam_contact and label == 'source':
                retained, = (row for row in read(baseline_trial)['study']['variants'] if row['label'] == 'source')
                assert retained['technical_pass'] and all(digest(Path(r['path'])) == r['sha256'] for r in retained['renders'])
                variant['variants'][0]['renders'] += retained['renders']
            study['variants'].extend(variant['variants'])
            if selection:
                study['candidate_snapshot'] = variant['candidate_snapshot']
    else:
        result = executor.util('\n\n'.join((prefix, snapshots, *shared, operation, script)),
                               label=f'sculpt_measure_and_render_{feature.replace("-", "_")}_variants')
        study = read(raw)
        assert study['source_restored'] and result['source_restored'] and digest(source) == source_hash
    record = {
        'source_sha256': source_hash, 'source_validation_sha256': digest(proof), 'atlas_sha256': digest(atlas),
        'author_receipt_sha256': digest(author_path), 'operation_sha256': sha256(operation.encode()).hexdigest(),
        'model_author_session': response['session_id'], 'study': study,
    }
    if architecture_refit:
        record['initial_architecture_validation_sha256'] = digest(original_trial)
        record['initial_architecture_author_session'] = initial_architecture['model_author_session']
        record['supplied_refit_operation_sha256'] = supplied_operation_sha256
        record['host_operation_adjustment'] = 'Skip the three absent R0 vertex IDs and their nonexistent rail quads.'
    if lip_refit:
        record['initial_lip_validation_sha256'] = digest(initial_lip_trial)
        record['initial_lip_author_session'] = initial_lip['model_author_session']
    if seam_outer:
        record['inner_seam_validation_sha256'] = digest(initial_seam_trial)
        record['inner_seam_author_session'] = inner_trial['model_author_session']
        record['seam_pixel_attribution_sha256'] = digest(seam_pixels)
    if midface_trace:
        record['initial_midface_validation_sha256'] = digest(study_path)
    if midface_refit:
        record['initial_midface_validation_sha256'] = digest(initial_midface_trial)
        record['initial_midface_author_session'] = initial_midface['model_author_session']
        record['iris_ray_occlusion_sha256'] = digest(midface_occlusion)
        record['supplied_refit_operation_sha256'] = supplied_operation_sha256
        record['host_operation_adjustment'] = 'Read verified profile dictionaries directly instead of using attribute fallbacks.'
    if balanced_wrap:
        record['initial_trial_sha256'] = digest(initial_trial)
    if orbital_refit:
        record['initial_form_sha256'] = digest(form_study)
    if portrait_profile:
        record['initial_portrait_sha256'] = digest(original_portrait)
    if resume_refit:
        record['resumed_reports_sha256'] = {name: digest(resume_refit / name)
                                           for name in ('source.json','taper_56.json')}
    if save:
        open_scene(saved_path)
        reopened_script = ["eyes = {s: scene.objects['SM_Eye_Seated_' + s] for s in orbits}",
                           "receipt = candidate_receipt()"]
        if chin_collar or collar_rim or newer_checkpoint:
            reopened_script += code_parts('blender_c140_chin_collar.py', ('collar_receipt',))
            reopened_script.append("receipt['collar_editability'] = collar_receipt(scene.objects['SM_Collar_Stand'])")
        reopened_script.append("print('__ORCH_JSON__:' + json.dumps(receipt))")
        check = '\n\n'.join((prefix, 'from pathlib import Path', snapshots, *shared,
                             *reopened_script))
        reopened = executor.util(check, label=f'verify_reopened_{feature.replace("-", "_")}_and_preserved_optics')
        if newer_checkpoint:
            collar_after = reopened.pop('collar_editability')
            assert collar_after == before['collar_editability']
        assert reopened == study['candidate_snapshot']
        record['saved_foundation'] = {
            'file': saved_path.name, 'sha256': digest(saved_path),
            'reopened_geometry': reopened['geometry'], 'optics': reopened['optics'],
            'comparison_validation_sha256': digest(study_path), 'review_sha256': digest(review_path),
            'orbital_rows_after_patch': before['orbital_rows_after_patch'],
        }
        if chin_collar or collar_rim:
            record['saved_foundation']['collar_editability'] = reopened['collar_editability']
            record['saved_foundation']['diagnostic_only'] = chin_study
            record['saved_foundation']['visible_regressions'] = (
                attribution_verdict['new_or_worsened_defects'] if collar_rim
                else verdict['visible_regressions_by_candidate'][panel]
            )
        if collar_rim:
            record['saved_foundation']['working_ancestor_sha256'] = working['sha256']
            record['saved_foundation']['four_way_review_sha256'] = digest(rim_comparison_path)
            record['saved_foundation']['profile_attribution_review_sha256'] = digest(attribution_path)
        if newer_checkpoint:
            record['saved_foundation']['collar_editability'] = collar_after
        if seam_contact:
            record['saved_foundation']['diagnostic_only'] = seam_study
        if lid_sections:
            record['saved_foundation']['diagnostic_only'] = lid_sections_study
    with report_path.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print({'variants': {v['label']: v['technical_pass'] for v in study['variants']}, 'selected': bool(selection)})
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=runtime, blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
