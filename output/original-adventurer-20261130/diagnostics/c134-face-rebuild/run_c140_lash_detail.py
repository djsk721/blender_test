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
proof_path = folder / 'saved-c140-refined-face-foundation-validation.json'
atlas_path = folder / 'c140-refined-orbital-sections.json'
author_path = folder / 'native-c140-lash-detail-response.json'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


saved = json.loads(proof_path.read_text())['saved_foundation']
source = folder / saved['file']
author = json.loads(author_path.read_text())
assert saved['sha256'] == digest(source) == author['source_sha256'] and saved['file'] == author['source_file']
inputs = [proof_path, atlas_path, folder / 'c140-refined-eye-profile.json',
          folder / 'native-c140-upper-orbit-blind-review/independent-review.json',
          folder / 'native-c140-upper-orbit-validation.json']
assert not author['failure'] and {p.name: digest(p) for p in inputs} == author['measurements']
response = author['response']
assert response['effective_model_id'] == 'openai/gpt-6.2-sol#high'
assert set(response['native_skills_loaded']) == {'character-artist', 'retopology', 'sculpting', 'stylized-style'}
operation = _extract_json(response['text'])['operation_code']
tree = ast.parse(operation)
assert any(isinstance(node, ast.FunctionDef) and node.name == 'plan_c140_lash_detail' for node in tree.body)
allowed = {'math', 'mathutils', 'collections', 'collections.abc', 'statistics', 'itertools', 'bisect'}
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        assert all(item.name in allowed for item in node.names)
    if isinstance(node, ast.ImportFrom):
        assert node.level == 0 and node.module in allowed
    if isinstance(node, ast.Name):
        assert not node.id.startswith('__') and node.id not in {
            'bpy', 'eval', 'exec', 'open', 'getattr', 'setattr', 'globals', 'locals',
        }
    if isinstance(node, ast.Attribute):
        assert not node.attr.startswith('__')


def extract(path, names):
    content = path.read_text()
    return '\n\n'.join(ast.get_source_segment(content, node) for node in ast.parse(content).body
                       if isinstance(node, ast.FunctionDef) and node.name in names)


atlas = json.loads(atlas_path.read_text())['measurements']['registered_rails']
rails = {side: [[point['id'] for point in row['rails']] for row in rows] for side, rows in atlas.items()}
work = Path(tempfile.mkdtemp(prefix='tarin-c140-lash-detail-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=work, checkpoints=CheckpointManager(base / 'production-02'),
    rpc_timeout_sec=260, ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
             'BLENDER_MCP_RUNTIME_DIR': str(work / 'runtime'), 'BLENDER_MCP_AUTO_RESTORE': 'false',
             'BLENDER_MCP_MANAGE_EXTERNAL': 'false', 'BLENDER_RENDER_DEVICE': 'CPU',
             'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
try:
    opened = executor.util(
        f'bpy.ops.wm.open_mainfile(filepath={str(source)!r}, use_scripts=False, load_ui=False)\n'
        "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
        label='open_the_preserved_face_for_the_upper_eyelash_trial',
    )
    assert Path(opened['opened']) == source
    raw = work / 'result.json'
    values = {'orbits': rails, 'expected': saved['reopened_geometry'], 'report_path': str(raw),
              'render_dir': str(folder / 'native-lash-detail-renders')}
    prefix = executor._scene_expr() + '\n'.join(f'{k}={v!r}' for k, v in values.items()) + '\n'
    measure = extract(folder.with_name('c173-orbital-volume-design') / 'blender_compound_revision.py', {'measure_mesh'})
    checks = extract(folder.with_name('c173-tangent-stitch-repair') / 'blender_repair.py', {'orbital_sight'})
    formed = '\n\n'.join((prefix, measure, checks, operation, (folder / 'blender_c140_lash_detail.py').read_text()))
    summary = executor.util(formed, label='build_and_validate_the_fitted_eyelash_detail_in_blender')
    report = json.loads(raw.read_text())
    assert report['source_restored']
    with (folder / 'native-c140-lash-detail-validation.json').open('x') as stream:
        json.dump({'source_sha256': saved['sha256'], 'author_receipt_sha256': digest(author_path),
                   'model_author_session': response['session_id'], 'operation_sha256': sha256(operation.encode()).hexdigest(),
                   'study': report}, stream, indent=2)
        stream.write('\n')
    print(summary)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=work / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
