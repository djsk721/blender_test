from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
from blender_orchestration.sequential_benchmark import BlenderSessionResetter
from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.provenance import ProvenanceLedger,GPT_FIRST_PROFILE,validate_model_roles

root=Path.cwd()
base=root/'output/original-adventurer-20261130'
component=base/'equipment-01/sword'
attempt=component/'carrier'/sys.argv[1]
proposal=json.loads((attempt/'response.json').read_text())
prompt=(attempt/'prompt.txt').read_text()
code=(attempt/'asset.py').read_text()
assert code in proposal['text'] and json.loads((attempt/'script_validation.json').read_text())['ok']
assert set(proposal['native_skills_loaded'])==set(proposal['native_skills_required'])=={'prop-artist','hard-surface','materials','uv-workflow'}
measurement=json.loads((component/('carrier-visible-attachment-measurements-128.json' if sys.argv[1] == 'attempt_02' else 'carrier-contact-measurements-128.json')).read_text())['ckpt_128']
layout=measurement['form']
approved=json.loads((component/'approved-standalone.json').read_text())
sword=base/approved['blend']['path']
assert sha256(sword.read_bytes()).hexdigest()==approved['blend']['sha256']
manager=CheckpointManager(base/'production-02')
assert manager.verify('ckpt_128').sha256==measurement['sha256']

tmp=Path(tempfile.mkdtemp(prefix='tarin-carrier-mcp-'))
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    port=sock.getsockname()[1]
os.environ['BLENDER_MCP_MANAGE_EXTERNAL']='false'
m='openai/gpt-6.2-sol'
ledger=ProvenanceLedger(validate_model_roles(m,m,profile=GPT_FIRST_PROFILE),attempt/'provenance.jsonl')
executor=BlenderExecutor(project_root=root,scene_name='SCENE_Tarin_Vey',run_dir=tmp,
    mcp_env={'BLENDER_HOST':'127.0.0.1','BLENDER_PORT':str(port),'BLENDER_MCP_RUNTIME_DIR':str(tmp/'runtime'),
             'BLENDER_MCP_AUTO_RESTORE':'false','BLENDER_MCP_MANAGE_EXTERNAL':'false',
             'BLENDER_RENDER_DEVICE':'CPU','BLENDER_CPU_SOFTWARE_VIEWPORT':'true'},
    ledger=ledger,checkpoints=manager,rpc_timeout_sec=420)

def execute(code,label,**vars):
    prefix=executor._scene_expr()+'\n'.join(f'{k}={v!r}' for k,v in vars.items())+'\n'
    return executor.util(prefix+code,label=label)

def write(p,o):
    with p.open('x') as f:json.dump(o,f,indent=2);f.write('\n')

try:
    executor.load_checkpoint('ckpt_128')
    first=execute("""
protected={o.name:bc.evaluated_mesh_fingerprint(o) for o in scene.objects if o.type=='MESH'}
with bpy.data.libraries.load(sword_path,link=False) as (source,dest):
    dest.collections=['COL_Tarin_HookedSword']
prop=dest.collections[0]
scene.collection.children['COL_Export'].children.link(prop)
root=next(o for o in prop.all_objects if o.type=='EMPTY' and o.parent is None)
root.matrix_world=Matrix(placement)
bpy.context.view_layer.update()
protected.update({o.name:bc.evaluated_mesh_fingerprint(o) for o in prop.all_objects if o.type=='MESH'})
print('__ORCH_JSON__:'+json.dumps({'protected':protected,'actual_approved_root':[list(row) for row in root.matrix_world]}))
""",'append_approved_sword_at_measured_pose',sword_path=str(sword),placement=layout['root_matrix_world'])
    assert len(first['protected'])>=50
    rec=ledger.register_producer_output(model_id=m,session_id=proposal['session_id'],work_order_id='carrier-'+attempt.name,
         prompt=prompt,response_text=proposal['text'],code=code)
    prod=executor.execute_producer_script(code,rec,phase='accessory',rollback_checkpoint_id='ckpt_128',protected_meshes=tuple(first['protected']))
    write(attempt/'mcp_execution.json',prod|{'provenance':rec.to_dict(),'original_sword_sha256':approved['blend']['sha256']})
    if not prod['ok']:raise RuntimeError(prod)
    protected=execute("""
actual={name:bc.evaluated_mesh_fingerprint(scene.objects[name]) for name in expected}
assert actual==expected
print('__ORCH_JSON__:'+json.dumps({'verified_original_meshes':len(actual)}))
""",'verify_no_character_sword_geometry_changed',expected=first['protected'])
    write(attempt/'protected_meshes.json',protected)
    media=attempt/'renders';media.mkdir()
    report=attempt/'validation.json'
    quality=(Path(__file__).with_name('validate_in_blender.py')).read_text()
    result=execute(quality,'validate_and_render_fitted_cuffs',measured_obstacles=layout['tested_obstacles'],
        blade_name=layout['blade_named_object'],render_dir=str(media),assembly_blend=str(attempt/'Tarin_Neutral_Pose_Sword_Assembly.blend'),
        carrier_blend=str(attempt/'Tarin_Fitted_Leather_Sword_Carrier.blend'),report_path=str(report))
    print(json.dumps(result))
finally:
    executor.close()
    BlenderSessionResetter(project_root=root,runtime_dir=tmp/'runtime',blender_port=port).reset_for_next_model(start_fresh_blender=False)
