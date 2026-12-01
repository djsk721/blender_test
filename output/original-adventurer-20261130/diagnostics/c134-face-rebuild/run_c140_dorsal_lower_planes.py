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
assert arguments in ([], ['--save-selected'], ['--lip-structure'], ['--lip-structure-contact-corrected'],
                     ['--save-lip-structure-study'], ['--malar-jaw'], ['--save-malar-jaw'],
                     ['--jaw-fold'], ['--save-jaw-fold'])
jaw_fold = arguments in (['--jaw-fold'], ['--save-jaw-fold'])
malar_jaw = arguments in (['--malar-jaw'], ['--save-malar-jaw']) or jaw_fold
save_lip_study = arguments == ['--save-lip-structure-study']
contact_corrected = arguments == ['--lip-structure-contact-corrected'] or save_lip_study
lip_structure = arguments == ['--lip-structure'] or contact_corrected
save = arguments in (['--save-selected'], ['--save-malar-jaw'], ['--save-jaw-fold']) or save_lip_study
kind = ('jaw-fold' if jaw_fold else 'malar-jaw' if malar_jaw else 'lip-structure-contact-corrected' if contact_corrected
        else 'lip-structure' if lip_structure else 'dorsal-lower-planes')
proof_path = folder / ('saved-c140-dorsal-lower-planes-validation.json' if lip_structure or malar_jaw
                       else 'saved-c140-malar-nasal-muzzle-validation.json')
author_path = folder / f'native-c140-{kind}-response.json'
study_path = folder / f'native-c140-{kind}-validation.json'
saved_kind = 'lip-structure' if lip_structure else kind
saved_path = (folder / 'Tarin_Vey_C140_lip_structure_study.blend' if save_lip_study else
              folder / f"Tarin_Vey_C140_{saved_kind.replace('-', '_')}.blend")
report_path = (
    folder / 'editable-study-c140-lip-structure-validation.json' if save_lip_study else
    folder / f'saved-c140-{saved_kind}-validation.json' if save else study_path
)
assert not report_path.exists()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


prior_source_record = json.loads(proof_path.read_text())
proof = prior_source_record['saved_foundation']
source = folder / proof['file']
assert digest(source) == proof['sha256']
author = json.loads(author_path.read_text())
assert (author['source_file'], author['source_sha256']) == (source.name, proof['sha256'])
inputs = (
    proof_path, folder / 'c140-primary-planes-face-sections.json', folder / 'formal-primary-planes-review/face-gate-report.json',
    folder / 'formal-primary-planes-review/renders/evidence.json', base / 'design-spec.md',
    folder / 'native-c140-orbital-transition-blind-review/independent-review.json',
)
if malar_jaw:
    atlas_path = folder / 'c140-malar-jaw-surface-atlas.json'
    inputs = (
        proof_path, atlas_path, folder / 'formal-dorsal-lower-planes-review/face-gate-report.json',
        folder / 'formal-dorsal-lower-planes-review/renders/evidence.json',
        folder / 'native-c140-socket-cheek-side-exposure-blind-review/independent-review.json',
        folder / 'native-c140-lip-structure-contact-corrected-blind-review/independent-review.json', base / 'design-spec.md',
    )
    atlas = json.loads(atlas_path.read_text())
    assert atlas['candidate_sha256'] == proof['sha256'] and atlas['source_reopen_sha256'] == digest(proof_path)
    fold_trace = {}
    if jaw_fold:
        trace_path = folder / 'c140-jaw-fold-ray-attribution.json'
        inputs += (trace_path, folder / 'native-c140-malar-jaw-validation.json',
                   folder / 'native-c140-malar-jaw-blind-review/independent-review.json')
        trace = json.loads(trace_path.read_text())
        assert trace['candidate_sha256'] == proof['sha256'] and trace['source_reopen_sha256'] == digest(proof_path)
        fold_trace = {
            side: {name: patch['rays'] for name, patch in patches.items() if name != 'below_ear_line'}
            for side, patches in trace['measurements']['views'].items()
        }
    assert {str(p.relative_to(base)): digest(p) for p in inputs} == author['inputs']
elif lip_structure:
    atlas_path = folder / 'c140-closed-lip-structure-atlas.json'
    inputs = (proof_path, atlas_path, folder / 'formal-dorsal-lower-planes-review/face-gate-report.json',
              folder / 'formal-dorsal-lower-planes-review/renders/evidence.json', base / 'design-spec.md')
    collision_guard = set()
    if contact_corrected:
        initial_author = folder / 'native-c140-lip-structure-response.json'
        initial_trials = folder / 'native-c140-lip-structure-validation.json'
        inputs += (initial_author, initial_trials)
        prior = json.loads(initial_trials.read_text())
        assert prior['source_sha256'] == proof['sha256'] and prior['author_receipt_sha256'] == digest(initial_author)
        collision_guard = {i for row in prior['study']['variants'][1:]
                           for pair in row['new_overlap'] for face in pair for i in face}
        assert collision_guard
    atlas = json.loads(atlas_path.read_text())
    assert atlas['candidate_sha256'] == proof['sha256'] and atlas['source_reopen_sha256'] == digest(proof_path)
    expected_contact = {int(i): p for i, p in atlas['measurements']['lip_contact_reference_vertices_mm'].items()}
    assert {str(p.relative_to(base)): digest(p) for p in inputs} == author['inputs']
else:
    assert {p.name: digest(p) for p in inputs} == author['inputs']
assert not author['failure']
model = 'openai/gpt-6.2-sol'
response = author['response']
assert response['effective_model_id'] == model + '#medium'
assert set(response['native_skills_loaded']) == {'character-artist', 'stylized-style', 'sculpting', 'retopology'}
operation = _extract_json(response['text'])['operation_code']
tree = ast.parse(operation)
function_name = ('plan_tarin_jaw_fold' if jaw_fold else 'plan_tarin_malar_jaw' if malar_jaw else
                 'plan_tarin_lip_structure' if lip_structure
                 else 'plan_tarin_dorsal_lower_planes')
assert any(isinstance(node, ast.FunctionDef) and node.name == function_name for node in tree.body)
modules = {'bisect', 'math', 'mathutils', 'mathutils.kdtree'}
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

if not (lip_structure or malar_jaw):
    guard_origin_path = folder / 'native-c140-malar-nasal-muzzle-validation.json'
    assert digest(guard_origin_path) == prior_source_record['previous_fit_sha256']
    guard_origin = json.loads(guard_origin_path.read_text())
    unsafe_ids = {i for v in guard_origin['study']['variants'][1:]
                  for pair in v['new_overlap'] for face in pair for i in face}
    assert unsafe_ids
selection = {}
if save:
    blind_path = folder / f'native-c140-{kind}-blind-review/independent-review.json'
    blind = json.loads(blind_path.read_text())
    assert not blind['failure'] and blind['response']['session_id'] != response['session_id']
    assert blind['validation_sha256'] == digest(study_path)
    verdict = _extract_json(blind['response']['text'])
    tie = verdict['visual_tie']
    if save_lip_study:
        assert tie is True and verdict['improvement_at_portrait_scale'] is False
        label = 'full'
        panel, = (p for p, variant in blind['panels'].items() if variant == label)
        assert verdict['visible_regressions_by_candidate'][panel] == []
    else:
        assert (tie.get('overall') if isinstance(tie, dict) else tie) is False
        regression_finding = verdict['visible_regressions_by_candidate'][verdict['preferred_candidate']]
        assert regression_finding == [] or (
            jaw_fold and isinstance(regression_finding, str)
            and regression_finding.startswith('No clear regression.')
            and 'no evident crease relocation, overfill, profile change, or collar distortion' in regression_finding
        )
        label = blind['panels'][verdict['preferred_candidate']]
    comparison = json.loads(study_path.read_text())
    assert comparison['source_sha256'] == proof['sha256'] and comparison['author_receipt_sha256'] == digest(author_path)
    selection = next(r for r in comparison['study']['variants'] if r['label'] == label)
    assert selection['technical_pass'] and label in ('moderate', 'full') and not saved_path.exists()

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
        label='open_the_verified_face_for_the_cheek_and_jaw_sculpt' if malar_jaw else
              'open_the_verified_face_for_the_closed_lip_sculpt' if lip_structure else
              'open_the_repaired_face_for_dorsal_lower_planes',
    )
    assert Path(opened['opened']) == source
    raw = tmp / 'primary-planes.json'
    expected = dict(proof['reopened_geometry'])
    expected_uv = expected.pop('temple_uv')
    expected_skin = expected.pop('skin_finish')
    configuration = {
        'expected_geometry': expected, 'expected_uv': expected_uv, 'expected_skin': expected_skin,
        'orbits': proof['orbital_rows_after_patch'],
        'selection': selection, 'save_path': str(saved_path) if save else '',
        'report_path': str(raw), 'render_dir': str(folder / f'native-c140-{kind}-renders'),
    }
    if lip_structure:
        configuration['expected_contact'] = expected_contact
        configuration['collision_guard'] = collision_guard
    elif malar_jaw:
        configuration['fold_trace'] = fold_trace
    elif not malar_jaw:
        configuration['unsafe_ids'] = unsafe_ids
    prefix = executor._scene_expr() + '\n'.join(f'{key}={value!r}' for key, value in configuration.items()) + '\n'

    functions = []
    for name, wanted in (
        ('blender_c140_lower_lid_loft.py', 'geometrical_overlap'),
        ('blender_c140_temple_uv.py', 'temple_uv_snapshot'),
        ('blender_c140_orbital_rebuild.py', 'skin_finish_snapshot'),
        ('../c173-orbital-volume-design/blender_compound_revision.py', 'measure_mesh'),
        ('../c173-tangent-stitch-repair/blender_repair.py', 'oral_counts'),
        ('blender_c140_malar_nasal_muzzle.py', 'visible'),
        ('blender_c140_malar_nasal_muzzle.py', 'boundary_distances'),
        ('blender_c140_malar_nasal_muzzle.py', 'normal_alignment'),
        ('blender_c140_malar_nasal_muzzle.py', 'stations'),
        ('blender_c140_malar_nasal_muzzle.py', 'render_views'),
        ('blender_c140_joined_lid_fit.py', 'triangle_texture_coordinates'),
        ('blender_c140_joined_lid_fit.py', 'connected_samples'),
        ('blender_c140_joined_lid_fit.py', 'sight'),
        ('blender_c140_orbital_transition.py', 'remains_visible'),
    ):
        source_text = (folder / name).read_text()
        functions.append(next(ast.get_source_segment(source_text, node) for node in ast.parse(source_text).body
                              if isinstance(node, ast.FunctionDef) and node.name == wanted))
    snapshots = (folder / 'blender_verify_oral_foundation.py').read_text()
    if lip_structure:
        measure_source = ast.parse((folder / 'blender_measure_c140_lip_structure.py').read_text())
        functions.append(ast.unparse(next(node for node in measure_source.body if isinstance(node, ast.Assign))))
        functions.append(ast.unparse(next(node for node in measure_source.body
                                          if isinstance(node, ast.FunctionDef) and node.name == 'sample_lip_depths')))
    elif malar_jaw:
        measure_source = (folder / 'blender_measure_c140_malar_jaw.py').read_text()
        nodes = ast.parse(measure_source).body
        functions.append(ast.get_source_segment(measure_source, next(
            node for node in nodes if isinstance(node, ast.Assign) and node.targets[0].id == 'MALAR_JAW_CAMERAS')))
        functions.append(ast.get_source_segment(measure_source, next(
            node for node in nodes if isinstance(node, ast.FunctionDef) and node.name == 'sample_cheek_charts')))
        orbital_script = (folder / 'blender_c140_orbital_rebuild.py').read_text()
        functions.append(next(ast.get_source_segment(orbital_script, node) for node in ast.parse(orbital_script).body
                              if isinstance(node, ast.FunctionDef) and node.name == 'component_pairs'))
    blender_kind = 'malar-jaw' if jaw_fold else saved_kind
    script = (folder / f"blender_c140_{blender_kind.replace('-', '_')}.py").read_text()
    code = '\n\n'.join((prefix, 'from mathutils.bvhtree import BVHTree', snapshots, *functions, operation, script))
    result = executor.util(code, label='reshape_and_validate_the_cheek_and_jaw' if malar_jaw else
                                       'reshape_and_validate_the_closed_lips' if lip_structure else
                                       'build_evaluate_and_render_the_dorsal_lower_planes')
    study = json.loads(raw.read_text())
    assert study['source_restored'] and result['source_restored'] and digest(source) == proof['sha256']
    record = {'source_sha256': proof['sha256'], 'source_validation_sha256': digest(proof_path), 'study': study,
              'author_receipt_sha256': digest(author_path), 'model_author_session': response['session_id'],
              'operation_sha256': sha256(operation.encode()).hexdigest()}
    if lip_structure or malar_jaw:
        record['atlas_sha256'] = digest(atlas_path)
    else:
        record['prior_oral_guard_sha256'] = digest(guard_origin_path)
    if save:
        opened = executor.util(
            f'bpy.ops.wm.open_mainfile(filepath={str(saved_path)!r}, use_scripts=False, load_ui=False)\n'
            "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
            label='reopen_the_saved_primary_plane_sculpt',
        )
        assert Path(opened['opened']) == saved_path
        check = '\n\n'.join((executor._scene_expr(), 'from mathutils.bvhtree import BVHTree', snapshots, *functions,
            'snapshot = ear_foundation_snapshot(scene)\n'
            'snapshot["temple_uv"] = temple_uv_snapshot(scene)\n'
            f'snapshot["skin_finish"] = skin_finish_snapshot(scene, {expected_skin!r})\n'
            "print('__ORCH_JSON__:' + json.dumps(snapshot))"))
        reopened = executor.util(check, label='verify_the_saved_primary_plane_sculpt')
        assert reopened == study['candidate_snapshot']
        record['saved_foundation'] = {
            'file': saved_path.name, 'sha256': digest(saved_path), 'reopened_geometry': reopened,
            'comparison_validation_sha256': digest(study_path), 'review_sha256': digest(blind_path),
            'orbital_rows_after_patch': proof['orbital_rows_after_patch'],
        }
        if save_lip_study:
            record['disposition'] = 'UNPROMOTED_STUDY'
    with report_path.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
