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
proof_path = folder / 'saved-c140-dorsal-lower-planes-validation.json'
profile_fit = sys.argv[1:] == ['--profile-fit']
refit = sys.argv[1:] == ['--refit'] or profile_fit
round_medial = sys.argv[1:] == ['--rounded-medial']
medial = sys.argv[1:] == ['--medial-canthus'] or round_medial
assert not sys.argv[1:] or refit or medial
initial_author = folder / 'native-c140-lid-shell-response.json'
initial_study = folder / 'native-c140-lid-shell-validation.json'
initial_review = folder / 'native-c140-lid-shell-blind-review/independent-review.json'
kind = ('medial-rounding' if round_medial else 'medial-canthus' if medial else
        'lid-shell-profile-fit' if profile_fit else 'lid-shell-refit' if refit else 'lid-shell')
medial_author = folder / 'native-c140-medial-canthus-response.json'
author_path = (folder / 'native-c140-medial-rounding-response.json' if round_medial else medial_author if medial else
               folder / 'native-c140-lid-shell-refit-response.json' if refit else initial_author)
unfitted_profile = folder / 'native-c140-lid-shell-refit-validation.json'
study_path = folder / f'native-c140-{kind}-validation.json'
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
    folder / 'formal-dorsal-lower-planes-review/face-gate-report.json', folder / 'formal-dorsal-lower-planes-review/renders/evidence.json',
    folder / 'native-c140-orbital-transition-blind-review/independent-review.json',
    folder / 'native-c140-joined-lid-retune-blind-review/independent-review.json', base / 'design-spec.md',
)
if refit:
    inputs = (proof_path, initial_author, initial_study, initial_review)
if medial:
    inputs = (
        proof_path, folder / 'saved-c140-support-ring-validation.json', folder / 'c140-facial-reblock-orbital-sections.json',
        folder / 'native-c140-lid-finish-validation.json', folder / 'native-c140-lid-finish-blind-review/independent-review.json',
        folder / 'native-c140-lid-shell-profile-fit-validation.json',
    )
if round_medial:
    inputs = (proof_path, medial_author, folder / 'native-c140-medial-canthus-validation.json',
              folder / 'native-c140-medial-canthus-blind-review/independent-review.json')
assert not author['failure'] and {str(p.relative_to(base)):digest(p) for p in inputs} == author['inputs']
if profile_fit:
    previous_refit = json.loads(unfitted_profile.read_text())
    assert previous_refit['source_sha256'] == proof['sha256']
    assert previous_refit['author_receipt_sha256'] == digest(author_path)
    assert all({n for n,f in v['checks'].items() if not f} == {'maintained_iris_and_globe_visibility'}
               for v in previous_refit['study']['variants'][1:])
    assert all(all(n.endswith('/side') for n,f in v['visibility_checks'].items() if not f)
               for v in previous_refit['study']['variants'][1:])
model = 'openai/gpt-6.2-sol'
response = author['response']
assert response['effective_model_id'] == model + '#medium'
assert set(response['native_skills_loaded']) == {'character-artist', 'stylized-style', 'sculpting', 'retopology'}
recipe = _extract_json(response['text'])
if round_medial:
    original_medial = json.loads(medial_author.read_text())
    assert original_medial['source_sha256']==proof['sha256'] and not original_medial['failure']
    lines = _extract_json(original_medial['response']['text'])['operation_code'].splitlines()
    replacements = recipe['replacements']
    assert 1 <= len(replacements) <= 6
    for patch in replacements:
        before, after = patch['old'].strip(), patch['new'].strip()
        assert '\n' not in before and '\n' not in after and '\r' not in after
        index, = (i for i, line in enumerate(lines) if line.strip()==before)
        indentation = lines[index][:-len(before)]
        assert indentation and before and after
        lines[index] = indentation+after
    operation = '\n'.join(lines)
else:
    operation = recipe['operation_code']
tree = ast.parse(operation)
assert any(isinstance(node, ast.FunctionDef) and node.name == 'plan_tarin_lid_shell' for node in tree.body)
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

tmp = Path(tempfile.mkdtemp(prefix=f'tarin-c140-{kind}-'))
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
        label='open_the_verified_face_for_eyelid_shell_retopology',
    )
    assert Path(opened['opened']) == source
    raw = tmp / 'lid-shell.json'
    expected = dict(proof['reopened_geometry'])
    expected_uv = expected.pop('temple_uv')
    expected_skin = expected.pop('skin_finish')
    prefix = executor._scene_expr() + '\n'.join(f'{key}={value!r}' for key, value in {
        'expected_geometry': expected, 'expected_uv': expected_uv, 'expected_skin': expected_skin,
        'orbits': proof['orbital_rows_after_patch'], 'refit': refit, 'profile_fit': profile_fit, 'medial': medial,
        'report_path': str(raw), 'render_dir': str(folder / f'native-c140-{kind}-renders'),
    }.items()) + '\n'

    functions = []
    for name, wanted in (
        ('blender_c140_crease_patch.py', 'source_face_data'),
        ('blender_c140_crease_patch.py', 'polygon_signature'),
        ('blender_c140_crease_patch.py', 'vertex_state'),
        ('blender_c140_lower_lid_loft.py', 'split_polygon'),
        ('blender_c140_lower_lid_loft.py', 'update_mesh_with_support'),
        ('blender_c140_lower_lid_loft.py', 'geometrical_overlap'),
        ('blender_c140_lower_lid_loft.py', 'ocular_contacts'),
        ('blender_c140_malar_nasal_muzzle.py', 'normal_alignment'),
        ('../c173-orbital-volume-design/blender_compound_revision.py', 'signed_clearance'),
        ('../c173-orbital-volume-design/blender_compound_revision.py', 'aperture'),
        ('blender_c140_joined_lid_fit.py', 'signed_globe'),
        ('blender_c140_joined_lid_fit.py', 'fit_contact'),
        ('blender_c140_joined_lid_fit.py', 'triangle_texture_coordinates'),
        ('blender_c140_joined_lid_fit.py', 'connected_samples'),
        ('blender_c140_joined_lid_fit.py', 'sight'),
        ('blender_c140_joined_lid_fit.py', 'orbital_profile'),
        ('blender_c140_joined_lid_fit.py', 'render_views'),
        ('blender_c140_temple_uv.py', 'temple_uv_snapshot'),
        ('blender_c140_orbital_rebuild.py', 'skin_finish_snapshot'),
        ('../c173-orbital-volume-design/blender_compound_revision.py', 'measure_mesh'),
        ('../c173-tangent-stitch-repair/blender_repair.py', 'oral_counts'),
    ):
        source_text = (folder / name).read_text()
        functions.append(next(ast.get_source_segment(source_text, node) for node in ast.parse(source_text).body
                              if isinstance(node, ast.FunctionDef) and node.name == wanted))
    snapshots = (folder / 'blender_verify_oral_foundation.py').read_text()
    script = (folder / 'blender_c140_lid_shell.py').read_text()
    code = '\n\n'.join((prefix, 'from mathutils.bvhtree import BVHTree', snapshots, *functions, operation, script))
    result = executor.util(code, label='retopologize_and_fit_the_connected_eyelid_shell')
    study = json.loads(raw.read_text())
    assert study['source_restored'] and result['source_restored'] and digest(source) == proof['sha256']
    record = {'source_sha256': proof['sha256'], 'source_validation_sha256': digest(proof_path), 'study': study,
              'author_receipt_sha256': digest(author_path), 'model_author_session': response['session_id'],
              'operation_sha256': sha256(operation.encode()).hexdigest()}
    record['input_digests_by_path'] = {str(p.relative_to(base)):digest(p) for p in inputs}
    if profile_fit:
        record['unfitted_profile_sha256'] = digest(unfitted_profile)
    with study_path.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
