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
directory = Path(__file__).resolve().parent
base = directory.parent.parent
manager = CheckpointManager(base / 'production-02')
checkpoint = manager.verify('ckpt_140')
author_file = directory / 'native-c140-orbital-rebuild-response.json'
proof_file = directory / 'saved-c140-oral-foundation-validation.json'
measurement_file = directory / 'c140-orbital-sections.json'
output = directory / 'native-c140-orbital-rebuild-validation.json'
assert not output.exists()
author = json.loads(author_file.read_text())
proof = json.loads(proof_file.read_text())
measurement = json.loads(measurement_file.read_text())
assert not author['failure'] and author['source_sha256'] == proof['source_sha256'] == checkpoint.sha256
assert measurement['source_sha256'] == checkpoint.sha256
assert sha256(measurement_file.read_bytes()).hexdigest() == author['inputs'][measurement_file.name]
reopened = proof['saved_foundation']
assert reopened['validation_sha256'] == author['inputs']['native-c140-oral-rebuild-validation.json']
assert reopened['blind_review_sha256'] == author['inputs']['independent-review.json']
scene_source = directory / reopened['file']
assert sha256(scene_source.read_bytes()).hexdigest() == reopened['sha256']
reply = author['response']
assert reply['effective_model_id'] == 'openai/gpt-6.2-sol#high'
assert set(reply['native_skills_loaded']) == {'character-artist', 'retopology', 'sculpting', 'stylized-style'}
operation = _extract_json(reply['text'])['operation_code']
parsed = ast.parse(operation)
assert any(isinstance(n, ast.FunctionDef) and n.name == 'plan_c140_lid_form' for n in parsed.body)
allowed_modules = {'math', 'mathutils', 'collections', 'statistics', 'bisect', 'heapq', 'itertools'}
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
            'orbits': atlas, 'report_path': str(report), 'render_dir': str(directory / 'native-orbital-renders'),
            'expected_mouth': reopened['reopened_geometry']['mouth_aperture'],
            'expected_body': reopened['reopened_geometry']['body_evaluated_geometry'],
        }.items()
    ) + '\n'
    geometry = extract('c173-orbital-volume-design/blender_compound_revision.py',
                       {'measure_mesh', 'aperture', 'signed_clearance'})
    benchmarks = extract('c173-tangent-stitch-repair/blender_repair.py',
                         {'oral_counts', 'orbital_sight', 'triangle_integrity', 'independent_overlaps'})
    summary = executor.util(
        '\n\n'.join((prefix, geometry, benchmarks, operation,
                     (directory / 'blender_c140_orbital_rebuild.py').read_text())),
        label='validate_the_connected_C140_eyelid_and_cheek_sculpt',
    )
    measurements = json.loads(report.read_text())
    assert summary['source_restored'] and measurements['source_restored']
    with output.open('x') as stream:
        json.dump({'source_checkpoint': checkpoint.checkpoint_id, 'source_sha256': checkpoint.sha256,
                   'editable_neutral_foundation_sha256': reopened['sha256'],
                   'author_receipt_sha256': sha256(author_file.read_bytes()).hexdigest(),
                   'operation_sha256': sha256(operation.encode()).hexdigest(),
                   'model_author_session': reply['session_id'], 'measurements': measurements}, stream, indent=2)
        stream.write('\n')
    print(summary)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=working / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
