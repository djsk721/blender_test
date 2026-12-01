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
tmp = Path(tempfile.mkdtemp(prefix='tarin-c159-optics-specular-'))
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

code=Path('/tmp/tarin-c159-optics-specular-mcp.py').read_text()
try:
    candidate='ckpt_159'
    saved=manager.verify(candidate)
    executor.load_checkpoint(candidate)
    output=tmp/'optics-specular.json'
    store=base/'diagnostics/c156-scleral-tones/texture'
    texture=json.loads((store/'texture-validation.json').read_text())['verification']
    assert texture['gate']=='PASS'
    count=run_probe(code,'evaluate_actual_packed_sclera_and_catchlight_swatches',report_path=str(output),
         diagnostic_render_dir=str(base/'diagnostics/c159-optics-specular'),
         eye_texture=str(store/'Tarin_Painted_Amber_Muted_Ivory.png'),expected_hash=texture['texture_png_sha256'],
         expected_pixel_hash=texture['reopened_image_pixel_sha256'])
    assert count=={'comparisons':3}
    publish('face-native-c159-optics-specular-study.json',{candidate:{'sha256':saved.sha256,'form':json.loads(output.read_text())}})
finally:
    executor.close()
    BlenderSessionResetter(project_root=root,runtime_dir=tmp/'runtime',blender_port=port).reset_for_next_model(start_fresh_blender=False)
