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
tmp = Path(tempfile.mkdtemp(prefix='tarin-c173-tangent-stitch-repair-'))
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

receipt_path=base/'diagnostics/c173-tangent-stitch-author-retry/native-author-response.json'
receipt=json.loads(receipt_path.read_text())
assert not receipt['failure']
answer=json.loads(receipt['response']['text'])
operation=answer['operation_code'].strip()
tree=ast.parse(operation)
assert any(isinstance(node,ast.FunctionDef) and node.name=='plan_stitch_fan' for node in tree.body)
for node in ast.walk(tree):
    if isinstance(node,ast.Import):
        assert all(item.name in {'math','collections','heapq','statistics','bisect'} for item in node.names)
    if isinstance(node,ast.ImportFrom):
        assert node.module in {'math','mathutils','collections','heapq','statistics','bisect'}
    if isinstance(node,ast.Call) and isinstance(node.func,ast.Name):
        assert node.func.id not in {'open','eval','exec','compile','input','__import__','setattr'}
        if node.func.id=='getattr':
            assert len(node.args)==3 and [item.id for item in node.args[:2] if isinstance(item,ast.Name)]==['r','k']
            assert isinstance(node.args[2],ast.Constant) and node.args[2].value is None
    if isinstance(node,ast.Attribute):
        assert not node.attr.startswith('__') or (node.attr=='__getitem__' and isinstance(node.value,ast.Name) and node.value.id=='x')
code="from mathutils import Vector\nfrom mathutils.bvhtree import BVHTree\nfrom itertools import product\nfrom collections import defaultdict\nfrom math import hypot\n\nbody=scene.objects['SM_BaseBody']\ndef mesh_eval(o):\n    ob=o.evaluated_get(bpy.context.evaluated_depsgraph_get())\n    m=ob.to_mesh()\n    try:\n        m.calc_loop_triangles()\n        p=[ob.matrix_world@v.co for v in m.vertices]\n        tris=[tuple(t.vertices) for t in m.loop_triangles]\n        ids=[t.polygon_index for t in m.loop_triangles]\n        pids=[tuple(poly.vertices) for poly in m.polygons]\n        return p,tris,ids,pids,BVHTree.FromPolygons(p,tris,all_triangles=True)\n    finally:ob.to_mesh_clear()\np,tri,tri_ids,faces,origin=mesh_eval(body)\n"
code+='\n'+operation+'\n'+Path(__file__).with_name('blender_repair.py').read_text()

try:
    results={}
    for candidate in sys.argv[1:]:
        saved=manager.verify(candidate)
        executor.load_checkpoint(candidate)
        output=tmp/(candidate+'-form.json')
        counts=run_probe(code,'repair_inverted_tangent_fans_at_the_orbital_stitches_in_blender',
                         report_path=str(output),expected_sha=saved.sha256,
                         surface_path=str(base/'face-native-c134-c170-registered-surface-mapped-study.json'),
                         plan_receipt_path=str(receipt_path),
                         fan_study_path=str(base/'face-native-c173-orbital-stitch-fans-study.json'),
                         fit_study_path=str(base/'face-native-c173-orbital-junction-supported-study.json'),
                         attribution_path=str(base/'face-native-c173-portrait-mark-attribution-study.json'),
                         seal_path=str(base/'face-native-c169-neutral-mouth-assembly-production-controls.json'),
                         diagnostic_render_dir=str(base/'diagnostics/c173-tangent-stitch-repair'))
        assert counts['vertices'] and counts['faces']
        results[candidate]={'sha256':saved.sha256,'form':json.loads(output.read_text())}
    publish('face-native-c173-tangent-stitch-repair-study.json',results)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root,runtime_dir=tmp/'runtime',blender_port=port).reset_for_next_model(start_fresh_blender=False)
