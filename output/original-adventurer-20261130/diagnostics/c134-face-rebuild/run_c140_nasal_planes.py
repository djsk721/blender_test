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
proof = folder / 'saved-c140-iris-edge-validation.json'
atlas = folder / 'c140-iris-edge-nasal-planes-atlas.json'
gate = folder / 'formal-iris-edge-review/face-gate-report.json'
arguments = sys.argv[1:]
verify_gaze = arguments in (['--verify-gaze'], ['--save-verified-gaze'])
retain_gaze = arguments in (['--retain-gaze'], ['--save-retain-gaze']) or verify_gaze
save = arguments in (['--save-selected'], ['--save-retain-gaze'], ['--save-verified-gaze'])
trace_gaze = arguments == ['--trace-gaze']
assert not arguments or save or trace_gaze or retain_gaze
author_name = 'native-c140-nasal-planes-retain-gaze' if retain_gaze else 'native-c140-nasal-planes'
trial_name = 'native-c140-nasal-planes-verified-gaze' if verify_gaze else author_name
author_path = folder / f'{author_name}-response.json'
study_path = folder / f'{trial_name}-validation.json'
review_path = folder / f'{trial_name}-blind-review/independent-review.json'
saved_path = folder / 'Tarin_Vey_C140_nasal_planes.blend'
report_path = (folder / 'saved-c140-nasal-planes-validation.json' if save else
               folder / 'c140-nasal-far-gaze-ray-attribution.json' if trace_gaze else study_path)
assert not report_path.exists()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def code_parts(file, names):
    text = (folder / file).read_text()
    nodes = ast.parse(text).body
    parts = [ast.get_source_segment(text, n) for n in nodes
             if (isinstance(n, ast.FunctionDef) and n.name in names)
             or (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in n.targets))]
    assert len(parts) == len(names)
    return parts


before = read(proof)['saved_foundation']
source = folder / before['file']
author = read(author_path)
source_hash = digest(source)
assert source_hash == before['sha256'] == author['source_sha256'] == read(atlas)['candidate_sha256']
assert author['source_file'] == source.name and not author['failure']
inputs = [proof, atlas, gate, base / 'design-spec.md']
if retain_gaze:
    inputs.extend(folder / p for p in ('native-c140-nasal-planes-validation.json',
                                       'c140-nasal-far-gaze-ray-attribution.json',
                                       'native-c140-nasal-planes-response.json'))
assert author['inputs'] == {str(p.relative_to(base)): digest(p) for p in inputs}
assert all(digest(root / p) == expected for p, expected in author['images'].items())
model = 'openai/gpt-6.2-sol'
response = author['response']
assert response['effective_model_id'] == model + '#medium'
assert set(response['native_skills_loaded']) == {'character-artist', 'stylized-style', 'sculpting', 'retopology'}
operation = _extract_json(response['text'])['operation_code']
tree = ast.parse(operation)
assert any(isinstance(n, ast.FunctionDef) and n.name == 'plan_tarin_nasal_planes' for n in tree.body)
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        assert all(k.name in ('math', 'mathutils') for k in node.names)
    if isinstance(node, ast.ImportFrom):
        assert node.level == 0 and node.module in ('math', 'mathutils')
    if isinstance(node, ast.Name):
        assert not node.id.startswith('__') and node.id not in {
            'bpy', 'open', 'eval', 'exec', 'getattr', 'setattr', 'globals', 'locals',
        }
    if isinstance(node, ast.Attribute):
        assert not node.attr.startswith('__')

selection = {}
if save:
    study = read(study_path)
    compared = read(review_path)
    verdict = _extract_json(compared['response']['text'])
    assert not compared['failure'] and compared['validation_sha256'] == digest(study_path)
    assert compared['response']['session_id'] != response['session_id']
    panel = verdict['preferred_candidate']
    chosen = compared['panels'][panel]
    assert verdict['visual_tie'] is False and chosen != 'source'
    assert verdict['visible_regressions_by_candidate'][panel] == []
    selection = next(row for row in study['study']['variants'] if row['label'] == chosen)
    assert selection['technical_pass'] and not saved_path.exists()

temporary = Path(tempfile.mkdtemp(prefix='tarin-c140-nasal-planes-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
runtime = temporary / 'runtime'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=temporary, rpc_timeout_sec=420,
    checkpoints=CheckpointManager(base / 'production-02'),
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port), 'BLENDER_MCP_RUNTIME_DIR': str(runtime),
             'BLENDER_MCP_AUTO_RESTORE': 'false', 'BLENDER_MCP_MANAGE_EXTERNAL': 'false',
             'BLENDER_RENDER_DEVICE': 'CPU', 'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
try:
    def open_scene(path):
        result = executor.util(
            f'bpy.ops.wm.open_mainfile(filepath={str(path)!r}, use_scripts=False, load_ui=False)\n'
            "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
            label='open_the_exact_nasal_planes_checkpoint',
        )
        assert Path(result['opened']) == path

    open_scene(source)
    geometry = before['reopened_geometry']
    raw = temporary / 'nasal-planes.json'
    config = {
        'expected_geometry': geometry, 'expected_skin': geometry['skin_finish'], 'expected_uv': geometry['temple_uv'],
        'expected_optics': before['optics'], 'original_mesh_names': set(geometry['other_meshes']),
        'orbits': before['orbital_rows_after_patch'], 'report_path': str(raw),
        'render_dir': str(folder / f'{trial_name}-renders'), 'selection': selection,
        'save_path': str(saved_path) if save else '', 'trace_gaze': trace_gaze, 'verify_gaze': verify_gaze,
    }
    prefix = executor._scene_expr() + '\n'.join(f'{k}={v!r}' for k,v in config.items())
    snapshots = (folder / 'blender_verify_oral_foundation.py').read_text()
    shared = [
        *code_parts('blender_c140_iris_edge.py', ('candidate_receipt',)),
        *code_parts('blender_c140_joined_lid_fit.py', ('local_eye_snapshot', 'triangle_texture_coordinates',
                                                     'connected_samples', 'sight')),
        *code_parts('blender_c140_temple_uv.py', ('temple_uv_snapshot',)),
        *code_parts('blender_c140_orbital_rebuild.py', ('skin_finish_snapshot', 'component_pairs')),
        *code_parts('blender_c140_lower_lid_loft.py', ('geometrical_overlap',)),
        *code_parts('blender_c140_malar_nasal_muzzle.py', ('normal_alignment', 'render_views')),
        *code_parts('blender_measure_c140_nasal_planes.py', ('nasal_focus',)),
        *code_parts('../c173-orbital-volume-design/blender_compound_revision.py', ('measure_mesh',)),
        *code_parts('../c173-tangent-stitch-repair/blender_repair.py', ('oral_counts',)),
    ]
    script = (folder / 'blender_c140_nasal_planes.py').read_text()
    result = executor.util('\n\n'.join((prefix, snapshots, *shared, operation, script)),
                           label='sculpt_measure_and_render_the_nasal_sidewall_variants')
    study = read(raw)
    assert study['source_restored'] and result['source_restored'] and digest(source) == source_hash
    record = {
        'source_sha256': source_hash, 'source_validation_sha256': digest(proof), 'atlas_sha256': digest(atlas),
        'author_receipt_sha256': digest(author_path), 'operation_sha256': sha256(operation.encode()).hexdigest(),
        'model_author_session': response['session_id'], 'study': study,
    }
    if save:
        open_scene(saved_path)
        check = '\n\n'.join((prefix, 'from pathlib import Path', snapshots, *shared,
                            "eyes = {s: scene.objects['SM_Eye_Seated_' + s] for s in orbits}\n"
                            "print('__ORCH_JSON__:' + json.dumps(candidate_receipt()))"))
        reopened = executor.util(check, label='verify_the_reopened_nasal_planes_and_preserved_optics')
        assert reopened == study['candidate_snapshot']
        record['saved_foundation'] = {
            'file': saved_path.name, 'sha256': digest(saved_path),
            'reopened_geometry': reopened['geometry'], 'optics': reopened['optics'],
            'comparison_validation_sha256': digest(study_path), 'review_sha256': digest(review_path),
            'orbital_rows_after_patch': before['orbital_rows_after_patch'],
        }
    with report_path.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=runtime, blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
