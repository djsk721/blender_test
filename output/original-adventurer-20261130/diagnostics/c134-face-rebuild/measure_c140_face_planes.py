import ast
from hashlib import sha256
import json
from pathlib import Path
import socket
import sys
import tempfile

from blender_orchestration.sequential_benchmark import BlenderSessionResetter
from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.provenance import GPT_FIRST_PROFILE, ProvenanceLedger, validate_model_roles

root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
temple_source = sys.argv[1:] == ['--temple-source']
support_ring = sys.argv[1:] == ['--support-ring']
primary_planes = sys.argv[1:] == ['--primary-planes']
collar_clearance = sys.argv[1:] == ['--collar-clearance']
lip_structure = sys.argv[1:] == ['--lip-structure']
assert not sys.argv[1:] or temple_source or support_ring or primary_planes or collar_clearance or lip_structure
measured = folder / ('saved-c140-dorsal-lower-planes-validation.json' if collar_clearance or lip_structure else
                     'saved-c140-malar-nasal-muzzle-validation.json' if primary_planes else
                     'saved-c140-support-ring-validation.json' if support_ring else
                     'saved-c140-temple-uv-validation.json' if temple_source else 'saved-c140-midface-foundation-validation.json')
gate = folder / ('formal-dorsal-lower-planes-review' if collar_clearance or lip_structure else
                 'formal-primary-planes-review' if primary_planes else
                 'formal-support-ring-review' if support_ring else
                 'formal-refined-review' if temple_source else 'formal-midface-review') / 'face-gate-report.json'
record = json.loads(measured.read_text())
proof = record['saved_foundation']
current = folder / proof['file']
assert proof['sha256'] == sha256(current.read_bytes()).hexdigest()
assert (record['source_sha256'] if temple_source else proof['sha256']) == json.loads(gate.read_text())['candidate_sha256']
reopened = proof['reopened'] if temple_source else proof['reopened_geometry']
tmp = Path(tempfile.mkdtemp(prefix='tarin-c140-face-plane-probe-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=tmp, rpc_timeout_sec=180,
    checkpoints=CheckpointManager(base / 'production-02'),
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port), 'BLENDER_MCP_RUNTIME_DIR': str(tmp / 'runtime'),
             'BLENDER_MCP_AUTO_RESTORE': 'false', 'BLENDER_MCP_MANAGE_EXTERNAL': 'false',
             'BLENDER_RENDER_DEVICE': 'CPU', 'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
try:
    result = executor.util(
        f'bpy.ops.wm.open_mainfile(filepath={str(current)!r}, use_scripts=False, load_ui=False)\n'
        "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
        label='open_the_reviewed_C140_face_for_cheek_muzzle_measurement',
    )
    assert Path(result['opened']) == current
    tmp_output = tmp / 'planes.json'
    path = folder.parent / 'c173-orbital-volume-design/blender_compound_revision.py'
    contents = path.read_text()
    capture = next(ast.get_source_segment(contents, n) for n in ast.parse(contents).body
                   if isinstance(n, ast.FunctionDef) and n.name == 'measure_mesh')
    prefix = executor._scene_expr() + f'report_path={str(tmp_output)!r}\n'
    prefix += f'expected_head={reopened["body_evaluated_geometry"]!r}\n'
    render_dir = folder / ('lip-structure-source-renders' if lip_structure else
                           'primary-planes-muzzle-renders' if primary_planes else
                           'support-ring-muzzle-plane-renders' if support_ring else
                           'temple-source-muzzle-plane-renders' if temple_source else 'muzzle-plane-renders')
    prefix += f'output_renders={str(render_dir)!r}\ntemple_source={bool(temple_source or support_ring or primary_planes)!r}\n'
    script = ('blender_measure_c140_lip_structure.py' if lip_structure else
              'blender_measure_c140_collar_clearance.py' if collar_clearance else 'blender_measure_c140_face_planes.py')
    result = executor.util(
        '\n\n'.join((prefix, capture, (folder / script).read_text())),
        label='measure_the_closed_lip_structure' if lip_structure else
              'measure_the_chin_and_collar_clearance' if collar_clearance else 'measure_the_current_nasal_lip_and_jaw_planes',
    )
    if lip_structure:
        assert result['profile_samples'] > 1600 and result['guard_vertices'] == 15 and result['details'] == 3
    elif collar_clearance:
        assert result['measured_garments'] == 4 and result['chin_triangle_count'] > 50
    else:
        assert result['recovered_face_rays'] >= 300 and result['details'] == 3
    payload = json.loads(tmp_output.read_text())
    file_name = ('c140-closed-lip-structure-atlas.json' if lip_structure else
                 'c140-dorsal-chin-collar-clearance.json' if collar_clearance else
                 'c140-primary-planes-face-sections.json' if primary_planes else
                 'c140-support-ring-face-planes.json' if support_ring else
                 'c140-temple-source-face-planes.json' if temple_source else 'c140-current-face-planes.json')
    with (folder / file_name).open('x') as output:
        json.dump({'candidate_sha256': proof['sha256'], 'review_sha256': sha256(gate.read_bytes()).hexdigest(),
                   'source_reopen_sha256': sha256(measured.read_bytes()).hexdigest(), 'measurements': payload},
                  output, indent=2)
        output.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
