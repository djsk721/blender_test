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
base = root / 'output/original-adventurer-20261130'
program_directory = Path(__file__).resolve().parent
kind = sys.argv[1] if len(sys.argv) == 2 else 'aperture'
assert kind in {'aperture', 'contour'} and len(sys.argv) <= 2
directory = program_directory if kind == 'aperture' else program_directory.with_name('c173-orbital-contour')
receipt_path = directory / ('native-orbital-author-response.json' if kind == 'aperture' else 'native-contour-author-response.json')
receipt = json.loads(receipt_path.read_text())
measurement_path = program_directory / 'reopened-orbital-sections.json'
measurements = json.loads(measurement_path.read_text())
source = base / measurements['source']
source_hash = sha256(source.read_bytes()).hexdigest()
assert source_hash == receipt['source_sha256']
assert source_hash == measurements['source_sha256']
assert sha256(measurement_path.read_bytes()).hexdigest() == receipt['source_measurements_sha256']
skills = {'character-artist', 'stylized-style', 'sculpting', 'retopology'}
producer = receipt['response']
assert not receipt['failure'] and producer['effective_model_id'] == 'openai/gpt-6.2-sol#high'
assert set(producer['native_skills_loaded']) == skills
payload = _extract_json(producer['text'])
assert payload is not None and isinstance(payload.get('operation_code'), str)
operation = payload['operation_code']
tree = ast.parse(operation)
entry_point = 'plan_compound_orbit' if kind == 'aperture' else 'plan_redistributed_orbit'
assert any(isinstance(n, ast.FunctionDef) and n.name == entry_point for n in tree.body)
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        assert all(a.name in {'math', 'mathutils', 'collections', 'statistics', 'bisect'} for a in node.names)
    if isinstance(node, ast.ImportFrom):
        assert node.level == 0 and node.module in {'math', 'mathutils', 'collections', 'statistics', 'bisect'}
    if isinstance(node, ast.Name):
        assert not node.id.startswith('__') and node.id not in {'bpy', 'eval', 'exec', 'open', 'getattr', 'setattr', 'globals', 'locals'}
    if isinstance(node, ast.Attribute):
        indexed_extremum = node.attr == '__getitem__' and isinstance(node.value, ast.Name) and node.value.id == 'xs'
        assert not node.attr.startswith('__') or indexed_extremum
stage = f'orbital_{kind}_revision'
publication = directory / 'blender-revision-validation.json'
assert not publication.exists()
temp = Path(tempfile.mkdtemp(prefix='tarin-compound-orbit-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
environment = {
    'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port), 'BLENDER_MCP_RUNTIME_DIR': str(temp / 'runtime'),
    'BLENDER_MCP_AUTO_RESTORE': 'false', 'BLENDER_MCP_MANAGE_EXTERNAL': 'false',
    'BLENDER_RENDER_DEVICE': 'CPU', 'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true',
}
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=temp, mcp_env=environment,
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    checkpoints=CheckpointManager(base / 'production-02'), rpc_timeout_sec=310,
)
# Share the established visibility, aperture and triangle measurements with the
# previous study so any differences come from the geometry in the reopened scene.
benchmarks = {'oral_counts', 'orbital_sight', 'independent_overlaps', 'triangle_integrity'}
previous = (base / 'diagnostics/c173-tangent-stitch-repair/blender_repair.py').read_text()
shared = '\n\n'.join(
    ast.get_source_segment(previous, n) for n in ast.parse(previous).body
    if isinstance(n, ast.FunctionDef) and n.name in benchmarks
)
try:
    executor.util(
        f'bpy.ops.wm.open_mainfile(filepath={str(source.resolve())!r}, use_scripts=False, load_ui=False)\n'
        "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
        label='open_verified_stitch_repair_for_compound_revision',
    )
    local_report = temp / 'report.json'
    variables = {
        'atlas_path': str(base / 'face-native-c134-c170-registered-surface-mapped-study.json'),
        'stitch_path': str(base / 'face-native-c173-orbital-stitch-fans-study.json'),
        'prior_path': str(base / 'face-native-c173-tangent-stitch-repair-study.json'),
        'report_path': str(local_report), 'render_directory': str(directory / 'renders'),
        'revision_kind': kind, 'sections_path': str(measurement_path),
    }
    code = executor._scene_expr() + '\n'.join(f'{k}={v!r}' for k, v in variables.items()) + '\n'
    code += '\n\n'.join((shared, operation, (program_directory / 'blender_compound_revision.py').read_text()))
    compile(code, '<Tarin compound orbital Blender operation>', 'exec')
    summary = executor.util(code, label=stage)
    info = json.loads(local_report.read_text())
    assert summary['variants'] == len(info['variants'])
    with publication.open('x') as transfer:
        json.dump({
            'revision_kind': kind, 'source': measurements['source'], 'source_sha256': source_hash,
            'model_author_session': producer['session_id'], 'model_id': producer['effective_model_id'],
            'author_response_sha256': sha256(receipt_path.read_bytes()).hexdigest(),
            'source_measurements_sha256': sha256(measurement_path.read_bytes()).hexdigest(),
            'form': info,
        }, transfer, separators=(',', ':'))
        transfer.write('\n')
    print(summary)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=temp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
