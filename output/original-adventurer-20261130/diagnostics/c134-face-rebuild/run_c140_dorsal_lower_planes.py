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
proof_path = folder / 'saved-c140-malar-nasal-muzzle-validation.json'
author_path = folder / 'native-c140-dorsal-lower-planes-response.json'
save = sys.argv[1:] == ['--save-selected']
assert not sys.argv[1:] or save
study_path = folder / 'native-c140-dorsal-lower-planes-validation.json'
saved_path = folder / 'Tarin_Vey_C140_dorsal_lower_planes.blend'
report_path = folder / 'saved-c140-dorsal-lower-planes-validation.json' if save else study_path
assert not report_path.exists()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


prior_source_record = json.loads(proof_path.read_text())
proof = prior_source_record['saved_foundation']
source = folder / proof['file']
assert digest(source) == proof['sha256']
author = json.loads(author_path.read_text())
assert (author['source_file'], author['source_sha256']) == (source.name, proof['sha256'])
inputs = (
    proof_path, folder / 'c140-primary-planes-face-sections.json', folder / 'formal-primary-planes-review/face-gate-report.json',
    folder / 'formal-primary-planes-review/renders/evidence.json', base / 'design-spec.md',
    folder / 'native-c140-orbital-transition-blind-review/independent-review.json',
)
assert not author['failure'] and {p.name: digest(p) for p in inputs} == author['inputs']
model = 'openai/gpt-6.2-sol'
response = author['response']
assert response['effective_model_id'] == model + '#medium'
assert set(response['native_skills_loaded']) == {'character-artist', 'stylized-style', 'sculpting', 'retopology'}
operation = _extract_json(response['text'])['operation_code']
tree = ast.parse(operation)
assert any(isinstance(node, ast.FunctionDef) and node.name == 'plan_tarin_dorsal_lower_planes' for node in tree.body)
modules = {'bisect', 'math', 'mathutils', 'mathutils.kdtree'}
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        assert all(item.name in modules for item in node.names)
    if isinstance(node, ast.ImportFrom):
        assert node.level == 0 and node.module in modules
    if isinstance(node, ast.Name):
        assert not node.id.startswith('__') and node.id not in {
            'bpy', 'eval', 'exec', 'open', 'getattr', 'setattr', 'globals', 'locals',
        }
    if isinstance(node, ast.Attribute):
        assert not node.attr.startswith('__')

guard_origin_path = folder / 'native-c140-malar-nasal-muzzle-validation.json'
assert digest(guard_origin_path) == prior_source_record['previous_fit_sha256']
guard_origin = json.loads(guard_origin_path.read_text())
unsafe_ids = {i for v in guard_origin['study']['variants'][1:] for pair in v['new_overlap'] for face in pair for i in face}
assert unsafe_ids
selection = {}
if save:
    blind_path = folder / 'native-c140-dorsal-lower-planes-blind-review/independent-review.json'
    blind = json.loads(blind_path.read_text())
    assert not blind['failure'] and blind['response']['session_id'] != response['session_id']
    assert blind['validation_sha256'] == digest(study_path)
    verdict = _extract_json(blind['response']['text'])
    tie = verdict['visual_tie']
    assert (tie.get('overall') if isinstance(tie, dict) else tie) is False
    assert verdict['visible_regressions_by_candidate'][verdict['preferred_candidate']] == []
    label = blind['panels'][verdict['preferred_candidate']]
    comparison = json.loads(study_path.read_text())
    assert comparison['source_sha256'] == proof['sha256'] and comparison['author_receipt_sha256'] == digest(author_path)
    selection = next(r for r in comparison['study']['variants'] if r['label'] == label)
    assert selection['technical_pass'] and label in ('moderate', 'full') and not saved_path.exists()

tmp = Path(tempfile.mkdtemp(prefix='tarin-c140-dorsal-lower-planes-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=tmp, checkpoints=CheckpointManager(base / 'production-02'),
    rpc_timeout_sec=420, ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
             'BLENDER_MCP_RUNTIME_DIR': str(tmp / 'runtime'), 'BLENDER_MCP_AUTO_RESTORE': 'false',
             'BLENDER_MCP_MANAGE_EXTERNAL': 'false', 'BLENDER_RENDER_DEVICE': 'CPU',
             'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
try:
    opened = executor.util(
        f'bpy.ops.wm.open_mainfile(filepath={str(source)!r}, use_scripts=False, load_ui=False)\n'
        "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
        label='open_the_repaired_face_for_dorsal_lower_planes',
    )
    assert Path(opened['opened']) == source
    raw = tmp / 'primary-planes.json'
    expected = dict(proof['reopened_geometry'])
    expected_uv = expected.pop('temple_uv')
    expected_skin = expected.pop('skin_finish')
    prefix = executor._scene_expr() + '\n'.join(f'{key}={value!r}' for key, value in {
        'expected_geometry': expected, 'expected_uv': expected_uv, 'expected_skin': expected_skin,
        'orbits': proof['orbital_rows_after_patch'],
        'unsafe_ids': unsafe_ids, 'selection': selection, 'save_path': str(saved_path) if save else '',
        'report_path': str(raw), 'render_dir': str(folder / 'native-c140-dorsal-lower-planes-renders'),
    }.items()) + '\n'

    functions = []
    for name, wanted in (
        ('blender_c140_lower_lid_loft.py', 'geometrical_overlap'),
        ('blender_c140_temple_uv.py', 'temple_uv_snapshot'),
        ('blender_c140_orbital_rebuild.py', 'skin_finish_snapshot'),
        ('../c173-orbital-volume-design/blender_compound_revision.py', 'measure_mesh'),
        ('../c173-tangent-stitch-repair/blender_repair.py', 'oral_counts'),
        ('blender_c140_malar_nasal_muzzle.py', 'visible'),
        ('blender_c140_malar_nasal_muzzle.py', 'boundary_distances'),
        ('blender_c140_malar_nasal_muzzle.py', 'normal_alignment'),
        ('blender_c140_malar_nasal_muzzle.py', 'stations'),
        ('blender_c140_malar_nasal_muzzle.py', 'render_views'),
        ('blender_c140_joined_lid_fit.py', 'triangle_texture_coordinates'),
        ('blender_c140_joined_lid_fit.py', 'connected_samples'),
        ('blender_c140_joined_lid_fit.py', 'sight'),
        ('blender_c140_orbital_transition.py', 'remains_visible'),
    ):
        source_text = (folder / name).read_text()
        functions.append(next(ast.get_source_segment(source_text, node) for node in ast.parse(source_text).body
                              if isinstance(node, ast.FunctionDef) and node.name == wanted))
    snapshots = (folder / 'blender_verify_oral_foundation.py').read_text()
    script = (folder / 'blender_c140_dorsal_lower_planes.py').read_text()
    code = '\n\n'.join((prefix, 'from mathutils.bvhtree import BVHTree', snapshots, *functions, operation, script))
    result = executor.util(code, label='build_evaluate_and_render_the_dorsal_lower_planes')
    study = json.loads(raw.read_text())
    assert study['source_restored'] and result['source_restored'] and digest(source) == proof['sha256']
    record = {'source_sha256': proof['sha256'], 'source_validation_sha256': digest(proof_path), 'study': study,
              'author_receipt_sha256': digest(author_path), 'model_author_session': response['session_id'],
              'operation_sha256': sha256(operation.encode()).hexdigest()}
    record['prior_oral_guard_sha256'] = digest(guard_origin_path)
    if save:
        opened = executor.util(
            f'bpy.ops.wm.open_mainfile(filepath={str(saved_path)!r}, use_scripts=False, load_ui=False)\n'
            "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
            label='reopen_the_saved_primary_plane_sculpt',
        )
        assert Path(opened['opened']) == saved_path
        check = '\n\n'.join((executor._scene_expr(), 'from mathutils.bvhtree import BVHTree', snapshots, *functions,
            'snapshot = ear_foundation_snapshot(scene)\n'
            'snapshot["temple_uv"] = temple_uv_snapshot(scene)\n'
            f'snapshot["skin_finish"] = skin_finish_snapshot(scene, {expected_skin!r})\n'
            "print('__ORCH_JSON__:' + json.dumps(snapshot))"))
        reopened = executor.util(check, label='verify_the_saved_primary_plane_sculpt')
        assert reopened == study['candidate_snapshot']
        record['saved_foundation'] = {
            'file': saved_path.name, 'sha256': digest(saved_path), 'reopened_geometry': reopened,
            'comparison_validation_sha256': digest(study_path), 'review_sha256': digest(blind_path),
            'orbital_rows_after_patch': proof['orbital_rows_after_patch'],
        }
    with report_path.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
