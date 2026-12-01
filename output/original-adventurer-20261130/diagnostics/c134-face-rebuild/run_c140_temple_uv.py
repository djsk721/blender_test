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
proof_path = folder / 'saved-c140-refined-face-foundation-validation.json'
author_path = folder / 'native-c140-temple-uv-response.json'
save_selected = sys.argv[1:] == ['--save']
assert not sys.argv[1:] or save_selected
candidate = folder / 'Tarin_Vey_C140_temple_uv.blend'
validation_path = folder / 'native-c140-temple-uv-validation.json'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


saved = json.loads(proof_path.read_text())['saved_foundation']
source = folder / saved['file']
author = json.loads(author_path.read_text())
assert saved['sha256'] == digest(source) == author['source_sha256'] and saved['file'] == author['source_file']
inputs = [proof_path, folder / 'c140-refined-temple-pigment.json',
          folder / 'c140-refined-surface-mark-rays.json', folder / 'native-c140-contacting-lids-validation.json']
assert not author['failure'] and {p.name: digest(p) for p in inputs} == author['measurements']
response = author['response']
assert response['effective_model_id'] == 'openai/gpt-6.2-sol#high'
assert set(response['native_skills_loaded']) == {'character-artist', 'uv-workflow', 'texture-workflow'}
operation = _extract_json(response['text'])['operation_code']
tree = ast.parse(operation)
assert any(isinstance(node, ast.FunctionDef) and node.name == 'plan_c140_temple_uv' for node in tree.body)
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        assert all(item.name in ('math', 'collections', 'itertools', 'statistics') for item in node.names)
    if isinstance(node, ast.ImportFrom):
        assert node.level == 0 and node.module in ('math', 'collections', 'itertools', 'statistics')
    if isinstance(node, ast.Name):
        assert not node.id.startswith('__') and node.id not in {
            'bpy', 'eval', 'exec', 'open', 'getattr', 'setattr', 'globals', 'locals',
        }
    if isinstance(node, ast.Attribute):
        assert not node.attr.startswith('__')

selected = {}
if save_selected:
    review_file = folder / 'native-c140-temple-uv-blind-review/independent-review.json'
    review = json.loads(review_file.read_text())
    decision = _extract_json(review['response']['text'])
    assert not review['failure'] and review['validation_sha256'] == digest(validation_path)
    assert review['response']['session_id'] != response['session_id']
    assert review['panels'].get(decision['preferred_candidate']) == 'mapped'
    validation = json.loads(validation_path.read_text())
    assert validation['source_sha256'] == saved['sha256'] and validation['author_receipt_sha256'] == digest(author_path)
    assert not candidate.exists()
    selected = validation['study']['secondary_uv_after']

tmp = Path(tempfile.mkdtemp(prefix='tarin-c140-temple-uv-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=tmp, checkpoints=CheckpointManager(base / 'production-02'),
    rpc_timeout_sec=260, ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
             'BLENDER_MCP_RUNTIME_DIR': str(tmp / 'runtime'), 'BLENDER_MCP_AUTO_RESTORE': 'false',
             'BLENDER_MCP_MANAGE_EXTERNAL': 'false', 'BLENDER_RENDER_DEVICE': 'CPU',
             'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
try:
    opened = executor.util(
        f'bpy.ops.wm.open_mainfile(filepath={str(source)!r}, use_scripts=False, load_ui=False)\n'
        "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
        label='open_the_saved_face_for_the_secondary_brow_uv_repair',
    )
    assert Path(opened['opened']) == source
    raw = tmp / 'uv-result.json'
    prefix = executor._scene_expr() + f'expected={saved["reopened_geometry"]!r}\n'
    prefix += f'report_path={str(raw)!r}\nrender_dir={str(folder / "native-temple-uv-renders")!r}\n'
    prefix += f'save_path={str(candidate) if save_selected else ""!r}\nselected={selected!r}\n'
    snapshots = (folder / 'blender_verify_oral_foundation.py').read_text()
    script = (folder / 'blender_c140_temple_uv.py').read_text()
    code = '\n\n'.join((prefix, snapshots, operation, script))
    result = executor.util(code, label='verify_clean_temple_projection_and_protected_brow_mask')
    study = json.loads(raw.read_text())
    assert study['source_restored'] and result['updated_loops'] == 8
    record = {'source_sha256': saved['sha256'], 'author_receipt_sha256': digest(author_path),
              'model_author_session': response['session_id'], 'operation_sha256': sha256(operation.encode()).hexdigest(),
              'study': study}
    output = validation_path
    if save_selected:
        executor.util(
            f'bpy.ops.wm.open_mainfile(filepath={str(candidate)!r}, use_scripts=False, load_ui=False)\n'
            "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
            label='reopen_the_selected_temple_uv_scene',
        )
        capture = next(ast.get_source_segment(script, n) for n in ast.parse(script).body
                       if isinstance(n, ast.FunctionDef) and n.name == 'temple_uv_snapshot')
        check = '\n\n'.join((prefix, snapshots, capture, "print('__ORCH_JSON__:' + json.dumps(temple_uv_snapshot(scene)))"))
        reopened = executor.util(check, label='confirm_packed_mask_and_selected_uv_after_reopen')
        assert study['saved_snapshot'] == reopened
        record['saved_foundation'] = {'file': candidate.name, 'sha256': digest(candidate),
                                      'source_validation_sha256': digest(validation_path),
                                      'review_sha256': digest(review_file), 'reopened': reopened}
        output = folder / 'saved-c140-temple-uv-validation.json'
    with output.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
