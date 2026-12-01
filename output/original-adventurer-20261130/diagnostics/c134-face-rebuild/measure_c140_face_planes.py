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

root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
measured = folder / 'saved-c140-midface-foundation-validation.json'
gate = folder / 'formal-midface-review/face-gate-report.json'
proof = json.loads(measured.read_text())['saved_foundation']
current = folder / proof['file']
assert proof['sha256'] == sha256(current.read_bytes()).hexdigest() == json.loads(gate.read_text())['candidate_sha256']
tmp = Path(tempfile.mkdtemp(prefix='tarin-c140-face-plane-probe-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=tmp, rpc_timeout_sec=180,
    checkpoints=CheckpointManager(base / 'production-02'),
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port), 'BLENDER_MCP_RUNTIME_DIR': str(tmp / 'runtime'),
             'BLENDER_MCP_AUTO_RESTORE': 'false', 'BLENDER_MCP_MANAGE_EXTERNAL': 'false',
             'BLENDER_RENDER_DEVICE': 'CPU', 'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
try:
    result = executor.util(
        f'bpy.ops.wm.open_mainfile(filepath={str(current)!r}, use_scripts=False, load_ui=False)\n'
        "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
        label='open_the_reviewed_C140_face_for_cheek_muzzle_measurement',
    )
    assert Path(result['opened']) == current
    tmp_output = tmp / 'planes.json'
    path = folder.parent / 'c173-orbital-volume-design/blender_compound_revision.py'
    contents = path.read_text()
    capture = next(ast.get_source_segment(contents, n) for n in ast.parse(contents).body
                   if isinstance(n, ast.FunctionDef) and n.name == 'measure_mesh')
    prefix = executor._scene_expr() + f'report_path={str(tmp_output)!r}\n'
    prefix += f'expected_head={proof["reopened_geometry"]["body_evaluated_geometry"]!r}\n'
    prefix += f'output_renders={str(folder / "muzzle-plane-renders")!r}\n'
    result = executor.util(
        '\n\n'.join((prefix, capture, (folder / 'blender_measure_c140_face_planes.py').read_text())),
        label='measure_the_current_nasal_lip_and_jaw_planes',
    )
    assert result['recovered_face_rays'] >= 300 and result['details'] == 3
    payload = json.loads(tmp_output.read_text())
    with (folder / 'c140-current-face-planes.json').open('x') as output:
        json.dump({'candidate_sha256': proof['sha256'], 'review_sha256': sha256(gate.read_bytes()).hexdigest(),
                   'source_reopen_sha256': sha256(measured.read_bytes()).hexdigest(), 'measurements': payload},
                  output, indent=2)
        output.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
