from hashlib import sha256
import json
from pathlib import Path
import socket
import struct
import sys
import tempfile
import os

from blender_orchestration.sequential_benchmark import BlenderSessionResetter
from blender_orchestration.v3.checkpoints import CheckpointManager, is_blend_file
from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.provenance import ProvenanceLedger, GPT_FIRST_PROFILE, validate_model_roles

root=Path.cwd()
prop=root/'output/original-adventurer-20261130/equipment-01/sword'
attempt=prop/sys.argv[1]
model='openai/gpt-6.2-sol'
response=json.loads((attempt/'response.json').read_text())
prompt=(attempt/'prompt.txt').read_text()
code=(attempt/'asset.py').read_text()
assert response['model_id']==model and response['effective_model_id']==model+'#high'
assert set(response['native_skills_loaded'])==set(response['native_skills_required'])
assert set(response['native_skills_loaded'])=={'prop-artist','hard-surface','materials','uv-workflow'}
assert code in response['text'] and json.loads((attempt/'script_validation.json').read_text())['ok']
session_dir=Path(tempfile.mkdtemp(prefix='tarin-sword-mcp-'))
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
os.environ['BLENDER_MCP_MANAGE_EXTERNAL']='false'
env={'BLENDER_HOST':'127.0.0.1','BLENDER_PORT':str(port),'BLENDER_MCP_RUNTIME_DIR':str(session_dir/'runtime'),
     'BLENDER_MCP_AUTO_RESTORE':'false','BLENDER_MCP_MANAGE_EXTERNAL':'false',
     'BLENDER_RENDER_DEVICE':'CPU','BLENDER_CPU_SOFTWARE_VIEWPORT':'true'}
ledger=ProvenanceLedger(validate_model_roles(model,model,profile=GPT_FIRST_PROFILE),attempt/'provenance.jsonl')
executor=BlenderExecutor(project_root=root,scene_name='SCENE_Tarin_Cinder_Span_Sword',run_dir=session_dir,mcp_env=env,
    ledger=ledger,checkpoints=CheckpointManager(session_dir),rpc_timeout_sec=420)

def write(path,data):
    with path.open('x') as f:
        json.dump(data,f,indent=2)
        f.write('\n')

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def read_glb(path):
    data=path.read_bytes()
    magic,version,length=struct.unpack_from('<4sII',data)
    assert magic==b'glTF' and version==2 and length==len(data)
    gltf={}
    cursor=12
    binary=0
    while cursor<len(data):
        size,kind=struct.unpack_from('<I4s',data,cursor)
        chunk=data[cursor+8:cursor+8+size]
        assert len(chunk)==size
        if kind==b'JSON':gltf=json.loads(chunk)
        if kind==b'BIN\0':binary=size
        cursor+=8+size
    assert cursor==len(data) and binary>0
    assert all('uri' not in image for image in gltf.get('images',[]))
    assert all('uri' not in buffer for buffer in gltf['buffers'])
    assert len(gltf['meshes'])>=5 and gltf.get('materials') and gltf.get('images')
    features={name:len(gltf[name]) for name in ('meshes','materials','nodes','images','textures','accessors')}
    assert all('TEXCOORD_0' in p['attributes'] and 'NORMAL' in p['attributes'] for mesh in gltf['meshes'] for p in mesh['primitives'])
    return {'version':version,'byte_count':length,'embedded_images':True,'binary_bytes':binary,'counts':features}

try:
    executor.init_scene()
    record=ledger.register_producer_output(model_id=model,session_id=response['session_id'],work_order_id=f'sword-{attempt.name}',
                                         prompt=prompt,response_text=response['text'],code=code)
    result=executor.execute_producer_script(code,record,phase='accessory',rollback_checkpoint_id=None)
    write(attempt/'mcp_execution.json',result|{'provenance':record.to_dict(),'native_skills_loaded':response['native_skills_loaded']})
    assert result['ok'],result
    render_dir=attempt/'renders';render_dir.mkdir()
    blend=attempt/'Tarin_Vey_Cinder_Span_Sword.blend'
    glb=attempt/'Tarin_Vey_Cinder_Span_Sword.glb'
    assert not blend.exists() and not glb.exists()
    render_code=Path(__file__).with_name('blender_studio.py').read_text()
    params=f'render_dir={str(render_dir)!r}\nblend_path={str(blend)!r}\nglb_path={str(glb)!r}\n'
    quality=executor.util(executor._scene_expr()+params+render_code,label='native_sword_quality_render_export')
    assert is_blend_file(blend)
    gltf=read_glb(glb)
    for image in quality['images']:
        image['sha256']=digest(Path(image['path']))
    write(attempt/'native_geometry_and_export.json',quality|{'blend':{'path':str(blend),'sha256':digest(blend)},
        'glb':{'path':str(glb),'sha256':digest(glb),**gltf},
        'studio_source_sha256':sha256(render_code.encode()).hexdigest()})
    print(json.dumps({'source':str(blend),'preview_glb':str(glb),'mesh_count':len(quality['mesh_quality'])}))
finally:
    executor.close()
    BlenderSessionResetter(project_root=root,runtime_dir=session_dir/'runtime',blender_port=port).reset_for_next_model(start_fresh_blender=False)
