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
proof = folder / 'saved-c140-lid-relief-validation.json'
atlas = folder / 'c140-lid-relief-skin-material-atlas.json'
gate = folder / 'formal-lid-relief-review/face-gate-report.json'
prior = folder / 'native-c140-lid-finish-blind-review/independent-review.json'
faired = folder / 'native-c140-lower-rim-wrap-faired-validation.json'
faired_review = folder / 'native-c140-lower-rim-wrap-faired-blind-review/independent-review.json'
author_path = folder / 'native-c140-lid-surface-response.json'
comparison_path = folder / 'native-c140-lid-surface-blind-review/independent-review.json'
study_path = folder / 'native-c140-lid-surface-validation.json'
saved_path = folder / 'Tarin_Vey_C140_lid_surface.blend'
save = sys.argv[1:] == ['--save-selected']
assert not sys.argv[1:] or save
report_path = folder / 'saved-c140-lid-surface-validation.json' if save else study_path
assert not report_path.exists()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def snippets(path, names):
    source = (folder / path).read_text()
    nodes = ast.parse(source).body
    matches = [ast.get_source_segment(source, n) for n in nodes
               if (isinstance(n, ast.FunctionDef) and n.name in names)
               or (isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in n.targets))]
    assert len(matches) == len(names)
    return matches


source_proof = read(proof)['saved_foundation']
source = folder / source_proof['file']
inputs = (proof, atlas, gate, faired, faired_review, prior, base / 'design-spec.md')
author = read(author_path)
response = author['response']
assert not author['failure'] and author['inputs'] == {str(p.relative_to(base)): digest(p) for p in inputs}
assert all(digest(root / rel) == value for rel,value in author['images'].items())
source_hash = digest(source)
assert source_hash == source_proof['sha256'] == author['source_sha256'] == read(atlas)['source_sha256']
assert digest(gate) == read(atlas)['formal_face_gate_sha256']
model = 'openai/gpt-6.2-sol'
assert response['effective_model_id'] == model + '#medium'
assert set(response['native_skills_loaded']) == {'character-artist', 'stylized-style', 'materials', 'texture-workflow'}
operation = _extract_json(response['text'])['operation_code']
code = ast.parse(operation)
assert any(isinstance(n, ast.FunctionDef) and n.name == 'plan_tarin_lid_surface' for n in code.body)
for n in ast.walk(code):
    if isinstance(n, ast.Import):
        assert all(i.name == 'math' for i in n.names)
    if isinstance(n, ast.ImportFrom):
        assert n.level == 0 and n.module == 'math'
    if isinstance(n, ast.Name):
        assert not n.id.startswith('__') and n.id not in {'bpy','open','eval','exec','getattr','setattr','globals','locals'}
    if isinstance(n, ast.Attribute):
        assert not n.attr.startswith('__')

evidence, verdict = read(faired), read(faired_review)
assert evidence['source_sha256'] == verdict['source_sha256'] == source_hash
assert verdict['validation_sha256'] == digest(faired)
assert _extract_json(verdict['response']['text'])['visual_tie'] is True
fair, = (row for row in evidence['study']['variants'] if row['label'] == 'fair')
assert fair['technical_pass']
selection = {}
if save:
    review = read(comparison_path)
    assert review['validation_sha256'] == digest(study_path) and not review['failure']
    assert review['response']['session_id'] != response['session_id']
    choice = _extract_json(review['response']['text'])
    panel = choice['preferred_candidate']
    assert choice['visual_tie'] is False and review['panels'][panel] != 'source'
    assert choice['visible_regressions_by_candidate'][panel] == []
    selection = next(v for v in read(study_path)['study']['variants'] if v['label'] == review['panels'][panel])
    assert selection['technical_pass'] and not saved_path.exists()

temp = Path(tempfile.mkdtemp(prefix='tarin-c140-lid-surface-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
runtime = temp / 'runtime'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=temp, rpc_timeout_sec=420,
    checkpoints=CheckpointManager(base / 'production-02'),
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port), 'BLENDER_MCP_RUNTIME_DIR': str(runtime),
             'BLENDER_MCP_AUTO_RESTORE': 'false', 'BLENDER_MCP_MANAGE_EXTERNAL': 'false',
             'BLENDER_RENDER_DEVICE': 'CPU', 'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)


def open_scene(path):
    receipt = executor.util(
        f'bpy.ops.wm.open_mainfile(filepath={str(path)!r}, use_scripts=False, load_ui=False)\n'
        "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
        label='open_verified_Tarin_lower_lid_appearance_checkpoint',
    )
    assert Path(receipt['opened']) == path


try:
    open_scene(source)
    geometry = source_proof['reopened_geometry']
    config = {
        'expected_geometry': geometry, 'expected_uv': geometry['temple_uv'], 'expected_skin': geometry['skin_finish'],
        'expected_optics': source_proof['optics'], 'orbits': source_proof['orbital_rows_after_patch'],
        'original_mesh_names': set(geometry['other_meshes']), 'selection': selection,
        'save_path': str(saved_path) if save else '',
        'render_dir': str(folder / 'native-c140-lid-surface-renders'),
        'texture_dir': str(folder / 'native-c140-lid-surface-textures'),
        'faired_offsets': {int(i): tuple(q*.001 for q in row) for i,row in fair['offsets_mm'].items()},
        'faired_visibility': fair['visibility'],
    }
    prefix = executor._scene_expr() + '\n'.join(f'{k}={v!r}' for k,v in config.items()) + '\n'
    shared = [
        (folder / 'blender_verify_oral_foundation.py').read_text(),
        *snippets('blender_c140_iris_edge.py', ('candidate_receipt',)),
        *snippets('blender_c140_joined_lid_fit.py', ('local_eye_snapshot','triangle_texture_coordinates',
                                                   'connected_samples','sight')),
        *snippets('blender_c140_temple_uv.py', ('temple_uv_snapshot',)),
        *snippets('blender_c140_orbital_rebuild.py', ('skin_finish_snapshot',)),
        *snippets('blender_measure_c140_lid_turn.py', ('LID_TURN_DETAIL_CAMERAS',)),
        *snippets('blender_c140_lid_finish.py', ('render_finish',)),
        *snippets('../c173-orbital-volume-design/blender_compound_revision.py', ('measure_mesh',)),
        *snippets('../c173-tangent-stitch-repair/blender_repair.py', ('oral_counts',)),
    ]
    script = (folder / 'blender_c140_lid_surface.py').read_text()
    study = {'source_restored': True, 'snapshot': None, 'variants': []}
    for label in ((selection['label'],) if save else ('source', 'soft', 'defined')):
        raw = temp / f'{label}.json'
        variant_config = f'active_label={label!r}\nreport_path={str(raw)!r}'
        status = executor.util('\n\n'.join((prefix, variant_config, *shared, operation, script)),
                               label=f'pack_and_evaluate_Tarin_lower_lid_{label}')
        variant = read(raw)
        assert status['source_restored'] and variant['source_restored'] and digest(source) == source_hash
        assert status['variants'] == [label] and len(variant['variants']) == 1
        study['variants'].append(variant['variants'][0])
        if save:
            study['snapshot'] = variant['snapshot']
    record = {
        'source_sha256': source_hash, 'source_proof_sha256': digest(proof), 'material_atlas_sha256': digest(atlas),
        'author_receipt_sha256': digest(author_path), 'sculpt_validation_sha256': digest(faired),
        'model_author_session': response['session_id'], 'operation_sha256': sha256(operation.encode()).hexdigest(),
        'study': study,
    }
    if save:
        open_scene(saved_path)
        recheck = '\n\n'.join((prefix, *shared, *snippets('blender_c140_lid_surface.py', ('material_receipt',)),
                                'eyes = {s: scene.objects["SM_Eye_Seated_" + s] for s in orbits}',
                                "print('__ORCH_JSON__:' + json.dumps({'body': candidate_receipt(), "
                                "'appearance': material_receipt()}))"))
        reopened = executor.util(recheck, label='verify_the_reopened_lower_lid_material_and_packed_textures')
        assert reopened == study['snapshot']
        record['saved_foundation'] = {
            'file': saved_path.name, 'sha256': digest(saved_path),
            'reopened_geometry': reopened['body']['geometry'], 'optics': reopened['body']['optics'],
            'orbital_rows_after_patch': source_proof['orbital_rows_after_patch'],
            'appearance': reopened['appearance'], 'comparison_validation_sha256': digest(study_path),
            'review_sha256': digest(comparison_path),
        }
    with report_path.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print({'variants': [v['label'] for v in study['variants']], 'saved': bool(study['snapshot'])})
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=runtime, blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
