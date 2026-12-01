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
tmp = Path(tempfile.mkdtemp(prefix='tarin-c156-muted-ivory-texture-'))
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

code=Path('/tmp/tarin-c156-build-muted-ivory-blender.py').read_text()
try:
    candidate='ckpt_156'
    saved=manager.verify(candidate)
    executor.load_checkpoint(candidate)
    output=tmp/'validated-texture.json'
    store=base/'diagnostics/c156-scleral-tones/texture'
    study=json.loads((base/'face-native-c156-scleral-tones-study.json').read_text())[candidate]
    assert study['sha256']==saved.sha256
    choice=json.loads((base/'diagnostics/c156-scleral-tones-comparison/independent-comparison.json').read_text())
    assert not choice['failure'] and json.loads(choice['results']['text'])['preferred_candidate']=='A'
    selected=next(row for row in study['form']['trials'] if row['variant']==choice['variants']['A'])
    count=run_probe(code,'save_reopen_and_pack_the_independently_selected_native_eye_texture',
         texture_path=str(store/'Tarin_Painted_Amber_Muted_Ivory.png'),report_path=str(output),
         expected_source_hash=study['form']['source_pixels_sha256'],
         expected_preview_hash=selected['trial_float_pixel_sha256'])
    assert count['reopened_texture'] and count['protected_texels']==selected['preserved_texels_with_zero_sclera_mask']
    publish('diagnostics/c156-scleral-tones/texture/texture-validation.json',
         {'source_sha256':saved.sha256,'diagnostic_review_session':choice['results']['session_id'],
          'verification':json.loads(output.read_text())})
finally:
    executor.close()
    BlenderSessionResetter(project_root=root,runtime_dir=tmp/'runtime',blender_port=port).reset_for_next_model(start_fresh_blender=False)
