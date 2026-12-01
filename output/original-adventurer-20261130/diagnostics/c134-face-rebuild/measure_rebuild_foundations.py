import ast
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
reference_review = directory.with_name('c134-c175-foundation-comparison') / 'independent-foundation-review.json'
review = json.loads(reference_review.read_text())
assert review['panels'] == {'A': ['ckpt_175', 163], 'B': ['ckpt_134', 122]} and not review['failure']
manager = CheckpointManager(base / 'production-02')
tmp = Path(tempfile.mkdtemp(prefix='tarin-rebuild-foundations-'))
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
def extract_functions(file, names):
    contents = file.read_text()
    return '\n\n'.join(ast.get_source_segment(contents, node) for node in ast.parse(contents).body
                       if isinstance(node, ast.FunctionDef) and node.name in names)

mesh_code = extract_functions(directory.with_name('c173-orbital-volume-design') / 'blender_compound_revision.py',
                              {'measure_mesh'})
oral_code = extract_functions(directory.with_name('c173-tangent-stitch-repair') / 'blender_repair.py',
                              {'oral_counts'})
try:
    reports = {}
    for panel, (checkpoint, _) in review['panels'].items():
        source = manager.verify(checkpoint)
        assert source.sha256 == review['source_sha256_by_panel'][panel]
        executor.load_checkpoint(checkpoint)
        result = tmp / f'{checkpoint}.json'
        render = directory / 'renders' / checkpoint
        prefix = executor._scene_expr() + f'report_path={str(result)!r}\noutput_dir={str(render)!r}\n'
        operation = '\n\n'.join((prefix, mesh_code, oral_code, (directory / 'blender_probe_rebuild.py').read_text()))
        counts = executor.util(operation, label='map_C134_and_C175_ear_surfaces_and_mouth_closure')
        facts = json.loads(result.read_text())
        assert counts['renders'] == 4 and len(facts['ear_interfaces']) == 2
        facts['source_sha256'] = source.sha256
        reports[checkpoint] = facts
    assert reports['ckpt_134']['oral_aperture']['front']['area_mm2'] > 2.
    assert reports['ckpt_175']['oral_aperture']['front']['area_mm2'] < .05
    with (directory / 'foundation-rebuild-measurements.json').open('x') as output:
        json.dump({'foundation_review_sha256': sha256(reference_review.read_bytes()).hexdigest(),
                   'checkpoints': reports}, output, indent=2)
        output.write('\n')
    print({key: data['oral_aperture']['front']['area_mm2'] for key, data in reports.items()})
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
