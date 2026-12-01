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
manager = CheckpointManager(base / 'production-02')
original = manager.verify('ckpt_174')
proof_path = directory / 'reopened-connected-base.json'
proof = json.loads(proof_path.read_text())
assert proof['source_sha256'] == original.sha256 and proof['reopened_verification']['gate'] == 'PASS'
candidate = directory / proof['scene']
assert sha256(candidate.read_bytes()).hexdigest() == proof['scene_sha256']
atlas = json.loads((base / 'face-native-c134-c170-registered-surface-mapped-study.json').read_text())
orbits = atlas['ckpt_170']['form']['orbital_ring_rows']
insertions = {
    vertex: orbits[side][str(col)]['ids'][6:8]
    for side, rail in proof['build']['inserted_ids'].items()
    for col, vertex in enumerate(rail)
}
scratch = Path(tempfile.mkdtemp(prefix='tarin-connected-uv-proof-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
environment = {
    'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port), 'BLENDER_MCP_RUNTIME_DIR': str(scratch / 'runtime'),
    'BLENDER_MCP_AUTO_RESTORE': 'false', 'BLENDER_MCP_MANAGE_EXTERNAL': 'false',
    'BLENDER_RENDER_DEVICE': 'CPU', 'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true',
}
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=scratch, mcp_env=environment,
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    checkpoints=manager, rpc_timeout_sec=180,
)
try:
    asset_source = (directory / 'blender_verify_connected_mesh_data.py').read_text()
    dimensions = proof['build']['original_counts']
    saved_baseline = scratch / 'original.json'
    values = {'inserted_connections': insertions, 'original_counts': dimensions, 'baseline_path': str(saved_baseline)}
    for name, filename in (('source', original.path), ('connected', candidate)):
        code = f'bpy.ops.wm.open_mainfile(filepath={str(Path(filename).resolve())!r}, use_scripts=False, load_ui=False)\n'
        code += executor._scene_expr()
        arguments = {**values, 'mode': name}
        code += '\n'.join(f'{k}={v!r}' for k, v in arguments.items()) + '\n' + asset_source
        evidence = executor.util(code, label=f'compare_{name}_mesh_uv_materials_and_evaluated_shape')
    assert evidence['gate'] == 'PASS' and evidence['inserted_quads_per_original'] == 2
    with (directory / 'connected-mesh-data-validation.json').open('x') as output:
        json.dump({'source_sha256': original.sha256, 'connected_scene_sha256': proof['scene_sha256'],
                   'reopen_proof_sha256': sha256(proof_path.read_bytes()).hexdigest(), 'verification': evidence},
                  output, indent=2)
        output.write('\n')
    print(evidence)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=scratch / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
