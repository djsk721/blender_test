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
checkpoint_id = 'ckpt_140'
manager = CheckpointManager(base / 'production-02')
source = manager.verify(checkpoint_id)
ear_report = base / 'face-native-c140-actual-editable-ear-seat-and-lobes-validation.json'
registered_cages = base / 'face-native-c134-c170-registered-surface-mapped-study.json'
operations = base / 'face-native-c169-neutral-mouth-assembly-production-controls.json'
map_gap = sys.argv[1:] == ['--map-gap']
native_rebuild = sys.argv[1:] == ['--native-rebuild']
assert not sys.argv[1:] or map_gap or native_rebuild
if native_rebuild:
    publication = directory / 'native-c140-oral-rebuild-validation.json'
elif map_gap:
    publication = directory / 'preserved-oral-gap-map.json'
else:
    publication = directory / 'preserved-oral-replay-validation.json'
operation = ''
contact = {}
author = None
if native_rebuild:
    receipt = directory / 'native-c140-oral-rebuild-response.json'
    author = json.loads(receipt.read_text())
    assert not author['failure'] and author['source_sha256'] == source.sha256
    reply = author['response']
    assert reply['effective_model_id'] == 'openai/gpt-6.2-sol#high'
    assert set(reply['native_skills_loaded']) == {'character-artist', 'retopology', 'sculpting'}
    for filename in ('preserved-oral-gap-map.json', 'preserved-oral-replay-validation.json'):
        assert sha256((directory / filename).read_bytes()).hexdigest() == author['measurements'][filename]
    assert sha256(ear_report.read_bytes()).hexdigest() == author['measurements'][ear_report.name]
    contact, = json.loads((directory / 'preserved-oral-gap-map.json').read_text())['measurements']['variants']
    assert contact['strength'] == .85
    contact = contact['contact_map']
    operation = _extract_json(reply['text'])['operation_code']
    parsed = ast.parse(operation)
    assert any(isinstance(n, ast.FunctionDef) and n.name == 'plan_c140_oral_contact' for n in parsed.body)
    allowed_modules = {'math', 'mathutils', 'collections', 'statistics', 'bisect', 'heapq'}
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
ear_proof = json.loads(ear_report.read_text())
assert ear_proof['verification']['gate'] == 'PASS' and source.sha256 == ear_proof['candidate_sha256']
assert all(row['openings'] == row['maximum_depth_displacement_mm'] == 0
           for row in ear_proof['verification']['protected_existing_face_and_mouth'].values())
cages = json.loads(registered_cages.read_text())
assert cages['ckpt_134']['sha256'] == ear_proof['source_sha256']
match = cages['ckpt_170']['form']
old = {i for eye in match['orbital_ring_rows'].values() for row in eye.values() for i in row['ids']}
values = json.loads(operations.read_text())['SM_BaseBody']
mouth_delta = {int(i): v for channel in values.values() for i, v in channel.items() if int(i) not in old}
assert len(mouth_delta) == 15

temp = Path(tempfile.mkdtemp(prefix='tarin-c140-oral-replay-'))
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
def extract(filename, names):
    text = (directory.parent / filename).read_text()
    return '\n\n'.join(ast.get_source_segment(text, node) for node in ast.parse(text).body
                       if isinstance(node, ast.FunctionDef) and node.name in names)

try:
    executor.load_checkpoint(checkpoint_id)
    result_path = temp / 'oral-trials.json'
    code = executor._scene_expr() + f'offsets={mouth_delta!r}\nreport_path={str(result_path)!r}\n'
    code += f"registered_topology={match['topology_sha256']!r}\nmap_gap={map_gap!r}\n"
    code += f'native_rebuild={native_rebuild!r}\nauthored_contact={contact!r}\n'
    code += f'render_dir={str(directory / "native-rebuild-renders")!r}\n'
    code += '\n\n'.join((
        extract('c173-orbital-volume-design/blender_compound_revision.py', {'measure_mesh'}),
        extract('c173-tangent-stitch-repair/blender_repair.py',
                {'independent_overlaps', 'triangle_integrity', 'oral_counts'}),
        operation,
        (directory / 'blender_oral_replay.py').read_text(),
    ))
    proof = executor.util(code, label='test_only_the_registered_15_internal_mouth_controls_on_C140')
    raw = json.loads(result_path.read_text())
    assert proof['restored'] and raw['cage_matches_registered_topology']
    with publication.open('x') as output:
        json.dump({'source_checkpoint': checkpoint_id, 'source_sha256': source.sha256,
                   'ear_proof_sha256': sha256(ear_report.read_bytes()).hexdigest(),
                   'source_controls_sha256': sha256(operations.read_bytes()).hexdigest(),
                   'model_author_session': author['response']['session_id'] if author else None,
                   'executed_operation_sha256': sha256(operation.encode()).hexdigest() if operation else None,
                   'measurements': raw}, output, indent=2)
        output.write('\n')
    print(proof)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=temp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
