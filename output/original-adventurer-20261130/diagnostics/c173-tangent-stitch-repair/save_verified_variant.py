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
base = root / 'output/original-adventurer-20261130'
study = base / 'face-native-c173-tangent-stitch-repair-study.json'
record = json.loads(study.read_text())['ckpt_173']
review_path = base / 'diagnostics/c173-tangent-stitch-repair-comparison/independent-comparison.json'
review = json.loads(review_path.read_text())
assert not review['failure'] and review['source_sha256'] == record['sha256']
assert review['results']['session_id'] != record['form']['model_author_session']
answer = json.loads(review['results']['text'])
panel = answer['preferred_candidate']
assert isinstance(panel, str) and panel in review['variants'], panel
selected = next(row for row in record['form']['variants'] if row['label'] == review['variants'][panel])
assert selected['technical_pass'] and len(selected['confirmed_unfolded_fans']) == 3
assert selected['aperture_samples_unchanged'] and not selected['new_nonadjacent_polygon_overlaps']
assert not selected['new_unintentional_reversals'] and not selected['new_dry_lid_globe_penetrations']
source = CheckpointManager(base / 'production-02').verify('ckpt_173')
assert source.sha256 == record['sha256']
artifact = Path(__file__).with_name('Tarin_Vey_orbital_stitch_repair.blend').resolve()
result = Path(__file__).with_name('reopened-validation.json')
assert not artifact.exists() and not result.exists()
workspace = Path(tempfile.mkdtemp(prefix='tarin-orbital-stitch-reopen-'))
before_path = workspace / 'original.json'
fans_path = base / 'face-native-c173-orbital-stitch-fans-study.json'
fans = json.loads(fans_path.read_text())['ckpt_173']['form']['stitch_fans']
selected_signatures = {
    label: (fans[label]['central_vertices'], fans[label]['neighbor_area_weighted_normal'], data['signed_area_mm2'])
    for label, data in selected['tangent_fan_measurements'].items()
}
model = 'openai/gpt-6.2-sol'

def run_blender_pass(label, mode, filepath):
    runtime = workspace / mode
    with socket.socket() as listener:
        listener.bind(('127.0.0.1', 0))
        port = listener.getsockname()[1]
    environment = {
        'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port), 'BLENDER_MCP_RUNTIME_DIR': str(runtime),
        'BLENDER_MCP_AUTO_RESTORE': 'false', 'BLENDER_MCP_MANAGE_EXTERNAL': 'false', 'BLENDER_RENDER_DEVICE': 'CPU',
        'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true',
    }
    executor = BlenderExecutor(
        project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=workspace,
        mcp_env=environment, ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
        checkpoints=CheckpointManager(base / 'production-02'), rpc_timeout_sec=150,
    )
    try:
        if mode == 'save':
            executor.load_checkpoint('ckpt_173')
        else:
            executor.util(
                f'import bpy, json\nbpy.ops.wm.open_mainfile(filepath={str(filepath)!r}, load_ui=False)\n'
                "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
                label='reopen_independent_diagnostic_blend',
            )
        variables = {
            'mode': mode, 'before_path': str(before_path), 'artifact_path': str(artifact),
            'raw_offsets': selected['offsets_world_um'], 'protected': selected['locked_mouth_and_eye_ids'],
            'expected_fans': selected_signatures, 'expected_aperture': selected['absolute_oral_aperture'],
        }
        code = executor._scene_expr() + '\n'.join(f'{k}={v!r}' for k, v in variables.items()) + '\n'
        code += Path(__file__).with_name('blender_save_verify.py').read_text()
        return executor.util(code, label=label)
    finally:
        executor.close()
        BlenderSessionResetter(project_root=root, runtime_dir=runtime, blender_port=port).reset_for_next_model(
            start_fresh_blender=False,
        )

run_blender_pass('save_native_tarin_stitch_repair', 'save', source.path)
verified = run_blender_pass('independently_verify_reopened_tarin_stitch_repair', 'verify', artifact)
assert verified['gate'] == 'PASS'
with result.open('x') as handle:
    json.dump({
        'scope': 'Editable diagnostic candidate for the face stage',
        'source_checkpoint': 'ckpt_173', 'source_sha256': source.sha256,
        'scene_file': artifact.name, 'scene_sha256': sha256(artifact.read_bytes()).hexdigest(),
        'model_author_session': record['form']['model_author_session'],
        'independent_comparison_session': review['results']['session_id'],
        'selected_variant': selected['label'], 'independently_observed_visual_outcome': answer,
        'study_sha256': sha256(study.read_bytes()).hexdigest(), 'verification': verified,
    }, handle, indent=2)
    handle.write('\n')
print(artifact)
