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
proof_path = folder / 'saved-c140-facial-reblock-foundation-validation.json'
author_path = folder / 'native-c140-scleral-gradient-response.json'
validation = folder / 'native-c140-scleral-gradient-validation.json'
assert not validation.exists()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


proof = json.loads(proof_path.read_text())['saved_foundation']
source = folder / proof['file']
author = json.loads(author_path.read_text())
assert proof['sha256'] == digest(source) == author['source_sha256'] and proof['file'] == author['source_file']
inputs = (
    proof_path, folder / 'c140-facial-reblock-orbital-sections.json', folder / 'c140-facial-reblock-lower-sections.json',
    folder / 'formal-facial-reblock-review/face-gate-report.json',
    folder / 'formal-facial-reblock-review/renders/evidence.json', base / 'design-spec.md',
    folder / 'native-c140-eye-shape-warp-validation.json',
    folder / 'native-c140-eye-shape-warp-blind-review/independent-review.json',
)
assert not author['failure'] and {p.name: digest(p) for p in inputs} == author['inputs']
response = author['response']
assert response['effective_model_id'] == 'openai/gpt-6.2-sol#medium'
assert set(response['native_skills_loaded']) == {'character-artist', 'stylized-style', 'materials', 'texture-workflow'}
operation = _extract_json(response['text'])['operation_code']
tree = ast.parse(operation)
assert any(isinstance(node, ast.FunctionDef) and node.name == 'tarin_scleral_rgb' for node in tree.body)
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        assert all(item.name == 'math' for item in node.names)
    if isinstance(node, ast.ImportFrom):
        assert node.level == 0 and node.module == 'math'
    if isinstance(node, ast.Name):
        assert not node.id.startswith('__') and node.id not in {
            'bpy', 'eval', 'exec', 'open', 'getattr', 'setattr', 'globals', 'locals',
        }
    if isinstance(node, ast.Attribute):
        assert not node.attr.startswith('__')

tmp = Path(tempfile.mkdtemp(prefix='tarin-c140-scleral-gradient-'))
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
        label='open_the_verified_face_for_scleral_pigment',
    )
    assert Path(opened['opened']) == source
    raw = tmp / 'optical-pigment.json'
    expected = dict(proof['reopened_geometry'])
    expected_uv = expected.pop('temple_uv')
    expected_skin = expected.pop('skin_finish')
    prefix = executor._scene_expr() + '\n'.join(f'{key}={value!r}' for key, value in {
        'expected_geometry': expected, 'expected_uv': expected_uv, 'expected_skin': expected_skin,
        'report_path': str(raw), 'render_dir': str(folder / 'native-scleral-gradient-renders'),
        'texture_dir': str(folder / 'native-scleral-gradient-textures'),
    }.items()) + '\n'

    functions = []
    for name, wanted in (
        ('blender_c140_temple_uv.py', 'temple_uv_snapshot'),
        ('blender_c140_orbital_rebuild.py', 'skin_finish_snapshot'),
        ('blender_c140_complexion.py', 'render'),
        ('../c173-orbital-volume-design/blender_compound_revision.py', 'measure_mesh'),
        ('../c173-tangent-stitch-repair/blender_repair.py', 'oral_counts'),
    ):
        text = (folder / name).read_text()
        functions.append(next(ast.get_source_segment(text, node) for node in ast.parse(text).body
                              if isinstance(node, ast.FunctionDef) and node.name == wanted))
    snapshots = (folder / 'blender_verify_oral_foundation.py').read_text()
    script = (folder / 'blender_c140_scleral_gradient.py').read_text()
    code = '\n\n'.join((prefix, 'from mathutils.bvhtree import BVHTree', snapshots, *functions, operation, script))
    result = executor.util(code, label='paint_pack_and_verify_the_iris_and_scleral_pigment')
    study = json.loads(raw.read_text())
    assert study['source_restored'] and result['variants'] == 3
    record = {'source_sha256': proof['sha256'], 'author_receipt_sha256': digest(author_path),
              'model_author_session': response['session_id'], 'operation_sha256': sha256(operation.encode()).hexdigest(),
              'study': study}
    with validation.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
