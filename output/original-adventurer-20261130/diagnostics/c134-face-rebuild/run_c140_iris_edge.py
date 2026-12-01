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
proof = folder / 'saved-c140-jaw-fold-validation.json'
diagnostic = folder / 'native-c140-palpebral-diagnostic-validation.json'
review = folder / 'native-c140-palpebral-diagnostic-blind-review/independent-review.json'
dense = folder / 'native-c140-palpebral-profile-density-validation.json'
author_path = folder / 'native-c140-iris-edge-response.json'
study_path = folder / 'native-c140-iris-edge-validation.json'
save = sys.argv[1:] == ['--save-selected']
assert not sys.argv[1:] or save
saved_path = folder / 'Tarin_Vey_C140_iris_edge.blend'
report_path = folder / 'saved-c140-iris-edge-validation.json' if save else study_path
assert not report_path.exists()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


source_record = read(proof)['saved_foundation']
source = folder / source_record['file']
source_hash = digest(source)
author, lids, visual, original_density = (read(p) for p in (author_path, diagnostic, review, dense))
assert source_record['sha256'] == source_hash
assert all(q['source_sha256'] == source_hash for q in (author, lids, visual, original_density))
inputs = (proof, diagnostic, review, dense, base / 'design-spec.md')
assert author['inputs'] == {str(p.relative_to(base)): digest(p) for p in inputs} and not author['failure']
assert visual['diagnostic_only'] and visual['validation_sha256'] == digest(diagnostic)
visual_ranking = _extract_json(visual['response']['text'])
assert visual['panels'][visual_ranking['preferred_candidate']] == 'moderate'
lid_shape, = (row for row in lids['study']['variants'] if row['label'] == 'moderate')
assert lid_shape['diagnostic_only'] and [k for k, v in lid_shape['checks'].items() if not v] == ['same_orbital_readability']
model = 'openai/gpt-6.2-sol'
response = author['response']
assert response['effective_model_id'] == model + '#medium'
assert set(response['native_skills_loaded']) == {'character-artist', 'stylized-style', 'materials', 'texture-workflow'}
operation = _extract_json(response['text'])['operation_code']
tree = ast.parse(operation)
assert any(isinstance(n, ast.FunctionDef) and n.name == 'tarin_iris_edge_uv' for n in tree.body)
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        assert all(k.name == 'math' for k in node.names)
    if isinstance(node, ast.ImportFrom):
        assert node.level == 0 and node.module == 'math'
    if isinstance(node, ast.Name):
        assert not node.id.startswith('__') and node.id not in {
            'bpy', 'open', 'eval', 'exec', 'getattr', 'setattr', 'globals', 'locals',
        }
    if isinstance(node, ast.Attribute):
        assert not node.attr.startswith('__')

selection = {}
if save:
    blind_path = folder / 'native-c140-iris-edge-blind-review/independent-review.json'
    comparison = read(blind_path)
    assert not comparison['failure'] and comparison['validation_sha256'] == digest(study_path)
    assert comparison['response']['session_id'] != response['session_id']
    verdict = _extract_json(comparison['response']['text'])
    assert verdict['visual_tie'] is False
    panel = verdict['preferred_candidate']
    chosen = comparison['panels'][panel]
    if chosen == 'contour':
        tied = verdict['tied_best_panels']
        assert panel in tied and all(comparison['panels'][letter] != 'source' for letter in tied)
        eligible = [
            (name, letter) for letter, name in comparison['panels'].items()
            if letter in tied and name in ('minimum', 'next') and not verdict['visible_regressions_by_candidate'][letter]
        ]
        chosen, panel = min(eligible)
    assert verdict['visible_regressions_by_candidate'][panel] == []
    selection = next(row for row in read(study_path)['study']['variants'] if row['label'] == chosen)
    assert selection['technical_pass'] and chosen in ('minimum', 'next') and not saved_path.exists()

tmp = Path(tempfile.mkdtemp(prefix='tarin-c140-iris-edge-'))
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
        label='open_the_verified_jaw_checkpoint_for_the_combined_eye_fit',
    )
    assert Path(opened['opened']) == source
    expected = dict(source_record['reopened_geometry'])
    expected_uv = expected.pop('temple_uv')
    expected_skin = expected.pop('skin_finish')
    raw = tmp / 'iris-fit.json'
    config = {
        'expected_geometry': expected, 'expected_uv': expected_uv, 'expected_skin': expected_skin,
        'original_mesh_names': set(expected['other_meshes']),
        'lid_offsets_mm': {int(i): d for i, d in lid_shape['offsets_mm'].items()},
        'expected_original_visibility': lids['study']['variants'][0]['visibility'],
        'expected_lid_visibility': lid_shape['visibility'],
        'expected_dense_visibility': {v['label']: v['dense_profile_diagnostic']
                                      for v in original_density['study']['variants'] if v['label'] != 'full'},
        'orbits': source_record['orbital_rows_after_patch'],
        'report_path': str(raw), 'render_dir': str(folder / 'native-c140-iris-edge-renders'),
        'selection': selection, 'save_path': str(saved_path) if save else '',
    }
    prefix = executor._scene_expr() + '\n'.join(f'{key}={value!r}' for key, value in config.items()) + '\n'
    snippets = []
    for file, names in (
        ('blender_c140_joined_lid_fit.py', ('local_eye_snapshot', 'triangle_texture_coordinates',
                                          'connected_samples', 'sight', 'render_views')),
        ('blender_c140_lid_turn.py', ('lid_visibility',)),
        ('blender_c140_temple_uv.py', ('temple_uv_snapshot',)),
        ('blender_c140_orbital_rebuild.py', ('skin_finish_snapshot', 'component_pairs')),
        ('blender_c140_lower_lid_loft.py', ('geometrical_overlap',)),
        ('../c173-orbital-volume-design/blender_compound_revision.py', ('measure_mesh', 'signed_clearance')),
        ('../c173-tangent-stitch-repair/blender_repair.py', ('oral_counts',)),
    ):
        source_text = (folder / file).read_text()
        nodes = [n for n in ast.parse(source_text).body if isinstance(n, ast.FunctionDef) and n.name in names]
        assert len(nodes) == len(names)
        snippets.extend(ast.get_source_segment(source_text, n) for n in nodes)
    cameras = (folder / 'blender_measure_c140_lid_turn.py').read_text()
    snippets.append(ast.get_source_segment(cameras, next(n for n in ast.parse(cameras).body if isinstance(n, ast.Assign))))
    snapshots = (folder / 'blender_verify_oral_foundation.py').read_text()
    script = (folder / 'blender_c140_iris_edge.py').read_text()
    result = executor.util('\n\n'.join((prefix, snapshots, *snippets, operation, script)),
                           label='verify_lid_fit_and_rebalance_visible_iris_area')
    study = read(raw)
    assert study['source_restored'] and result['source_restored'] and digest(source) == source_hash
    record = {
        'source_sha256': source_hash, 'source_validation_sha256': digest(proof),
        'lid_geometry_validation_sha256': digest(diagnostic), 'lid_review_sha256': digest(review),
        'dense_profile_validation_sha256': digest(dense), 'author_receipt_sha256': digest(author_path),
        'operation_sha256': sha256(operation.encode()).hexdigest(), 'model_author_session': response['session_id'],
        'study': study,
    }
    if save:
        reopened = executor.util(
            f'bpy.ops.wm.open_mainfile(filepath={str(saved_path)!r}, use_scripts=False, load_ui=False)\n'
            "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
            label='reopen_the_selected_combined_eye_fit',
        )
        assert Path(reopened['opened']) == saved_path
        script_functions = next(ast.get_source_segment(script, n) for n in ast.parse(script).body
                                if isinstance(n, ast.FunctionDef) and n.name == 'candidate_receipt')
        check = '\n\n'.join((
            executor._scene_expr(), 'from pathlib import Path', snapshots, *snippets, script_functions,
            f'expected_skin={expected_skin!r}\noriginal_mesh_names={set(expected["other_meshes"])!r}\n'
            "eyes = {s: scene.objects['SM_Eye_Seated_' + s] for s in ('L', 'R')}\n"
            "print('__ORCH_JSON__:' + json.dumps(candidate_receipt()))",
        ))
        reopened_receipt = executor.util(check, label='verify_the_saved_iris_edge_and_eyelid_geometry')
        assert reopened_receipt == study['candidate_snapshot']
        record['saved_foundation'] = {
            'file': saved_path.name, 'sha256': digest(saved_path),
            'reopened_geometry': reopened_receipt['geometry'], 'optics': reopened_receipt['optics'],
            'comparison_validation_sha256': digest(study_path), 'review_sha256': digest(blind_path),
            'orbital_rows_after_patch': source_record['orbital_rows_after_patch'],
        }
    with report_path.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
