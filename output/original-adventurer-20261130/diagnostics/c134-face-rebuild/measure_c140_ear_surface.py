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
proof_path = directory / 'saved-c140-midface-foundation-validation.json'
proof = json.loads(proof_path.read_text())['saved_foundation']
source = directory / proof['file']
assert sha256(source.read_bytes()).hexdigest() == proof['sha256']
service = Path(tempfile.mkdtemp(prefix='tarin-c140-ear-atlas-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=service, rpc_timeout_sec=180,
    checkpoints=CheckpointManager(base / 'production-02'),
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
             'BLENDER_MCP_RUNTIME_DIR': str(service / 'runtime'), 'BLENDER_MCP_AUTO_RESTORE': 'false',
             'BLENDER_MCP_MANAGE_EXTERNAL': 'false', 'BLENDER_RENDER_DEVICE': 'CPU',
             'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
try:
    opened = executor.util(
        f'bpy.ops.wm.open_mainfile(filepath={str(source)!r}, use_scripts=False, load_ui=False)\n'
        "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
        label='open_verified_head_to_map_the_two_actual_ear_meshes',
    )
    assert Path(opened['opened']) == source
    report = service / 'exterior.json'
    attrs = {'report_path': str(report), 'render_dir': str(directory / 'ear-surface-renders'),
             'known_meshes': proof['reopened_geometry']['other_meshes']}
    prefix = executor._scene_expr() + '\n'.join(f'{k}={v!r}' for k,v in attrs.items()) + '\n'
    shared = (directory.with_name('c173-orbital-volume-design') / 'blender_compound_revision.py').read_text()
    measure = next(ast.get_source_segment(shared, n) for n in ast.parse(shared).body
                   if isinstance(n, ast.FunctionDef) and n.name == 'measure_mesh')
    probe = (directory / 'blender_measure_c140_ear_surface.py').read_text()
    counts = executor.util('\n\n'.join((prefix, measure, probe)), label='locate_real_ear_relief_and_root_contact')
    assert counts['ear_count'] == 2 and counts['detail_views'] == 4
    with (directory / 'c140-ear-surface-atlas.json').open('x') as output:
        json.dump({'source_scene': source.name, 'source_sha256': proof['sha256'],
                   'source_reopen_sha256': sha256(proof_path.read_bytes()).hexdigest(),
                   'measurements': json.loads(report.read_text())}, output, indent=2)
        output.write('\n')
    print(counts)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=service / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
