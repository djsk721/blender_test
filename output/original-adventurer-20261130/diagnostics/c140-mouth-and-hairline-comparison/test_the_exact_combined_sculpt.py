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
tmp = Path(tempfile.mkdtemp(prefix='tarin-c140-fixed-ear-shape-lip-hairline-'))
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

code="from mathutils import Vector\nfrom mathutils.bvhtree import BVHTree\nfrom itertools import product\nfrom collections import defaultdict\nfrom math import hypot\n\nbody=scene.objects['SM_BaseBody']\ndef mesh_eval(o):\n    ob=o.evaluated_get(bpy.context.evaluated_depsgraph_get())\n    m=ob.to_mesh()\n    try:\n        m.calc_loop_triangles()\n        p=[ob.matrix_world@v.co for v in m.vertices]\n        tris=[tuple(t.vertices) for t in m.loop_triangles]\n        ids=[t.polygon_index for t in m.loop_triangles]\n        pids=[tuple(poly.vertices) for poly in m.polygons]\n        return p,tris,ids,pids,BVHTree.FromPolygons(p,tris,all_triangles=True)\n    finally:ob.to_mesh_clear()\np,tri,tri_ids,faces,origin=mesh_eval(body)\n" + Path(__file__).with_name('test_native_lip_and_hairline_replay_in_blender.py').read_text()
try:
    results={}
    for candidate in sys.argv[1:]:
        saved=manager.verify(candidate)
        executor.load_checkpoint(candidate)
        output=tmp/(candidate+'-form.json')
        counts=run_probe(code,'test_oral_contours_and_hair_root_surfaces_after_the_ear_retopology',
                        report_path=str(output),diagnostic_render_dir=str(base/'diagnostics/c140-mouth-and-hairline-comparison'),
                        oral_study=str(base/'face-native-c134-continuously-supported-closed-lip-study.json'),
                        hair_study=str(base/'face-native-c134-hair-rim-skin-contact-repair-study.json'),
                        root_lock_study=str(base/'face-native-c134-constrained-hair-root-seating-study.json'),
                        ear_mapping=str(base/'face-native-c134-ear-head-uv-and-shape-transfer.json'))
        assert counts['vertices'] and counts['faces']
        results[candidate]={'sha256':saved.sha256,'form':json.loads(output.read_text())}
    publish('face-native-c140-combined-lip-and-hairline-study.json',results)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root,runtime_dir=tmp/'runtime',blender_port=port).reset_for_next_model(start_fresh_blender=False)
