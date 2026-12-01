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
session_dir=Path(tempfile.mkdtemp(prefix='tarin-sword-reopen-'))
with socket.socket() as s:
    s.bind(('127.0.0.1',0))
    port=s.getsockname()[1]
os.environ['BLENDER_MCP_MANAGE_EXTERNAL']='false'
env={'BLENDER_HOST':'127.0.0.1','BLENDER_PORT':str(port),'BLENDER_MCP_RUNTIME_DIR':str(session_dir/'runtime'),
     'BLENDER_MCP_AUTO_RESTORE':'false','BLENDER_MCP_MANAGE_EXTERNAL':'false',
     'BLENDER_RENDER_DEVICE':'CPU','BLENDER_CPU_SOFTWARE_VIEWPORT':'true'}
ledger=ProvenanceLedger(validate_model_roles(model,model,profile=GPT_FIRST_PROFILE),None)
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
    blend=attempt/'Tarin_Vey_Cinder_Span_Sword.blend'
    glb=attempt/'Tarin_Vey_Cinder_Span_Sword.glb'
    assert is_blend_file(blend)
    gltf=read_glb(glb)
    open_result=executor.util(
        f"assert 'FINISHED' in bpy.ops.wm.open_mainfile(filepath={str(blend)!r},use_scripts=False)\n"
        + executor._scene_expr()
        + "print('__ORCH_JSON__:'+json.dumps({'reopened':bpy.data.filepath,'actual_scene':scene.name}))",
        label='independent_sword_source_reopen')
    assert Path(open_result['reopened']).resolve()==blend
    studio_path=Path(__file__).with_name('blender_studio.py')
    source=studio_path.read_text()
    probe=source[:source.index("stage=scene.collection")]
    probe+="print('__ORCH_JSON__:'+json.dumps({'asset_root':roots[0].name,'size_m':list(size),'pivot_world_m':list(roots[0].location),'mesh_quality':records,'material_count':len(assets),'packed_textures':textures}))"
    quality=executor.util(executor._scene_expr()+probe,label='reopened_native_sword_mesh_and_texture_health')
    result=executor.util(executor._scene_expr()+f"""source=scene
stock=source.collection.children['COL_Export'].children['COL_Tarin_HookedSword']
old=[o for o in stock.all_objects if o.type=='MESH']
old_count=len(old)
assert old_count>0
test=bpy.data.scenes.new('SCENE_Tarin_Sword_GLTF_Import_Check')
view=test.view_layers[0]
with bpy.context.temp_override(scene=test,view_layer=view):
    assert 'FINISHED' in bpy.ops.import_scene.gltf(filepath={str(glb)!r})
    view.update()
def measure(objects):
    pts=[o.matrix_world@Vector(c) for o in objects for c in o.bound_box]
    return [max(q[i] for q in pts)-min(q[i] for q in pts) for i in range(3)]
new=[o for o in test.objects if o.type=='MESH']
assert len(new)==old_count and len(stock.all_objects)>=old_count,(len(new),old_count)
source_size=measure(old)
import_size=measure(new)
assert max(abs(a-b) for a,b in zip(source_size,import_size))<.0006,(source_size,import_size)
assert all(o.data.materials and o.data.uv_layers for o in new)
print('__ORCH_JSON__:'+json.dumps({{'reopened_blend_mesh_count':old_count,'fresh_glb_import_mesh_count':len(new),
    'blend_bounds_m':source_size,'reimport_bounds_m':import_size,'all_imported_meshes_uv_and_material':True,
    'isolated_scene':test.name}}))
""",label='native_sword_gltf_import_in_explicit_scene_context')
    from PIL import Image
    images=[]
    for v in ('front','rear','edge','three_quarter','guard_detail'):
        image=attempt/'renders'/(v+'.png')
        with Image.open(image) as f:res=list(f.size)
        images.append({'view':v,'path':str(image),'resolution':res,'sha256':digest(image)})
    write(attempt/'validation.json',quality|{'images':images,'blend':{'path':str(blend),'sha256':digest(blend)},
        'glb':{'path':str(glb),'sha256':digest(glb),**gltf},'blender_reimport':result,
        'studio_source_sha256':sha256(source.encode()).hexdigest(),
        'reopen_notes':'Fresh managed Blender plus an explicit isolated scene/layer override for the GLB importer'})
    print(json.dumps({'source':str(blend),'preview_glb':str(glb),'meshes':len(quality['mesh_quality']),'size_m':quality['size_m'],'reimport':result}))
finally:
    executor.close()
    BlenderSessionResetter(project_root=root,runtime_dir=session_dir/'runtime',blender_port=port).reset_for_next_model(start_fresh_blender=False)
