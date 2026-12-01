from hashlib import sha256
import ast
import json
from pathlib import Path
import socket
import tempfile

from blender_orchestration.sequential_benchmark import BlenderSessionResetter
from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.provenance import GPT_FIRST_PROFILE, ProvenanceLedger, validate_model_roles


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
directory = Path(__file__).resolve().parent
audit = json.loads((base / 'production-review-continuation-122.json').read_text())
checkpoint_audits = (audit['latest_reviewed_face'],)
assert [item['checkpoint_id'] for item in checkpoint_audits] == ['ckpt_175']
proofs = {}
tmp = Path(tempfile.mkdtemp(prefix='tarin-integrated-portrait-measure-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
environment = {
    'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port), 'BLENDER_MCP_RUNTIME_DIR': str(tmp / 'runtime'),
    'BLENDER_MCP_AUTO_RESTORE': 'false', 'BLENDER_MCP_MANAGE_EXTERNAL': 'false',
    'BLENDER_RENDER_DEVICE': 'CPU', 'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true',
}
model = 'openai/gpt-6.2-sol'
manager = CheckpointManager(base / 'production-02')
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=tmp, mcp_env=environment,
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    checkpoints=manager, rpc_timeout_sec=170,
)
try:
    for record in checkpoint_audits:
        name = record['checkpoint_id']
        saved = manager.verify(name)
        assert saved.sha256 == record['sha256']
        executor.load_checkpoint(name)
        result_path = tmp / (name + '.json')
        code = executor._scene_expr() + f'report_path={str(result_path)!r}\n'
        base_probe = (directory.with_name('c174-lower-face-structure') / 'blender_measure_lower_face.py').read_text()
        shared = {'evaluated_tree', 'sample'}
        code += '\n\n'.join(ast.get_source_segment(base_probe, node) for node in ast.parse(base_probe).body
                               if isinstance(node, ast.FunctionDef) and node.name in shared)
        code += '\n' + (directory / 'blender_measure_portrait.py').read_text()
        summary = executor.util(code, label='measure_lid_support_nasal_profile_and_muzzle_planes')
        facts = json.loads(result_path.read_text())
        assert summary['front_sections'] >= 50 and summary['profile_sections'] >= 24
        proofs[name] = {'checkpoint_sha256': saved.sha256, 'measurements': facts}
    with (directory / 'integrated-portrait-measurements.json').open('x') as output:
        json.dump({'checkpoints': proofs}, output, separators=(',', ':'))
        output.write('\n')
    print(summary)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
