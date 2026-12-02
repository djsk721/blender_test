import json
import os
from pathlib import Path
import socket

import pytest

from blender_orchestration.sequential_benchmark import BlenderSessionResetter
from blender_orchestration.v3.blender_checks import compare_character_export
from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.provenance import GPT_FIRST_PROFILE, ProvenanceLedger, validate_model_roles


ROOT = Path(__file__).resolve().parents[2]
CLIPS = ['ACT_Idle', 'ACT_Run', 'ACT_Walk']


def test_animated_reimport_must_keep_source_skin_bindings_and_clips():
    source = dict(mesh_count=2, height_m=1.7, material_count=1, texture_count=0, unmaterialed_meshes=[],
                  missing_images=[], rig_count=1, skins=2, actions=CLIPS)
    result = compare_character_export(source, source | {'skins': 1}, 'animated')
    assert not result['valid'] and not result['checks']['rig']
    result = compare_character_export(source | {'actions': CLIPS[:2]}, source, 'animated')
    assert not result['valid'] and not result['checks']['animations']
    result = compare_character_export(source, source | {'actions': [name + '.001' for name in CLIPS]}, 'animated')
    assert result['valid']


@pytest.mark.skipif(os.getenv('V3_LIVE_MCP') != '1', reason='opt-in isolated Blender MCP test')
def test_live_v3_animated_export_reports_source_and_roundtrip(tmp_path):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    runtime = tmp_path / 'runtime'
    model = 'openai/gpt-6.2-astra'
    roles = validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)
    ex = BlenderExecutor(project_root=ROOT, scene_name='SCENE_ExportValidation', run_dir=tmp_path,
                         mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
                                  'BLENDER_MCP_RUNTIME_DIR': str(runtime), 'BLENDER_MCP_AUTO_RESTORE': 'false',
                                  'BLENDER_MCP_MANAGE_EXTERNAL': 'false', 'BLENDER_RENDER_DEVICE': 'CPU',
                                  'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
                         ledger=ProvenanceLedger(roles), checkpoints=CheckpointManager(tmp_path), rpc_timeout_sec=120)
    resetter = BlenderSessionResetter(project_root=ROOT, runtime_dir=runtime, blender_port=port)
    try:
        ex.init_scene()
        ex.util(ex._scene_expr() + '''
bpy.ops.mesh.primitive_cube_add(size=.4, location=(0, 0, .2))
mesh = bpy.context.object
mesh.name = 'SM_ExportValidation'
bt.link_to_collection(mesh, bpy.data.collections['COL_Export'])
texture = bt.create_painted_image_texture('IMG_ExportValidation', 16, 16, [], base_color=(.5, .2, .1, 1.0))
bt.assign_material(mesh, bt.make_pbr_material('MAT_ExportValidation', '#AD583E', image_texture=texture))
rig_info = bt.create_rig_and_bind(scene, [{'name': 'Root', 'head': (0, 0, 0), 'tail': (0, 0, .4), 'parent': None}])
rig = scene.objects[rig_info['armature_name']]
for index, name in enumerate(('ACT_Idle', 'ACT_Run', 'ACT_Walk')):
    bt.create_cycle_animation(rig, {1: {'Root': (0, 0, 0)}, 8: {'Root': (0, 0, index + 1)}}, action_name=name)
    anim = rig.animation_data
    action = anim.action
    anim.action = None
    track = anim.nla_tracks.new()
    track.name = name
    track.strips.new(name, 1 + 24 * index, action)
rig.data.pose_position = 'REST'
scene.frame_set(5, subframe=.25)
print('__ORCH_JSON__:' + json.dumps({'ok': True}))
''', label='build_export_validation_fixture')
        checkpoint = ex.save_checkpoint(stage='animation', label='export_validation_fixture')
        ex.load_checkpoint(checkpoint.checkpoint_id)
        inventory = ex.production_inventory()['export']
        assert inventory['rig_count'] == 1 and inventory['skins'] == 1
        assert inventory['actions'] == CLIPS
        motion = ex.util(ex._scene_expr() + '''
rig = next(obj for obj in scene.objects if obj.type == 'ARMATURE')
anim = rig.animation_data
render = bt.render_standard_views
def sample(_scene, _directory, label, **kwargs):
    return {'renders': [{'clip': anim.action.name, 'use_nla': anim.use_nla,
                         'angle': rig.pose.bones['Root'].rotation_euler.z, 'label': label}]}
try:
    bt.render_standard_views = sample
    result = bc.motion_review(scene, '', animation=True, samples=1)
finally:
    bt.render_standard_views = render
result['restored'] = [scene.frame_current, scene.frame_subframe, rig.data.pose_position, anim.use_nla, anim.action is None]
print('__ORCH_JSON__:' + json.dumps(result))
''', label='animated_pose_sampling')
        assert motion['ok'] and len(motion['renders']) == 12
        assert {s['clip'] for s in motion['renders']} == set(CLIPS)
        assert all(not s['use_nla'] and s['label'].startswith(s['clip']) for s in motion['renders'])
        assert len({round(s['angle'], 5) for s in motion['renders'] if s['label'].endswith('_2')}) == 3
        assert motion['restored'] == [5, .25, 'REST', True, True]
        result = ex.export_glb(tmp_path / 'validation.glb', mode='animated')
        assert result['valid'], json.dumps(result, indent=2)
        assert result['reimport_mesh_count'] == 1
        for key in ('source', 'reimported'):
            inventory = result['reimport_checks'][key]
            assert inventory['rig_count'] == 1 and inventory['skins'] == 1
            assert inventory['texture_count'] == 1 and inventory['missing_images'] == []
            assert {name.split('.')[0] for name in inventory['actions']} == set(CLIPS)
        pose = ex.util(ex._scene_expr() + '''
rig = next(obj for obj in scene.objects if obj.type == 'ARMATURE')
print('__ORCH_JSON__:' + json.dumps({'pose': rig.data.pose_position}))
''', label='export_pose_restored')
        assert pose['pose'] == 'REST'
    finally:
        ex.close()
        resetter.reset_for_next_model(start_fresh_blender=False)
