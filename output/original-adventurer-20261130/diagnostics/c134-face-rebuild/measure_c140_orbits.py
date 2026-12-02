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
directory = Path(__file__).resolve().parent
base = directory.parent.parent
manager = CheckpointManager(base / 'production-02')
checkpoint = manager.verify('ckpt_140')
ear_proof = base / 'face-native-c140-actual-editable-ear-seat-and-lobes-validation.json'
proof = json.loads(ear_proof.read_text())
assert proof['candidate_sha256'] == checkpoint.sha256 and proof['verification']['gate'] == 'PASS'
nape = sys.argv[1:] == ['--nape']
canthus = sys.argv[1:] == ['--canthus']
frame_lower = sys.argv[1:] == ['--orbital-frame-lower']
reblock_lower = sys.argv[1:] == ['--reblock-lower']
reblock_orbits = sys.argv[1:] == ['--reblock-orbits']
reblock_optics = sys.argv[1:] == ['--reblock-eye-profile']
reblock_marks = sys.argv[1:] == ['--reblock-surface-marks']
broad_cheek = sys.argv[1:] == ['--broad-cheek']
iris_source = sys.argv[1:] == ['--iris-edge-lid-turn']
collar_source = sys.argv[1:] == ['--collar-rim-visibility']
lid_projection = sys.argv[1:] == ['--lid-relief-rim-visibility'] or collar_source
lid_material = sys.argv[1:] == ['--lid-relief-material']
lid_checkpoint = lid_projection or lid_material
lid_turn = sys.argv[1:] == ['--lid-turn'] or iris_source
transitions = sys.argv[1:] == ['--transitions'] or broad_cheek
reblock_source = reblock_lower or reblock_orbits or reblock_optics or reblock_marks
lower_orbit = sys.argv[1:] == ['--lower-orbit'] or frame_lower or reblock_lower
eye_profile = sys.argv[1:] == ['--eye-profile'] or reblock_optics
surface_marks = sys.argv[1:] == ['--surface-marks'] or reblock_marks
temple_pigment = sys.argv[1:] == ['--temple-pigment']
refined = sys.argv[1:] == ['--refined'] or nape or canthus or lower_orbit or eye_profile or surface_marks or temple_pigment or reblock_source or transitions or lid_turn or lid_checkpoint
assert not sys.argv[1:] or refined
latest_proof = directory / ('saved-c140-collar-rim-validation.json' if collar_source else
                            'saved-c140-lid-relief-validation.json' if lid_checkpoint else
                            'saved-c140-iris-edge-validation.json' if iris_source else
                            'saved-c140-jaw-fold-validation.json' if lid_turn else
                            'saved-c140-dorsal-lower-planes-validation.json' if broad_cheek else
                            'saved-c140-malar-nasal-muzzle-validation.json' if transitions else
                            'saved-c140-facial-reblock-foundation-validation.json' if reblock_source else
                            'saved-c140-orbital-frame-foundation-validation.json' if frame_lower else
                            'saved-c140-refined-face-foundation-validation.json')
if refined:
    current = json.loads(latest_proof.read_text())
    source_scene = directory / current['saved_foundation']['file']
    source_sha = current['saved_foundation']['sha256']
    assert source_sha == sha256(source_scene.read_bytes()).hexdigest()
    expected_keys = len(current['saved_foundation']['reopened_geometry']['shape_keys'])
    assert expected_keys == (51 if collar_source else 50 if lid_checkpoint else 49 if iris_source else 48 if lid_turn else 47 if broad_cheek else 46 if transitions else
                             45 if frame_lower or reblock_source else 44)
    if reblock_source:
        gate = json.loads((directory / 'formal-facial-reblock-review/face-gate-report.json').read_text())
        assert gate['candidate_sha256'] == source_sha
    if transitions:
        gate_folder = 'formal-dorsal-lower-planes-review' if broad_cheek else 'formal-primary-planes-review'
        gate = json.loads((directory / gate_folder / 'face-gate-report.json').read_text())
        assert gate['candidate_sha256'] == source_sha and not gate['face_gate_passed']
    if lid_turn or lid_checkpoint:
        gate_folder = ('formal-collar-rim-review' if collar_source else
                       'formal-lid-relief-review' if lid_checkpoint else
                       'formal-iris-edge-review' if iris_source else 'formal-jaw-fold-review')
        gate_path = directory / gate_folder / 'face-gate-report.json'
        gate = json.loads(gate_path.read_text())
        assert gate['candidate_sha256'] == source_sha and not gate['face_gate_passed']
    report_name = ('c140-collar-rim-orbital-visibility.json' if collar_source else
                   'c140-lid-relief-skin-material-atlas.json' if lid_material else
                   'c140-lid-relief-rim-visibility-atlas.json' if lid_projection else
                   'c140-iris-edge-lid-surface-atlas.json' if iris_source else
                   'c140-jaw-fold-lid-turn-atlas.json' if lid_turn else
                   'c140-dorsal-socket-cheek-atlas.json' if broad_cheek else
                   'c140-primary-planes-orbital-transitions.json' if transitions else
                   'c140-facial-reblock-surface-marks.json' if reblock_marks else
                   'c140-facial-reblock-eye-profile.json' if reblock_optics else
                   'c140-facial-reblock-lower-sections.json' if reblock_lower else
                   'c140-facial-reblock-orbital-sections.json' if reblock_orbits else
                   'c140-orbital-frame-lower-sections.json' if frame_lower else
                   'c140-refined-nape-sections.json' if nape else
                   'c140-refined-canthus-occlusion.json' if canthus else
                   'c140-refined-eye-profile.json' if eye_profile else
                   'c140-refined-surface-mark-rays.json' if surface_marks else
                   'c140-refined-temple-pigment.json' if temple_pigment else
                   'c140-refined-lower-orbit-sections.json' if lower_orbit else 'c140-refined-orbital-sections.json')
else:
    source_scene = None
    source_sha = checkpoint.sha256
    expected_keys = 39
    report_name = 'c140-orbital-sections.json'
atlas = base / 'face-native-c134-c170-registered-surface-mapped-study.json'
c140_layout = json.loads(atlas.read_text())['ckpt_170']['form']['orbital_ring_rows']
rows = (current['saved_foundation']['orbital_rows_after_patch'] if transitions or lid_turn or lid_checkpoint else
        {side: [c140_layout[side][str(c)]['ids'] for c in range(64)] for side in ('L', 'R')})
temp = Path(tempfile.mkdtemp(prefix='tarin-c140-orbit-work-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
model = 'openai/gpt-6.2-sol'
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=temp, checkpoints=manager, rpc_timeout_sec=180,
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
             'BLENDER_MCP_RUNTIME_DIR': str(temp / 'runtime'), 'BLENDER_MCP_AUTO_RESTORE': 'false',
             'BLENDER_MCP_MANAGE_EXTERNAL': 'false', 'BLENDER_RENDER_DEVICE': 'CPU',
             'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
try:
    if refined:
        opened = executor.util(
            f'bpy.ops.wm.open_mainfile(filepath={str(source_scene)!r}, use_scripts=False, load_ui=False)\n'
            "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
            label='open_the_current_refined_face_for_true_lid_sections',
        )
        assert Path(opened['opened']) == source_scene
    else:
        executor.load_checkpoint('ckpt_140')
    output_file = temp / 'orbits.json'
    shared = (directory.with_name('c173-orbital-volume-design') / 'blender_compound_revision.py').read_text()
    capture_mesh = next(ast.get_source_segment(shared, n) for n in ast.parse(shared).body
                        if isinstance(n, ast.FunctionDef) and n.name == 'measure_mesh')
    prefix = executor._scene_expr() + f'rails={rows!r}\nreport_path={str(output_file)!r}\n'
    prefix += f'reblock_marks={reblock_marks!r}\nbroad_cheek={broad_cheek!r}\n'
    if lid_turn:
        render_folder = 'iris-edge-lid-surface-closeups' if iris_source else 'lid-turn-atlas-closeups'
        prefix += f'atlas_render_dir={str(directory / render_folder)!r}\ntrace_surface_faces={iris_source!r}\n'
    if nape or canthus or lower_orbit or eye_profile or surface_marks or temple_pigment or transitions or lid_turn or lid_checkpoint:
        expected = current['saved_foundation']['reopened_geometry']
        prefix += f'expected={expected!r}\n'
    script = ('blender_measure_c140_lid_material.py' if lid_material else
              'blender_measure_c140_rim_visibility.py' if lid_projection else
              'blender_measure_c140_lid_turn.py' if lid_turn else
              'blender_measure_c140_transitions.py' if transitions else
              'blender_measure_c140_nape.py' if nape else
              'blender_measure_c140_canthus.py' if canthus else
              'blender_measure_c140_eye_profile.py' if eye_profile else
              'blender_measure_c140_surface_marks.py' if surface_marks else
              'blender_measure_c140_temple_pigment.py' if temple_pigment else
              'blender_measure_c140_lower_orbit.py' if lower_orbit else 'blender_measure_c140_orbits.py')
    marks = directory / 'c140-refined-surface-mark-rays.json'
    if temple_pigment:
        evidence = json.loads(marks.read_text())
        assert evidence['source_sha256'] == source_sha
        rows = evidence['measurements']['inspected_regions']['temple']['pointwise']
        keys = ['269,237', '271,237', '274,237', '265,239', '266,240', '270,233', '272,243', '276,242']
        prefix += f'pixel_probes={({key: rows[key] for key in keys})!r}\n'
    operation = '\n\n'.join((prefix, capture_mesh, (directory / script).read_text()))
    summary = executor.util(operation, label='measure_skin_shading_and_lower_lid_texture_registration' if lid_material else
                            'trace_the_actual_dry_lid_strip_in_each_review_camera' if lid_projection else
                            'measure_the_signed_eyelid_sections_for_the_rebuilt_roll' if lid_turn else
                            'measure_the_orbital_transition_to_the_surrounding_brow_and_cheek' if transitions else
                            'measure_the_evaluated_nape' if nape else
                            'trace_the_far_eye_occlusion' if canthus else
                            'measure_the_exposed_eye_and_protected_contact' if eye_profile else
                            'trace_reviewed_skin_marks_from_the_render_cameras' if surface_marks else
                            'trace_the_temple_pigment_in_the_existing_shader' if temple_pigment else
                            'measure_the_lower_lid_to_cheek_surface' if lower_orbit else
                            'measure_real_C140_tarsal_and_canthal_sections')
    if lid_material:
        assert summary['shape_keys'] == expected_keys and summary['local_triangles'] > 300
    elif lid_projection:
        assert summary['shape_keys'] == expected_keys and summary['columns'] == 128
        assert summary['registered_dry_strip_triangles'] > 200 and summary['camera_sample_count'] > 4000
    elif lid_turn:
        assert summary['shape_keys'] == expected_keys and summary['stations'] == 128
        assert summary['rails'] == 1661 and summary['new_closeups'] == 4
        if iris_source:
            assert summary['traced_skin_polygons'] > 100
    elif transitions:
        assert summary['shape_keys'] == expected_keys and summary['sections'] == 32
        assert summary['signed_surface_samples'] >= 1200 and summary['outside_boundary_samples'] > 400
        if broad_cheek:
            assert summary['malar_surface_samples'] >= 400
    elif nape:
        assert summary['shape_keys'] == expected_keys and summary['profile_columns'] > 15
    elif canthus:
        assert summary['shape_keys'] == expected_keys and all(t > 200 for t in summary['front_open_samples'].values())
    elif lower_orbit:
        assert summary['shape_keys'] == expected_keys and summary['connected_sections'] >= 20
    elif eye_profile:
        assert summary['shape_keys'] == expected_keys and min(summary['exposed'].values()) > 150
    elif surface_marks:
        assert summary['shape_keys'] == expected_keys and summary['camera_regions'] == (3 if reblock_marks else 2)
    elif temple_pigment:
        assert summary['shape_keys'] == expected_keys and summary['pixel_probes'] == len(keys)
    else:
        assert summary == {'registered_orbital_vertices': 1664, 'sections': 96, 'shape_keys': expected_keys}
    with (directory / report_name).open('x') as output:
        json.dump({
            'source_checkpoint': checkpoint.checkpoint_id, 'source_sha256': source_sha,
            'source_scene': source_scene.name if refined else None,
            'source_snapshot_sha256': sha256(latest_proof.read_bytes()).hexdigest() if refined else None,
            'orbit_mesh_registration_sha256': sha256(atlas.read_bytes()).hexdigest(),
            'post_ear_proof_sha256': sha256(ear_proof.read_bytes()).hexdigest(),
            **({'formal_face_gate_sha256': sha256(gate_path.read_bytes()).hexdigest()} if iris_source or lid_checkpoint else {}),
            **({'surface_mark_rays_sha256': sha256(marks.read_bytes()).hexdigest()} if temple_pigment else {}),
            'measurements': json.loads(output_file.read_text()),
        }, output, indent=2)
        output.write('\n')
    print(summary)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=temp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )
