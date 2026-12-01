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
proof_path = folder / 'saved-c140-dorsal-lower-planes-validation.json'
save = sys.argv[1:] == ['--save-refit']
refit = sys.argv[1:] == ['--refit'] or save
assert not sys.argv[1:] or refit
initial_author = folder / 'native-c140-lid-shell-response.json'
initial_study = folder / 'native-c140-lid-shell-validation.json'
initial_review = folder / 'native-c140-lid-shell-blind-review/independent-review.json'
kind = 'lid-shell-refit' if refit else 'lid-shell'
author_path = folder / f'native-c140-{kind}-response.json'
study_path = folder / f'native-c140-{kind}-validation.json'
candidate = folder / 'Tarin_Vey_C140_lid_shell.blend'
report = folder / 'saved-c140-lid-shell-validation.json' if save else study_path
assert not report.exists()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


proof = json.loads(proof_path.read_text())['saved_foundation']
source = folder / proof['file']
assert digest(source) == proof['sha256']
author = json.loads(author_path.read_text())
assert (author['source_file'], author['source_sha256']) == (source.name, proof['sha256'])
inputs = (
    proof_path, folder / 'saved-c140-support-ring-validation.json', folder / 'c140-facial-reblock-orbital-sections.json',
    folder / 'formal-dorsal-lower-planes-review/face-gate-report.json', folder / 'formal-dorsal-lower-planes-review/renders/evidence.json',
    folder / 'native-c140-orbital-transition-blind-review/independent-review.json',
    folder / 'native-c140-joined-lid-retune-blind-review/independent-review.json', base / 'design-spec.md',
)
if refit:
    inputs = (proof_path, initial_author, initial_study, initial_review)
assert not author['failure'] and {str(p.relative_to(base)):digest(p) for p in inputs} == author['inputs']
model = 'openai/gpt-6.2-sol'
response = author['response']
assert response['effective_model_id'] == model + '#medium'
assert set(response['native_skills_loaded']) == {'character-artist', 'stylized-style', 'sculpting', 'retopology'}
operation = _extract_json(response['text'])['operation_code']
tree = ast.parse(operation)
assert any(isinstance(node, ast.FunctionDef) and node.name == 'plan_tarin_lid_shell' for node in tree.body)
modules = {'math', 'mathutils'}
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

selection = {}
if save:
    visual_path = folder / f'native-c140-{kind}-blind-review/independent-review.json'
    visual = json.loads(visual_path.read_text())
    compared = json.loads(study_path.read_text())
    verdict = _extract_json(visual['response']['text'])
    tie = verdict['visual_tie']
    assert (tie.get('overall') if isinstance(tie, dict) else tie) is False
    assert not visual['failure'] and visual['response']['session_id'] != response['session_id']
    assert visual['validation_sha256'] == digest(study_path)
    assert compared['source_sha256'] == proof['sha256'] and compared['author_receipt_sha256'] == digest(author_path)
    label = visual['panels'][verdict['preferred_candidate']]
    assert label in ('full','moderate')
    selection = next(v for v in compared['study']['variants'] if v['label'] == label)
    assert selection['technical_pass'] and not candidate.exists()

tmp = Path(tempfile.mkdtemp(prefix='tarin-c140-lid-shell-'))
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
        label='open_the_verified_face_for_eyelid_shell_retopology',
    )
    assert Path(opened['opened']) == source
    raw = tmp / 'lid-shell.json'
    expected = dict(proof['reopened_geometry'])
    expected_uv = expected.pop('temple_uv')
    expected_skin = expected.pop('skin_finish')
    prefix = executor._scene_expr() + '\n'.join(f'{key}={value!r}' for key, value in {
        'expected_geometry': expected, 'expected_uv': expected_uv, 'expected_skin': expected_skin,
        'orbits': proof['orbital_rows_after_patch'], 'selection': selection, 'refit': refit,
        'save_path': str(candidate) if save else '',
        'report_path': str(raw), 'render_dir': str(folder / f'native-c140-{kind}-renders'),
    }.items()) + '\n'

    functions = []
    for name, wanted in (
        ('blender_c140_crease_patch.py', 'source_face_data'),
        ('blender_c140_crease_patch.py', 'polygon_signature'),
        ('blender_c140_crease_patch.py', 'vertex_state'),
        ('blender_c140_lower_lid_loft.py', 'split_polygon'),
        ('blender_c140_lower_lid_loft.py', 'update_mesh_with_support'),
        ('blender_c140_lower_lid_loft.py', 'geometrical_overlap'),
        ('blender_c140_lower_lid_loft.py', 'ocular_contacts'),
        ('blender_c140_malar_nasal_muzzle.py', 'normal_alignment'),
        ('../c173-orbital-volume-design/blender_compound_revision.py', 'signed_clearance'),
        ('../c173-orbital-volume-design/blender_compound_revision.py', 'aperture'),
        ('blender_c140_joined_lid_fit.py', 'signed_globe'),
        ('blender_c140_joined_lid_fit.py', 'fit_contact'),
        ('blender_c140_joined_lid_fit.py', 'triangle_texture_coordinates'),
        ('blender_c140_joined_lid_fit.py', 'connected_samples'),
        ('blender_c140_joined_lid_fit.py', 'sight'),
        ('blender_c140_joined_lid_fit.py', 'orbital_profile'),
        ('blender_c140_joined_lid_fit.py', 'render_views'),
        ('blender_c140_temple_uv.py', 'temple_uv_snapshot'),
        ('blender_c140_orbital_rebuild.py', 'skin_finish_snapshot'),
        ('../c173-orbital-volume-design/blender_compound_revision.py', 'measure_mesh'),
        ('../c173-tangent-stitch-repair/blender_repair.py', 'oral_counts'),
    ):
        source_text = (folder / name).read_text()
        functions.append(next(ast.get_source_segment(source_text, node) for node in ast.parse(source_text).body
                              if isinstance(node, ast.FunctionDef) and node.name == wanted))
    snapshots = (folder / 'blender_verify_oral_foundation.py').read_text()
    script = (folder / 'blender_c140_lid_shell.py').read_text()
    code = '\n\n'.join((prefix, 'from mathutils.bvhtree import BVHTree', snapshots, *functions, operation, script))
    result = executor.util(code, label='retopologize_and_fit_the_connected_eyelid_shell')
    study = json.loads(raw.read_text())
    assert study['source_restored'] and result['source_restored'] and digest(source) == proof['sha256']
    record = {'source_sha256': proof['sha256'], 'source_validation_sha256': digest(proof_path), 'study': study,
              'author_receipt_sha256': digest(author_path), 'model_author_session': response['session_id'],
              'operation_sha256': sha256(operation.encode()).hexdigest()}
    record['input_digests_by_path'] = {str(p.relative_to(base)):digest(p) for p in inputs}
    if save:
        assert all(value == compared['study'][name] for name, value in study.items()
                   if name not in ('variants','candidate_snapshot'))
        opened = executor.util(
            f'bpy.ops.wm.open_mainfile(filepath={str(candidate)!r}, use_scripts=False, load_ui=False)\n'
            "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
            label='reopen_the_saved_eyelid_shell',
        )
        assert Path(opened['opened']) == candidate
        check = '\n\n'.join((executor._scene_expr(), 'from mathutils.bvhtree import BVHTree', snapshots, *functions,
                             'snapshot = ear_foundation_snapshot(scene)\n'
                             'snapshot["temple_uv"] = temple_uv_snapshot(scene)\n'
                             f'snapshot["skin_finish"] = skin_finish_snapshot(scene, {expected_skin!r})\n'
                             "print('__ORCH_JSON__:' + json.dumps(snapshot))"))
        reopened = executor.util(check,label='verify_the_saved_eyelid_shell_and_eye_seating')
        assert reopened == study['candidate_snapshot']
        record['saved_foundation'] = {
            'file':candidate.name,'sha256':digest(candidate),'reopened_geometry':reopened,
            'comparison_validation_sha256':digest(study_path),'review_sha256':digest(visual_path),
            'orbital_rows_after_patch':study['orbital_rows_after_patch'],
        }
    with report.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
