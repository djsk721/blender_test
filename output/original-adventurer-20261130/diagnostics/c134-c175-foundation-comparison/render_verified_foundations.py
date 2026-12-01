from hashlib import sha256
import json
from pathlib import Path
import socket
import tempfile

from blender_orchestration.sequential_benchmark import BlenderSessionResetter
from blender_orchestration.v3.checkpoints import CheckpointManager
from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.provenance import GPT_FIRST_PROFILE, ProvenanceLedger, validate_model_roles


root = Path.cwd()
directory = Path(__file__).resolve().parent
base = directory.parent.parent
manager = CheckpointManager(base / 'production-02')
tmp = Path(tempfile.mkdtemp(prefix='tarin-face-foundations-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=tmp, checkpoints=manager, rpc_timeout_sec=180,
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
             'BLENDER_MCP_RUNTIME_DIR': str(tmp / 'runtime'), 'BLENDER_MCP_AUTO_RESTORE': 'false',
             'BLENDER_MCP_MANAGE_EXTERNAL': 'false', 'BLENDER_RENDER_DEVICE': 'CPU',
             'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
render_code = """
frame={'min':[-.537,-.2685,0.], 'max':[.537,.2685,1.79],
       'center':[0.,0.,.895], 'size':[1.074,.537,1.79]}
assert focus
renders=[]
for mode in ('clay','lookdev'):
    views=['face_front','face_three_quarter'] if mode=='lookdev' else list(focus)
    result=bt.render_standard_views(scene, output_dir, mode, views=views, res=(480,600),
            samples=12, focus_boxes=focus, use_gpu=False, mode=mode, verify_framing=True,
            comparison_bounds=frame)
    renders.extend(result['renders'])
print('__ORCH_JSON__:' + json.dumps({'renders': renders}))
"""
try:
    executor.load_checkpoint('ckpt_175')
    settings = executor.util(
        executor._scene_expr() + "\nprint('__ORCH_JSON__:' + json.dumps(bc.face_focus_boxes(scene)))",
        label='capture_current_face_camera_lock_for_saved_foundations',
    )
    assert set(settings) == {'face_front', 'face_side', 'face_three_quarter'}
    reports = {}
    for checkpoint in ('ckpt_175', 'ckpt_134'):
        source = manager.verify(checkpoint)
        executor.load_checkpoint(checkpoint)
        target = directory / 'renders' / checkpoint
        prefix = executor._scene_expr() + f'focus={settings!r}\noutput_dir={str(target)!r}\n'
        report = executor.util(prefix + render_code, label='render_verified_foundation_under_fixed_lights')
        assert len(report['renders']) == 5
        for row in report['renders']:
            artifact = Path(row['path'])
            assert artifact.stat().st_size == row['bytes'] and row['resolution'] == [480, 600]
            row['sha256'] = sha256(artifact.read_bytes()).hexdigest()
        reports[checkpoint] = {'sha256': source.sha256, 'renders': report['renders']}
    with (directory / 'matched-render-evidence.json').open('x') as output:
        json.dump({'focus': settings, 'lighting_preset': 'render_standard_views',
                   'samples': 12, 'device': 'CPU', 'checkpoints': reports}, output, indent=2)
        output.write('\n')
    print(sorted(reports))
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
