import hashlib
import json
import math
import os
from pathlib import Path
import socket
import subprocess
import sys
from unittest.mock import Mock
from zipfile import ZipFile

import pytest
from PIL import Image
from PIL import Image

from blender_orchestration.mcp_adapter import MCPAdapterError, PolicyViolationError
from blender_orchestration.reference_manifest import build_manifest_with_primary
from blender_orchestration.v3.blender_checks import compare_character_export
from blender_orchestration.v3.geometry import resolve_geometry
from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.pipeline import Blocked, Production
from blender_orchestration.v3.provenance import ProvenanceLedger
from blender_orchestration.sequential_benchmark import BlenderSessionResetter
from blender_orchestration.v3.reviewer import build_review_prompt, parse_review
from blender_orchestration.v3.script_validator import validate_blender_script
from blender_orchestration.v3.status import StageStatus
from blender_orchestration.v3.visual_guidance import check_attachment_intersections, compare_attachment_bounds
from tests.blender_mcp.test_harness_v3 import roles

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def bundle(tmp_path):
    def sha(p):
        return hashlib.sha256(p.read_bytes()).hexdigest()
    blend = tmp_path / 'body.blend'
    blend.write_bytes(b'Blender library fixture')
    archive = tmp_path / 'body.zip'
    with ZipFile(archive, 'w') as z:
        z.write(blend, blend.name)
    data = json.loads((ROOT / 'assets/approved_base_meshes/blender_human_base_meshes/provenance.json').read_text())
    for key, path in [('archive_zip', archive), ('blend_library', blend)]:
        data['files'][key] = {'rel_path': path.name, 'sha256': sha(path), 'bytes': path.stat().st_size}
    manifest = tmp_path / 'provenance.json'
    manifest.write_text(json.dumps(data))
    return manifest, data


def test_strategy_cli_and_missing_inputs(tmp_path):
    result = subprocess.run([sys.executable, str(ROOT / 'scripts/run_harness_v3.py'), '--help'],
                            capture_output=True, text=True, check=True)
    for option in ('{FROM_SCRATCH,BASE_MESH}', '--base-mesh-manifest', '--base-mesh-name', '--anchor-proportion-repair'):
        assert option in result.stdout
    assert resolve_geometry('FROM_SCRATCH') == {'geometry_strategy': 'FROM_SCRATCH'}
    with pytest.raises(ValueError, match='requires --base-mesh-manifest'):
        resolve_geometry('BASE_MESH')
    with pytest.raises(ValueError, match='requires --base-mesh-name'):
        resolve_geometry('BASE_MESH', tmp_path / 'absent.json')
    with pytest.raises(PolicyViolationError, match='manifest missing'):
        resolve_geometry('BASE_MESH', tmp_path / 'absent.json', 'Body')


@pytest.mark.parametrize('field,expected', [('archive_zip', 'archive SHA-256 mismatch'),
    ('blend_library', 'Base mesh SHA-256 mismatch'), ('license', 'license'), ('source_url', 'distribution provenance')])
def test_base_mesh_rejects_bad_provenance(bundle, field, expected):
    manifest, data = bundle
    if field in data['files']:
        data['files'][field]['sha256'] = '0' * 64
    else:
        data[field] = 'invalid'
    manifest.write_text(json.dumps(data))
    with pytest.raises(PolicyViolationError, match=expected):
        resolve_geometry('BASE_MESH', manifest, 'Body')


def test_rejects_library_not_in_verified_archive(bundle):
    manifest, data = bundle
    blend = manifest.parent / data['files']['blend_library']['rel_path']
    blend.write_bytes(b'different library approved by mistake')
    data['files']['blend_library']['sha256'] = hashlib.sha256(blend.read_bytes()).hexdigest()
    manifest.write_text(json.dumps(data))
    with pytest.raises(PolicyViolationError, match='does not match archive member'):
        resolve_geometry('BASE_MESH', manifest, 'Body')


def test_source_bound_loader_is_the_only_supported_route():
    assert validate_blender_script('loaded = load_approved_body()').ok
    for code in ('bmo.verify_and_load_base_mesh(scene, path, name)', 'bpy.data.libraries.load(path)'):
        assert not validate_blender_script(code).ok


def test_reference_analysis_retry_preserves_full_attachment_set(tmp_path):
    refs = tmp_path / 'refs'
    refs.mkdir()
    for name in ('face.png', 'turn.png'):
        Image.new('RGB', (12, 12)).save(refs / name)
    p = Production(run=tmp_path / 'run', root=ROOT, goal='goal', mode='static', roles=roles(),
                   manifest=build_manifest_with_primary(refs, 'face.png'), invoke=Mock(), budget=3, timeout=30, samples=4)
    plan = dict.fromkeys(('target_proportions', 'structural_geometry', 'face_landmarks', 'hair_masses', 'costume_layers',
                          'accessories', 'materials', 'rigging_requirements', 'animation_requirements', 'assumptions'), [])
    names = [f.name for f in p.files]
    replies = [{'per_reference': [{'file': names[0]}, {'file': names[0]}]},
               {'per_reference': [{'file': name} for name in names]}, plan]
    p.invoke.side_effect = [{'model_id': roles().producer, 'returncode': 0, 'session_id': f'qwen-{i}',
                             'text': json.dumps(reply)} for i, reply in enumerate(replies)]
    p.ledger.start('plan')
    assert p.plan() == plan
    assert all(call.kwargs['files'] == p.files for call in p.invoke.call_args_list)
    assert (p.run / 'handoffs/reference_analysis/response.json').exists()
    assert (p.run / 'handoffs/reference_analysis_retry/response.json').exists()


def test_technical_retries_preserve_qwen_source_and_failures(tmp_path):
    ref = tmp_path / 'ref.png'
    Image.new('RGB', (12, 12)).save(ref)
    invoke = Mock()
    scripts = ('return', 'bad_call()', 'next_bad_call()', 'pass')
    invoke.side_effect = [{'model_id': roles().producer, 'returncode': 0, 'session_id': f'qwen-{i}',
                           'text': f'```python\n{code}\n```'} for i, code in enumerate(scripts)]
    p = Production(run=tmp_path / 'run', root=ROOT, goal='goal', mode='static', roles=roles(),
                   manifest=build_manifest_with_primary(tmp_path, ref.name), invoke=invoke, budget=0, timeout=30, samples=4)
    ex = Mock()
    ex.execute_producer_script.side_effect = [
        {'ok': False, 'error': 'SyntaxError: return outside function', 'scene_unchanged': True},
        {'ok': False, 'error': 'Invalid keyword color'},
        {'ok': False, 'error': 'Bad vertex group membership'},
        {'ok': True, 'audit': {'mesh_count': 1}},
    ]
    p.ledger.start('plan')
    p.ledger.record_execution('plan', 'plan.json')
    p.ledger.finish('plan', StageStatus.PASS)
    p.ledger.start('silhouette')
    parent = p.run / 'candidate'
    assert p.edit(ex, 'silhouette', 'work', p.files, parent, None) == 'pass'
    assert [c.args[0] for c in ex.execute_producer_script.call_args_list] == list(scripts)
    assert ex.init_scene.call_count == 2
    assert 'SyntaxError: return outside function' in invoke.call_args.args[1]
    assert 'Invalid keyword color' in invoke.call_args.args[1]
    assert 'next_bad_call()' in invoke.call_args.args[1]
    assert all((parent / f'producer_{i}' / 'mcp.json').is_file() for i in range(1, 5))


@pytest.mark.parametrize('outcome,calls', [
    ('recovered', 2), ('timeout', 2), ('quota', 1), ('identity', 1), ('provider', 1),
])
def test_edit_retries_a_local_producer_timeout_once(tmp_path, outcome, calls):
    ref = tmp_path / 'ref.png'
    Image.new('RGB', (12, 12)).save(ref)
    producer = roles().producer
    timed_out = {'model_id': producer, 'returncode': 124, 'session_id': 'interrupted',
                 'timed_out': True, 'quota_blocked': None, 'errors': ['Timed out after 540s'],
                 'text': '```python\nprint("discarded")\n```'}
    reply = {'model_id': producer, 'returncode': 0, 'session_id': 'complete',
             'text': '```python\npass\n```'}
    responses = {
        'recovered': [timed_out, reply],
        'timeout': [timed_out, timed_out],
        'quota': [timed_out | {'quota_blocked': True}],
        'identity': [timed_out | {'model_id': roles().reviewer}],
        'provider': [timed_out | {'errors': ['Unauthorized', *timed_out['errors']]}],
    }
    p = Production(run=tmp_path / 'run', root=ROOT, goal='goal', mode='static', roles=roles(),
                   manifest=build_manifest_with_primary(tmp_path, ref.name), invoke=Mock(side_effect=responses[outcome]),
                   budget=0, timeout=540, samples=4)
    p.ledger.start('plan')
    p.ledger.record_execution('plan', 'plan.json')
    p.ledger.finish('plan', StageStatus.PASS)
    p.ledger.start('silhouette')
    ex = Mock()
    parent = p.run / 'candidate'
    if outcome == 'recovered':
        ex.execute_producer_script.return_value = {'ok': True, 'audit': {'mesh_count': 1}}
        assert p.edit(ex, 'silhouette', 'work', p.files, parent, 'ckpt_prior', step='assembly') == 'pass'
        ex.execute_producer_script.assert_called_once()
        code, record = ex.execute_producer_script.call_args.args
        assert code == 'pass' and record.session_id == 'complete'
        assert ex.execute_producer_script.call_args.kwargs['rollback_checkpoint_id'] == 'ckpt_prior'
    else:
        with pytest.raises(Blocked, match='producer call failed'):
            p.edit(ex, 'silhouette', 'work', p.files, parent, 'ckpt_prior', step='assembly')
        ex.execute_producer_script.assert_not_called()
    assert p.invoke.call_count == calls
    assert [c.kwargs['files'] for c in p.invoke.call_args_list] == [p.files] * calls
    assert (parent / 'producer_1' / 'response.json').is_file()
    assert not (parent / 'producer_1' / 'asset.py').exists()
    if calls == 2:
        retry_prompt = p.invoke.call_args.args[1]
        assert 'timed out before Blender execution' in retry_prompt
        assert 'discarded' not in retry_prompt
    ex.load_checkpoint.assert_not_called()
    ex.init_scene.assert_not_called()


def test_checkpoint_and_execution_identity(tmp_path, bundle):
    ref = tmp_path / 'ref.png'
    Image.new('RGB', (12, 12)).save(ref)
    options = dict(run=tmp_path / 'run', root=tmp_path, goal='goal', mode='animated', roles=roles(),
                   manifest=build_manifest_with_primary(tmp_path, ref.name), invoke=Mock(), budget=3, timeout=30, samples=4)
    base = dict(geometry_strategy='BASE_MESH', base_mesh_manifest=bundle[0], base_mesh_name='Exact Body')
    p = Production(**options, **base)
    assert p.identity['base_mesh']['object_name'] == 'Exact Body'
    p.plan_path.parent.mkdir()
    p.plan_path.write_text('{}')
    file = p.manager.new_path('silhouette', 'candidate')
    file.write_bytes(b'BLENDER' + b'x' * 2048)
    p.approved = p.manager.register(file, stage='silhouette', label='candidate', extra=p.geometry).checkpoint_id
    p.persist()
    rec = p.provenance.register_producer_output(model_id=roles().producer, session_id='qwen', work_order_id='silhouette',
                                               prompt='prompt', response_text='pass', code='pass')
    p.provenance.authorize_execution('pass', rec)
    for line in p.provenance.log_path.read_text().splitlines():
        assert json.loads(line)['geometry'] == p.geometry
    assert Production(**options, **base, resume=file).approved == p.approved
    with pytest.raises(ValueError, match='Resume identity mismatch'):
        Production(**options, resume=file)
    with pytest.raises(ValueError, match='Resume identity mismatch'):
        Production(**options, **(base | {'base_mesh_name': 'Another Body'}), resume=file)
    p.manager.entries[p.approved].extra = {}
    p.manager._save()
    with pytest.raises(ValueError, match='checkpoint geometry identity mismatch'):
        Production(**options, **base, resume=file)


def test_basemesh_review_is_not_a_different_gate():
    opts = dict(phase='silhouette', goal_excerpt='target', plan_excerpt='', render_names=['sheet.png'],
                reference_lines=['reference.png'], prior_summary=None)
    assert 'sufficiently transformed' in build_review_prompt(**opts, base_mesh=True)
    assert 'sufficiently transformed' not in build_review_prompt(**opts)
    review = json.dumps({'stage_score_100': 74, 'passed': True, 'observations_by_view': {'front': ['tubular arms']}})
    assert not parse_review(review, phase='silhouette', render_views=['front'])['passed']


def test_reimport_requires_character_data_in_animated_mode():
    model = dict(mesh_count=4, height_m=1.7, material_count=3, texture_count=2, unmaterialed_meshes=[],
                 missing_images=[], rig_count=1, skins=4, actions=['ACT_Idle.001', 'ACT_Walk.001', 'ACT_Run.001'])
    assert compare_character_export(model, model, 'animated')['valid']
    for field, value, check in [('mesh_count', 2, 'mesh'), ('height_m', .017, 'scale'),
                                ('material_count', 0, 'materials'), ('texture_count', 0, 'textures'),
                                ('skins', 0, 'rig'), ('actions', [], 'animations')]:
        result = compare_character_export(model, model | {field: value}, 'animated')
        assert not result['valid'] and not result['checks'][check]


@pytest.mark.skipif(os.getenv('V3_LIVE_MCP') != '1', reason='opt-in isolated Blender MCP test')
def test_live_exact_mesh_selection(tmp_path, monkeypatch):
    manifest = ROOT / 'assets/approved_base_meshes/blender_human_base_meshes/provenance.json'
    geometry = resolve_geometry('BASE_MESH', manifest, 'GEO-body_female_stylized')
    source = geometry['base_mesh']
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    runtime = tmp_path / 'runtime'
    for key, value in {'BLENDER_RENDER_DEVICE': 'CPU', 'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true',
                       'BLENDER_MCP_MANAGE_EXTERNAL': 'false'}.items():
        monkeypatch.setenv(key, value)
    ex = BlenderExecutor(project_root=ROOT, scene_name='SCENE_Selection', run_dir=tmp_path,
        mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
                 'BLENDER_MCP_RUNTIME_DIR': str(runtime), 'BLENDER_MCP_AUTO_RESTORE': 'false'},
        ledger=ProvenanceLedger(roles(), geometry=geometry), checkpoints=CheckpointManager(tmp_path), rpc_timeout_sec=120)
    try:
        result = ex.inspect_base_mesh(source)
        assert (result['name'], result['vertices'], result['polygons']) == (source['object_name'], 12502, 12500)
        with pytest.raises(MCPAdapterError, match='exact name required'):
            ex.inspect_base_mesh(source | {'object_name': 'GEO-body_female'})
        with pytest.raises(MCPAdapterError, match='not a nonempty polygon mesh'):
            ex.inspect_base_mesh(source | {'object_name': 'stylized_body_female'})
        assert ex.init_scene()['audit']['mesh_count'] == 0
        # Generic validator fixture only: mutate an anonymous calibration cube, never production geometry.
        calibration = ex.util(ex._scene_expr() + '''
bpy.ops.mesh.primitive_cube_add(size=1.7, location=(0, 0, .85))
cube = bpy.context.object
cube.name = 'SM_Calibration'
bt.link_to_collection(cube, bpy.data.collections['COL_Export'])
print('__ORCH_JSON__:' + json.dumps({
    'geometry_sha256': bc.scene_fingerprint(scene, only={'SM_Calibration'}, include_evaluated=True),
}))
''', label='calibration_fixture')
        saved = ex.save_checkpoint(stage='test', label='rollback')
        record = Mock(record_id='generic-fixture')
        ex.ledger = Mock(geometry={})  # the production provenance enforcement is tested separately
        script = 'obj = bpy.data.objects["SM_Calibration"]\nobj.data.vertices[0].co.x += .1\nobj.location.z += 4'
        result = ex.execute_producer_script(script, record, phase='test', target_height=1.7,
                                            rollback_checkpoint_id=saved.checkpoint_id)
        assert not result['ok'] and 'out of world bounds' in result['error']
        assert result['scene_unchanged'] and not result['needs_recovery']
        assert result['rollback_fingerprint']['before'] == result['rollback_fingerprint']['restored']
        result = ex.execute_producer_script('scene.objects["SM_Calibration"].location.z += .01', record,
                                            phase='test', target_height=1.7, protected_meshes=('SM_Calibration',),
                                            rollback_checkpoint_id=saved.checkpoint_id)
        assert not result['ok'] and 'Protected mesh source, transform or evaluated geometry changed' in result['error']
        assert result['scene_unchanged'] and not result['needs_recovery']
        result = ex.execute_producer_script(
            'obj = scene.objects["SM_Calibration"]\n'
            'mod = obj.modifiers.new(name="FixtureSmooth", type="SMOOTH")\n'
            'mod.factor = .1',
            record, phase='test', protected_meshes=('SM_Calibration',),
            rollback_checkpoint_id=saved.checkpoint_id,
        )
        assert not result['ok'] and 'Protected mesh' in result['error']
        assert result['scene_unchanged'] and not result['needs_recovery']
        assert result['rollback_fingerprint']['before'] == result['rollback_fingerprint']['restored']
        restored = ex.util(ex._scene_expr() + '''
obj = scene.objects['SM_Calibration']
print('__ORCH_JSON__:' + json.dumps({
    'modifier_count': len(obj.modifiers),
    'geometry_sha256': bc.scene_fingerprint(scene, only={'SM_Calibration'}, include_evaluated=True),
}))
''', label='evaluated_lock_restored')
        assert restored['modifier_count'] == 0
        assert restored['geometry_sha256'] == calibration['geometry_sha256']
        ex.util(ex._scene_expr() + '''
scene.objects['SM_Calibration'].name = 'SM_BaseBody'
print('__ORCH_JSON__:' + json.dumps({'ok': True}))
''', label='body_lock_fixture')
        locked = ex.save_checkpoint(stage='test', label='body_lock')
        result = ex.execute_producer_script('scene.objects["SM_BaseBody"].location.z += .01', record,
                                            phase='test', target_height=1.7, protect_body=True,
                                            rollback_checkpoint_id=locked.checkpoint_id)
        assert not result['ok'] and 'Protected body' in result['error'] and result['scene_unchanged']
        ex.util(ex._scene_expr() + '''
body = scene.objects['SM_BaseBody']
body.shape_key_add(name='Basis')
key = body.shape_key_add(name='FixturePose')
key.value = 1.0
bpy.ops.mesh.primitive_cube_add(size=.15, location=(.9, 0, .1))
companion = bpy.context.object
companion.name = 'SM_CalibrationCompanion'
bt.link_to_collection(companion, bpy.data.collections['COL_Export'])
print('__ORCH_JSON__:' + json.dumps({'ok': True}))
''', label='raw_pose_fixture')
        evaluated = ex.util(ex._scene_expr() + '''
body = scene.objects['SM_BaseBody']
pose = body.data.shape_keys.key_blocks['FixturePose']
group = body.vertex_groups.new(name='TestEvaluatedSelection')
group.add([0], 1.0, 'REPLACE')
group.add([1], 0.01, 'REPLACE')
before = bt.evaluated_world_vertices(body, group.index)
source = body.data.vertices[0].co.copy()
pose.data[0].co.x += 0.04
bpy.context.view_layer.update()
after = bt.evaluated_world_vertices(body, group.index)
unchanged_source = (source - body.data.vertices[0].co).length
pose.data[0].co.x -= 0.04
body.vertex_groups.remove(group)
bpy.context.view_layer.update()
print('__ORCH_JSON__:' + json.dumps({'points': len(after), 'movement': (after[0] - before[0]).length,
                                      'source_movement': unchanged_source}))
''', label='evaluated_world_vertices_fixture')
        assert evaluated['points'] == 1 and evaluated['movement'] == pytest.approx(.04, abs=1e-6)
        assert evaluated['source_movement'] < 1e-6
        pose = ex.save_checkpoint(stage='test', label='raw_pose')
        ex.ledger = Mock(geometry=geometry)
        result = ex.execute_producer_script('scene.objects["SM_BaseBody"].data.vertices[0].co.x += .01', record,
                                            phase='silhouette_assembly', rollback_checkpoint_id=pose.checkpoint_id)
        assert not result['ok'] and 'evaluated body geometry did not change' in result['error']
        assert result['scene_unchanged'] and not result['needs_recovery']
        evidence = result['base_mesh_attempt']
        assert evidence['changed'] and not evidence['evaluated_geometry']['changed']
        result = ex.execute_producer_script('scene.objects["SM_CalibrationCompanion"].location.x += .01', record,
                                            phase='silhouette_assembly', rollback_checkpoint_id=pose.checkpoint_id)
        assert result['ok'] and not result['base_mesh']['changed']
        assert not result['base_mesh']['evaluated_geometry']['changed']
        ex.load_checkpoint(pose.checkpoint_id)
        result = ex.execute_producer_script(
            'body = scene.objects["SM_BaseBody"]\n'
            'body.data.shape_keys.key_blocks["FixturePose"].data[0].co.x += .01',
            record, phase='silhouette_assembly', rollback_checkpoint_id=pose.checkpoint_id,
        )
        assert result['ok'] and result['base_mesh']['changed']
        assert result['base_mesh']['evaluated_geometry']['changed']
        ex.load_checkpoint(pose.checkpoint_id)
        result = ex.execute_producer_script(
            'temporary_mesh = scene.objects["SM_BaseBody"].data.copy()', record,
            phase='face', rollback_checkpoint_id=pose.checkpoint_id,
            preserve_mesh_names=True, protected_meshes=('SM_CalibrationCompanion',),
        )
        assert not result['ok'] and 'left all evaluated mesh geometry unchanged' in result['error']
        assert result['scene_unchanged'] and not result['needs_recovery']
        result = ex.execute_producer_script(
            'body = scene.objects["SM_BaseBody"]\n'
            'body.data.shape_keys.key_blocks["FixturePose"].data[0].co.x += .01', record,
            phase='face', rollback_checkpoint_id=pose.checkpoint_id,
            preserve_mesh_names=True, protected_meshes=('SM_CalibrationCompanion',),
        )
        assert result['ok'] and result['scoped_face_meshes_changed'] == ['SM_BaseBody']
        ex.load_checkpoint(locked.checkpoint_id)
        ex.ledger = Mock(geometry={})
        fixture = ex.util(ex._scene_expr() + f'''
from blender_orchestration import base_mesh_ops as bmo
fixture = bmo.verify_and_load_base_mesh(scene, {source['manifest_path']!r}, {source['object_name']!r}, new_name='SM_StockFixture')
fitted = bmo.create_fitted_boots(fixture['object'], 'SM_FixtureBoot', shaft_top_z=.44,
                               cuff_height=.05, integrated_cuff=True)
stats = bmo.body_structure(fitted['boots'])
try:
    bmo.create_fitted_boots(fixture['object'], 'SM_FixtureBoot', shaft_top_z=float('nan'), integrated_cuff=True)
except ValueError as error:
    invalid = str(error)
else:
    invalid = ''
print('__ORCH_JSON__:' + json.dumps({{'stats': stats, 'cuff': fitted['cuff_name'], 'invalid': invalid,
                                       'object_preserved': scene.objects.get('SM_FixtureBoot') is not None}}))
''', label='stock_boot_fixture')
        assert fixture['stats']['components'] == 2 and not fixture['stats']['non_manifold_edges']
        assert fixture['cuff'] is None
        assert fixture['object_preserved'] and 'must be finite' in fixture['invalid']
        taper = ex.util(ex._scene_expr() + '''
obj = scene.objects['SM_BaseBody']
before = [obj.matrix_world @ v.co for v in obj.data.vertices]
bt.taper_mesh_bands(obj, [(0., .5, .02), (1.7, 1., 0.)])
after = [obj.matrix_world @ v.co for v in obj.data.vertices]
lowest = min(range(len(before)), key=lambda i: before[i].z)
highest = max(range(len(before)), key=lambda i: before[i].z)
print('__ORCH_JSON__:' + json.dumps({'bottom_x': after[lowest].x / before[lowest].x,
    'top_distance': (after[highest] - before[highest]).length, 'count': len(after)}))
''', label='generic_taper_fixture')
        assert taper['count'] == 8 and taper['bottom_x'] == pytest.approx(.5) and taper['top_distance'] < 1e-6
        ext = ex.util(ex._scene_expr() + '''
rib = bt.sculpt_tapered_ribbon(
    'SM_VertRibbon',
    [(0.0, 0.14, 1.40), (0.0, 0.16, 1.15), (0.0, 0.15, 0.85)],
    [0.24, 0.28, 0.04],
    [0.04, 0.05, 0.01],
    up_hint=(0.0, 0.0, 1.0),
    subsurf=0,
    collection=bpy.data.collections['COL_Export'],
)
rib_vs = [rib.matrix_world @ v.co for v in rib.data.vertices]
x_span = max(v.x for v in rib_vs) - min(v.x for v in rib_vs)
y_span = max(v.y for v in rib_vs) - min(v.y for v in rib_vs)
bt.taper_mesh_bands(rib, [(0.85, 0.5, 0.0, 0.5), (1.40, 1.0, 0.0, 1.0)])
rib_vs2 = [rib.matrix_world @ v.co for v in rib.data.vertices]
y_span2 = max(v.y for v in rib_vs2 if v.z < 0.95) - min(v.y for v in rib_vs2 if v.z < 0.95)

from blender_orchestration import base_mesh_ops as bmo
stock = bpy.data.objects['SM_StockFixture']
stock_dup = stock.copy()
stock_dup.data = stock.data.copy()
stock_dup.name = 'SM_StockDup'
bpy.data.collections['COL_Export'].objects.link(stock_dup)
lm_stock = bmo.inspect_anatomical_regions(stock, assign_vertex_groups=False)['landmarks']
collar = bmo.create_fitted_collar(stock, 'SM_TestCollar', bottom_z=lm_stock['shoulder_L'][2] - 0.02)
collar_stats = bmo.body_structure(collar)
collar_max_z = max((collar.matrix_world @ v.co).z for v in collar.data.vertices)
collar_max_x = max(abs((collar.matrix_world @ v.co).x) for v in collar.data.vertices)
ear_res = bmo.reshape_base_body_ears(stock)
stock_ear_stats = bmo.body_structure(stock)
hair_cap = bmo.create_fitted_hair_cap(stock, 'SM_TestHairCap')
hair_cap_stats = bmo.body_structure(hair_cap)
hair_cap_max_z = max((hair_cap.matrix_world @ v.co).z for v in hair_cap.data.vertices)
stock_head_top_z = lm_stock['head_top_z']
crown_braid = bmo.create_fitted_crown_braid(stock, 'SM_TestCrownBraid')
crown_stats = bmo.body_structure(crown_braid)
crown_max_x = max(abs((crown_braid.matrix_world @ v.co).x) for v in crown_braid.data.vertices)
hip_pouch = bmo.create_fitted_hip_pouch(stock, 'SM_TestHipPouch')
pouch_stats = bmo.body_structure(hip_pouch)
pouch_center_x = sum((hip_pouch.matrix_world @ v.co).x for v in hip_pouch.data.vertices) / max(1, len(hip_pouch.data.vertices))
body_foot_min_y = min((stock.matrix_world @ v.co).y for v in stock.data.vertices if (stock.matrix_world @ v.co).z <= lm_stock['ankle_L'][2] + 0.02)
boots_wide = bmo.create_fitted_boots(stock, 'SM_WideBoots', shaft_top_z=0.44, cuff_height=0.05, integrated_cuff=True, foot_fullness=1.35, cuff_flare=0.022, heel_height=0.020)['boots']
boot_stats = bmo.body_structure(boots_wide)
boot_strap = bmo.create_fitted_boots(stock, 'SM_StrapBoots', shaft_top_z=0.44, cuff_height=0.05, integrated_cuff=True, cuff_flare=0.016, ankle_strap=True)['boots']
boot_strap_stats = bmo.body_structure(boot_strap)
boot_strap_min_y = min((boot_strap.matrix_world @ v.co).y for v in boot_strap.data.vertices)
boot_cuff_max_x = max(((boot_strap.matrix_world @ v.co).x for v in boot_strap.data.vertices if 0.39 <= (boot_strap.matrix_world @ v.co).z <= 0.44), default=0.0)
boot_mid_max_x = max(((boot_strap.matrix_world @ v.co).x for v in boot_strap.data.vertices if 0.22 <= (boot_strap.matrix_world @ v.co).z <= 0.30), default=0.0)
boot_ank_ys = [(boot_strap.matrix_world @ v.co).y for v in boot_strap.data.vertices if (boot_strap.matrix_world @ v.co).x > 0 and 0.09 <= (boot_strap.matrix_world @ v.co).z <= 0.16]
boot_calf_ys = [(boot_strap.matrix_world @ v.co).y for v in boot_strap.data.vertices if (boot_strap.matrix_world @ v.co).x > 0 and 0.26 <= (boot_strap.matrix_world @ v.co).z <= 0.36]
boot_ankle_span_y = (max(boot_ank_ys) - min(boot_ank_ys)) if boot_ank_ys else 999.0
boot_calf_span_y = (max(boot_calf_ys) - min(boot_calf_ys)) if boot_calf_ys else 0.0
boot_min_y = min((boots_wide.matrix_world @ v.co).y for v in boots_wide.data.vertices)
sleeve = bmo.extract_sleeve_from_arm(stock, 'SM_TestSleeve', side='L', start_frac=0.04, end_frac=0.82, rim_flare=0.02, end_taper=0.004)
bodice_garment = bmo.extract_garment_from_body(stock, 'SM_Top_TestBodice', z_min=lm_stock['waist'][2] - 0.03, z_max=lm_stock['shoulder_L'][2], surface_offset_m=0.012, thickness_m=0.005, collection=bpy.data.collections['COL_Export'])
garment_waist_max_x = max(((bodice_garment.matrix_world @ v.co).x for v in bodice_garment.data.vertices if abs((bodice_garment.matrix_world @ v.co).z - lm_stock['waist'][2]) <= 0.03), default=0.0)
belt = bmo.create_fitted_waist_belt(stock, 'SM_TestBelt', clearance_m=0.010, diagonal_tilt_m=0.025, add_buckle=False)['belt']
belt_max_x = max((belt.matrix_world @ v.co).x for v in belt.data.vertices)
skirt = bmo.create_flared_skirt_from_waist(stock, 'SM_TestSkirt', flare_y_scale=0.5, front_split_deg=30.0)
body_depth_before = max((stock.matrix_world @ v.co).y for v in stock.data.vertices if 0.78 <= (stock.matrix_world @ v.co).z <= 1.36) - min((stock.matrix_world @ v.co).y for v in stock.data.vertices if 0.78 <= (stock.matrix_world @ v.co).z <= 1.36)
arm_x_before = max((stock.matrix_world @ v.co).x for v in stock.data.vertices if 0.90 <= (stock.matrix_world @ v.co).z <= 1.25)
thigh_x_before = max((stock.matrix_world @ v.co).x for v in stock.data.vertices if 0.60 <= (stock.matrix_world @ v.co).z <= 0.75 and abs((stock.matrix_world @ v.co).x) < 0.22)
reprop = bmo.reproportion_character_assembly(
    stock,
    [boots_wide, sleeve, belt, skirt],
    target_height_m=1.70,
    target_heads_tall=6.8,
    leg_length=0.018,
    bust_depth_m=0.035,
    glute_depth_m=0.035,
    lumbar_depth_m=0.018,
    waist_cinch_m=0.018,
)
body_depth_after = max((stock.matrix_world @ v.co).y for v in stock.data.vertices if 0.78 <= (stock.matrix_world @ v.co).z <= 1.36) - min((stock.matrix_world @ v.co).y for v in stock.data.vertices if 0.78 <= (stock.matrix_world @ v.co).z <= 1.36)
hair_sheet = bt.build_sculpted_hair_sheet(
    'SM_TestHairSheet',
    [(0.07, 0.12, 1.50), (-0.07, 0.12, 1.50)],
    [(-0.06, 0.14, 0.90), (0.06, 0.14, 0.90)],
    mid_curve=[(-0.15, 0.16, 1.20), (0.15, 0.16, 1.20)],
    collection=bpy.data.collections['COL_Export'],
)
draped_hair = bmo.create_draped_back_hair_sheet(stock, 'SM_TestDrapedBackHair', width_m=0.30, tip_z=lm_stock['waist'][2] - 0.06, tip_width_m=0.045, layered_locks=5, collection=bpy.data.collections['COL_Export'])
draped_stats = bmo.body_structure(draped_hair)
draped_vs = [draped_hair.matrix_world @ v.co for v in draped_hair.data.vertices]
draped_z_lo, draped_z_hi = min(v.z for v in draped_vs), max(v.z for v in draped_vs)
draped_mid_xs = [v.x for v in draped_vs if abs(v.z - 0.5 * (draped_z_lo + draped_z_hi)) <= 0.06]
draped_mid_ys = [v.y for v in draped_vs if abs(v.z - 0.5 * (draped_z_lo + draped_z_hi)) <= 0.06 and abs(v.x) <= 0.04]
draped_tip_xs = [v.x for v in draped_vs if v.z <= draped_z_lo + 0.05]
draped_nape_ys = [v.y for v in draped_vs if lm_stock['neck'][2] - 0.06 <= v.z <= lm_stock['neck'][2] + 0.02 and abs(v.x) <= 0.04]
body_upper_back_y = max(((stock.matrix_world @ v.co).y for v in stock.data.vertices if lm_stock['shoulder_L'][2] - 0.02 <= (stock.matrix_world @ v.co).z <= lm_stock['neck'][2] and abs((stock.matrix_world @ v.co).x) <= 0.08), default=0.10)
draped_nape_y = min(draped_nape_ys) if draped_nape_ys else 999.0
draped_mid_span = (max(draped_mid_xs) - min(draped_mid_xs)) if draped_mid_xs else 0.0
draped_mid_depth_y = (max(draped_mid_ys) - min(draped_mid_ys)) if draped_mid_ys else 0.0
draped_tip_span = (max(draped_tip_xs) - min(draped_tip_xs)) if draped_tip_xs else 999.0
v_ribbon = bt.sculpt_tapered_ribbon(
    'SM_TestCheekLock',
    [(0.07, -0.05, 1.58), (0.07, -0.06, 1.50), (0.065, -0.055, 1.42)],
    [0.025, 0.020, 0.008],
    [0.012, 0.010, 0.005],
    up_hint=(0.0, 0.0, 1.0),
    subsurf=0,
    collection=bpy.data.collections['COL_Export'],
)
v_ribbon_x_span = max((v_ribbon.matrix_world @ v.co).x for v in v_ribbon.data.vertices) - min((v_ribbon.matrix_world @ v.co).x for v in v_ribbon.data.vertices)
hair_mid_xs = [(hair_sheet.matrix_world @ v.co).x for v in hair_sheet.data.vertices if 1.15 <= (hair_sheet.matrix_world @ v.co).z <= 1.25]
hair_mid_x_span = (max(hair_mid_xs) - min(hair_mid_xs)) if hair_mid_xs else 0.0
hair_stats = bmo.body_structure(hair_sheet)
belt_for_order = bmo.create_fitted_waist_belt(stock, 'SM_Belt_OrderTest', clearance_m=0.006, diagonal_tilt_m=0.02, add_buckle=False)['belt']
skirt_rebuilt = bmo.create_flared_skirt_from_waist(stock, 'SM_TestSkirtRebuilt', flare_y_scale=0.5, front_split_deg=30.0, hem_point_m=0.014)
belt_order_max_x = max((belt_for_order.matrix_world @ v.co).x for v in belt_for_order.data.vertices)
skirt_rebuilt_top_max_x = max(((skirt_rebuilt.matrix_world @ v.co).x for v in skirt_rebuilt.data.vertices if (skirt_rebuilt.matrix_world @ v.co).z >= reprop['landmarks_after']['waist'][2] - 0.03), default=999.0)
angled_sleeve = bmo.extract_sleeve_from_arm(stock, 'SM_TestAngledSleeve', side='L', start_frac=0.0, end_frac=0.52, cuff_angle_m=0.04, subsurf=0)
forearm_sleeve = bmo.extract_sleeve_from_arm(stock, 'SM_TestForearmSleeve', side='L', start_frac=0.45, end_frac=0.94, surface_offset_m=0.006, cuff_flare=0.016, cuff_angle_m=0.02, subsurf=0)
angled_vs = [angled_sleeve.matrix_world @ v.co for v in angled_sleeve.data.vertices]
el_y_ref = lm_stock['elbow_L'][1]
angled_outer_z = min((v.z for v in angled_vs if v.x > 0.18 and v.y > el_y_ref + 0.005), default=999.0)
angled_inner_z = min((v.z for v in angled_vs if v.x > 0.14 and v.y < el_y_ref - 0.005), default=0.0)
hip_xs_before = [(stock.matrix_world @ v.co).x for v in stock.data.vertices if abs((stock.matrix_world @ v.co).z - reprop['landmarks_after']['hips'][2]) <= 0.04 and abs((stock.matrix_world @ v.co).x) <= 0.22]
hip_width_before = max(hip_xs_before) - min(hip_xs_before)
sh_xs_before = [(stock.matrix_world @ v.co).x for v in stock.data.vertices if abs((stock.matrix_world @ v.co).z - reprop['landmarks_after']['shoulder_L'][2]) <= 0.04 and abs((stock.matrix_world @ v.co).x) <= 0.25 and abs((stock.matrix_world @ v.co).y - reprop['landmarks_after']['shoulder_L'][1]) <= 0.12]
shoulder_width_before = max(sh_xs_before) - min(sh_xs_before)
midriff_z_ref = reprop['landmarks_after']['waist'][2] + 0.05
midriff_front_y_before = min(((stock.matrix_world @ v.co).y for v in stock.data.vertices if abs((stock.matrix_world @ v.co).z - midriff_z_ref) <= 0.03 and abs((stock.matrix_world @ v.co).x) <= 0.08), default=0.0)
reprop2 = bmo.reproportion_character_assembly(
    stock,
    [boots_wide, sleeve, belt, skirt, collar, skirt_rebuilt, angled_sleeve, forearm_sleeve],
    target_height_m=1.70,
    head_scale=-0.12,
    shoulder_width_delta_m=0.040,
    hip_width_delta_m=-0.040,
    waist_cinch_m=0.025,
)
midriff_front_y_after = min(((stock.matrix_world @ v.co).y for v in stock.data.vertices if abs((stock.matrix_world @ v.co).z - reprop2['landmarks_after']['waist'][2] - 0.05) <= 0.03 and abs((stock.matrix_world @ v.co).x) <= 0.08), default=-1.0)
arm_x_after = max((stock.matrix_world @ v.co).x for v in stock.data.vertices if 0.90 <= (stock.matrix_world @ v.co).z <= 1.25)
thigh_x_after = max((stock.matrix_world @ v.co).x for v in stock.data.vertices if 0.60 <= (stock.matrix_world @ v.co).z <= 0.75 and abs((stock.matrix_world @ v.co).x) < 0.22)
crown_with_cap = bmo.create_fitted_crown_braid(stock, 'SM_TestCrownWithCap', radius=0.018, clearance_m=0.003)
crown_cap_max_z = max((crown_with_cap.matrix_world @ v.co).z for v in crown_with_cap.data.vertices)
crown_cap_min_y = min((crown_with_cap.matrix_world @ v.co).y for v in crown_with_cap.data.vertices)
hair_cap_ref_max_z = max((hair_cap.matrix_world @ v.co).z for v in hair_cap.data.vertices)
hair_cap_ref_min_y = min((hair_cap.matrix_world @ v.co).y for v in hair_cap.data.vertices)
hip_xs_after = [(stock.matrix_world @ v.co).x for v in stock.data.vertices if abs((stock.matrix_world @ v.co).z - reprop2['landmarks_after']['hips'][2]) <= 0.04 and abs((stock.matrix_world @ v.co).x) <= 0.22]
hip_width_after = max(hip_xs_after) - min(hip_xs_after)
sh_xs_after = [(stock.matrix_world @ v.co).x for v in stock.data.vertices if abs((stock.matrix_world @ v.co).z - reprop2['landmarks_after']['shoulder_L'][2]) <= 0.04 and abs((stock.matrix_world @ v.co).x) <= 0.25 and abs((stock.matrix_world @ v.co).y - reprop2['landmarks_after']['shoulder_L'][1]) <= 0.12]
shoulder_width_after = max(sh_xs_after) - min(sh_xs_after)
reprop3 = bmo.reproportion_character_assembly(
    stock_dup,
    [],
    target_height_m=1.70,
    target_heads_tall=6.9,
    head_scale=-0.10,
)
bpy.data.objects.remove(stock_dup, do_unlink=True)
skirt_z = max((skirt_rebuilt.matrix_world @ v.co).z for v in skirt_rebuilt.data.vertices)
print('__ORCH_JSON__:' + json.dumps({
    'x_span': x_span, 'y_span': y_span, 'y_span_tapered': y_span2,
    'elbow_x': lm_stock['elbow_L'][0], 'sh_x': lm_stock['shoulder_L'][0], 'wrist_x': lm_stock['wrist_L'][0], 'hand_x': lm_stock['hand_L'][0],
    'chin_z': lm_stock['chin'][2], 'collar_max_z': collar_max_z, 'collar_max_x': collar_max_x, 'collar_non_manifold': collar_stats['non_manifold_edges'],
    'hair_cap_max_z': hair_cap_max_z, 'stock_head_top_z': stock_head_top_z, 'hair_cap_non_manifold': hair_cap_stats['non_manifold_edges'],
    'ear_modified': ear_res['vertices_modified'], 'stock_ear_non_manifold': stock_ear_stats['non_manifold_edges'],
    'cranium_rx_m': lm_stock['cranium_rx_m'], 'crown_max_x': crown_max_x, 'crown_non_manifold': crown_stats['non_manifold_edges'],
    'pouch_verts': len(hip_pouch.data.vertices), 'pouch_non_manifold': pouch_stats['non_manifold_edges'], 'pouch_center_x': pouch_center_x,
    'boot_components': boot_stats['components'], 'boot_non_manifold': boot_stats['non_manifold_edges'],
    'boot_strap_components': boot_strap_stats['components'], 'boot_strap_non_manifold': boot_strap_stats['non_manifold_edges'], 'boot_strap_min_y': boot_strap_min_y,
    'boot_cuff_max_x': boot_cuff_max_x, 'boot_mid_max_x': boot_mid_max_x,
    'boot_ankle_span_y': boot_ankle_span_y, 'boot_calf_span_y': boot_calf_span_y,
    'boot_min_y': boot_min_y, 'body_foot_min_y': body_foot_min_y,
    'sleeve_verts': len(sleeve.data.vertices), 'belt_verts': len(belt.data.vertices), 'skirt_verts': len(skirt.data.vertices),
    'garment_waist_max_x': garment_waist_max_x, 'belt_max_x': belt_max_x,
    'reprop_height': reprop['after_height_m'], 'reprop_heads': reprop['heads_tall'], 'reprop_companions': len(reprop['companions_updated']),
    'reprop2_height': reprop2['after_height_m'], 'reprop2_heads': reprop2['heads_tall'], 'reprop2_waist_z': reprop2['landmarks_after']['waist'][2],
    'reprop3_heads': reprop3['heads_tall'],
    'body_depth_before': body_depth_before, 'body_depth_after': body_depth_after,
    'hip_width_before': hip_width_before, 'hip_width_after': hip_width_after,
    'shoulder_width_before': shoulder_width_before, 'shoulder_width_after': shoulder_width_after,
    'skirt_rebuilt_top_z': skirt_z, 'hair_verts': len(hair_sheet.data.vertices), 'hair_non_manifold': hair_stats['non_manifold_edges'], 'hair_mid_x_span': hair_mid_x_span,
    'draped_non_manifold': draped_stats['non_manifold_edges'], 'draped_mid_span': draped_mid_span, 'draped_mid_depth_y': draped_mid_depth_y, 'draped_tip_span': draped_tip_span,
    'draped_nape_y': draped_nape_y, 'body_upper_back_y': body_upper_back_y,
    'v_ribbon_x_span': v_ribbon_x_span,
    'arm_x_before': arm_x_before, 'arm_x_after': arm_x_after,
    'thigh_x_before': thigh_x_before, 'thigh_x_after': thigh_x_after,
    'midriff_front_y_before': midriff_front_y_before, 'midriff_front_y_after': midriff_front_y_after,
    'belt_order_max_x': belt_order_max_x, 'skirt_rebuilt_top_max_x': skirt_rebuilt_top_max_x,
    'angled_outer_z': angled_outer_z, 'angled_inner_z': angled_inner_z,
    'forearm_verts': len(forearm_sleeve.data.vertices),
    'crown_cap_max_z': crown_cap_max_z, 'hair_cap_ref_max_z': hair_cap_ref_max_z,
    'crown_cap_min_y': crown_cap_min_y, 'hair_cap_ref_min_y': hair_cap_ref_min_y,
}))
''', label='generic_v32_helpers_fixture')
        assert ext['x_span'] > ext['y_span'] * 2.5
        arm_span = ext['hand_x'] - ext['sh_x']
        assert ext['sh_x'] + 0.25 * arm_span <= ext['elbow_x'] <= ext['sh_x'] + 0.55 * arm_span
        assert ext['elbow_x'] < ext['wrist_x'] < ext['hand_x']
        assert ext['collar_non_manifold'] == 0 and ext['collar_max_z'] <= ext['chin_z'] - 0.025 and ext['collar_max_x'] <= 0.072
        assert ext['hair_cap_non_manifold'] == 0 and ext['hair_cap_max_z'] > ext['stock_head_top_z'] + 0.012
        assert ext['ear_modified'] > 0 and ext['stock_ear_non_manifold'] == 0
        assert ext['crown_non_manifold'] == 0 and ext['crown_max_x'] <= ext['cranium_rx_m'] + 0.030
        assert ext['pouch_verts'] > 0 and ext['pouch_non_manifold'] == 0 and abs(ext['pouch_center_x']) <= 0.25
        assert ext['boot_components'] == 2 and ext['boot_non_manifold'] == 0
        assert ext['boot_min_y'] <= ext['body_foot_min_y']
        assert ext['boot_strap_components'] == 4 and ext['boot_strap_non_manifold'] == 0 and ext['boot_strap_min_y'] <= ext['body_foot_min_y']
        assert ext['boot_cuff_max_x'] > ext['boot_mid_max_x'] + 0.006
        assert ext['boot_ankle_span_y'] < ext['boot_calf_span_y'] - 0.006
        assert ext['sleeve_verts'] > 0 and ext['belt_verts'] > 0 and ext['skirt_verts'] > 0
        assert ext['belt_max_x'] > ext['garment_waist_max_x'] + 0.004
        assert ext['reprop_height'] == pytest.approx(1.70, abs=0.02)
        assert ext['reprop_heads'] >= 6.5 and ext['reprop_companions'] == 4
        assert ext['body_depth_after'] > ext['body_depth_before'] + 0.025
        assert ext['hip_width_after'] < ext['hip_width_before'] - 0.015
        assert ext['shoulder_width_after'] > ext['shoulder_width_before'] + 0.010
        assert ext['arm_x_after'] > ext['arm_x_before'] + 0.010
        assert ext['thigh_x_after'] < ext['thigh_x_before'] - 0.010
        assert ext['midriff_front_y_after'] > ext['midriff_front_y_before'] + 0.008
        assert ext['belt_order_max_x'] > ext['skirt_rebuilt_top_max_x'] + 0.002
        assert ext['angled_outer_z'] < ext['angled_inner_z'] - 0.005 and ext['forearm_verts'] > 0
        assert ext['crown_cap_max_z'] >= ext['hair_cap_ref_max_z'] - 0.015
        assert ext['crown_cap_min_y'] >= ext['hair_cap_ref_min_y'] - 0.018
        assert ext['reprop2_height'] == pytest.approx(1.70, abs=0.02)
        assert ext['reprop2_heads'] > ext['reprop_heads']
        assert ext['reprop3_heads'] >= 6.5
        assert abs(ext['skirt_rebuilt_top_z'] - ext['reprop2_waist_z']) < 0.08
        assert ext['hair_verts'] > 0 and ext['hair_non_manifold'] == 0 and ext['hair_mid_x_span'] >= 0.27
        assert ext['draped_non_manifold'] == 0 and ext['draped_mid_span'] >= 0.25 and ext['draped_mid_depth_y'] >= 0.045 and ext['draped_tip_span'] < 0.14
        assert ext['draped_nape_y'] <= ext['body_upper_back_y'] + 0.040
        assert ext['v_ribbon_x_span'] < 0.08
        anchored = ex.util(ex._scene_expr() + '''
from blender_orchestration import base_mesh_ops as bmo

body = bpy.data.objects['SM_StockFixture']
body.location.z += .10
bpy.context.view_layer.update()
landmarks = bmo.inspect_anatomical_regions(body, assign_vertex_groups=False)['landmarks']
anchor_z = landmarks['waist'][2]
shoulder_z = landmarks['shoulder_L'][2]
bpy.ops.mesh.primitive_cube_add(size=shoulder_z - anchor_z, location=(.12, 0, anchor_z))
companion = bpy.context.object
companion.shape_key_add(name='Basis')
pose = companion.shape_key_add(name='FixturePose')
for point in pose.data:
    point.co.z += .005

def world_points(obj, points):
    return [obj.matrix_world @ point.co for point in points]

def max_motion(before, after, *, anchored):
    return max((b - a).length for a, b in zip(before, after) if (a.z <= anchor_z) == anchored)

body_before = world_points(body, body.data.vertices)
pose_before = world_points(companion, pose.data)
result = bmo.reproportion_character_assembly(
    body, [companion], anchor_below_z=anchor_z, target_heads_tall=8.0, shoulder_width_delta_m=.03,
)
body_after = world_points(body, body.data.vertices)
pose_after = world_points(companion, pose.data)
enlarged = bmo.reproportion_character_assembly(
    body, [companion], anchor_below_z=anchor_z, target_heads_tall=5.5,
)
body_enlarged = world_points(body, body.data.vertices)
print('__ORCH_JSON__:' + json.dumps({
    'body_below_motion': max_motion(body_before, body_after, anchored=True),
    'pose_below_motion': max_motion(pose_before, pose_after, anchored=True),
    'pose_above_motion': max_motion(pose_before, pose_after, anchored=False),
    'source_ground_z': min(p.z for p in body_before),
    'head_top_drop': landmarks['head_top_z'] - result['landmarks_after']['head_top_z'],
    'head_top_gain': enlarged['landmarks_after']['head_top_z'] - result['landmarks_after']['head_top_z'],
    'enlarged_below_motion': max_motion(body_after, body_enlarged, anchored=True),
    'heads_tall': result['heads_tall'],
    'enlarged_heads_tall': enlarged['heads_tall'],
    'leg_length': result['validated_controls']['leg_length'],
    'scale_factor': result['scale_factor'],
}))
''', label='anchored_proportions_fixture')
        assert anchored['source_ground_z'] > .05
        assert anchored['body_below_motion'] == anchored['pose_below_motion'] == 0.0
        assert anchored['pose_above_motion'] > .001
        assert anchored['head_top_drop'] > .01
        assert anchored['head_top_gain'] > .01 and anchored['enlarged_below_motion'] == 0.0
        assert anchored['enlarged_heads_tall'] < anchored['heads_tall']
        assert anchored['leg_length'] == 0.0 and anchored['scale_factor'] == 1.0
        sculpt = ex.util(ex._scene_expr() + '''
def fixture_cube(name):
    bpy.ops.mesh.primitive_cube_add(size=.30, location=(.45, 0, .6))
    obj = bpy.context.object
    obj.name = name
    return obj

def evaluated_points(obj):
    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        return [evaluated.matrix_world @ vertex.co for vertex in mesh.vertices]
    finally:
        evaluated.to_mesh_clear()

keyed = fixture_cube('SM_KeyedSculptFixture')
keyed.shape_key_add(name='Basis')
pose = keyed.shape_key_add(name='FixtureSculptPose')
pose.value = 1.0
alternate = keyed.shape_key_add(name='FixtureInactivePose', from_mix=False)
alternate.value = 0.0
companion = fixture_cube('SM_SculptCompanionFixture')
for key_point, vertex in zip(pose.data, companion.data.vertices):
    key_point.co.z += .025
    vertex.co.z += .025
keyed.data.update()
companion.data.update()

before = evaluated_points(keyed)
alternate_before = keyed.matrix_world @ alternate.data[0].co
controls = [{'center': tuple(before[0]), 'delta': (.03, 0, 0), 'radius': .10}]
keyed_report = bt.deform_mesh_sculpt(keyed, controls)
companion_report = bt.deform_mesh_sculpt(companion, controls)
after = evaluated_points(keyed)
companion_after = evaluated_points(companion)
inactive_motion_x = (keyed.matrix_world @ alternate.data[0].co).x - alternate_before.x
upper_index = max(range(len(after)), key=lambda i: after[i].z)
upper_control = [{'center': tuple(after[upper_index]), 'delta': (.02, 0, 0), 'radius': .20}]
bt.deform_mesh_sculpt(keyed, upper_control, z_falloff=(.50, .65))
anchored = evaluated_points(keyed)
print('__ORCH_JSON__:' + json.dumps({
    'evaluated_motion_x': after[0].x - before[0].x,
    'far_motion': (after[-1] - before[-1]).length,
    'companion_error': max((a - b).length for a, b in zip(after, companion_after)),
    'shape_value': pose.value,
    'inactive_value': alternate.value,
    'inactive_motion_x': inactive_motion_x,
    'anchored_upper_motion_x': anchored[upper_index].x - after[upper_index].x,
    'anchored_lower_motion': max((new - old).length for old, new in zip(after, anchored) if old.z <= .5),
    'keyed_report': keyed_report,
    'companion_report': companion_report,
}))
''', label='shape_key_sculpt_fixture')
        assert sculpt['evaluated_motion_x'] == pytest.approx(.03, abs=1e-6)
        assert sculpt['far_motion'] == 0.0
        assert sculpt['companion_error'] < 1e-6
        assert sculpt['shape_value'] == 1.0
        assert sculpt['inactive_value'] == 0.0
        assert sculpt['inactive_motion_x'] == pytest.approx(.03 * math.exp(-(.025 / .1) ** 2), abs=1e-6)
        assert sculpt['anchored_upper_motion_x'] == pytest.approx(.02, abs=1e-6)
        assert sculpt['anchored_lower_motion'] == 0.0
        assert sculpt['keyed_report']['vertices_moved'] == sculpt['companion_report']['vertices_moved'] == 1
        bands = ex.util(ex._scene_expr() + '''
mesh = bpy.data.meshes.new('FixtureBandMesh')
rings = [(x, y, z) for z in (.2, .4, .6) for x, y in ((.1, .1), (-.1, .1), (-.1, -.1), (.1, -.1))]
faces = [(i, j, j + 4, i + 4) for ring in (0, 4)
         for i, j in ((ring + p, ring + (p + 1) % 4) for p in range(4))]
mesh.from_pydata(rings, [], faces)
obj = bpy.data.objects.new('FixtureBandObject', mesh)
scene.collection.objects.link(obj)
obj.location = (.45, .2, .1)
basis = obj.shape_key_add(name='Basis')
pose = obj.shape_key_add(name='FixtureBandPose')
for point in list(pose.data)[4:8]:
    point.co.y += .025
pose.value = .5

def points():
    bpy.context.view_layer.update()
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    return [evaluated.matrix_world @ v.co for v in evaluated.data.vertices]

before = points()
before_faces = [tuple(poly.vertices) for poly in mesh.polygons]
bt.taper_mesh_bands(obj, [(.31, 1, 0), (.50, 1.25, .04, 1.25), (.69, 1, 0)], center_x=.45)
after = points()
bt.remap_mesh_heights(obj, anchors=[(.31, .31), (.50, .53), (.69, .69)])
remapped = points()
print('__ORCH_JSON__:' + json.dumps({
    'mid_motion': list(after[4] - before[4]),
    'root_and_tip_motion': max((after[i] - before[i]).length for i in (0, 1, 2, 3, 8, 9, 10, 11)),
    'shape_value': pose.value,
    'shape_delta_y': pose.data[4].co.y - basis.data[4].co.y,
    'mid_remap': list(remapped[4] - after[4]),
    'remap_fixed_movement': max((remapped[i] - after[i]).length for i in (0, 1, 2, 3, 8, 9, 10, 11)),
    'faces_preserved': before_faces == [tuple(poly.vertices) for poly in mesh.polygons],
}))
''', label='shape_key_bands_fixture')
        assert bands['mid_motion'] == pytest.approx([.025, .068125, 0.0], abs=1e-6)
        assert bands['root_and_tip_motion'] == 0.0 and bands['faces_preserved']
        assert bands['shape_value'] == .5
        assert bands['shape_delta_y'] == pytest.approx(.03125, abs=1e-6)
        assert bands['mid_remap'] == pytest.approx([0.0, 0.0, .03], abs=1e-6)
        assert bands['remap_fixed_movement'] == 0.0
        join = ex.util(ex._scene_expr() + '''
def surface(name, quads):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([point for quad in quads for point in quad], [],
                     [tuple(range(i, i + 4)) for i in range(0, 4 * len(quads), 4)])
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    obj.location.z = .40
    return obj

def quad(x, z, other_z=None):
    end = z if other_z is None else other_z
    return [(x, 0, z), (x + .15, 0, z), (x + .15, .15, end), (x, .15, end)]

support = surface('FixturePlane', [[(-1, -1, 0), (2, -1, 0), (2, 1, 0), (-1, 1, 0)]])
patch = surface('FixtureIslands', [quad(0, .04), quad(.25, .05), quad(.50, -.04),
                                 quad(.75, -.025, .025), quad(3, .05)])
patch.shape_key_add(name='Basis')
pose = patch.shape_key_add(name='SurfaceContact')
for vertex in list(pose.data)[:4]:
    vertex.co.z = .002
pose.value = 1.0
bpy.context.view_layer.update()
pair = dict(subject=patch.name, support=support.name, clearance_m=.008, penetration_m=.008,
            bounds=[[-.1, -.1, .30], [1, .20, .50]], max_bound_shift_m={'x': .003, 'z': .005},
            max_intersecting_triangle_pairs=0)
original = bc.attachment_report(scene, [pair])[0]
patch.location.y += .030
bpy.context.view_layer.update()
fit = bc.attachment_report(scene, [pair])[0]
patch.location.y -= .030
patch.location.z += .065
bpy.context.view_layer.update()
lift = bc.attachment_report(scene, [pair])[0]
props = bpy.types.ShrinkwrapModifier.bl_rna.properties.keys()
bm = bmesh.new()
vertices = [bm.verts.new(p) for p in ((0, 0, 0), (.1, 0, 0))]
bm.verts.ensure_lookup_table()
indices_before = [v.index for v in vertices]
bm.verts.index_update()
indices_after = [v.index for v in vertices]
validity = [v.is_valid for v in vertices]
bm.free()
supports = (((0, 0, 0),), ((1, 0, 0), (.4, 0, 0)))
tree = bt.build_kdtree(points=(point for support in supports for point in support))
neighbors = [i for co, i, distance in tree.find_n(Vector((.9, 0, 0)), 2)]
print('__ORCH_JSON__:' + json.dumps({'report': original, 'fit': fit, 'lift': lift,
    'shrinkwrap_rna': list(props), 'indices_before': indices_before,
    'indices_after': indices_after, 'validity': validity, 'neighbors': neighbors,
    'mesh_vertices': len(patch.data.vertices), 'key_points': len(pose.data)}))
''', label='attachment_and_rna_fixture')
        assert {'target', 'wrap_method', 'offset', 'vertex_group'} <= set(join['shrinkwrap_rna'])
        assert not {'wrap_target', 'factor', 'shrinkwrap_factor'} & set(join['shrinkwrap_rna'])
        assert join['indices_before'] == [-1, -1] and join['indices_after'] == [0, 1]
        assert join['validity'] == [True, True]
        assert join['neighbors'] == [1, 2] and join['mesh_vertices'] == join['key_points'] == 20
        attachment = join['report']
        attached, detached, buried, crossing, outside = attachment['islands']
        assert attachment['status'] == 'MEASURED'
        assert attached['max_gap_m'] == pytest.approx(.002) and attached['within_tolerance'] == attached['samples']
        assert detached['unattached'] and detached['max_gap_m'] == pytest.approx(.05)
        assert buried['penetration_samples'] == buried['samples'] and not buried['unattached']
        assert crossing['gap_samples'] and crossing['penetration_samples'] and crossing['within_tolerance']
        assert attachment['intersecting_triangle_pairs'] > 0
        assert check_attachment_intersections([attachment])[0]['status'] == 'EXCEEDED'
        assert check_attachment_intersections([join['lift']])[0]['status'] == 'WITHIN_LIMIT'
        assert outside == {'status': 'OUTSIDE_JOIN', 'samples': 0}
        assert all(check['passed'] for check in compare_attachment_bounds([attachment], [join['fit']]))
        x_check, z_check = compare_attachment_bounds([attachment], [join['lift']])
        assert x_check['passed'] and z_check['status'] == 'EXCEEDED'
        assert z_check['min_bound_delta_m'] == pytest.approx(.065)
        ex.init_scene()
        ex.util(ex._scene_expr() + '''
col = bpy.data.collections['COL_Export']
for name, size, location in [('SM_Body', 1., (0, 0, .5)), ('SM_Head', .16, (0, 0, 1.17)),
                             ('SM_HiddenFixture', .3, (3, 0, .4))]:
    bpy.ops.mesh.primitive_cube_add(size=size, location=location)
    obj = bpy.context.object
    obj.name = name
    bt.link_to_collection(obj, col)
    obj.hide_render = name == 'SM_HiddenFixture'
print('__ORCH_JSON__:' + json.dumps({'ok': True}))
''', label='matched_camera_fixture')
        frame = {'min': [-.5, -.5, 0], 'max': [.5, .5, 1.4], 'center': [0, 0, .7], 'size': [1., 1., 1.4]}
        render = ex.render(tmp_path / 'camera', 'fixture', mode='clay', res=(160, 200), samples=1,
                           body_views=('front',), comparison_bounds=frame)['render']
        assert render['bounds']['max'][0] == pytest.approx(.5)
        assert render['renders'][0]['camera']['type'] == 'ORTHO' and render['renders'][0]['framing']['valid']
        face = next(item for item in render['renders'] if item['view'] == 'face_front')
        with Image.open(face['path']) as image:
            x0, _, x1, _ = image.getchannel('A').point(lambda alpha: 255 if alpha >= 128 else 0).getbbox()
            assert x1 - x0 >= image.width * .4
        ex.util(ex._scene_expr() + '''
body = scene.objects['SM_Body']
body.modifiers.new(name='Evaluated triangle test', type='DECIMATE').ratio = .5
print('__ORCH_JSON__:' + json.dumps({'ok': True}))
''', label='triangle_budget_fixture')
        audit = ex.measure()['audit']
        assert audit['source_triangles'] == 36 and audit['source_triangles_by_mesh']['SM_Body'] == 12
        rendered_body = next(mesh for mesh in audit['meshes'] if mesh['name'] == 'SM_Body')
        assert rendered_body['triangles'] < audit['source_triangles_by_mesh']['SM_Body']
        baked = ex.util(ex._scene_expr() + '''
body = scene.objects['SM_Body']
before = bc.evaluated_mesh_fingerprint(body)
counts = bt.bake_static_decimation(body, 'Evaluated triangle test')
after = bc.evaluated_mesh_fingerprint(body)
print('__ORCH_JSON__:' + json.dumps({'before': before, 'after': after, 'counts': counts,
                                     'remaining_modifiers': len(body.modifiers)}))
''', label='static_decimation_fixture')
        assert baked['counts'] == {'source_triangles_before': 12, 'source_triangles_after': rendered_body['triangles']}
        assert baked['before'] == baked['after'] and not baked['remaining_modifiers']
        grouped_head = ex.util(ex._scene_expr() + '''
combined = bt.join_objects([scene.objects['SM_Body'], scene.objects['SM_Head']],
                           'SM_Head_CombinedFixture', collection=bpy.data.collections['COL_Export'])
group = combined.vertex_groups.new(name='Head')
indices = [v.index for v in combined.data.vertices if (combined.matrix_world @ v.co).z > 1.05]
group.add(indices, 1., 'REPLACE')
bpy.context.view_layer.update()
head = bc.head_region(scene)
print('__ORCH_JSON__:' + json.dumps({'head': head, 'proportions': bc.proportion_report(scene)}))
''', label='combined_head_measurement_fixture')
        assert grouped_head['head']['source'] == 'SM_Head_CombinedFixture/Head'
        assert grouped_head['head']['height'] == pytest.approx(.16, abs=1e-6)
        assert grouped_head['proportions']['estimated_head_height_m'] == pytest.approx(.16)
        ex.init_scene()
        open_socket = ex.util(ex._scene_expr() + '''
col = bpy.data.collections['COL_Export']
bpy.ops.mesh.primitive_cube_add(size=.24, location=(0, 0, 1.2))
head = bpy.context.object
head.name = 'SM_Head_OpenSocket'
bt.link_to_collection(head, col)
bm = bmesh.new()
bm.from_mesh(head.data)
front = min(bm.faces, key=lambda face: face.calc_center_median().y)
bmesh.ops.delete(bm, geom=[front], context='FACES_ONLY')
bm.to_mesh(head.data)
bm.free()
head.data.update()
bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8, radius=.015, location=(0, -.11, 1.2))
eye = bpy.context.object
eye.name = 'SM_Eye_OpenSocket'
bt.link_to_collection(eye, col)
points = [head.matrix_world @ vertex.co for vertex in head.data.vertices if vertex.co.x > 0]
mesh = bpy.data.meshes.new('ContactFixture')
mesh.from_pydata(points, [], [(0, 1, 2)])
contact = bpy.data.objects.new('SM_Brow_ContactFixture', mesh)
col.objects.link(contact)
bpy.context.view_layer.update()
print('__ORCH_JSON__:' + json.dumps(bc.face_report(scene)))
''', label='open_socket_face_fixture')
        assert open_socket['eyes'][0]['head_surface_y'] is None
        assert [(f['code'], f['object']) for f in open_socket['findings']] == [
            ('FLOATING_FACIAL_PART', 'SM_Eye_OpenSocket'),
        ]
        assert open_socket['eyes'][0]['eye_samples'] == 9
        assert open_socket['eyes'][0]['occluded_samples'] == 0
        fit = ex.util(ex._scene_expr() + '''
head = scene.objects['SM_Head_OpenSocket']
eye = scene.objects['SM_Eye_OpenSocket']
bm = bmesh.new()
bm.from_mesh(head.data)
bmesh.ops.holes_fill(bm, edges=[edge for edge in bm.edges if edge.is_boundary])
bm.to_mesh(head.data)
bm.free()
head.data.update()
eye.location.y = -.095
bpy.context.view_layer.update()
buried = bc.face_report(scene)
eye.location.y = -.133
bpy.context.view_layer.update()
bulging = bc.face_report(scene)
print('__ORCH_JSON__:' + json.dumps({'buried': buried, 'bulging': bulging}))
''', label='orbital_placement_fixture')
        assert fit['buried']['eyes'][0]['occluded_samples'] == 9
        assert 'EMBEDDED_EYE' in [finding['code'] for finding in fit['buried']['findings']]
        assert fit['bulging']['eyes'][0]['occluded_samples'] == 0
        assert 'PROTRUDING_EYE' in [finding['code'] for finding in fit['bulging']['findings']]
    finally:
        ex.close()
        BlenderSessionResetter(project_root=ROOT, runtime_dir=runtime, blender_port=port).reset_for_next_model(
            start_fresh_blender=False, preserve_backups=True)
