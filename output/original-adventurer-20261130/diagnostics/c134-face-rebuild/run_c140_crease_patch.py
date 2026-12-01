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
proof_path = folder / 'saved-c140-facial-reblock-foundation-validation.json'
save_ring = sys.argv[1:] == ['--save-support-ring']
support_ring = sys.argv[1:] == ['--support-ring'] or save_ring
kind = 'support-ring' if support_ring else 'crease-patch'
author_path = folder / f'native-c140-{kind}-response.json'
inspect_ring = sys.argv[1:] == ['--inspect-ring']
inspect = sys.argv[1:] == ['--inspect'] or inspect_ring
assert not sys.argv[1:] or inspect or support_ring
study_path = folder / f'native-c140-{kind}-validation.json'
report_file = folder / ('c140-crease-support-ring-inputs.json' if inspect_ring else
                        'c140-crease-patch-inputs.json' if inspect else
                        'saved-c140-support-ring-validation.json' if save_ring else study_path.name)
candidate = folder / 'Tarin_Vey_C140_support_ring.blend'
assert not report_file.exists()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


proof = json.loads(proof_path.read_text())['saved_foundation']
source = folder / proof['file']
assert digest(source) == proof['sha256']
model = 'openai/gpt-6.2-sol'
operation = ''
if not inspect:
    author = json.loads(author_path.read_text())
    assert proof['sha256'] == author['source_sha256'] and proof['file'] == author['source_file']
    inputs = (
        proof_path, folder / 'c140-facial-reblock-orbital-sections.json', folder / 'c140-facial-reblock-lower-sections.json',
        folder / 'formal-facial-reblock-review/face-gate-report.json',
        folder / 'formal-facial-reblock-review/renders/evidence.json', base / 'design-spec.md',
        folder / 'c140-facial-reblock-surface-marks.json', folder / 'native-c140-surface-fairing-expanded-validation.json',
        folder / 'native-c140-surface-fairing-expanded-blind-review/independent-review.json',
        folder / 'native-c140-canthal-overlap-validation.json',
    )
    if support_ring:
        inputs += (folder / 'native-c140-crease-patch-validation.json', folder / 'c140-crease-support-ring-inputs.json')
        assert json.loads(inputs[-1].read_text())['source_sha256'] == proof['sha256']
    assert not author['failure'] and {p.name: digest(p) for p in inputs} == author['inputs']
    response = author['response']
    assert response['effective_model_id'] == model + '#medium'
    assert set(response['native_skills_loaded']) == {'character-artist', 'stylized-style', 'sculpting', 'retopology'}
    operation = _extract_json(response['text'])['operation_code']
    operation = operation.replace('world = points.__getitem__', 'world = lambda index: points[index]')
    tree = ast.parse(operation)
    expected_function = 'plan_tarin_support_ring' if support_ring else 'plan_tarin_crease_patch'
    assert any(isinstance(node, ast.FunctionDef) and node.name == expected_function for node in tree.body)
    modules = {'math', 'mathutils', 'mathutils.geometry', 'collections', 'itertools', 'functools'}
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

selection = {}
if save_ring:
    visual = folder / 'native-c140-support-ring-blind-review/independent-review.json'
    reviewed = json.loads(visual.read_text())
    decision = _extract_json(reviewed['response']['text'])
    assert not reviewed['failure'] and reviewed['validation_sha256'] == digest(study_path)
    assert reviewed['response']['session_id'] != response['session_id']
    assert reviewed['panels'][decision['preferred_candidate']] == 'patched' and not decision['visual_tie']
    compared = json.loads(study_path.read_text())
    assert compared['source_sha256'] == proof['sha256'] and compared['author_receipt_sha256'] == digest(author_path)
    assert not candidate.exists()
    selection = {k: compared['study'][k] for k in ('planned_regions', 'uv_patch_decisions')}
    selected_variant = next(row for row in compared['study']['variants'] if row['label'] == 'patched')
    selection['vertex_ids'] = selected_variant['surviving_vertex_ids']
    assert selected_variant['technical_pass']

tmp = Path(tempfile.mkdtemp(prefix='tarin-c140-crease-patch-'))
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
        label='open_the_verified_face_for_local_retopology',
    )
    assert Path(opened['opened']) == source
    raw = tmp / 'crease-patch.json'
    expected = dict(proof['reopened_geometry'])
    expected_uv = expected.pop('temple_uv')
    expected_skin = expected.pop('skin_finish')
    prefix = executor._scene_expr() + '\n'.join(f'{key}={value!r}' for key, value in {
        'expected_geometry': expected, 'expected_uv': expected_uv, 'expected_skin': expected_skin,
        'report_path': str(raw), 'render_dir': str(folder / f'native-{kind}-renders'),
        'inspect_only': inspect,
        'inspect_ring': inspect_ring,
        'support_ring': support_ring,
        'save_path': str(candidate) if save_ring else '',
        'previously_reviewed_patch': selection,
        'ring_layout': (json.loads(inputs[-1].read_text())['study']['support_rings'] if support_ring else {}),
    }.items()) + '\n'

    functions = []
    for name, wanted in (
        ('blender_c140_temple_uv.py', 'temple_uv_snapshot'),
        ('blender_c140_orbital_rebuild.py', 'skin_finish_snapshot'),
        ('../c173-orbital-volume-design/blender_compound_revision.py', 'measure_mesh'),
        ('../c173-tangent-stitch-repair/blender_repair.py', 'oral_counts'),
    ):
        text = (folder / name).read_text()
        functions.append(next(ast.get_source_segment(text, node) for node in ast.parse(text).body
                              if isinstance(node, ast.FunctionDef) and node.name == wanted))
    snapshots = (folder / 'blender_verify_oral_foundation.py').read_text()
    script = (folder / 'blender_c140_crease_patch.py').read_text()
    code = '\n\n'.join((prefix, 'from mathutils.bvhtree import BVHTree', snapshots, *functions, operation, script))
    result = executor.util(code, label='retopologize_the_verified_seam_patches')
    study = json.loads(raw.read_text())
    record = {'source_sha256': proof['sha256'], 'source_validation_sha256': digest(proof_path), 'study': study}
    if inspect:
        assert result['inspected'] == 3
    else:
        assert study['source_restored']
        record.update({'author_receipt_sha256': digest(author_path), 'model_author_session': response['session_id'],
                       'operation_sha256': sha256(operation.encode()).hexdigest(),
                       'blender_patch_input_sha256': digest(inputs[-1] if support_ring else folder / 'c140-crease-patch-inputs.json')})
    if save_ring:
        opened = executor.util(
            f'bpy.ops.wm.open_mainfile(filepath={str(candidate)!r}, use_scripts=False, load_ui=False)\n'
            "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
            label='reopen_the_saved_support_ring_repair',
        )
        assert Path(opened['opened']) == candidate
        check = '\n\n'.join((executor._scene_expr(), 'from mathutils.bvhtree import BVHTree', snapshots, *functions,
            'snapshot = ear_foundation_snapshot(scene)\n'
            'snapshot["temple_uv"] = temple_uv_snapshot(scene)\n'
            f'snapshot["skin_finish"] = skin_finish_snapshot(scene, {expected_skin!r})\n'
            "print('__ORCH_JSON__:' + json.dumps(snapshot))"))
        reopened = executor.util(check, label='verify_the_reopened_topology_shape_key_mouth_and_skin_state')
        assert reopened == study['candidate_snapshot']
        orbital_atlas = folder / 'c140-facial-reblock-orbital-sections.json'
        atlas = json.loads(orbital_atlas.read_text())
        assert atlas['source_sha256'] == proof['sha256']
        mapped = {old: i for i, old in enumerate(selection['vertex_ids'])}
        orbital_rows = {
            side: [[mapped.get(rail['id']) for rail in row['rails']] for row in rows]
            for side, rows in atlas['measurements']['registered_rails'].items()
        }
        assert all(None not in row[1:] for rows in orbital_rows.values() for row in rows)
        assert sum(row[0] is None for rows in orbital_rows.values() for row in rows) == 3
        record['saved_foundation'] = {'file': candidate.name, 'sha256': digest(candidate), 'reopened_geometry': reopened,
                                     'comparison_validation_sha256': digest(study_path), 'review_sha256': digest(visual),
                                     'orbital_registration_source_sha256': digest(orbital_atlas),
                                     'orbital_rows_after_patch': orbital_rows}
    with report_file.open('x') as stream:
        json.dump(record, stream, indent=2)
        stream.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
