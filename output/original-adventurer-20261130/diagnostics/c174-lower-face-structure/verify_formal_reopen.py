import ast
from hashlib import sha256
import json
from pathlib import Path
import socket
import sys
import tempfile

from blender_orchestration.sequential_benchmark import BlenderSessionResetter
from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.provenance import GPT_FIRST_PROFILE, ProvenanceLedger, validate_model_roles


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
directory = Path(__file__).resolve().parent
validation = json.loads((directory / 'reopened-validation.json').read_text())
assert validation['verification']['gate'] == 'PASS'
approved = directory / validation['scene_file']
assert sha256(approved.read_bytes()).hexdigest() == validation['scene_sha256']
manager = CheckpointManager(base / 'production-02')
candidate = manager.verify(sys.argv[1])
assert candidate.stage == 'face'
formal_result = directory / 'formal-reopen-validation.json'
assert not formal_result.exists()
shared = (base / 'diagnostics/c173-tangent-stitch-repair/blender_save_verify.py').read_text()
parts = {'inherited_body', 'inherited_objects', 'lips'}
body_signatures = '\n\n'.join(
    ast.get_source_segment(shared, node) for node in ast.parse(shared).body
    if isinstance(node, ast.FunctionDef) and node.name in parts
)
assert len(body_signatures) > 1000
model = 'openai/gpt-6.2-sol'


def inspect(filepath):
    runtime = Path(tempfile.mkdtemp(prefix='tarin-exact-formal-reopen-'))
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    environment = {
        'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port), 'BLENDER_MCP_RUNTIME_DIR': str(runtime / 'runtime'),
        'BLENDER_MCP_AUTO_RESTORE': 'false', 'BLENDER_MCP_MANAGE_EXTERNAL': 'false',
        'BLENDER_RENDER_DEVICE': 'CPU', 'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true',
    }
    executor = BlenderExecutor(
        project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=runtime,
        mcp_env=environment, ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
        checkpoints=manager, rpc_timeout_sec=180,
    )
    try:
        code = f'bpy.ops.wm.open_mainfile(filepath={str(filepath)!r}, use_scripts=False, load_ui=False)\n'
        code += executor._scene_expr()
        code += (
            'from hashlib import sha256\nfrom struct import pack\nfrom mathutils.bvhtree import BVHTree\n'
            "body = scene.objects['SM_BaseBody']\nkey_name = None\n"
        )
        code += body_signatures + '\n'
        code += (directory.with_name('c173-brow-malar-contact') / 'blender_inspect_formal_reopen.py').read_text()
        return executor.util(code, label='independently_reopen_and_identify_tarin_face_scene')
    finally:
        executor.close()
        BlenderSessionResetter(project_root=root, runtime_dir=runtime / 'runtime', blender_port=port).reset_for_next_model(
            start_fresh_blender=False,
        )


expected = inspect(approved.resolve())
actual = inspect(Path(candidate.path).resolve())
matched = {name: value == actual.get(name) for name, value in expected.items()}
linked = {
    'formal_checkpoint': candidate.checkpoint_id, 'formal_sha256': candidate.sha256,
    'independent_scene_sha256': validation['scene_sha256'], 'validation_groups_equal': matched,
    'shape_keys': actual['shape_keys'], 'verified_mesh_count': len(actual['other_scene_meshes']) + 1,
    'expected_geometry_sha256': expected['evaluated_geometry'],
    'actual_geometry_sha256': actual['evaluated_geometry'], 'mouth_aperture': actual['mouth_aperture'],
    'release_face_geometry': 'PASS' if all(matched.values()) else 'FAIL',
}
with formal_result.open('x') as output:
    json.dump(linked, output, indent=2)
    output.write('\n')
assert all(matched.values()), matched
print(candidate.checkpoint_id, linked['release_face_geometry'])
