import ast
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
tmp = Path(tempfile.mkdtemp(prefix='tarin-c163-cross-seed-orbit-'))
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
    checkpoints=manager, rpc_timeout_sec=310)

def load_snippet(path):
    source = ast.parse(Path(path).read_text())
    for node in source.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'snippet' for t in node.targets):
            return ast.literal_eval(node.value)
    raise ValueError(path)

def run_probe(code, label, **variables):
    prefix = executor._scene_expr() + '\n'.join(f'{k}={v!r}' for k,v in variables.items()) + '\n'
    return executor.util(prefix+code, label=label)

def publish(name, value):
    with (base/name).open('x') as handle:
        json.dump(value,handle,separators=(',',':'))
        handle.write('\n')

from math import dist

code=Path('/tmp/tarin-c163-orbit-transfer-sections-blender.py').read_text()
try:
    out={}
    for candidate in ('ckpt_161','ckpt_163'):
        saved=manager.verify(candidate)
        executor.load_checkpoint(candidate)
        data=tmp/(candidate+'.json')
        result=run_probe(code,'measure_corresponding_orbital_rows_and_eye_mesh_for_rebuild',report_path=str(data),
                        orbital_transfer=str(base/'face-native-c132-faired-orbit-topology-weights-uv-transfer.json'),
                        ear_transfer=str(base/'face-native-c134-ear-head-uv-and-shape-transfer.json'))
        assert result=={'band_count':1664,'optic_count':2}
        out[candidate]={'sha256':saved.sha256,'measurements':json.loads(data.read_text())}
    first,second=(out[c]['measurements'] for c in ('ckpt_161','ckpt_163'))
    shared={a:{'local_shape_identical':first['optics'][a]['local_shape_sha256']==second['optics'][a]['local_shape_sha256'],
              'uv_identical':first['optics'][a]['uv_sha256']==second['optics'][a]['uv_sha256'],
              'world_center_delta_mm':dist(first['optics'][a]['world_center'],second['optics'][a]['world_center'])*1000} for a in ('L','R')}
    bands={str(j):{'mean_world_delta_mm':sum(dist(first['bands'][i]['world_m'],second['bands'][i]['world_m'])
                   for i in first['bands'] if (int(i)-10689)%13==j)*1000/128} for j in range(13)}
    publish('face-native-c163-cross-seed-orbital-sections.json',{'sources':out,'optic_correspondence':shared,'mean_deltas_by_rail':bands})
finally:
    executor.close()
    BlenderSessionResetter(project_root=root,runtime_dir=tmp/'runtime',blender_port=port).reset_for_next_model(start_fresh_blender=False)
