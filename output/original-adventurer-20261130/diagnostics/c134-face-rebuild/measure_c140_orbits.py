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
directory = Path(__file__).resolve().parent
base = directory.parent.parent
manager = CheckpointManager(base / 'production-02')
checkpoint = manager.verify('ckpt_140')
ear_proof = base / 'face-native-c140-actual-editable-ear-seat-and-lobes-validation.json'
proof = json.loads(ear_proof.read_text())
assert proof['candidate_sha256'] == checkpoint.sha256 and proof['verification']['gate'] == 'PASS'
atlas = base / 'face-native-c134-c170-registered-surface-mapped-study.json'
c140_layout = json.loads(atlas.read_text())['ckpt_170']['form']['orbital_ring_rows']
rows = {side: [c140_layout[side][str(c)]['ids'] for c in range(64)] for side in ('L', 'R')}
temp = Path(tempfile.mkdtemp(prefix='tarin-c140-orbit-work-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=temp, checkpoints=manager, rpc_timeout_sec=180,
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
             'BLENDER_MCP_RUNTIME_DIR': str(temp / 'runtime'), 'BLENDER_MCP_AUTO_RESTORE': 'false',
             'BLENDER_MCP_MANAGE_EXTERNAL': 'false', 'BLENDER_RENDER_DEVICE': 'CPU',
             'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
try:
    executor.load_checkpoint('ckpt_140')
    output_file = temp / 'orbits.json'
    shared = (directory.with_name('c173-orbital-volume-design') / 'blender_compound_revision.py').read_text()
    capture_mesh = next(ast.get_source_segment(shared, n) for n in ast.parse(shared).body
                        if isinstance(n, ast.FunctionDef) and n.name == 'measure_mesh')
    prefix = executor._scene_expr() + f'rails={rows!r}\nreport_path={str(output_file)!r}\n'
    operation = '\n\n'.join((prefix, capture_mesh, (directory / 'blender_measure_c140_orbits.py').read_text()))
    summary = executor.util(operation, label='measure_real_C140_tarsal_and_canthal_sections')
    assert summary == {'registered_orbital_vertices': 1664, 'sections': 96, 'shape_keys': 39}
    with (directory / 'c140-orbital-sections.json').open('x') as output:
        json.dump({
            'source_checkpoint': checkpoint.checkpoint_id, 'source_sha256': checkpoint.sha256,
            'orbit_mesh_registration_sha256': sha256(atlas.read_bytes()).hexdigest(),
            'post_ear_proof_sha256': sha256(ear_proof.read_bytes()).hexdigest(),
            'measurements': json.loads(output_file.read_text()),
        }, output, indent=2)
        output.write('\n')
    print(summary)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=temp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
