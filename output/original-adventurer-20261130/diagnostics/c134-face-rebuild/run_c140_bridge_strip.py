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
arguments = sys.argv[1:]
save_neutral = arguments == ['--save-neutral']
normal_fit = arguments in (['--normal-fit'], ['--save-normal-fit']) or save_neutral
save = arguments in (['--save'], ['--save-normal-fit']) or save_neutral
assert not arguments or normal_fit or save
proof = directory / 'saved-c140-collar-rim-validation.json'
atlas_file = directory / 'c140-collar-rim-bridge-controls.json'
gate = directory / 'formal-collar-rim-review/face-gate-report.json'
previous_trial = directory / 'native-c140-midface-surface-refit-validation.json'
previous_review = directory / 'native-c140-midface-surface-refit-blind-review/independent-review.json'
author_file = directory / 'native-c140-bridge-strip-response.json'
first_trial_file = directory / 'native-c140-bridge-strip-validation.json'
iteration = 'native-c140-bridge-strip-normal-fit' if normal_fit else 'native-c140-bridge-strip'
trial_file = directory / f'{iteration}-validation.json'
review_file = directory / f'{iteration}-blind-review/independent-review.json'
saved_path = directory / ('Tarin_Vey_C140_bridge_strip_study.blend' if save_neutral else 'Tarin_Vey_C140_bridge_strip.blend')
report_path = (directory / 'study-c140-bridge-strip-validation.json' if save_neutral else
               directory / 'saved-c140-bridge-strip-validation.json' if save else trial_file)
assert not report_path.exists()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def snippets(file, names):
    content = (directory / file).read_text()
    names = set(names)
    found = {}
    for node in ast.parse(content).body:
        if isinstance(node, ast.FunctionDef) and node.name in names:
            found[node.name] = ast.get_source_segment(content, node)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in names:
                    found[target.id] = ast.get_source_segment(content, node)
    assert found.keys() == names
    return list(found.values())


saved = read(proof)['saved_foundation']
source = directory / saved['file']
source_hash = digest(source)
author, atlas = read(author_file), read(atlas_file)
assert source_hash == saved['sha256'] == atlas['candidate_sha256'] == author['source_sha256']
assert read(gate)['candidate_sha256'] == source_hash and not read(gate)['face_gate_passed']
assert atlas['source_reopen_sha256'] == digest(proof) and atlas['review_sha256'] == digest(gate)
assert author['source_file'] == source.name and not author['failure']
inputs = (proof, atlas_file, gate, previous_trial, previous_review, base / 'design-spec.md')
assert author['inputs'] == {str(path.relative_to(base)): digest(path) for path in inputs}
assert all(digest(root / rel) == expected for rel, expected in author['images'].items())
if normal_fit:
    first_trial = read(first_trial_file)
    assert first_trial['source_sha256'] == source_hash and first_trial['author_receipt_sha256'] == digest(author_file)
    assert first_trial['study']['source_restored']
model = 'openai/gpt-6.2-sol'
response = author['response']
assert response['effective_model_id'] == model + '#medium'
assert set(response['native_skills_loaded']) == {'character-artist', 'stylized-style', 'sculpting', 'retopology'}
operation = _extract_json(response['text'])['operation_code']
tree = ast.parse(operation)
assert any(isinstance(n, ast.FunctionDef) and n.name == 'plan_tarin_bridge_strip' for n in tree.body)
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        assert all(alias.name in ('math', 'mathutils') for alias in node.names)
    if isinstance(node, ast.ImportFrom):
        assert node.level == 0 and node.module in ('math', 'mathutils')
    if isinstance(node, ast.Name):
        assert not node.id.startswith('__') and node.id not in {'bpy', 'open', 'eval', 'exec',
                                                                'getattr', 'setattr', 'globals', 'locals'}
    if isinstance(node, ast.Attribute):
        assert not node.attr.startswith('__')

selection = {}
if save:
    assert not saved_path.exists()
    trial, compared = read(trial_file), read(review_file)
    assert trial['source_sha256'] == compared['source_sha256'] == source_hash
    assert trial['author_receipt_sha256'] == digest(author_file)
    assert compared['validation_sha256'] == digest(trial_file) and not compared['failure']
    assert compared['response']['session_id'] != response['session_id']
    verdict = _extract_json(compared['response']['text'])
    if save_neutral:
        label = 'neutral'
        panel, = (p for p, candidate in compared['panels'].items() if candidate == label)
    else:
        panel = verdict['preferred_candidate']
        label = compared['panels'][panel]
        assert not verdict['visual_tie'] and label in ('soft', 'formed')
    assert verdict['visible_regressions_by_candidate'][panel] == []
    selection, = (v for v in trial['study']['variants'] if v['label'] == label)
    assert selection['technical_pass']

service = Path(tempfile.mkdtemp(prefix='tarin-c140-bridge-strip-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
runtime = service / 'runtime'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=service, rpc_timeout_sec=520,
    checkpoints=CheckpointManager(base / 'production-02'),
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
             'BLENDER_MCP_RUNTIME_DIR': str(runtime), 'BLENDER_MCP_AUTO_RESTORE': 'false',
             'BLENDER_MCP_MANAGE_EXTERNAL': 'false', 'BLENDER_RENDER_DEVICE': 'CPU',
             'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)

try:
    def open_scene(path):
        result = executor.util(
            f'bpy.ops.wm.open_mainfile(filepath={str(path)!r}, use_scripts=False, load_ui=False)\n'
            "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
            label='open_exact_bridge_strip_scene',
        )
        assert Path(result['opened']) == path

    open_scene(source)
    geometry = saved['reopened_geometry']
    raw = service / 'bridge-strip.json'
    config = {
        'expected_geometry': geometry, 'expected_skin': geometry['skin_finish'],
        'expected_optics': saved['optics'], 'original_mesh_names': set(geometry['other_meshes']),
        'bridge_faces': {int(k): v for k, v in atlas['measurements']['native_face_details'].items()},
        'orbits': saved['orbital_rows_after_patch'], 'selection': selection,
        'report_path': str(raw), 'render_dir': str(directory / (
            f'{iteration}-individual-renders' if normal_fit else f'{iteration}-renders')),
        'save_path': str(saved_path) if save else '', 'normal_fit': normal_fit, 'active_variant': '',
    }
    prefix = executor._scene_expr() + '\n'.join(f'{k}={v!r}' for k, v in config.items())
    shared = [
        (directory / 'blender_verify_oral_foundation.py').read_text(),
        *snippets('blender_c140_iris_edge.py', ('candidate_receipt',)),
        *snippets('blender_c140_joined_lid_fit.py', ('local_eye_snapshot', 'triangle_texture_coordinates',
                                                   'connected_samples', 'sight')),
        *snippets('blender_c140_orbital_rebuild.py', ('skin_finish_snapshot',)),
        *snippets('blender_c140_temple_uv.py', ('temple_uv_snapshot',)),
        *snippets('blender_c140_malar_nasal_muzzle.py', ('normal_alignment',)),
        *snippets('blender_c140_lid_finish.py', ('render_finish',)),
        *snippets('blender_c140_chin_collar.py', ('build_shape', 'collar_receipt')),
        *snippets('blender_c140_crease_patch.py', ('source_face_data', 'vertex_state', 'polygon_signature')),
        *snippets('blender_c140_lower_lid_loft.py', ('update_mesh_with_support', 'geometrical_overlap')),
        *snippets('blender_measure_c140_midface_surface.py', ('MIDFACE_CAMERAS', 'midface_profile')),
        *snippets('../c173-orbital-volume-design/blender_compound_revision.py', ('measure_mesh',)),
        *snippets('../c173-tangent-stitch-repair/blender_repair.py', ('oral_counts',)),
    ]
    blender_script = (directory / 'blender_c140_bridge_strip.py').read_text()
    pieces = ('neutral', 'soft', 'formed') if normal_fit and not save else ('',)
    study = None
    for label in pieces:
        local_result = service / f'{label}.json' if label else raw
        override = f'active_variant={label!r}\nreport_path={str(local_result)!r}'
        result = executor.util('\n\n'.join((prefix, override, *shared, operation, blender_script)),
                               label=f'fit_and_measure_lower_bridge_{label or "selection"}_in_blender')
        row = read(local_result)
        assert result['source_restored'] and row['source_restored'] and digest(source) == source_hash
        if study is None:
            study = row
        else:
            assert row['topology'] == study['topology']
            study['variants'].extend(row['variants'])
    record = {'source_sha256': source_hash, 'source_validation_sha256': digest(proof),
              'atlas_sha256': digest(atlas_file), 'author_receipt_sha256': digest(author_file),
              'operation_sha256': sha256(operation.encode()).hexdigest(),
              'model_author_session': response['session_id'], 'study': study}
    if normal_fit:
        record['first_trial_validation_sha256'] = digest(first_trial_file)
        assert all(study['topology'][key] == value for key, value in first_trial['study']['topology'].items())
    if save:
        assert study['topology'] == trial['study']['topology']
        open_scene(saved_path)
        reopening = (
            "eyes = {side: scene.objects['SM_Eye_Seated_' + side] for side in orbits}\n"
            "receipt = candidate_receipt()\n"
            "receipt['collar_editability'] = collar_receipt(scene.objects['SM_Collar_Stand'])\n"
            "print('__ORCH_JSON__:' + json.dumps(receipt))"
        )
        reopened = executor.util('\n\n'.join((prefix, 'from math import hypot', *shared, reopening)),
                                 label='verify_reopened_bridge_strip_shape_and_unchanged_optics')
        assert reopened.pop('collar_editability') == saved['collar_editability']
        assert reopened == study['candidate_snapshot']
        record['saved_foundation'] = {
            'file': saved_path.name, 'sha256': digest(saved_path), 'reopened_geometry': reopened['geometry'],
            'optics': reopened['optics'], 'orbital_rows_after_patch': saved['orbital_rows_after_patch'],
            'collar_editability': saved['collar_editability'],
            'comparison_validation_sha256': digest(trial_file), 'review_sha256': digest(review_file),
            'diagnostic_only': save_neutral,
        }
    else:
        neutral, = (row for row in read(previous_trial)['study']['variants'] if row['label'] == 'source')
        assert neutral['technical_pass']
        assert all(digest(Path(row['path'])) == row['sha256'] for row in neutral['renders'])
        study['variants'].insert(0, {'label': 'source', 'technical_pass': True, 'renders': neutral['renders']})
    with report_path.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print({'source_restored': study['source_restored'],
           'variants': {row['label']: row['technical_pass'] for row in study['variants']}})
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=runtime, blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
