from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import sys
import tempfile

from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.provenance import GPT_FIRST_PROFILE, ProvenanceLedger, validate_model_roles
from blender_orchestration.sequential_benchmark import BlenderSessionResetter

root = Path.cwd()
base = root/'output/original-adventurer-20261130'
tmp = Path(tempfile.mkdtemp(prefix='tarin-verify-scleral-occlusion-'))
with socket.socket() as sock:
    sock.bind(('127.0.0.1',0))
    port = sock.getsockname()[1]
os.environ['BLENDER_MCP_MANAGE_EXTERNAL'] = 'false'
manager = CheckpointManager(base/'production-02')
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=tmp,
    mcp_env={'BLENDER_HOST':'127.0.0.1','BLENDER_PORT':str(port),'BLENDER_MCP_RUNTIME_DIR':str(tmp/'runtime'),
             'BLENDER_MCP_AUTO_RESTORE':'false','BLENDER_MCP_MANAGE_EXTERNAL':'false',
             'BLENDER_RENDER_DEVICE':'CPU','BLENDER_CPU_SOFTWARE_VIEWPORT':'true'},
    ledger=ProvenanceLedger(validate_model_roles(model,model,profile=GPT_FIRST_PROFILE)),
    checkpoints=manager, rpc_timeout_sec=330)

def run_probe(code, label, **variables):
    prefix = executor._scene_expr() + '\n'.join(f'{k}={v!r}' for k,v in variables.items()) + '\n'
    return executor.util(prefix+code, label=label)

code=Path(__file__).with_name('reopen_in_blender.py').read_text()
try:
    prop=base/'equipment-01/sword'
    a=prop/'carrier'/sys.argv[1]
    src=a/'Tarin_Neutral_Pose_Sword_Assembly.blend'
    lib=a/'Tarin_Fitted_Leather_Sword_Carrier.blend'
    opened=executor.util(f"bpy.ops.wm.open_mainfile(filepath={str(src)!r}, use_scripts=False)\n"+executor._scene_expr()+"print('__ORCH_JSON__:'+json.dumps({'opened':len(scene.objects)}))",label='reopen_accepted_neutral_assembly')
    assert opened['opened']>52
    result=run_probe(code,'verify_separately_saved_native_assembly_and_library',library_path=str(lib),
        technical_validation=json.loads((a/'validation.json').read_text()),
        source_matrix=json.loads((prop/'carrier-contact-measurements-128.json').read_text())['ckpt_128']['form']['root_matrix_world'])
    result['assembly_sha256']=sha256(src.read_bytes()).hexdigest()
    result['carrier_library_sha256']=sha256(lib.read_bytes()).hexdigest()
    with (a/'native_reopen_validation.json').open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('reopened_assembly_meshes','approved_sword_meshes_present')}))
finally:
    executor.close()
    BlenderSessionResetter(project_root=root,runtime_dir=tmp/'runtime',blender_port=port).reset_for_next_model(start_fresh_blender=False)
