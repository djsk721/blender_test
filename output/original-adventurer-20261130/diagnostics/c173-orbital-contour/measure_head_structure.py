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
repair = Path(__file__).resolve().parent
verified = json.loads((repair / 'reopened-validation.json').read_text())
assert verified['verification']['gate'] == 'PASS'
source = repair / verified['scene_file']
source_hash = sha256(source.read_bytes()).hexdigest()
assert source_hash == verified['scene_sha256']
design_file = repair / 'independent-head-structure.json'
assert not json.loads(design_file.read_text())['failure']
run = Path(tempfile.mkdtemp(prefix='tarin-brow-to-cheek-planes-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
environment = {
    'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port), 'BLENDER_MCP_RUNTIME_DIR': str(run / 'runtime'),
    'BLENDER_MCP_AUTO_RESTORE': 'false', 'BLENDER_MCP_MANAGE_EXTERNAL': 'false',
    'BLENDER_RENDER_DEVICE': 'CPU', 'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true',
}
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=run, mcp_env=environment,
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    checkpoints=CheckpointManager(base / 'production-02'), rpc_timeout_sec=160,
)
try:
    canon = str(source.resolve())
    executor.util(
        f'bpy.ops.wm.open_mainfile(filepath={canon!r}, use_scripts=False, load_ui=False)\n'
        "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
        label='open_reopened_tarin_contour_revision',
    )
    temp_output = run / 'measurements.json'
    contour_study = repair / 'blender-revision-validation.json'
    code = executor._scene_expr() + f'study_path={str(contour_study)!r}\nreport_path={str(temp_output)!r}\n'
    code += repair.joinpath('blender_measure_head_structure.py').read_text()
    status = executor.util(code, label='measure_tarin_brow_to_cheek_depth_and_turning_planes')
    facts = json.loads(temp_output.read_text())
    assert status['valid_rows'] == 30 and len(facts['hemisphere_sections']) == 2
    with Path(__file__).with_name('reopened-head-structure-measurements.json').open('x') as output:
        json.dump({
            'source_sha256': source_hash, 'source': str(source.relative_to(base)),
            'independent_review_sha256': sha256(design_file.read_bytes()).hexdigest(),
            'source_contour_study_sha256': sha256(contour_study.read_bytes()).hexdigest(), 'measurements': facts,
        }, output, indent=2)
        output.write('\n')
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=run / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
