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


from blender_orchestration.v3.reviewer import _extract_json

root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
directory = Path(__file__).resolve().parent
kind = sys.argv[1] if len(sys.argv) == 2 else 'contour'
settings = {
    'contour': ('c173-orbital-contour', 'Tarin_Vey_eyelid_contour_revision.blend', 'Tarin dry eyelid and cheek contour'),
    'brow_malar': ('c173-brow-malar', 'Tarin_Vey_brow_and_cheekbone.blend', 'Tarin connected brow and cheekbone'),
    'brow_malar_refined': ('c173-brow-malar-refined', 'Tarin_Vey_brow_and_cheekbone.blend',
                           'Tarin connected brow and cheekbone'),
    'brow_malar_contact': ('c173-brow-malar-contact', 'Tarin_Vey_brow_and_cheekbone.blend',
                           'Tarin connected brow and cheekbone'),
    'lid_loft': ('c174-face-structure-audit', 'Tarin_Vey_connected_eyelid_rebuild.blend',
                 'Tarin connected eyelid sections'),
    'lower_face': ('c174-lower-face-structure', 'Tarin_Vey_muzzle_jaw_and_neck.blend',
                   'Tarin muzzle and mandibular plane sculpt'),
}
assert kind in settings and len(sys.argv) <= 2
diagnostic_directory, filename, key_name = settings[kind]
directory = directory.with_name(diagnostic_directory)
study_path = directory / 'blender-revision-validation.json'
record = json.loads(study_path.read_text())
review_path = directory / 'blind-comparison/independent-comparison.json'
review = json.loads(review_path.read_text())
assert not review['failure'] and review['source_sha256'] == record['source_sha256']
assert review['response']['session_id'] != record['model_author_session']
answer = _extract_json(review['response']['text'])
assert answer is not None
preference = answer['preferred_candidate']
panels = [preference] if isinstance(preference, str) else preference
assert isinstance(panels, list) and panels and all(panel in review['choices'] for panel in panels), preference
labels = {review['choices'][panel] for panel in panels}
assert 'source' not in labels
trials = [row for row in record['form']['variants'] if row['label'] in labels]
assert len(trials) == len(labels)
selected = min(trials, key=lambda row: max(sum(x * x for x in offset) for offset in row['offsets_world_um'].values()))
assert selected['technical_pass'] and selected['aperture'] == record['form']['source_apertures']
source = base / record['source']
assert sha256(source.read_bytes()).hexdigest() == record['source_sha256']
artifact = directory / filename
result = directory / 'reopened-validation.json'
assert not artifact.exists() and not result.exists()
workspace = Path(tempfile.mkdtemp(prefix=f'tarin-{kind}-reopen-'))
before_path = workspace / 'original.json'
fans_path = base / 'face-native-c173-orbital-stitch-fans-study.json'
fans = json.loads(fans_path.read_text())['ckpt_173']['form']['stitch_fans']
selected_signatures = {
    label: (fans[label]['central_vertices'], fans[label]['neighbor_area_weighted_normal'], data['signed_area_mm2'])
    for label, data in selected['stitches'].items()
}
model = 'openai/gpt-6.2-sol'
shared_source = base / 'diagnostics/c173-tangent-stitch-repair/blender_save_verify.py'
blender_code = shared_source.read_text()
old_key_name = "key_name = 'Tarin orbital stitch fan repair'"
assert blender_code.count(old_key_name) == 1
blender_code = blender_code.replace(old_key_name, f"key_name = {key_name!r}")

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
        executor.util(
            f'import bpy, json\nbpy.ops.wm.open_mainfile(filepath={str(filepath.resolve())!r}, use_scripts=False, load_ui=False)\n'
            "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
            label='open_source_or_reopen_contour_diagnostic',
        )
        variables = {
            'mode': mode, 'before_path': str(before_path), 'artifact_path': str(artifact),
            'raw_offsets': selected['offsets_world_um'], 'protected': record['form']['locked_vertices'],
            'expected_fans': selected_signatures, 'expected_aperture': selected['oral_aperture'],
        }
        code = executor._scene_expr() + '\n'.join(f'{k}={v!r}' for k, v in variables.items()) + '\n'
        code += blender_code
        return executor.util(code, label=label)
    finally:
        executor.close()
        BlenderSessionResetter(project_root=root, runtime_dir=runtime, blender_port=port).reset_for_next_model(
            start_fresh_blender=False,
        )

run_blender_pass(f'save_native_tarin_{kind}', 'save', source)
verified = run_blender_pass(f'independent_reopen_tarin_{kind}', 'verify', artifact)
assert verified['gate'] == 'PASS' and verified['edited_vertices'] == selected['changed_vertices']
with result.open('x') as report:
    json.dump({
        'scope': 'Editable candidate for the face stage', 'revision_kind': kind,
        'source': record['source'], 'source_sha256': record['source_sha256'],
        'scene_file': artifact.name, 'scene_sha256': sha256(artifact.read_bytes()).hexdigest(),
        'model_author_session': record['model_author_session'],
        'independent_comparison_session': review['response']['session_id'],
        'selected_variant': selected['label'], 'independent_findings': answer,
        'selection_basis': 'Among visual ties, preserve the smaller maximum displacement.',
        'study_sha256': sha256(study_path.read_bytes()).hexdigest(),
        'review_sha256': sha256(review_path.read_bytes()).hexdigest(),
        'verification': verified,
    }, report, indent=2)
    report.write('\n')
print(artifact)
