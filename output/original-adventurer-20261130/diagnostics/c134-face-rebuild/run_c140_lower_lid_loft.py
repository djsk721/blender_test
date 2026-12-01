import ast
from hashlib import sha256
import json
from pathlib import Path
import socket
import tempfile

from blender_orchestration.sequential_benchmark import BlenderSessionResetter
from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.provenance import GPT_FIRST_PROFILE, ProvenanceLedger, validate_model_roles
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
proof_path = folder / 'saved-c140-support-ring-validation.json'
author_path = folder / 'native-c140-lower-lid-loft-response.json'
study_path = folder / 'native-c140-lower-lid-loft-validation.json'
assert not study_path.exists()

def digest(path):
    return sha256(path.read_bytes()).hexdigest()


proof = json.loads(proof_path.read_text())['saved_foundation']
source = folder / proof['file']
assert digest(source) == proof['sha256']
author = json.loads(author_path.read_text())
assert (author['source_file'], author['source_sha256']) == (source.name, proof['sha256'])
inputs = (
    proof_path, folder / 'c140-facial-reblock-orbital-sections.json', folder / 'formal-support-ring-review/face-gate-report.json',
    folder / 'formal-support-ring-review/renders/evidence.json', base / 'design-spec.md',
    folder / 'native-c140-lamella-validation.json', folder / 'native-c140-lamella-blind-review/independent-review.json',
)
assert not author['failure'] and {p.name: digest(p) for p in inputs} == author['inputs']
model = 'openai/gpt-6.2-sol'
response = author['response']
assert response['effective_model_id'] == model + '#medium'
assert set(response['native_skills_loaded']) == {'character-artist', 'stylized-style', 'sculpting', 'retopology'}
operation = _extract_json(response['text'])['operation_code']
tree = ast.parse(operation)
assert any(isinstance(node, ast.FunctionDef) and node.name == 'plan_tarin_lower_lid_loft' for node in tree.body)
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

tmp = Path(tempfile.mkdtemp(prefix='tarin-c140-loft-'))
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
        label='open_the_repaired_face_for_lower_lid_loft',
    )
    assert Path(opened['opened']) == source
    raw = tmp / 'loft.json'
    expected = dict(proof['reopened_geometry'])
    expected_uv = expected.pop('temple_uv')
    expected_skin = expected.pop('skin_finish')
    prefix = executor._scene_expr() + '\n'.join(f'{key}={value!r}' for key, value in {
        'expected_geometry': expected, 'expected_uv': expected_uv, 'expected_skin': expected_skin,
        'orbits': proof['orbital_rows_after_patch'],
        'report_path': str(raw), 'render_dir': str(folder / 'native-c140-lower-lid-loft-renders'),
    }.items()) + '\n'

    functions = []
    for name, wanted in (
        ('blender_c140_crease_patch.py', 'source_face_data'),
        ('blender_c140_crease_patch.py', 'polygon_signature'),
        ('blender_c140_crease_patch.py', 'vertex_state'),
        ('blender_c140_temple_uv.py', 'temple_uv_snapshot'),
        ('blender_c140_orbital_rebuild.py', 'skin_finish_snapshot'),
        ('../c173-orbital-volume-design/blender_compound_revision.py', 'measure_mesh'),
        ('../c173-tangent-stitch-repair/blender_repair.py', 'oral_counts'),
    ):
        source_text = (folder / name).read_text()
        functions.append(next(ast.get_source_segment(source_text, node) for node in ast.parse(source_text).body
                              if isinstance(node, ast.FunctionDef) and node.name == wanted))
    snapshots = (folder / 'blender_verify_oral_foundation.py').read_text()
    script = (folder / 'blender_c140_lower_lid_loft.py').read_text()
    code = '\n\n'.join((prefix, 'from mathutils.bvhtree import BVHTree', snapshots, *functions, operation, script))
    result = executor.util(code, label='build_evaluate_and_render_the_lower_lid_loft')
    study = json.loads(raw.read_text())
    assert study['source_restored'] and result['source_restored'] and digest(source) == proof['sha256']
    record = {'source_sha256': proof['sha256'], 'source_validation_sha256': digest(proof_path), 'study': study,
              'author_receipt_sha256': digest(author_path), 'model_author_session': response['session_id'],
              'operation_sha256': sha256(operation.encode()).hexdigest()}
    with study_path.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
