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
base = root / 'output/original-adventurer-20261130'
directory = Path(__file__).resolve().parent
proof = json.loads((directory / 'connected-lid-rail-feasibility.json').read_text())['checkpoints']['ckpt_174']
assert proof['measurements']['new_vertices'] == proof['measurements']['new_quads'] == 128
manager = CheckpointManager(base / 'production-02')
latest = manager.verify('ckpt_174')
assert latest.sha256 == proof['checkpoint_sha256']
atlas_file = base / 'face-native-c134-c170-registered-surface-mapped-study.json'
atlas = json.loads(atlas_file.read_text())['ckpt_170']['form']['orbital_ring_rows']
indices = {side: [rows[str(col)]['ids'] for col in range(64)] for side, rows in atlas.items()}
publication = directory / 'Tarin_Vey_connected_lid_topology.blend'
evidence = directory / 'reopened-connected-base.json'
assert not publication.exists() and not evidence.exists()
model = 'openai/gpt-6.2-sol'
build_script = (directory / 'blender_measure_native_subdivision.py').read_text()
prefix_digest = next(ast.get_source_segment(build_script, node) for node in ast.parse(build_script).body
                     if isinstance(node, ast.FunctionDef) and node.name == 'stored_body_prefix')


def run(label, filepath, operation):
    temp = Path(tempfile.mkdtemp(prefix='tarin-connected-topology-' + label + '-'))
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    environment = {
        'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port), 'BLENDER_MCP_RUNTIME_DIR': str(temp / 'runtime'),
        'BLENDER_MCP_AUTO_RESTORE': 'false', 'BLENDER_MCP_MANAGE_EXTERNAL': 'false',
        'BLENDER_RENDER_DEVICE': 'CPU', 'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true',
    }
    executor = BlenderExecutor(
        project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=temp, mcp_env=environment,
        ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
        checkpoints=manager, rpc_timeout_sec=180,
    )
    try:
        code = f'bpy.ops.wm.open_mainfile(filepath={str(Path(filepath).resolve())!r}, use_scripts=False, load_ui=False)\n'
        code += executor._scene_expr() + operation
        return executor.util(code, label=label)
    finally:
        executor.close()
        BlenderSessionResetter(project_root=root, runtime_dir=temp / 'runtime', blender_port=port).reset_for_next_model(
            start_fresh_blender=False,
        )


with tempfile.TemporaryDirectory(prefix='tarin-lid-build-report-') as transient:
    report_path = Path(transient) / 'build.json'
    variables = {'orbital_ids': indices, 'report_path': str(report_path), 'publish_artifact': str(publication)}
    operation = '\n'.join(f'{k}={v!r}' for k, v in variables.items()) + '\n' + build_script
    status = run('write_connected_lid_topology_blend', latest.path, operation)
    built = json.loads(report_path.read_text())
assert status['new_vertices'] == built['new_vertices'] == 128
assert built['interpolated_shape_layer_max_error_m'] == 0.
values = {'section_ids': built['inserted_ids'], 'orbital_ids': indices, 'source_prefix': built['source_prefix_sha256'],
          'original_counts': built['original_counts'], 'expected_uv_layers': built['uv_layers_in_edit_mesh']}
verify = '\n'.join(f'{k}={v!r}' for k, v in values.items()) + '\n'
verify += 'from hashlib import sha256\nfrom struct import pack\n' + prefix_digest + '\n'
verify += (directory / 'blender_verify_connected_base.py').read_text()
verified = run('independently_reopen_connected_lid_topology', publication, verify)
assert verified['gate'] == 'PASS' and verified['inserted_vertices'] == 128
with evidence.open('x') as output:
    json.dump({
        'source_checkpoint': 'ckpt_174', 'source_sha256': latest.sha256,
        'scene': publication.name, 'scene_sha256': sha256(publication.read_bytes()).hexdigest(),
        'registered_atlas_sha256': sha256(atlas_file.read_bytes()).hexdigest(),
        'build': built, 'reopened_verification': verified,
    }, output, indent=2)
    output.write('\n')
print(publication)
