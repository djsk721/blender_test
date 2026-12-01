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
proof_path = folder / 'saved-c140-temple-uv-validation.json'
save_finish = sys.argv[1:] == ['--save-skin-sheen']
skin_sheen = sys.argv[1:] == ['--skin-sheen'] or save_finish
assert not sys.argv[1:] or skin_sheen
kind = 'skin-sheen' if skin_sheen else 'complexion'
author_path = folder / f'native-c140-{kind}-response.json'
validation_path = folder / f'native-c140-{kind}-validation.json'
output_path = folder / 'saved-c140-skin-sheen-validation.json' if save_finish else validation_path
assert not output_path.exists()
candidate = folder / 'Tarin_Vey_C140_skin_sheen.blend'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


saved = json.loads(proof_path.read_text())['saved_foundation']
source = folder / saved['file']
author = json.loads(author_path.read_text())
assert saved['sha256'] == digest(source) == author['source_sha256'] and saved['file'] == author['source_file']
inputs = [proof_path, folder / 'saved-c140-refined-face-foundation-validation.json',
          folder / 'c140-refined-orbital-sections.json', folder / 'c140-refined-eye-profile.json',
          folder / 'formal-refined-review/face-gate-report.json', folder / 'native-c140-temple-uv-validation.json']
dependency = 'complexion' if skin_sheen else 'lacrimal-transition'
inputs.extend((folder / f'native-c140-{dependency}-validation.json',
               folder / f'native-c140-{dependency}-blind-review/independent-review.json'))
assert not author['failure'] and {p.name: digest(p) for p in inputs} == author['inputs']
response = author['response']
assert response['effective_model_id'] == 'openai/gpt-6.2-sol#medium'
assert set(response['native_skills_loaded']) == {'character-artist', 'stylized-style', 'materials', 'texture-workflow'}
design = _extract_json(response['text'])
if skin_sheen:
    limits = {'Roughness': (.59, .88), 'Specular IOR Level': (.15, .45),
              'Subsurface Weight': (0., .12), 'Subsurface Scale': (.001, .005)}
    values = design['variants']
    assert set(values) == {'balanced', 'dry'}
    for inputs_by_socket in values.values():
        assert inputs_by_socket.keys() == limits.keys()
        assert all(type(value) in (int, float) and limits[name][0] <= value <= limits[name][1]
                   for name, value in inputs_by_socket.items())
    operation = f"authored_variants={values!r}\nexpected_principled={author['baseline']!r}"
else:
    operation = design['operation_code']
    tree = ast.parse(operation)
    assert any(isinstance(node, ast.FunctionDef) and node.name == 'tarin_complexion_factors' for node in tree.body)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert all(item.name == 'math' for item in node.names)
        if isinstance(node, ast.ImportFrom):
            assert node.level == 0 and node.module == 'math'
        if isinstance(node, ast.Name):
            assert not node.id.startswith('__') and node.id not in {
                'bpy', 'eval', 'exec', 'open', 'getattr', 'setattr', 'globals', 'locals',
            }
        if isinstance(node, ast.Attribute):
            assert not node.attr.startswith('__')

selected = None
if save_finish:
    study = json.loads(validation_path.read_text())
    review_path = folder / 'native-c140-skin-sheen-blind-review/independent-review.json'
    review = json.loads(review_path.read_text())
    selection = _extract_json(review['response']['text'])
    assert study['source_sha256'] == saved['sha256'] and study['author_receipt_sha256'] == digest(author_path)
    assert not review['failure'] and review['validation_sha256'] == digest(validation_path)
    assert review['response']['session_id'] != response['session_id']
    preferred = review['panels'][selection['preferred_candidate']]
    assert preferred in values and not selection['visual_tie']
    selected = next(row for row in study['study']['variants'] if row['label'] == preferred)
    assert selected['technical_pass'] and not candidate.exists()

tmp = Path(tempfile.mkdtemp(prefix=f'tarin-c140-{kind}-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=tmp, checkpoints=CheckpointManager(base / 'production-02'),
    rpc_timeout_sec=260, ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
             'BLENDER_MCP_RUNTIME_DIR': str(tmp / 'runtime'), 'BLENDER_MCP_AUTO_RESTORE': 'false',
             'BLENDER_MCP_MANAGE_EXTERNAL': 'false', 'BLENDER_RENDER_DEVICE': 'CPU',
             'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
try:
    opened = executor.util(
        f'bpy.ops.wm.open_mainfile(filepath={str(source)!r}, use_scripts=False, load_ui=False)\n'
        "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
        label='open_the_verified_face_for_complexion_paint',
    )
    assert Path(opened['opened']) == source
    raw = tmp / 'material.json'
    old = json.loads(inputs[1].read_text())['saved_foundation']
    assert old['sha256'] == json.loads(proof_path.read_text())['source_sha256']
    expected = saved['reopened'] | {'other_meshes': old['reopened_geometry']['other_meshes']}
    prefix = executor._scene_expr() + f'expected={expected!r}\n'
    prefix += f'report_path={str(raw)!r}\nrender_dir={str(folder / f"native-{kind}-renders")!r}\n'
    prefix += f'selected_finish={selected!r}\nsave_path={str(candidate) if save_finish else ""!r}\n'
    snapshots = (folder / 'blender_verify_oral_foundation.py').read_text()
    uv_script = (folder / 'blender_c140_temple_uv.py').read_text()
    uv_capture = next(ast.get_source_segment(uv_script, n) for n in ast.parse(uv_script).body
                      if isinstance(n, ast.FunctionDef) and n.name == 'temple_uv_snapshot')
    script = (folder / 'blender_c140_complexion.py').read_text()
    parts = (prefix, snapshots, uv_capture, operation, script)
    if skin_sheen:
        shared = [ast.get_source_segment(script, node) for node in ast.parse(script).body
                  if isinstance(node, ast.FunctionDef) and node.name in ('complexion_snapshot', 'render')]
        assert len(shared) == 2
        parts = (prefix, snapshots, uv_capture, *shared, operation,
                 (folder / 'blender_c140_skin_sheen.py').read_text())
    code = '\n\n'.join(parts)
    result = executor.util(code, label='verify_and_render_regional_complexion_with_the_scar_unchanged')
    study = json.loads(raw.read_text())
    assert study['source_restored'] and result['variants'] == (1 if save_finish else 3)
    record = {'source_sha256': saved['sha256'], 'author_receipt_sha256': digest(author_path),
              'model_author_session': response['session_id'], 'operation_sha256': sha256(operation.encode()).hexdigest(),
              'study': study}
    if save_finish:
        opened = executor.util(
            f'bpy.ops.wm.open_mainfile(filepath={str(candidate)!r}, use_scripts=False, load_ui=False)\n'
            "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
            label='reopen_the_selected_blender_skin_finish',
        )
        assert Path(opened['opened']) == candidate
        sheen_script = parts[-1]
        capture = next(ast.get_source_segment(sheen_script, node) for node in ast.parse(sheen_script).body
                       if isinstance(node, ast.FunctionDef) and node.name == 'measure_principled')
        check = '\n\n'.join((
            prefix, snapshots, uv_capture, shared[0], operation, capture,
            '''mesh = scene.objects['SM_BaseBody'].data
material = mesh.materials[mesh.polygons[257].material_index]
print('__ORCH_JSON__:' + json.dumps({'material': complexion_snapshot(scene),
                                    'principled': measure_principled(material)}))''',
        ))
        reopened = executor.util(check, label='confirm_the_skin_material_after_reopening')
        assert reopened == study['saved_candidate']
        assert reopened['principled'] == selected['principled']
        record['saved_foundation'] = {'file': candidate.name, 'sha256': digest(candidate),
                                     'review_sha256': digest(review_path),
                                     'comparison_validation_sha256': digest(validation_path),
                                     'selected_label': selected['label'], 'reopened': reopened}
    with output_path.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
