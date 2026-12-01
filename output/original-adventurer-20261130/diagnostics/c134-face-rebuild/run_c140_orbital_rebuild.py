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
save_trial = sys.argv[1:] in (['--save-preferred'], ['--save-midface'])
midface = sys.argv[1:] in (['--midface'], ['--save-midface'])
retain_lower_lid = sys.argv[1:] == ['--reseat-supported']
reseat_visibility = sys.argv[1:] == ['--reseat-visual'] or retain_lower_lid
reseat = sys.argv[1:] == ['--reseat'] or reseat_visibility
assert not sys.argv[1:] or save_trial or midface or reseat
region = 'globe-seating' if reseat else 'midface' if midface else 'orbital'
stem = f'native-c140-{region}'
if not reseat:
    stem += '-reconstruction' if midface else '-rebuild'
author_file = directory / f'{stem}-response.json'
if reseat:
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
else:
    tested_file = initial_test
saved_kind = 'midface' if midface else 'lid'
output = directory / f'saved-c140-{saved_kind}-foundation-validation.json' if save_trial else tested_file
assert not output.exists()
author = json.loads(author_file.read_text())
proof = json.loads(proof_file.read_text())
measurement = json.loads(measurement_file.read_text())
assert not author['failure'] and proof['source_sha256'] == measurement['source_sha256'] == checkpoint.sha256
reopened = proof['saved_foundation']
receipts = author['measurements'] if reseat else author['inputs']
assert sha256(measurement_file.read_bytes()).hexdigest() == receipts[measurement_file.name]
if reseat:
    assert reopened['sha256'] == author['source_sha256'] and reopened['file'] == author['source_file']
    formal_path = directory / 'formal-midface-review/face-gate-report.json'
    assert sha256(proof_file.read_bytes()).hexdigest() == receipts[proof_file.name]
    assert sha256(formal_path.read_bytes()).hexdigest() == receipts[formal_path.name]
elif midface:
    assert reopened['sha256'] == author['source_sha256'] and reopened['file'] == author['source_scene']
    assert sha256(proof_file.read_bytes()).hexdigest() == author['inputs'][proof_file.name]
    formal_path = directory / 'formal-face-review/face-gate-report.json'
    assert sha256(formal_path.read_bytes()).hexdigest() == author['inputs'][formal_path.name]
else:
    assert author['source_sha256'] == checkpoint.sha256
    assert reopened['validation_sha256'] == author['inputs']['native-c140-oral-rebuild-validation.json']
    assert reopened['blind_review_sha256'] == author['inputs']['independent-review.json']
scene_source = directory / reopened['file']
assert sha256(scene_source.read_bytes()).hexdigest() == reopened['sha256']
previous_visibility = None
previous_reseat_review = None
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
trial_scene = directory / ('Tarin_Vey_C140_midface_and_scalp.blend' if midface
                           else 'Tarin_Vey_C140_lid_and_neutral_contact.blend')
saved_inputs = {}
selected = {}
scalp_offsets = {}
expected_scalp = {}
if save_trial:
    assert not trial_scene.exists()
    reviewed_file = directory / f'native-c140-{region}-blind-review/independent-review.json'
    reviewed = json.loads(reviewed_file.read_text())
    expected = sha256(tested_file.read_bytes()).hexdigest()
    assert not reviewed['failure'] and reviewed['validation_sha256'] == expected
    decision = _extract_json(reviewed['response']['text'])
    assert decision['improvement_at_portrait_scale']['visible']
    if midface:
        assert not decision['visual_tie'] and reviewed['panels'][decision['preferred_candidate']] == 'moderate'
        selection_reason = 'The independent reviewer preferred the moderate lower lid support and corner taper.'
    else:
        assert decision['visual_tie']
        assert decision['improvement_at_portrait_scale']['assessment'].startswith('B and C tie ahead of A.')
        selection_reason = 'The two revisions tied ahead of the source. The moderate version uses smaller changes.'
    tested = json.loads(tested_file.read_text())
    assert tested['editable_neutral_foundation_sha256'] == reopened['sha256']
    assert tested['author_receipt_sha256'] == sha256(author_file.read_bytes()).hexdigest()
    selected = next(row for row in tested['measurements']['variants'] if row['label'] == 'moderate')
    assert selected['technical_pass'] and reviewed['panels']['C'] == 'moderate'
    saved_inputs = {
        'comparison_validation_sha256': expected, 'review_sha256': sha256(reviewed_file.read_bytes()).hexdigest(),
        'selected_label': 'moderate', 'selection_reason': selection_reason,
    }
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
assert reply['effective_model_id'] == 'openai/gpt-6.2-sol#high'
assert set(reply['native_skills_loaded']) == {'character-artist', 'retopology', 'sculpting', 'stylized-style'}
operation = _extract_json(reply['text'])['operation_code']
if midface:
    operation = operation.replace('key=u.__getitem__', 'key=lambda column: u[column]')
parsed = ast.parse(operation)
entry_point = 'plan_c140_reseat' if reseat else 'plan_c140_midface' if midface else 'plan_c140_lid_form'
assert any(isinstance(n, ast.FunctionDef) and n.name == entry_point for n in parsed.body)
allowed_modules = {'math', 'mathutils', 'collections', 'collections.abc', 'statistics', 'bisect', 'heapq', 'itertools'}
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
            'render_dir': str(directory / (f'native-{region}-supported-renders' if retain_lower_lid else
                                           f'native-{region}-visual-renders' if reseat_visibility else f'native-{region}-renders')),
            'expected_mouth': reopened['reopened_geometry']['mouth_aperture'],
            'expected_body': reopened['reopened_geometry']['body_evaluated_geometry'],
            'save_path': str(trial_scene) if save_trial else '',
            'selected': selected,
            'midface': midface,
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
    summary = executor.util(
        '\n\n'.join((prefix, geometry, benchmarks, snapshot, operation,
                     (directory / 'blender_c140_orbital_rebuild.py').read_text())),
        label='validate_the_connected_C140_eyelid_and_cheek_sculpt',
    )
    measurements = json.loads(report.read_text())
    assert summary['source_restored'] and measurements['source_restored']
    if save_trial:
        executor.util(
            f'bpy.ops.wm.open_mainfile(filepath={str(trial_scene)!r}, use_scripts=False, load_ui=False)\n'
            "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
            label='reopen_the_C140_lid_and_neutral_contact_scene',
        )
        check = '\n\n'.join((executor._scene_expr(), geometry, benchmarks, snapshot))
        check += '\nprint("__ORCH_JSON__:" + json.dumps(oral_foundation_snapshot(scene)))'
        details = executor.util(check, label='verify_the_saved_face_and_inherited_shape_keys')
        assert details == measurements['candidate_snapshot']
        assert len(details['shape_keys']) == (42 if midface else 41)
        saved_inputs.update({'file': trial_scene.name, 'sha256': sha256(trial_scene.read_bytes()).hexdigest(),
                             'reopened_geometry': details})
    with output.open('x') as stream:
        json.dump({'source_checkpoint': checkpoint.checkpoint_id, 'source_sha256': checkpoint.sha256,
                   'editable_neutral_foundation_sha256': reopened['sha256'],
                   'author_receipt_sha256': sha256(author_file.read_bytes()).hexdigest(),
                   'operation_sha256': sha256(operation.encode()).hexdigest(),
                   'model_author_session': reply['session_id'], 'measurements': measurements,
                   'saved_foundation': saved_inputs or None,
                   'previous_reseat_review_sha256': previous_reseat_review,
                   'previous_visibility_validation_sha256': previous_visibility}, stream, indent=2)
        stream.write('\n')
    print(summary)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=working / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
