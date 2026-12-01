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
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
directory = Path(__file__).resolve().parent
base = directory.parent.parent
manager = CheckpointManager(base / 'production-02')
history = manager.verify('ckpt_141')
nape = sys.argv[1:] == ['--nape-taper']
assert not sys.argv[1:] or nape
proof = directory / ('saved-c140-refined-face-foundation-validation.json' if nape else
                     'saved-c140-lid-foundation-validation.json')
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

operation_code = ''
if nape:
    authored = directory / 'native-c140-nape-taper-response.json'
    author = json.loads(authored.read_text())
    assert not author['failure'] and (author['source_file'], author['source_sha256']) == (saved['file'], saved['sha256'])
    inputs = [proof, directory / 'c140-refined-nape-sections.json', directory / 'formal-refined-review/face-gate-report.json',
              directory / 'scalp-contact-validation.json']
    assert {path.name: digest(path) for path in inputs} == author['measurements']
    native = author['response']
    assert native['effective_model_id'] == 'openai/gpt-6.2-sol#high'
    assert set(native['native_skills_loaded']) == {'character-artist', 'retopology', 'sculpting', 'stylized-style'}
    operation_code = _extract_json(native['text'])['operation_code']
    parsed = ast.parse(operation_code)
    assert any(isinstance(node, ast.FunctionDef) and node.name == 'plan_nape_edge' for node in parsed.body)
    allowed_modules = {'math', 'mathutils', 'collections', 'collections.abc', 'heapq', 'statistics', 'itertools'}
    for node in ast.walk(parsed):
        if isinstance(node, ast.Import):
            assert all(item.name in allowed_modules for item in node.names)
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0 and node.module in allowed_modules
        if isinstance(node, ast.Name):
            assert not node.id.startswith('__') and node.id not in {
                'bpy', 'eval', 'exec', 'open', 'getattr', 'setattr', 'globals', 'locals',
            }
        if isinstance(node, ast.Attribute):
            assert not node.attr.startswith('__')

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
    if not nape:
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
    raw_report = tmp / 'head.json'
    variables = {'report_path': str(raw_report),
                 'head_fingerprint': saved['reopened_geometry']['body_evaluated_geometry']}
    if nape:
        variables.update({'render_dir': str(directory / 'nape-taper-renders'),
                          'expected_meshes': saved['reopened_geometry']['other_meshes']})
    else:
        variables.update({'hair_world_um': hair, 'expected_hair': remembered,
                          'render_dir': str(directory / 'scalp-contact-renders')})
    prefix = executor._scene_expr() + '\n'.join(f'{k}={v!r}' for k,v in variables.items()) + '\n'
    shared = (directory.with_name('c173-orbital-volume-design') / 'blender_compound_revision.py').read_text()
    measure = next(ast.get_source_segment(shared, n) for n in ast.parse(shared).body
                   if isinstance(n, ast.FunctionDef) and n.name == 'measure_mesh')
    if nape:
        repair_path = directory.with_name('c173-tangent-stitch-repair') / 'blender_repair.py'
        repair = repair_path.read_text()
        validation = '\n\n'.join(ast.get_source_segment(repair, node) for node in ast.parse(repair).body
                                if isinstance(node, ast.FunctionDef)
                                and node.name in ('independent_overlaps', 'triangle_integrity'))
        operation = '\n\n'.join((prefix, measure, validation, operation_code,
                                  (directory / 'blender_c140_nape_taper.py').read_text()))
        result = executor.util(operation, label='sculpt_validate_and_render_the_current_nape_transition')
    else:
        operation = '\n\n'.join((prefix, measure, (directory / 'blender_c140_scalp_contact.py').read_text()))
        result = executor.util(operation, label='replay_the_verified_temple_and_nape_fit_on_the_current_head')
    details = json.loads(raw_report.read_text())
    assert result['variants'] == (3 if nape else 2) and details['source_restored']
    validation_file = directory / ('native-c140-nape-taper-validation.json' if nape else 'scalp-contact-validation.json')
    record = {'source_sha256': saved['sha256'], 'source_reopen_sha256': digest(proof), 'study': details}
    if nape:
        record.update({'author_receipt_sha256': digest(authored), 'model_author_session': native['session_id'],
                       'operation_sha256': sha256(operation_code.encode()).hexdigest()})
    else:
        record.update({'historical_checkpoint': 'ckpt_141', 'historical_sha256': history.sha256,
                       'control_sha256': digest(existing)})
    with validation_file.open('x') as output:
        json.dump(record, output, indent=2)
        output.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
