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
directory = Path(__file__).resolve().parent
base = directory.parent.parent
trial_path = directory / 'blender-revision-validation.json'
trial = json.loads(trial_path.read_text())
manager = CheckpointManager(base / 'production-02')
saved = manager.verify('ckpt_175')
assert saved.sha256 == trial['source_sha256']
assert all(row['technical_pass'] for row in trial['form']['variants'])
tmp = Path(tempfile.mkdtemp(prefix='tarin-c175-surface-marks-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=tmp, checkpoints=manager, rpc_timeout_sec=170,
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
             'BLENDER_MCP_RUNTIME_DIR': str(tmp / 'runtime'), 'BLENDER_MCP_AUTO_RESTORE': 'false',
             'BLENDER_MCP_MANAGE_EXTERNAL': 'false'},
)
try:
    executor.load_checkpoint('ckpt_175')
    result_path = tmp / 'marks.json'
    prefix = executor._scene_expr() + f'trial_path={str(trial_path)!r}\nreport_path={str(result_path)!r}\n'
    result = executor.util(prefix + (directory / 'blender_measure_surface_marks.py').read_text(),
                           label='attribute_under_eye_grooves_and_alar_pinches_to_evaluated_surface')
    facts = json.loads(result_path.read_text())
    assert result['variants'] == ['source', 'moderate', 'full'] and result['sample_regions'] == 6
    facts['checkpoint_sha256'] = saved.sha256
    facts['trial_report_sha256'] = sha256(trial_path.read_bytes()).hexdigest()
    facts['render_sha256'] = {p.name: sha256(p.read_bytes()).hexdigest()
                              for p in sorted((directory / 'renders').glob('*detail_eyes*'))}
    with (directory / 'surface-mark-measurements.json').open('x') as output:
        json.dump(facts, output, indent=2)
        output.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
