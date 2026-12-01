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
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
program_directory = Path(__file__).resolve().parent
kind = sys.argv[1] if len(sys.argv) == 2 else 'aperture'
settings = {
    'aperture': ('c173-orbital-volume-design', 'native-orbital-author-response.json', 'plan_compound_orbit'),
    'contour': ('c173-orbital-contour', 'native-contour-author-response.json', 'plan_redistributed_orbit'),
    'brow_malar': ('c173-brow-malar', 'native-author-response.json', 'plan_brow_malar_form'),
    'brow_malar_refined': ('c173-brow-malar-refined', 'native-author-response.json', 'plan_brow_malar_form'),
    'brow_malar_contact': ('c173-brow-malar-contact', 'native-author-response.json', 'plan_brow_malar_form'),
    'lid_loft': ('c174-face-structure-audit', 'native-section-author-response.json', 'plan_lofted_lid'),
    'eye_proportion': ('c174-eye-proportion', 'native-eye-proportion-author-response.json', 'plan_proportion_skin'),
    'connected_rail': ('c174-connected-lid-rail', 'native-connected-rail-retry-response.json', 'plan_connected_rail'),
    'lower_face': ('c174-lower-face-structure', 'native-lower-face-author-response.json', 'plan_lower_face_planes'),
    'integrated_portrait': ('c175-integrated-portrait', 'native-portrait-author-response.json', 'plan_integrated_portrait'),
    'integrated_portrait_contact': ('c175-integrated-portrait-contact', 'native-portrait-author-response.json',
                                    'plan_integrated_portrait'),
    'integrated_portrait_continuous': ('c175-continuous-portrait', 'native-continuous-portrait-response.json',
                                      'plan_continuous_portrait'),
    'integrated_portrait_reconstruction': ('c175-face-surface-reconstruction',
                                          'native-surface-reconstruction-response.json', 'plan_face_surface'),
    'integrated_portrait_reconstruction_repair': ('c175-face-surface-reconstruction-repair',
                                                 'native-surface-reconstruction-response.json', 'plan_face_surface'),
}
assert kind in settings and len(sys.argv) <= 2
directory_name, receipt_name, entry_point = settings[kind]
broad_structure = kind.startswith('brow_malar')
integrated_portrait = kind.startswith('integrated_portrait')
reconstruct_face = kind.startswith('integrated_portrait_reconstruction')
repair_reconstruction = kind == 'integrated_portrait_reconstruction_repair'
directory = program_directory.with_name(directory_name)
author_directory = directory
if kind == 'brow_malar_contact':
    author_directory = directory.with_name('c173-brow-malar-refined')
elif kind == 'integrated_portrait_contact':
    author_directory = directory.with_name('c175-integrated-portrait')
elif repair_reconstruction:
    author_directory = directory.with_name('c175-face-surface-reconstruction')
receipt_path = author_directory / receipt_name
directory.mkdir(exist_ok=True)
receipt = json.loads(receipt_path.read_text())
sections_path = program_directory / 'reopened-orbital-sections.json'
if broad_structure:
    measurement_path = directory.with_name('c173-orbital-contour') / 'reopened-head-structure-measurements.json'
elif kind == 'lid_loft':
    measurement_path = directory / 'measured-orbital-comparison.json'
elif kind == 'eye_proportion':
    measurement_path = directory / 'projected-proportions-fit.json'
elif kind == 'connected_rail':
    measurement_path = directory / 'connected-lid-rail-feasibility.json'
elif kind == 'lower_face':
    measurement_path = directory / 'lower-face-structure-measurements.json'
elif integrated_portrait:
    measurement_path = directory.with_name('c175-integrated-portrait') / 'integrated-portrait-measurements.json'
else:
    measurement_path = sections_path
measurements = json.loads(measurement_path.read_text())
topology_base = None
if kind == 'connected_rail':
    formal_source = base / receipt['source']
    source_checkpoint_hash = measurements['checkpoints']['ckpt_174']['checkpoint_sha256']
    assert sha256(formal_source.read_bytes()).hexdigest() == source_checkpoint_hash == receipt['source_sha256']
    source_review = directory.with_name('c174-eye-proportion') / 'blind-comparison/independent-comparison.json'
    assert sha256(source_review.read_bytes()).hexdigest() == receipt['previous_blind_comparison_sha256']
    topology_proof_file = directory / 'reopened-connected-base.json'
    topology_base = json.loads(topology_proof_file.read_text())
    assert topology_base['source_sha256'] == source_checkpoint_hash
    assert topology_base['reopened_verification']['gate'] == 'PASS'
    preserved_data = json.loads((directory / 'connected-mesh-data-validation.json').read_text())
    assert preserved_data['verification']['gate'] == 'PASS'
    assert preserved_data['connected_scene_sha256'] == topology_base['scene_sha256']
    source_path = str((directory / topology_base['scene']).relative_to(base))
    measured_source_sha256 = topology_base['scene_sha256']
elif kind in {'lid_loft', 'eye_proportion', 'lower_face'}:
    source_path = receipt['source']
    if kind == 'lid_loft':
        measured_source_sha256 = measurements['recorded_checkpoints']['ckpt_174']
    else:
        measured_source_sha256 = measurements['checkpoints']['ckpt_174']['checkpoint_sha256']
        if kind == 'eye_proportion':
            last_review = directory.with_name('c174-face-structure-audit') / 'blind-comparison/independent-comparison.json'
            assert sha256(last_review.read_bytes()).hexdigest() == receipt['previous_review_sha256']
    reopened = json.loads((directory.with_name('c173-brow-malar-contact') / 'formal-reopen-validation.json').read_text())
    assert reopened['release_face_geometry'] == 'PASS' and measured_source_sha256 == reopened['formal_sha256']
elif integrated_portrait:
    source_path = receipt['source']
    measured_source_sha256 = measurements['checkpoints']['ckpt_175']['checkpoint_sha256']
    reopened = json.loads((directory.with_name('c174-lower-face-structure') / 'formal-reopen-validation.json').read_text())
    assert reopened['release_face_geometry'] == 'PASS' and reopened['formal_sha256'] == measured_source_sha256
    gate_audit = base / 'production-review-continuation-122.json'
    assert sha256(gate_audit.read_bytes()).hexdigest() == receipt['gate_audit_sha256']
else:
    source_path = measurements['source']
    measured_source_sha256 = measurements['source_sha256']
source = base / source_path
source_hash = sha256(source.read_bytes()).hexdigest()
assert source_hash == measured_source_sha256
if topology_base is None:
    assert source_hash == receipt['source_sha256']
if kind == 'connected_rail':
    receipt_hash_key = 'subdivision_study_sha256'
elif broad_structure or integrated_portrait or kind in {'lid_loft', 'eye_proportion', 'lower_face'}:
    receipt_hash_key = 'measurements_sha256'
else:
    receipt_hash_key = 'source_measurements_sha256'
assert sha256(measurement_path.read_bytes()).hexdigest() == receipt[receipt_hash_key]
if broad_structure:
    reopened = json.loads((measurement_path.parent / 'reopened-validation.json').read_text())
    review = measurement_path.parent / 'independent-head-structure.json'
    assert reopened['verification']['gate'] == 'PASS' and reopened['scene_sha256'] == source_hash
    assert sha256(review.read_bytes()).hexdigest() == receipt['visual_direction_sha256']
    if kind in {'brow_malar_refined', 'brow_malar_contact'}:
        previous_trial = directory.with_name('c173-brow-malar') / 'blender-revision-validation.json'
        assert sha256(previous_trial.read_bytes()).hexdigest() == receipt['rejected_trial_sha256']
scar_triangles = []
if kind == 'brow_malar_contact':
    failed_contact_path = author_directory / 'blender-revision-validation.json'
    failed_contact = json.loads(failed_contact_path.read_text())
    assert failed_contact['source_sha256'] == source_hash
    assert failed_contact['author_response_sha256'] == sha256(receipt_path.read_bytes()).hexdigest()
    edited = [row for row in failed_contact['form']['variants'] if row['label'] != 'source']
    assert len(edited) == 2
    for row in edited:
        assert {key for key, passed in row['gates'].items() if not passed} == {'no_new_overlap_with_existing_head_components'}
        assert all(name == 'SM_Brow_HealedCut_R' for name, check in row['nearby_component_contacts'].items()
                   if check['added_polygon_pairs'])
        contact = row['nearby_component_contacts']['SM_Brow_HealedCut_R']
        assert not contact['source_pair_count'] and not contact['lost_polygon_pairs']
        scar_triangles.extend(pair[0] for pair in contact['added_polygon_pairs'])
    scar_triangles = sorted(set(scar_triangles))
    assert scar_triangles
repair_body_faces = []
repair_attestation = None
guarded_edges = {}
repair_edge_keys = set()
repair_triangles = set()
reconstruction_repair_sha256 = None
if kind == 'integrated_portrait_contact':
    failed_path = author_directory / 'blender-revision-validation.json'
    failed = json.loads(failed_path.read_text())
    assert failed['source_sha256'] == source_hash
    assert failed['author_response_sha256'] == sha256(receipt_path.read_bytes()).hexdigest()
    for row in failed['form']['variants']:
        if row['label'] != 'source':
            assert {key for key, passed in row['gates'].items() if not passed} == {'no_new_nonadjacent_overlaps'}
            repair_body_faces.extend(i for pair in row['new_nonadjacent_overlaps'] for i in pair)
    repair_body_faces = sorted(set(repair_body_faces))
    assert repair_body_faces
    repair_attestation = sha256(failed_path.read_bytes()).hexdigest()
elif kind == 'integrated_portrait_continuous' or reconstruct_face:
    previous = directory.with_name('c175-integrated-portrait-contact')
    trial_proof = previous / 'blender-revision-validation.json'
    surface_proof = previous / 'surface-mark-measurements.json'
    review_directory = directory.with_name('c175-continuous-portrait') if reconstruct_face else previous
    review_proof = review_directory / 'blind-comparison/independent-comparison.json'
    assert sha256(trial_proof.read_bytes()).hexdigest() == receipt['trial_receipt_sha256']
    assert sha256(surface_proof.read_bytes()).hexdigest() == receipt['surface_marks_sha256']
    assert sha256(review_proof.read_bytes()).hexdigest() == receipt['preceding_blind_review_sha256']
    contact_revision = json.loads(trial_proof.read_text())
    measured_edges = json.loads(surface_proof.read_text())
    assert contact_revision['source_sha256'] == measured_edges['checkpoint_sha256'] == source_hash
    for region in measured_edges['changes']['full'].values():
        for edge in region['largest_edge_sharpening'][:2]:
            guarded_edges[tuple(edge['vertices'])] = tuple(edge['faces'])
    assert len(guarded_edges) >= 6
    repair_body_faces = contact_revision['local_body_contact_faces']
    assert repair_body_faces
    repair_attestation = sha256(trial_proof.read_bytes()).hexdigest()
    if repair_reconstruction:
        prior = author_directory / 'blender-revision-validation.json'
        failing = json.loads(prior.read_text())
        assert failing['source_sha256'] == source_hash
        assert failing['author_response_sha256'] == sha256(receipt_path.read_bytes()).hexdigest()
        for row in failing['form']['variants']:
            if row['label'] == 'source':
                continue
            assert {key for key, passed in row['gates'].items() if not passed} <= {
                'no_new_reversed_or_collapsed_triangles', 'no_sharpening_above_3_degrees_at_measured_defects',
            }
            repair_edge_keys.update(tuple(record['edge']) for record in row['measured_defect_edges']
                                    if record['change_deg'] > 3.)
            repair_triangles.update(tuple(t) for t in row['triangle_quality']['reversed'])
            repair_triangles.update(tuple(t) for t in row['triangle_quality']['collapsed'])
        assert repair_edge_keys and repair_triangles
        reconstruction_repair_sha256 = sha256(prior.read_bytes()).hexdigest()
skills = {'character-artist', 'stylized-style', 'sculpting', 'retopology'}
producer = receipt['response']
assert not receipt['failure'] and producer['effective_model_id'] == 'openai/gpt-6.2-sol#high'
assert set(producer['native_skills_loaded']) == skills
payload = _extract_json(producer['text'])
assert payload is not None and isinstance(payload.get('operation_code'), str)
operation = payload['operation_code']
if reconstruct_face:
    # The executor supplies visible as a set. Use normal membership syntax.
    operation = operation.replace(
        "visible.get if hasattr(visible,'get') else visible.__contains__",
        "(lambda index: index in visible)",
    )
tree = ast.parse(operation)
assert any(isinstance(n, ast.FunctionDef) and n.name == entry_point for n in tree.body)
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        assert all(a.name in {'math', 'mathutils', 'collections', 'statistics', 'bisect', 'heapq'} for a in node.names)
    if isinstance(node, ast.ImportFrom):
        assert node.level == 0 and node.module in {'math', 'mathutils', 'collections', 'statistics', 'bisect', 'heapq'}
    if isinstance(node, ast.Name):
        assert not node.id.startswith('__') and node.id not in {'bpy', 'eval', 'exec', 'open', 'getattr', 'setattr', 'globals', 'locals'}
    if isinstance(node, ast.Attribute):
        indexed_extremum = node.attr == '__getitem__' and isinstance(node.value, ast.Name) and node.value.id == 'xs'
        assert not node.attr.startswith('__') or indexed_extremum
stage = f'orbital_{kind}_revision'
publication = directory / 'blender-revision-validation.json'
assert not publication.exists()
temp = Path(tempfile.mkdtemp(prefix='tarin-compound-orbit-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
environment = {
    'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port), 'BLENDER_MCP_RUNTIME_DIR': str(temp / 'runtime'),
    'BLENDER_MCP_AUTO_RESTORE': 'false', 'BLENDER_MCP_MANAGE_EXTERNAL': 'false',
    'BLENDER_RENDER_DEVICE': 'CPU', 'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true',
}
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=temp, mcp_env=environment,
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    checkpoints=CheckpointManager(base / 'production-02'), rpc_timeout_sec=310,
)
# Share the established visibility, aperture and triangle measurements with the
# previous study so any differences come from the geometry in the reopened scene.
benchmarks = {'oral_counts', 'orbital_sight', 'independent_overlaps', 'triangle_integrity'}
previous = (base / 'diagnostics/c173-tangent-stitch-repair/blender_repair.py').read_text()
shared = '\n\n'.join(
    ast.get_source_segment(previous, n) for n in ast.parse(previous).body
    if isinstance(n, ast.FunctionDef) and n.name in benchmarks
)
try:
    executor.util(
        f'bpy.ops.wm.open_mainfile(filepath={str(source.resolve())!r}, use_scripts=False, load_ui=False)\n'
        "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
        label='open_verified_face_source_for_revision',
    )
    local_report = temp / 'report.json'
    variables = {
        'atlas_path': str(base / 'face-native-c134-c170-registered-surface-mapped-study.json'),
        'stitch_path': str(base / 'face-native-c173-orbital-stitch-fans-study.json'),
        'prior_path': str(base / 'face-native-c173-tangent-stitch-repair-study.json'),
        'report_path': str(local_report), 'render_directory': str(directory / 'renders'),
        'revision_kind': 'brow_malar' if broad_structure else 'integrated_portrait' if integrated_portrait else kind,
        'repair_body_faces': repair_body_faces,
        'guarded_edges': guarded_edges,
        'reconstruct_face': reconstruct_face,
        'repair_edge_keys': sorted(repair_edge_keys),
        'repair_triangles': sorted(repair_triangles),
        'lock_stitch_neighborhood': integrated_portrait or kind in {
            'brow_malar_refined', 'brow_malar_contact', 'lid_loft', 'eye_proportion', 'connected_rail', 'lower_face',
        },
        'scar_contact_faces': scar_triangles, 'sections_path': str(sections_path),
        'connected_base': topology_base,
        'seal_path': str(base / 'face-native-c169-neutral-mouth-assembly-production-controls.json'),
        'proportion_fit_path': str(measurement_path) if kind == 'eye_proportion' else '',
        'broad_structure_measurement_path': str(measurement_path) if broad_structure else '',
    }
    code = executor._scene_expr() + '\n'.join(f'{k}={v!r}' for k, v in variables.items()) + '\n'
    code += '\n\n'.join((shared, operation, (program_directory / 'blender_compound_revision.py').read_text()))
    compile(code, '<Tarin compound orbital Blender operation>', 'exec')
    summary = executor.util(code, label=stage)
    info = json.loads(local_report.read_text())
    assert summary['variants'] == len(info['variants'])
    with publication.open('x') as transfer:
        json.dump({
            'revision_kind': kind, 'source': source_path, 'source_sha256': source_hash,
            'model_author_session': producer['session_id'], 'model_id': producer['effective_model_id'],
            'author_response_sha256': sha256(receipt_path.read_bytes()).hexdigest(),
            'executed_operation_sha256': sha256(operation.encode()).hexdigest(),
            'source_measurements_sha256': sha256(measurement_path.read_bytes()).hexdigest(),
            'topology_proof_sha256': sha256(topology_proof_file.read_bytes()).hexdigest() if topology_base else None,
            'scar_contact_faces_pinned': scar_triangles,
            'local_body_contact_faces': repair_body_faces, 'contact_repair_source_sha256': repair_attestation,
            'surface_marks_sha256': receipt.get('surface_marks_sha256'),
            'reconstruction_repair_sha256': reconstruction_repair_sha256,
            'source_failed_contact_report_sha256': sha256(failed_contact_path.read_bytes()).hexdigest() if scar_triangles else None,
            'form': info,
        }, transfer, separators=(',', ':'))
        transfer.write('\n')
    print(summary)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=temp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
