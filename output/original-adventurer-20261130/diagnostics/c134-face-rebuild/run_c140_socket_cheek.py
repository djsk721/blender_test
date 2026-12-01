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
arguments = sys.argv[1:]
assert arguments in ([], ['--side-exposure'], ['--lid-flow-anatomical'], ['--lid-turn'],
                     ['--lid-turn-profile'], ['--lid-turn-retain-rim'], ['--palpebral-contour'],
                     ['--palpebral-iris-fit'], ['--palpebral-profile-clearance'], ['--palpebral-diagnostic'],
                     ['--palpebral-balanced'], ['--palpebral-profile-density'])
palpebral_density = arguments == ['--palpebral-profile-density']
palpebral_balanced = arguments == ['--palpebral-balanced']
palpebral_diagnostic = arguments == ['--palpebral-diagnostic']
profile_clearance = arguments == ['--palpebral-profile-clearance']
iris_fit = arguments == ['--palpebral-iris-fit'] or profile_clearance
palpebral_contour = arguments == ['--palpebral-contour'] or iris_fit or palpebral_diagnostic or palpebral_balanced or palpebral_density
retain_rim = arguments == ['--lid-turn-retain-rim']
profile_turn = arguments == ['--lid-turn-profile']
lid_turn = arguments == ['--lid-turn'] or profile_turn or retain_rim or palpebral_contour
proof_path = folder / ('saved-c140-jaw-fold-validation.json' if lid_turn
                       else 'saved-c140-dorsal-lower-planes-validation.json')
lid_flow = arguments == ['--lid-flow-anatomical']
side_exposure = arguments == ['--side-exposure'] or lid_flow
name = ('palpebral-profile-density' if palpebral_density else 'palpebral-balanced' if palpebral_balanced
        else 'palpebral-diagnostic' if palpebral_diagnostic else
        'palpebral-profile-clearance' if profile_clearance else 'palpebral-iris-fit' if iris_fit
        else 'palpebral-contour' if palpebral_contour
        else 'lid-turn-retain-rim' if retain_rim else 'lid-turn-profile' if profile_turn
        else 'lid-turn' if lid_turn else 'lid-flow-anatomical' if lid_flow
        else 'socket-cheek-side-exposure' if side_exposure else 'socket-cheek')
author_path = folder / ('native-c140-palpebral-contour-response.json' if palpebral_contour else
                        'native-c140-lid-turn-retain-rim-response.json' if retain_rim else
                        'native-c140-lid-turn-response.json' if lid_turn else
                        'native-c140-lid-flow-response.json' if lid_flow else 'native-c140-socket-cheek-response.json')
initial_path = folder / 'native-c140-socket-cheek-validation.json'
study_path = folder / f'native-c140-{name}-validation.json'
assert not study_path.exists()

def digest(path):
    return sha256(path.read_bytes()).hexdigest()


proof = json.loads(proof_path.read_text())['saved_foundation']
source = folder / proof['file']
assert digest(source) == proof['sha256']
author = json.loads(author_path.read_text())
assert (author['source_file'], author['source_sha256']) == (source.name, proof['sha256'])
atlas_path = folder / ('c140-jaw-fold-lid-turn-atlas.json' if lid_turn else 'c140-dorsal-socket-cheek-atlas.json')
inputs = (
    proof_path, atlas_path, folder / 'formal-dorsal-lower-planes-review/face-gate-report.json',
    folder / 'formal-dorsal-lower-planes-review/renders/evidence.json',
    folder / 'native-c140-medial-rounding-blind-review/independent-review.json',
    folder / 'native-c140-orbital-transition-blind-review/independent-review.json', base / 'design-spec.md',
)
if palpebral_contour:
    inputs = (
        proof_path, atlas_path, folder / 'formal-jaw-fold-review/face-gate-report.json',
        folder / 'formal-jaw-fold-review/renders/evidence.json',
        folder / 'native-c140-lid-turn-retain-rim-blind-review/independent-review.json',
        folder / 'native-c140-eye-shape-warp-blind-review/independent-review.json',
        folder / 'native-c140-tapered-aperture-assess-taper-blind-review/independent-review.json', base / 'design-spec.md',
    )
elif lid_turn:
    inputs = (
        proof_path, atlas_path, folder / 'formal-jaw-fold-review/face-gate-report.json',
        folder / 'formal-jaw-fold-review/renders/evidence.json',
        folder / 'native-c140-lid-flow-anatomical-blind-review/independent-review.json',
        folder / 'native-c140-lid-shell-profile-fit-blind-review/independent-review.json', base / 'design-spec.md',
    )
    if retain_rim:
        inputs += (folder / 'native-c140-lid-turn-profile-validation.json',
                   folder / 'native-c140-lid-turn-profile-blind-review/independent-review.json')
elif lid_flow:
    inputs = (
        proof_path, atlas_path, folder / 'native-c140-socket-cheek-side-exposure-validation.json',
        folder / 'native-c140-socket-cheek-side-exposure-blind-review/independent-review.json', base / 'design-spec.md',
    )
assert not author['failure'] and {str(p.relative_to(base)):digest(p) for p in inputs} == author['inputs']
atlas = json.loads(atlas_path.read_text())
assert atlas['source_sha256']==proof['sha256'] and atlas['source_snapshot_sha256']==digest(proof_path)
exterior = set()
if not lid_turn:
    exterior = {i for side in atlas['measurements']['malar_grid'].values() for row in side for i in row['vertex_ids']}
    exterior.update(i for eye in atlas['measurements']['sections'].values() for section in eye
                    for row in section['profile'] if row['distance_mm'] >= section['outer_boundary_projected_mm']-1.
                    for i in row['vertex_ids'])
    assert len(exterior) >= 220
model = 'openai/gpt-6.2-sol'
response = author['response']
assert response['effective_model_id'] == model + '#medium'
assert set(response['native_skills_loaded']) == {'character-artist', 'stylized-style', 'sculpting', 'retopology'}
operation = _extract_json(response['text'])['operation_code']
native_operation_sha256 = sha256(operation.encode()).hexdigest()
if lid_turn and not (retain_rim or palpebral_contour):
    # The native code indexes the dry-rail arrays by R0 through R6.
    assert operation.count('[(0.0, 0.0)]*6') == 3
    operation = operation.replace('[(0.0, 0.0)]*6', '[(0.0, 0.0)]*7')
if palpebral_contour:
    # The runner supplies dictionaries and lists, so lookup needs no attribute fallback.
    fallback = 'lookup(container, key, getattr(container, key, default))'
    assert operation.count(fallback) == 1
    operation = operation.replace(fallback, 'lookup(container, key, default)')
tree = ast.parse(operation)
function_name = ('plan_tarin_palpebral_contour' if palpebral_contour else 'plan_tarin_lid_turn' if lid_turn
                 else 'plan_tarin_lid_flow' if lid_flow else 'plan_tarin_socket_cheek')
assert any(isinstance(node, ast.FunctionDef) and node.name == function_name for node in tree.body)
profiles = {}
if lid_turn:
    for side, rows in atlas['measurements']['profiles'].items():
        profiles[side] = {
            int(c): row | {'rails': {int(r): record for r, record in row['rails'].items()}}
            for c, row in rows.items()
        }
elif lid_flow:
    definitions = author['profile_controls']
    radii = definitions['radii_mm']
    profiles['radii_mm'] = radii
    for side, sections in atlas['measurements']['sections'].items():
        profiles[side] = {}
        for section in sections:
            depths = {q['distance_mm']: q['y_mm'] for q in section['profile']}
            profiles[side][section['column']] = {
                'origin': [round(x, 3) for x in section['anchor_world_mm']],
                'axis': [round(x, 4) for x in section['outward_xz']],
                'depth': [round(depths[r], 3) if r in depths else None for r in radii],
            }
    assert json.loads(json.dumps(profiles)) == definitions
modules = {'math', 'mathutils', 'mathutils.kdtree'}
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

initial_turn = {}
if profile_turn or iris_fit or palpebral_diagnostic or palpebral_density:
    initial_turn_path = folder / ('native-c140-palpebral-contour-validation.json' if palpebral_contour
                                  else 'native-c140-lid-turn-validation.json')
    prior_turn = json.loads(initial_turn_path.read_text())
    assert prior_turn['source_sha256'] == proof['sha256'] and prior_turn['author_receipt_sha256'] == digest(author_path)
    initial_turn = {
        row['label']: row['offsets_mm'] for row in prior_turn['study']['variants'] if row['label'] != 'source'
    }
if profile_clearance:
    previous_fit_path = folder / 'native-c140-palpebral-iris-fit-validation.json'
    previous_fit = json.loads(previous_fit_path.read_text())
    assert previous_fit['original_palpebral_validation_sha256'] == digest(initial_turn_path)
    assert previous_fit['source_sha256'] == proof['sha256']
if palpebral_balanced:
    diagnostic_path = folder / 'native-c140-palpebral-diagnostic-validation.json'
    comparison_path = folder / 'native-c140-palpebral-diagnostic-blind-review/independent-review.json'
    comparison = json.loads(comparison_path.read_text())
    assert comparison['diagnostic_only'] and comparison['validation_sha256'] == digest(diagnostic_path)
    verdict = _extract_json(comparison['response']['text'])
    assert not comparison['failure'] and not verdict['visual_tie']
    assert comparison['panels'][verdict['preferred_candidate']] == 'moderate'
tmp = Path(tempfile.mkdtemp(prefix=f'tarin-c140-{name}-'))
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
        label='open_the_verified_face_for_the_lid_wrap' if lid_turn else
              'open_the_verified_face_for_the_broad_orbital_planes',
    )
    assert Path(opened['opened']) == source
    raw = tmp / f'{name}.json'
    expected = dict(proof['reopened_geometry'])
    expected_uv = expected.pop('temple_uv')
    expected_skin = expected.pop('skin_finish')
    prefix = executor._scene_expr() + '\n'.join(f'{key}={value!r}' for key, value in {
        'expected_geometry': expected, 'expected_uv': expected_uv, 'expected_skin': expected_skin,
        'orbits': proof['orbital_rows_after_patch'],
        'report_path': str(raw), 'render_dir': str(folder / f'native-c140-{name}-renders'),
        'atlas_exterior': exterior, 'side_exposure': side_exposure,
        'lid_flow': lid_flow, 'profiles': profiles,
        'profile_turn': profile_turn or retain_rim or palpebral_contour, 'initial_turn': initial_turn,
        'retain_rim': retain_rim, 'palpebral_contour': palpebral_contour, 'iris_fit': iris_fit,
        'profile_clearance': profile_clearance, 'palpebral_diagnostic': palpebral_diagnostic,
        'palpebral_balanced': palpebral_balanced, 'palpebral_density': palpebral_density,
    }.items()) + '\n'

    functions = []
    for module_file, wanted in (
        ('blender_c140_orbital_transition.py', 'station_table'),
        ('blender_c140_orbital_transition.py', 'surface_coordinates'),
        ('blender_c140_orbital_transition.py', 'sample_surfaces'),
        ('blender_c140_orbital_transition.py', 'slope_report'),
        ('blender_c140_orbital_transition.py', 'remains_visible'),
        ('blender_c140_lower_lid_loft.py', 'geometrical_overlap'),
        ('blender_c140_malar_nasal_muzzle.py', 'normal_alignment'),
        ('blender_c140_malar_nasal_muzzle.py', 'boundary_distances'),
        ('blender_c140_malar_nasal_muzzle.py', 'visible'),
        ('blender_c140_orbital_rebuild.py', 'component_pairs'),
        ('../c173-orbital-volume-design/blender_compound_revision.py', 'signed_clearance'),
        ('blender_c140_joined_lid_fit.py', 'triangle_texture_coordinates'),
        ('blender_c140_joined_lid_fit.py', 'connected_samples'),
        ('blender_c140_joined_lid_fit.py', 'sight'),
        ('blender_c140_joined_lid_fit.py', 'render_views'),
        ('blender_c140_temple_uv.py', 'temple_uv_snapshot'),
        ('blender_c140_orbital_rebuild.py', 'skin_finish_snapshot'),
        ('../c173-orbital-volume-design/blender_compound_revision.py', 'measure_mesh'),
        ('../c173-tangent-stitch-repair/blender_repair.py', 'oral_counts'),
    ):
        source_text = (folder / module_file).read_text()
        functions.append(next(ast.get_source_segment(source_text, node) for node in ast.parse(source_text).body
                              if isinstance(node, ast.FunctionDef) and node.name == wanted))
    if lid_turn:
        fit = (folder / 'blender_c140_joined_lid_fit.py').read_text()
        functions.extend(ast.get_source_segment(fit, node) for node in ast.parse(fit).body
                         if isinstance(node, ast.FunctionDef) and node.name in ('signed_globe', 'fit_contact'))
        measures = (folder / 'blender_measure_c140_lid_turn.py').read_text()
        functions.append(ast.get_source_segment(measures, next(node for node in ast.parse(measures).body
                                                              if isinstance(node, ast.Assign))))
    if profile_turn or retain_rim or palpebral_contour:
        shell = (folder / 'blender_c140_lid_shell.py').read_text()
        functions.append(ast.get_source_segment(shell, next(node for node in ast.parse(shell).body
                            if isinstance(node, ast.FunctionDef) and node.name == 'restored_profile_vertices')))
    snapshots = (folder / 'blender_verify_oral_foundation.py').read_text()
    script = (folder / ('blender_c140_lid_turn.py' if lid_turn else 'blender_c140_socket_cheek.py')).read_text()
    code = '\n\n'.join((prefix, 'from mathutils.bvhtree import BVHTree', snapshots, *functions, operation, script))
    result = executor.util(code, label='sculpt_and_validate_the_two_eyelid_turns' if lid_turn else
                                       'sculpt_and_validate_the_broad_brow_and_cheek_relief')
    study = json.loads(raw.read_text())
    assert study['source_restored'] and result['source_restored'] and digest(source) == proof['sha256']
    record = {'source_sha256': proof['sha256'], 'source_validation_sha256': digest(proof_path), 'study': study,
              'author_receipt_sha256': digest(author_path), 'model_author_session': response['session_id'],
              'operation_sha256': sha256(operation.encode()).hexdigest()}
    record['input_digests_by_path'] = {str(p.relative_to(base)):digest(p) for p in inputs}
    if lid_turn:
        record['native_operation_sha256'] = native_operation_sha256
        record['adapter_repairs'] = [
            'Initialize the three unused missing R0 slots with the adjacent R1 ID for planner input only.',
            'Retain an individual wet vertex when the existing contact projector has no valid result.',
        ]
        if not (retain_rim or palpebral_contour):
            record['adapter_repairs'].insert(1, 'Allocate seven entries for each of the three rail-indexed arrays that use index 6.')
        if palpebral_contour:
            record['adapter_repairs'] = ['Use the provided dict/list lookup directly and omit its unused attribute fallback.']
    if profile_turn:
        record['initial_lid_turn_validation_sha256'] = digest(initial_turn_path)
    if iris_fit or palpebral_diagnostic or palpebral_density:
        record['original_palpebral_validation_sha256'] = digest(initial_turn_path)
    if palpebral_diagnostic or palpebral_density:
        for expected_variant, variant in zip(prior_turn['study']['variants'], study['variants'], strict=True):
            for field in ('visibility', 'aperture_sections'):
                assert expected_variant[field] == variant[field]
            assert expected_variant.get('checks') == variant.get('checks')
    if profile_clearance:
        record['prior_iris_fit_validation_sha256'] = digest(previous_fit_path)
    if palpebral_balanced:
        record['diagnostic_visual_preference_sha256'] = digest(comparison_path)
    if side_exposure and not lid_flow:
        original = json.loads(initial_path.read_text())
        assert original['source_sha256']==proof['sha256'] and original['author_receipt_sha256']==digest(author_path)
        for before,after in zip(original['study']['variants'],study['variants'],strict=True):
            for field in ('visibility','malar_sections','sections'):
                assert before[field]==after[field]
            if before['label']!='source':
                assert before['moves_mm']==after['moves_mm']
                assert all(before['checks'][key]==value for key,value in after['checks'].items()
                           if key!='preserved_visible_irises_and_globes')
        record['initial_visibility_validation_sha256'] = digest(initial_path)
    with study_path.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
