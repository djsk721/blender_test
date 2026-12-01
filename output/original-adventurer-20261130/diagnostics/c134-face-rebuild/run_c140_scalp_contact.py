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
history = manager.verify('ckpt_141')
proof = directory / 'saved-c140-lid-foundation-validation.json'
existing = base / 'face-native-c140-lip-and-hairline-editable-controls.json'
previous = base / 'face-native-c141-actual-lip-and-hairline-reopen-validation.json'
selection = base / 'face-native-c140-lip-and-hairline-production-selection.json'

def digest(file):
    return sha256(file.read_bytes()).hexdigest()

current = json.loads(proof.read_text())
saved = current['saved_foundation']
source = directory / saved['file']
assert digest(source) == saved['sha256']
older = json.loads(previous.read_text())
assert older['candidate_sha256'] == history.sha256
assert current['source_sha256'] == older['source_sha256'] == manager.verify('ckpt_140').sha256
assert json.loads(selection.read_text())['artifact_sha256'][existing.name] == digest(existing)
hair = {name: next(iter(key.values())) for name, key in json.loads(existing.read_text())['shape_key_tables'].items()
        if name.startswith('SM_Hair_')}
assert {name: len(offsets) for name, offsets in hair.items()} == {
    'SM_Hair_CroppedScalp': 102, 'SM_Hair_CrownRoll': 16, 'SM_Hair_BrowRoll': 11, 'SM_Hair_NapeRoll': 59,
}
assert all(name in older['verification']['exact_scoped_meshes'] for name in hair)

tmp = Path(tempfile.mkdtemp(prefix='tarin-c140-scalp-contact-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=tmp, checkpoints=manager, rpc_timeout_sec=240,
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
             'BLENDER_MCP_RUNTIME_DIR': str(tmp / 'runtime'), 'BLENDER_MCP_AUTO_RESTORE': 'false',
             'BLENDER_MCP_MANAGE_EXTERNAL': 'false', 'BLENDER_RENDER_DEVICE': 'CPU',
             'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
try:
    executor.load_checkpoint('ckpt_141')
    remembered = executor.util(
        executor._scene_expr() + f'names={list(hair)!r}\n'
        "print('__ORCH_JSON__:' + json.dumps({n: bc.evaluated_mesh_fingerprint(scene.objects[n]) for n in names}))",
        label='capture_verified_historical_hair_geometry',
    )
    assert set(remembered) == set(hair)
    opened = executor.util(
        f'bpy.ops.wm.open_mainfile(filepath={str(source)!r}, use_scripts=False, load_ui=False)\n'
        "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
        label='open_reopened_C140_face_for_the_scalp_interface',
    )
    assert Path(opened['opened']) == source
    render_dir = directory / 'scalp-contact-renders'
    raw_report = tmp / 'head.json'
    variables = {'hair_world_um': hair, 'expected_hair': remembered, 'report_path': str(raw_report),
                 'render_dir': str(render_dir), 'head_fingerprint': saved['reopened_geometry']['body_evaluated_geometry']}
    prefix = executor._scene_expr() + '\n'.join(f'{k}={v!r}' for k,v in variables.items()) + '\n'
    shared = (directory.with_name('c173-orbital-volume-design') / 'blender_compound_revision.py').read_text()
    measure = next(ast.get_source_segment(shared, n) for n in ast.parse(shared).body
                   if isinstance(n, ast.FunctionDef) and n.name == 'measure_mesh')
    operation = '\n\n'.join((prefix, measure, (directory / 'blender_c140_scalp_contact.py').read_text()))
    result = executor.util(operation, label='replay_the_verified_temple_and_nape_fit_on_the_current_head')
    details = json.loads(raw_report.read_text())
    assert result['variants'] == 2 and details['source_restored']
    with (directory / 'scalp-contact-validation.json').open('x') as output:
        json.dump({'source_sha256': saved['sha256'], 'historical_checkpoint': 'ckpt_141',
                   'historical_sha256': history.sha256, 'control_sha256': digest(existing),
                   'source_reopen_sha256': digest(proof), 'study': details}, output, indent=2)
        output.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
