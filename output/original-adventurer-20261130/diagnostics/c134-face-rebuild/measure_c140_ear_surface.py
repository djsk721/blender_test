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
proof_path = directory / 'saved-c140-midface-foundation-validation.json'
proof = json.loads(proof_path.read_text())['saved_foundation']
source = directory / proof['file']
assert sha256(source.read_bytes()).hexdigest() == proof['sha256']
relief = sys.argv[1:] == ['--outer-relief']
save = sys.argv[1:] == ['--save-integration']
integration = sys.argv[1:] == ['--integrate'] or save
rebuild = sys.argv[1:] == ['--rebuild'] or relief or integration
assert not sys.argv[1:] or rebuild
atlas_path = directory / 'c140-ear-surface-atlas.json'
if save:
    publication = directory / 'saved-c140-ear-integration-validation.json'
elif integration:
    publication = directory / 'native-c140-ear-integration-validation.json'
elif relief:
    publication = directory / 'native-c140-ear-exterior-validation.json'
elif rebuild:
    publication = directory / 'native-c140-ear-cartilage-validation.json'
else:
    publication = atlas_path
assert not publication.exists()
operation = ''
author = None
scope = {}
additional_exterior = {}
prior_scope_sha256 = None
selected = {}
selection_proof = {}
editable = directory / 'Tarin_Vey_C140_midface_scalp_and_ears.blend'
if rebuild:
    task = 'ear-integration' if integration else 'ear-cartilage'
    author_path = directory / f'native-c140-{task}-response.json'
    author = json.loads(author_path.read_text())
    assert not author['failure'] and author['source_sha256'] == proof['sha256'] and author['source_file'] == source.name
    assert sha256(proof_path.read_bytes()).hexdigest() == author['measurements'][proof_path.name]
    assert sha256(atlas_path.read_bytes()).hexdigest() == author['measurements'][atlas_path.name]
    formal = directory / 'formal-midface-review/face-gate-report.json'
    assert sha256(formal.read_bytes()).hexdigest() == author['measurements'][formal.name]
    replies = author['response']
    assert replies['effective_model_id'] == 'openai/gpt-6.2-sol#high'
    assert set(replies['native_skills_loaded']) == {'character-artist', 'retopology', 'sculpting', 'stylized-style'}
    operation = _extract_json(replies['text'])['operation_code']
    parsed = ast.parse(operation)
    entry = 'plan_c140_ear_integration' if integration else 'plan_c140_ear'
    assert any(isinstance(n, ast.FunctionDef) and n.name == entry for n in parsed.body)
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
    atlas = json.loads(atlas_path.read_text())
    assert atlas['source_sha256'] == proof['sha256']
    scope = atlas['measurements']['ears']
    if relief or integration:
        preceding = 'ear-exterior' if integration else 'ear-cartilage'
        prior_file = directory / f'native-c140-{preceding}-validation.json'
        prior = json.loads(prior_file.read_text())
        assert prior['source_sha256'] == proof['sha256']
        if integration:
            accepted = {
                prior_file.name: prior_file,
                'independent-review.json': directory / 'native-c140-ear-exterior-blind-review/independent-review.json',
            }
            assert all(sha256(file.read_bytes()).hexdigest() == author['measurements'][name]
                       for name, file in accepted.items())
        else:
            assert prior['operation_sha256'] == sha256(operation.encode()).hexdigest()
        prior_scope_sha256 = sha256(prior_file.read_bytes()).hexdigest()
        for side, data in scope.items():
            visible = {int(i) for i, pos in data['exterior_vertices'].items() if pos['clearance_to_head_mm'] >= 1.2}
            covered = set(data['immutable_root_vertices'])
            additional_exterior[side] = sorted(covered & visible)
            data['immutable_root_vertices'] = sorted(covered - visible)
    if save:
        assert not editable.exists()
        tested_path = directory / 'native-c140-ear-integration-validation.json'
        blind_path = directory / 'native-c140-ear-integration-blind-review/independent-review.json'
        tested = json.loads(tested_path.read_text())
        blind = json.loads(blind_path.read_text())
        tested_digest = sha256(tested_path.read_bytes()).hexdigest()
        assert tested['source_sha256'] == proof['sha256'] == blind['source_sha256']
        assert not blind['failure'] and blind['validation_sha256'] == tested_digest
        decision = _extract_json(blind['response']['text'])
        choice = blind['panels'][decision['preferred_candidate']]
        assert choice == 'moderate' and not decision['visual_tie']
        selected = next(row for row in tested['measurements']['variants'] if row['label'] == choice)
        assert selected['technical_pass'] and tested['operation_sha256'] == sha256(operation.encode()).hexdigest()
        selection_proof = {'review_sha256': sha256(blind_path.read_bytes()).hexdigest(),
                           'validation_sha256': tested_digest, 'selected_label': choice}
service = Path(tempfile.mkdtemp(prefix='tarin-c140-ear-atlas-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=service, rpc_timeout_sec=180,
    checkpoints=CheckpointManager(base / 'production-02'),
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
             'BLENDER_MCP_RUNTIME_DIR': str(service / 'runtime'), 'BLENDER_MCP_AUTO_RESTORE': 'false',
             'BLENDER_MCP_MANAGE_EXTERNAL': 'false', 'BLENDER_RENDER_DEVICE': 'CPU',
             'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
try:
    opened = executor.util(
        f'bpy.ops.wm.open_mainfile(filepath={str(source)!r}, use_scripts=False, load_ui=False)\n'
        "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
        label='open_verified_head_to_map_the_two_actual_ear_meshes',
    )
    assert Path(opened['opened']) == source
    report = service / 'exterior.json'
    folder = 'ear-integration-renders' if integration else (
        'ear-exterior-renders' if relief else 'ear-cartilage-renders' if rebuild else 'ear-surface-renders')
    attrs = {'report_path': str(report), 'render_dir': str(directory / folder),
             'known_meshes': proof['reopened_geometry']['other_meshes'], 'ear_scope': scope,
             'known_head': proof['reopened_geometry']['body_evaluated_geometry'], 'integration': integration,
             'save_path': str(editable) if save else '', 'selected': selected}
    prefix = executor._scene_expr() + '\n'.join(f'{k}={v!r}' for k,v in attrs.items()) + '\n'
    shared = (directory.with_name('c173-orbital-volume-design') / 'blender_compound_revision.py').read_text()
    measure = next(ast.get_source_segment(shared, n) for n in ast.parse(shared).body
                   if isinstance(n, ast.FunctionDef) and n.name == 'measure_mesh')
    passed_checks = ''
    if save:
        repairs = (directory.with_name('c173-tangent-stitch-repair') / 'blender_repair.py').read_text()
        oral = next(ast.get_source_segment(repairs, n) for n in ast.parse(repairs).body
                    if isinstance(n, ast.FunctionDef) and n.name == 'oral_counts')
        passed_checks = '\n\n'.join((oral, (directory / 'blender_verify_oral_foundation.py').read_text()))
    file = 'blender_c140_ear_cartilage.py' if rebuild else 'blender_measure_c140_ear_surface.py'
    probe = (directory / file).read_text()
    label = 'test_native_cartilage_relief_on_the_actual_ear_shells' if rebuild else 'locate_real_ear_relief_and_root_contact'
    counts = executor.util('\n\n'.join((prefix, measure, passed_checks, operation, probe)), label=label)
    assert counts['ear_count'] == 2 and counts['detail_views'] == 4
    results = json.loads(report.read_text())
    if save:
        executor.util(
            f'bpy.ops.wm.open_mainfile(filepath={str(editable)!r}, use_scripts=False, load_ui=False)\n'
            "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
            label='reopen_the_editable_C140_ear_anatomy',
        )
        validation = '\n\n'.join((executor._scene_expr(), measure, passed_checks,
                                  "print('__ORCH_JSON__:' + json.dumps(ear_foundation_snapshot(scene)))"))
        reopened = executor.util(validation, label='verify_both_ear_shape_keys_and_the_combined_body')
        assert reopened == results['saved_geometry_snapshot'] and len(reopened['shape_keys']) == 43
        selection_proof.update({'file': editable.name, 'sha256': sha256(editable.read_bytes()).hexdigest(),
                                'reopened_geometry': reopened})
    with publication.open('x') as output:
        json.dump({'source_scene': source.name, 'source_sha256': proof['sha256'],
                   'source_reopen_sha256': sha256(proof_path.read_bytes()).hexdigest(),
                   'model_author_session': author['response']['session_id'] if author else None,
                   'operation_sha256': sha256(operation.encode()).hexdigest() if operation else None,
                   'original_scope_validation_sha256': prior_scope_sha256,
                   'additional_exterior_vertices_1_2_mm_from_head': additional_exterior,
                   'measurements': results, 'saved_candidate': selection_proof or None}, output, indent=2)
        output.write('\n')
    print(counts)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=service / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
