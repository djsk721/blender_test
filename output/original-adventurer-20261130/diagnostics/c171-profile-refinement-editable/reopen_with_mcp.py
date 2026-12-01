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
work=Path(tempfile.mkdtemp(prefix='tarin-c171-profile-diagnostic-reopen-'))
with socket.socket() as s:
    s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
os.environ['BLENDER_MCP_MANAGE_EXTERNAL']='false'
manager=CheckpointManager(base/'production-02')
role='openai/gpt-6.2-sol'
executor=BlenderExecutor(project_root=root,scene_name='SCENE_Tarin_Vey',run_dir=work,mcp_env={
    'BLENDER_HOST':'127.0.0.1','BLENDER_PORT':str(port),'BLENDER_MCP_RUNTIME_DIR':str(work/'runtime'),
    'BLENDER_MCP_AUTO_RESTORE':'false','BLENDER_MCP_MANAGE_EXTERNAL':'false','BLENDER_RENDER_DEVICE':'CPU','BLENDER_CPU_SOFTWARE_VIEWPORT':'true'},
    ledger=ProvenanceLedger(validate_model_roles(role,role,profile=GPT_FIRST_PROFILE)),checkpoints=manager,rpc_timeout_sec=310)
code=Path(__file__).with_name('blender_reopen.py').read_text()
snapshot=work/'source.json'
actual=work/'reopened.json'
scene_file=base/'diagnostics/c171-profile-refinement-editable/Tarin_Vey_profile_refinement.blend'
study=base/'face-native-c171-profile-refinement-editable-study.json'

try:
    source=manager.verify('ckpt_171')
    executor.load_checkpoint('ckpt_171')
    for mode in (False,True):
        data={'snapshot':str(snapshot),'report_out':str(actual),'saved_report':str(study),
              'target_file':str(scene_file),'reopen_saved_file':mode}
        values='\n'.join(f'{key}={value!r}' for key,value in data.items())+'\n'
        out=executor.util(executor._scene_expr()+values+code,label='reopen_and_measure_the_saved_diagnostic_profile_refinement')
        assert out['vertices'] and out['verified_diagnostic_reopen']==mode
    with (base/'face-native-c171-profile-refinement-editable-validation.json').open('x') as f:
        json.dump({'registered_source':source.sha256,'reopened':str(scene_file),'verification':json.loads(actual.read_text())},f,indent=2)
        f.write('\n')
finally:
    executor.close()
    BlenderSessionResetter(project_root=root,runtime_dir=work/'runtime',blender_port=port).reset_for_next_model(start_fresh_blender=False)
