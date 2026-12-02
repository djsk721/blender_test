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
malar_jaw = sys.argv[1:] == ['--malar-jaw']
jaw_fold = sys.argv[1:] == ['--jaw-fold']
nasal_planes = sys.argv[1:] == ['--nasal-planes']
portrait = sys.argv[1:] == ['--portrait-planes']
chin_collar = sys.argv[1:] == ['--chin-collar']
collar_rim = sys.argv[1:] == ['--collar-rim-study']
mouth_topology = sys.argv[1:] == ['--collar-rim-mouth-topology']
mouth_seam = sys.argv[1:] == ['--collar-rim-mouth-seam']
seam_render = sys.argv[1:] == ['--collar-rim-seam-render']
midface_surface = sys.argv[1:] == ['--collar-rim-midface']
bridge_controls = sys.argv[1:] == ['--collar-rim-bridge-controls']
assert not sys.argv[1:] or temple_source or support_ring or primary_planes or collar_clearance or lip_structure or malar_jaw or jaw_fold or nasal_planes or portrait or chin_collar or collar_rim or mouth_topology or mouth_seam or seam_render or midface_surface or bridge_controls
measured = folder / ('saved-c140-collar-rim-validation.json' if mouth_topology or mouth_seam or seam_render or midface_surface or bridge_controls else
                     'study-c140-chin-collar-validation.json' if collar_rim else
                     'saved-c140-lid-relief-validation.json' if portrait or chin_collar else
                     'saved-c140-iris-edge-validation.json' if nasal_planes else
                     'saved-c140-dorsal-lower-planes-validation.json' if collar_clearance or lip_structure or malar_jaw or jaw_fold else
                     'saved-c140-malar-nasal-muzzle-validation.json' if primary_planes else
                     'saved-c140-support-ring-validation.json' if support_ring else
                     'saved-c140-temple-uv-validation.json' if temple_source else 'saved-c140-midface-foundation-validation.json')
gate = folder / ('formal-collar-rim-review' if midface_surface or bridge_controls else
                 'formal-lid-relief-review' if portrait or chin_collar or collar_rim else
                 'formal-iris-edge-review' if nasal_planes else
                 'formal-dorsal-lower-planes-review' if collar_clearance or lip_structure or malar_jaw or jaw_fold else
                 'formal-primary-planes-review' if primary_planes else
                 'formal-support-ring-review' if support_ring else
                 'formal-refined-review' if temple_source else 'formal-midface-review') / 'face-gate-report.json'
record = json.loads(measured.read_text())
proof = record['saved_foundation']
current = folder / proof['file']
assert proof['sha256'] == sha256(current.read_bytes()).hexdigest()
if mouth_topology:
    gate = folder / 'native-c140-collar-rim-attribution-blind-review/independent-review.json'
    assert proof['profile_attribution_review_sha256'] == sha256(gate.read_bytes()).hexdigest()
elif mouth_seam:
    gate = folder / 'native-c140-lip-chin-refit-blind-review/independent-review.json'
    review = json.loads(gate.read_text())
    trial = folder / 'native-c140-lip-chin-refit-validation.json'
    assert not review['failure'] and review['source_sha256'] == proof['sha256']
    assert review['validation_sha256'] == sha256(trial.read_bytes()).hexdigest()
elif seam_render:
    gate = folder / 'formal-collar-rim-review/face-gate-report.json'
    trial = folder / 'native-c140-seam-contact-validation.json'
    tested = json.loads(trial.read_text())
    assert tested['source_sha256'] == proof['sha256'] == json.loads(gate.read_text())['candidate_sha256']
    baseline, = (row for row in tested['study']['variants'] if row['label'] == 'source')
    macro, = (r for r in baseline['renders'] if (r['view'], r['mode']) == ('mouth_seam', 'lookdev'))
    assert sha256(Path(macro['path']).read_bytes()).hexdigest() == macro['sha256']
else:
    assert (record['source_sha256'] if temple_source or collar_rim else proof['sha256']) == json.loads(gate.read_text())['candidate_sha256']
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
    if mouth_seam:
        prefix += f'expected_aperture={reopened["mouth_aperture"]!r}\n'
    if seam_render:
        producer = ast.parse((folder / 'blender_c140_seam_contact.py').read_text())
        camera = next(node for node in producer.body if isinstance(node, ast.Assign)
                      and any(isinstance(target, ast.Name) and target.id == 'SEAM_MACRO_FOCUS' for target in node.targets))
        prefix += f'seam_camera={ast.literal_eval(camera.value)!r}\nseam_render_record={macro!r}\n'
    render_dir = folder / ('collar-rim-midface-source-renders' if midface_surface else
                           'nasal-planes-source-renders' if nasal_planes else
                           'malar-jaw-source-renders' if malar_jaw else
                           'lip-structure-source-renders' if lip_structure else
                           'primary-planes-muzzle-renders' if primary_planes else
                           'support-ring-muzzle-plane-renders' if support_ring else
                           'temple-source-muzzle-plane-renders' if temple_source else 'muzzle-plane-renders')
    prefix += f'output_renders={str(render_dir)!r}\ntemple_source={bool(temple_source or support_ring or primary_planes)!r}\n'
    if jaw_fold:
        measurement_source = (folder / 'blender_measure_c140_malar_jaw.py').read_text()
        first = next(node for node in ast.parse(measurement_source).body if isinstance(node, ast.Assign))
        prefix += ast.get_source_segment(measurement_source, first) + '\n'
        comparison = folder / 'native-c140-malar-jaw-validation.json'
        comparison_data = json.loads(comparison.read_text())
        assert comparison_data['source_sha256'] == proof['sha256']
        source_variant = comparison_data['study']['variants'][0]
        assert source_variant['label'] == 'source'
        view, = (r for r in source_variant['renders'] if r['mode'] == 'clay' and r['view'] == 'mandible_profile')
        assert sha256(Path(view['path']).read_bytes()).hexdigest() == view['sha256']
        prefix += f'profile_sha256={view["sha256"]!r}\n'
    if portrait:
        prefix += f'orbits={proof["orbital_rows_after_patch"]!r}\n'
    if midface_surface:
        prefix += f'orbits={proof["orbital_rows_after_patch"]!r}\n'
    if bridge_controls:
        prior = json.loads((folder / 'native-c140-midface-surface-refit-validation.json').read_text())
        assert prior['source_sha256'] == proof['sha256']
        before, = (row for row in prior['study']['variants'] if row['label'] == 'source')
        prefix += f'maximum_source_slope={before["witnesses"]["steepest_dorsal_step_mm_per_mm"]!r}\n'
        prefix += f'orbits={proof["orbital_rows_after_patch"]!r}\n'
    if collar_rim:
        prefix += f'expected_stand={reopened["other_meshes"]["SM_Collar_Stand"]!r}\n'
    script = ('blender_measure_c140_bridge_controls.py' if bridge_controls else
              'blender_measure_c140_midface_surface.py' if midface_surface else
              'blender_measure_c140_seam_render.py' if seam_render else
              'blender_measure_c140_mouth_seam.py' if mouth_seam else
              'blender_measure_c140_mouth_topology.py' if mouth_topology else
              'blender_measure_c140_collar_rim.py' if collar_rim else
              'blender_measure_c140_chin_collar.py' if chin_collar else
              'blender_measure_c140_portrait_planes.py' if portrait else
              'blender_measure_c140_nasal_planes.py' if nasal_planes else
              'blender_measure_c140_jaw_fold.py' if jaw_fold else
              'blender_measure_c140_malar_jaw.py' if malar_jaw else
              'blender_measure_c140_lip_structure.py' if lip_structure else
              'blender_measure_c140_collar_clearance.py' if collar_clearance else 'blender_measure_c140_face_planes.py')
    result = executor.util(
        '\n\n'.join((prefix, capture, (folder / script).read_text())),
        label='locate_native_controls_for_a_smoother_low_bridge_crest' if bridge_controls else
              'trace_the_current_nasal_silhouette_and_midface_planes' if midface_surface else
              'trace_dark_mouth_pixels_to_the_exact_blender_surface' if seam_render else
              'attribute_the_shared_mouth_seam_notch_to_native_faces' if mouth_seam else
              'attribute_lip_and_chin_silhouette_to_native_mesh_in_blender' if mouth_topology else
              'trace_the_study_collar_rim_and_native_control_rings' if collar_rim else
              'measure_lip_to_chin_profile_and_collar_projection_clearance' if chin_collar else
              'measure_the_full_neutral_portrait_planes_and_protected_landmarks' if portrait else
              'measure_the_nasal_silhouette_and_upper_cheek_turn_in_blender' if nasal_planes else
              'trace_the_reviewed_jaw_fold_to_the_actual_skin_faces' if jaw_fold else
              'measure_the_oblique_cheek_and_jaw_surface' if malar_jaw else
              'measure_the_closed_lip_structure' if lip_structure else
              'measure_the_chin_and_collar_clearance' if collar_clearance else 'measure_the_current_nasal_lip_and_jaw_planes',
    )
    if bridge_controls:
        assert result['source_bridge_edge_faces'] == 2 and result['interior_bridge_candidates'] >= 3
    elif midface_surface:
        assert result['sections'] == 3 and result['native_controls'] > 450 and result['profile_slices'] > 80
    elif seam_render:
        assert result['sample_count'] >= 90 and result['regions'] == 5
    elif mouth_seam:
        assert result['views'] == 3 and result['front_gap_samples'] == reopened['mouth_aperture']['front']['gap_samples']
    elif mouth_topology:
        assert result['guard_vertices'] == 15 and result['graph_vertices'] > 80 and result['profile_samples'] > 1000
    elif collar_rim:
        assert result == {'native_vertices':160,'top_rim_edges':32,'camera_sections':3}
    elif chin_collar:
        assert result['profile_samples'] > 250 and result['measured_garments'] == 4
        assert result['camera_sections'] == 3
    elif portrait:
        assert result['rays'] > 1900 and result['oral_contact_vertices'] == 15
    elif nasal_planes:
        assert result['frontal_rays'] > 1300 and result['details'] == 4
    elif jaw_fold:
        assert result['samples'] > 350 and result['body_face_count'] >= 6
    elif malar_jaw:
        assert result['right_samples'] > 1900 and result['left_samples'] > 1900 and result['details'] == 4
    elif lip_structure:
        assert result['profile_samples'] > 1600 and result['guard_vertices'] == 15 and result['details'] == 3
    elif collar_clearance:
        assert result['measured_garments'] == 4 and result['chin_triangle_count'] > 50
    else:
        assert result['recovered_face_rays'] >= 300 and result['details'] == 3
    payload = json.loads(tmp_output.read_text())
    file_name = ('c140-collar-rim-bridge-controls.json' if bridge_controls else
                 'c140-collar-rim-midface-surface.json' if midface_surface else
                 'c140-collar-rim-seam-render-attribution.json' if seam_render else
                 'c140-collar-rim-mouth-seam.json' if mouth_seam else
                 'c140-collar-rim-mouth-topology.json' if mouth_topology else
                 'c140-chin-collar-study-rim-atlas.json' if collar_rim else
                 'c140-lid-relief-chin-collar-atlas.json' if chin_collar else
                 'c140-lid-relief-portrait-plane-atlas.json' if portrait else
                 'c140-iris-edge-nasal-planes-atlas.json' if nasal_planes else
                 'c140-jaw-fold-ray-attribution.json' if jaw_fold else
                 'c140-malar-jaw-surface-atlas.json' if malar_jaw else
                 'c140-closed-lip-structure-atlas.json' if lip_structure else
                 'c140-dorsal-chin-collar-clearance.json' if collar_clearance else
                 'c140-primary-planes-face-sections.json' if primary_planes else
                 'c140-support-ring-face-planes.json' if support_ring else
                 'c140-temple-source-face-planes.json' if temple_source else 'c140-current-face-planes.json')
    with (folder / file_name).open('x') as output:
        binding = {'validation_sha256': sha256(trial.read_bytes()).hexdigest()} if seam_render else {}
        json.dump({'candidate_sha256': proof['sha256'], 'review_sha256': sha256(gate.read_bytes()).hexdigest(),
                   'source_reopen_sha256': sha256(measured.read_bytes()).hexdigest(), **binding, 'measurements': payload},
                  output, indent=2)
        output.write('\n')
    print(result)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
