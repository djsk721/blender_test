import json
import os
from pathlib import Path
import socket
import sys
import tempfile

from blender_orchestration.sequential_benchmark import BlenderSessionResetter
from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.provenance import GPT_FIRST_PROFILE, ProvenanceLedger, validate_model_roles

root=Path.cwd()
base=root/'output/original-adventurer-20261130'
work=Path(tempfile.mkdtemp(prefix='tarin-c138-lid-contour-and-lips-'))
with socket.socket() as s:
    s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
os.environ['BLENDER_MCP_MANAGE_EXTERNAL']='false'
manager=CheckpointManager(base/'production-02')
role='openai/gpt-6.2-sol'
executor=BlenderExecutor(project_root=root,scene_name='SCENE_Tarin_Vey',run_dir=work,mcp_env={
    'BLENDER_HOST':'127.0.0.1','BLENDER_PORT':str(port),'BLENDER_MCP_RUNTIME_DIR':str(work/'runtime'),
    'BLENDER_MCP_AUTO_RESTORE':'false','BLENDER_MCP_MANAGE_EXTERNAL':'false','BLENDER_RENDER_DEVICE':'CPU','BLENDER_CPU_SOFTWARE_VIEWPORT':'true'},
    ledger=ProvenanceLedger(validate_model_roles(role,role,profile=GPT_FIRST_PROFILE)),checkpoints=manager,rpc_timeout_sec=310)
code=Path(__file__).with_name('validate_lid_and_lip_controls_in_blender.py').read_text()
src=work/'source.json'
trial=work/'candidate.json'
transfer=base/'face-native-c134-almond-eye-contour-and-sealed-mouth-controls.json'

selection=base/'face-native-c134-almond-eye-contour-and-sealed-mouth-selection.json'

def run(checkpoint,source):
    entry=manager.verify(checkpoint)
    executor.load_checkpoint(checkpoint)
    dst=src if source else trial
    data={'report_path':str(dst),'transfer_path':str(transfer),'snapshot_path':str(src),'selection_path':str(selection),'inspect_source':source}
    res=executor.util(executor._scene_expr()+'\n'.join(f'{k}={v!r}' for k,v in data.items())+'\n'+code,label='native_reopened_continuous_canthus_and_guarded_mouth_proof')
    assert res['vertices'] and res['source_only']==source
    return entry.sha256

try:
    source=run('ckpt_134',True)
    checkpoint=sys.argv[1]
    target=run(checkpoint,False)
    with (base/'face-native-c138-actual-reshaped-lid-arc-and-lips-validation.json').open('x') as f:
        json.dump({'source_checkpoint':'ckpt_134','source_sha256':source,'reopened_checkpoint':checkpoint,'candidate_sha256':target,
                   'verification':json.loads(trial.read_text())},f,indent=2);f.write('\n')
finally:
    executor.close()
    BlenderSessionResetter(project_root=root,runtime_dir=work/'runtime',blender_port=port).reset_for_next_model(start_fresh_blender=False)
