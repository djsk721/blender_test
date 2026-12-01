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
folder = Path(__file__).resolve().parent
base = folder.parent.parent
proof_path = folder / 'saved-c140-malar-nasal-muzzle-validation.json'
retuned = sys.argv[1:] == ['--retuned']
profile_replay = sys.argv[1:] == ['--profile-check']
assert not sys.argv[1:] or profile_replay or retuned
profile_check = profile_replay or retuned
original_author = folder / 'native-c140-joined-lid-fit-response.json'
author_path = folder / 'native-c140-joined-lid-retune-response.json' if retuned else original_author
initial_path = folder / 'native-c140-joined-lid-fit-validation.json'
trial_name = 'joined-lid-retune' if retuned else 'joined-lid-fit-profile' if profile_replay else 'joined-lid-fit'
study_path = folder / f'native-c140-{trial_name}-validation.json'
assert not study_path.exists()

def digest(path):
    return sha256(path.read_bytes()).hexdigest()


proof = json.loads(proof_path.read_text())['saved_foundation']
source = folder / proof['file']
assert digest(source) == proof['sha256']
author = json.loads(author_path.read_text())
assert (author['source_file'], author['source_sha256']) == (source.name, proof['sha256'])
inputs = (
    proof_path, folder / 'saved-c140-support-ring-validation.json', folder / 'c140-facial-reblock-orbital-sections.json',
    base / 'design-spec.md', folder / 'formal-primary-planes-review/face-gate-report.json',
    folder / 'formal-primary-planes-review/renders/evidence.json',
    folder / 'native-c140-globe-supported-blind-review/independent-review.json',
    folder / 'native-c140-canthal-overlap-blind-review/independent-review.json',
    folder / 'native-c140-lower-lid-loft-blind-review/independent-review.json',
)
if retuned:
    inputs = (initial_path, original_author, proof_path)
assert not author['failure'] and {p.name: digest(p) for p in inputs} == author['inputs']
model = 'openai/gpt-6.2-sol'
response = author['response']
assert response['effective_model_id'] == model + '#medium'
assert set(response['native_skills_loaded']) == {'character-artist', 'stylized-style', 'sculpting', 'retopology'}
operation = _extract_json(response['text'])['operation_code']
tree = ast.parse(operation)
assert any(isinstance(node, ast.FunctionDef) and node.name == 'plan_tarin_joined_lid_fit' for node in tree.body)
modules = {'math', 'mathutils'}
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        assert all(item.name in modules for item in node.names)
    if isinstance(node, ast.ImportFrom):
        assert node.level == 0 and node.module in modules
    if isinstance(node, ast.Name):
        assert not node.id.startswith('__') and node.id not in {
            'bpy', 'eval', 'exec', 'open', 'getattr', 'setattr', 'globals', 'locals',
        }
    if isinstance(node, ast.Attribute):
        assert not node.attr.startswith('__')

tmp = Path(tempfile.mkdtemp(prefix='tarin-c140-joined-lid-fit-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=tmp, checkpoints=CheckpointManager(base / 'production-02'),
    rpc_timeout_sec=420, ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
             'BLENDER_MCP_RUNTIME_DIR': str(tmp / 'runtime'), 'BLENDER_MCP_AUTO_RESTORE': 'false',
             'BLENDER_MCP_MANAGE_EXTERNAL': 'false', 'BLENDER_RENDER_DEVICE': 'CPU',
             'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
try:
    opened = executor.util(
        f'bpy.ops.wm.open_mainfile(filepath={str(source)!r}, use_scripts=False, load_ui=False)\n'
        "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
        label='open_the_verified_face_for_the_joined_lid_sculpt',
    )
    assert Path(opened['opened']) == source
    raw = tmp / 'joined-orbital-fit.json'
    expected = dict(proof['reopened_geometry'])
    expected_uv = expected.pop('temple_uv')
    expected_skin = expected.pop('skin_finish')
    prefix = executor._scene_expr() + '\n'.join(f'{key}={value!r}' for key, value in {
        'expected_geometry': expected, 'expected_uv': expected_uv, 'expected_skin': expected_skin,
        'orbits': proof['orbital_rows_after_patch'],
        'report_path': str(raw), 'render_dir': str(folder / f'native-c140-{trial_name}-renders'),
        'profile_check': profile_check, 'retuned': retuned,
    }.items()) + '\n'

    functions = []
    for name, wanted in (
        ('blender_c140_lower_lid_loft.py', 'geometrical_overlap'),
        ('blender_c140_malar_nasal_muzzle.py', 'normal_alignment'),
        ('blender_c140_orbital_rebuild.py', 'component_pairs'),
        ('../c173-orbital-volume-design/blender_compound_revision.py', 'signed_clearance'),
        ('../c173-orbital-volume-design/blender_compound_revision.py', 'aperture'),
        ('blender_c140_temple_uv.py', 'temple_uv_snapshot'),
        ('blender_c140_orbital_rebuild.py', 'skin_finish_snapshot'),
        ('../c173-orbital-volume-design/blender_compound_revision.py', 'measure_mesh'),
        ('../c173-tangent-stitch-repair/blender_repair.py', 'oral_counts'),
    ):
        source_text = (folder / name).read_text()
        functions.append(next(ast.get_source_segment(source_text, node) for node in ast.parse(source_text).body
                              if isinstance(node, ast.FunctionDef) and node.name == wanted))
    snapshots = (folder / 'blender_verify_oral_foundation.py').read_text()
    script = (folder / 'blender_c140_joined_lid_fit.py').read_text()
    code = '\n\n'.join((prefix, 'from mathutils.bvhtree import BVHTree', snapshots, *functions, operation, script))
    result = executor.util(code, label='sculpt_and_validate_the_joined_lids_and_eye_seating')
    study = json.loads(raw.read_text())
    assert study['source_restored'] and result['source_restored'] and digest(source) == proof['sha256']
    record = {'source_sha256': proof['sha256'], 'source_validation_sha256': digest(proof_path), 'study': study,
              'author_receipt_sha256': digest(author_path), 'model_author_session': response['session_id'],
              'operation_sha256': sha256(operation.encode()).hexdigest()}
    if profile_replay:
        initial = json.loads(initial_path.read_text())
        assert initial['source_sha256'] == proof['sha256'] and initial['author_receipt_sha256'] == digest(author_path)
        for a,b in zip(initial['study']['variants'],study['variants'],strict=True):
            assert a['visibility'] == b['visibility'] and a['aperture'] == b['aperture']
            if a['label'] != 'source':
                assert a['offsets_world_mm'] == b['offsets_world_mm'] and a['skin_crossings'] == b['skin_crossings']
        record['initial_fit_validation_sha256'] = digest(initial_path)
    record['input_digests_by_path'] = {str(p.relative_to(base)):digest(p) for p in inputs}
    with study_path.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
