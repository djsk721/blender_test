from hashlib import sha256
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
audit = json.loads((base / 'production-review-continuation-121.json').read_text())
checkpoint_audits = (audit['latest_reviewed_face'],)
assert [item['checkpoint_id'] for item in checkpoint_audits] == ['ckpt_174']
proofs = {}
tmp = Path(tempfile.mkdtemp(prefix='tarin-lower-face-structure-'))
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
        code += (directory / 'blender_measure_lower_face.py').read_text()
        summary = executor.util(code, label='measure_muzzle_and_jaw_to_neck_cross_sections')
        facts = json.loads(result_path.read_text())
        assert summary['side_sections'] > 20 and summary['front_sections'] >= 20
        proofs[name] = {'checkpoint_sha256': saved.sha256, 'measurements': facts}
    with (directory / 'lower-face-structure-measurements.json').open('x') as output:
        json.dump({'checkpoints': proofs}, output, separators=(',', ':'))
        output.write('\n')
    print(summary)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
