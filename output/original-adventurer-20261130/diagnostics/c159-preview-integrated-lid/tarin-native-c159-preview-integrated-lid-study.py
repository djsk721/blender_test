import ast
import json
import os
from pathlib import Path
from hashlib import sha256
import socket
import sys
import tempfile

from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.script_validator import extract_python_block
from blender_orchestration.v3.provenance import GPT_FIRST_PROFILE, ProvenanceLedger, validate_model_roles
from blender_orchestration.sequential_benchmark import BlenderSessionResetter

root = Path.cwd()
base = root/'output/original-adventurer-20261130'
tmp = Path(tempfile.mkdtemp(prefix='tarin-c159-integrated-lid-'))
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

selected_order=base/'face-native-apply-the-exact-nasal-cheek-and-lid-transfer.md'
geometry_transfer=extract_python_block(selected_order.read_text())
assert geometry_transfer
code=geometry_transfer+"\n"+"from mathutils import Vector\nfrom mathutils.bvhtree import BVHTree\nfrom itertools import product\nfrom collections import defaultdict\nfrom math import hypot\n\nbody=scene.objects['SM_BaseBody']\ndef mesh_eval(o):\n    ob=o.evaluated_get(bpy.context.evaluated_depsgraph_get())\n    m=ob.to_mesh()\n    try:\n        m.calc_loop_triangles()\n        p=[ob.matrix_world@v.co for v in m.vertices]\n        tris=[tuple(t.vertices) for t in m.loop_triangles]\n        ids=[t.polygon_index for t in m.loop_triangles]\n        pids=[tuple(poly.vertices) for poly in m.polygons]\n        return p,tris,ids,pids,BVHTree.FromPolygons(p,tris,all_triangles=True)\n    finally:ob.to_mesh_clear()\np,tri,tri_ids,faces,origin=mesh_eval(body)\n" + Path('/tmp/tarin-c159-integrated-lid-study-blender.py').read_text().replace('saved_checkpoint_159_face','selected_nasal_portrait_preview')
try:
    results={}
    for candidate in sys.argv[1:]:
        saved=manager.verify(candidate)
        executor.load_checkpoint(candidate)
        output=tmp/(candidate+'-form.json')
        counts=run_probe(code,'retain_the_new_profile_and_test_lid_wrap_and_corner_continuity',
                        report_path=str(output),diagnostic_render_dir=str(base/'diagnostics/c159-preview-integrated-lid'),
                        orbital_transfer=str(base/'face-native-c132-faired-orbit-topology-weights-uv-transfer.json'),
                        ear_transfer=str(base/'face-native-c134-ear-head-uv-and-shape-transfer.json'))
        assert counts['vertices'] and counts['faces']
        results[candidate]={'saved_source_sha256':saved.sha256,'shaped_preview_code_sha256':sha256(geometry_transfer.encode()).hexdigest(), 'shaped_preview_only':True, 'form':json.loads(output.read_text())}
    publish('face-native-c159-preview-integrated-lid-study.json',results)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root,runtime_dir=tmp/'runtime',blender_port=port).reset_for_next_model(start_fresh_blender=False)
