from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import socket
import sys
import tempfile
from uuid import uuid4

from blender_orchestration.sequential_benchmark import BlenderSessionResetter
from blender_orchestration.v3.checkpoints import CheckpointManager, write_json_atomic
from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.pipeline import Production
from blender_orchestration.v3.provenance import GPT_FIRST_PROFILE, ProvenanceLedger, validate_model_roles
from blender_orchestration.v3.reviewer import IndependentReviewer, aggregate_blind_reviews, verify_render_evidence


root = Path.cwd()
directory = Path(__file__).resolve().parent
base = directory.parent.parent
production = base / 'production-02'
midface = sys.argv[1:] == ['--midface']
collar_rim = sys.argv[1:] == ['--collar-rim']
cheek_sections = sys.argv[1:] == ['--cheek-sections']
lower_orbit = sys.argv[1:] == ['--lower-orbit']
orbital_frame = sys.argv[1:] == ['--orbital-frame']
skin_sheen = sys.argv[1:] == ['--skin-sheen']
facial_reblock = sys.argv[1:] == ['--facial-reblock']
support_ring = sys.argv[1:] == ['--support-ring']
primary_planes = sys.argv[1:] == ['--primary-planes']
dorsal_lower_planes = sys.argv[1:] == ['--dorsal-lower-planes']
jaw_fold = sys.argv[1:] == ['--jaw-fold']
iris_edge = sys.argv[1:] == ['--iris-edge']
lid_relief = sys.argv[1:] == ['--lid-relief']
refined = (
    sys.argv[1:] == ['--refined'] or lower_orbit or orbital_frame or skin_sheen or facial_reblock
    or support_ring or primary_planes or dorsal_lower_planes or jaw_fold or iris_edge or lid_relief
)
refined = refined or collar_rim or cheek_sections
assert not sys.argv[1:] or midface or refined
out = directory / ('formal-lid-relief-review' if lid_relief else
                   'formal-iris-edge-review' if iris_edge else
                   'formal-jaw-fold-review' if jaw_fold else
                   'formal-dorsal-lower-planes-review' if dorsal_lower_planes else
                   'formal-primary-planes-review' if primary_planes else
                   'formal-support-ring-review' if support_ring else
                   'formal-facial-reblock-review' if facial_reblock else
                   'formal-skin-sheen-review' if skin_sheen else
                   'formal-orbital-frame-review' if orbital_frame else
                   'formal-lower-orbit-review' if lower_orbit else 'formal-refined-review' if refined else
                   'formal-midface-review' if midface else 'formal-face-review')
saved_name = ('facial-reblock' if facial_reblock else 'orbital-frame' if orbital_frame else 'lower-orbit' if lower_orbit else
              'refined-face' if refined else 'midface' if midface else 'lid')
saved_file = (directory / 'saved-c140-lid-relief-validation.json' if lid_relief
              else directory / 'saved-c140-iris-edge-validation.json' if iris_edge
              else directory / 'saved-c140-jaw-fold-validation.json' if jaw_fold
              else directory / 'saved-c140-dorsal-lower-planes-validation.json' if dorsal_lower_planes
              else directory / 'saved-c140-malar-nasal-muzzle-validation.json' if primary_planes
              else directory / 'saved-c140-support-ring-validation.json' if support_ring
              else directory / 'saved-c140-skin-sheen-validation.json' if skin_sheen
              else directory / f'saved-c140-{saved_name}-foundation-validation.json')
if collar_rim:
    out = directory / 'formal-collar-rim-review'
    saved_file = directory / 'saved-c140-collar-rim-validation.json'
if cheek_sections:
    out = directory / 'formal-cheek-sections-review'
    saved_file = directory / 'saved-c140-cheek-sections-validation.json'
save = json.loads(saved_file.read_text())
source = save['saved_foundation']
current = directory / source['file']

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

assert digest(current) == source['sha256']
manager = CheckpointManager(production)
checkpoint = manager.verify('ckpt_140')
if collar_rim:
    collar_study = json.loads((directory / 'study-c140-chin-collar-validation.json').read_text())
    origin = collar_study['saved_foundation']
    earlier = json.loads((directory / 'saved-c140-lid-relief-validation.json').read_text())['saved_foundation']
    assert save['source_sha256'] == origin['sha256'] == digest(directory / origin['file'])
    assert collar_study['source_sha256'] == earlier['sha256'] == source['working_ancestor_sha256']
    assert earlier['sha256'] == digest(directory / earlier['file'])
    assert origin['diagnostic_only'] and not source['diagnostic_only'] and source['visible_regressions'] == []
    assert source['optics'] == origin['optics']
    assert source['orbital_rows_after_patch'] == origin['orbital_rows_after_patch']
    before = origin['reopened_geometry']
    proof = source['reopened_geometry']
    assert proof.keys() == before.keys()
    assert all(value == before[name] for name, value in proof.items() if name != 'other_meshes')
    old_meshes, new_meshes = before['other_meshes'], proof['other_meshes']
    stand_name = 'SM_Collar_Stand'
    assert new_meshes.keys() == old_meshes.keys()
    assert all(value == old_meshes[name] for name, value in new_meshes.items() if name != stand_name)
    assert new_meshes[stand_name] != old_meshes[stand_name]
    old_stand, new_stand = origin['collar_editability'], source['collar_editability']
    assert new_stand['shape_keys'][:-1] == old_stand['shape_keys']
    assert new_stand['solidify'] == old_stand['solidify']
    assert new_stand['native_vertex_count'] == old_stand['native_vertex_count']
    selected, = save['study']['variants']
    assert selected['technical_pass'] and selected['label'] == 'fair'
elif cheek_sections:
    origin = json.loads((directory / 'saved-c140-collar-rim-validation.json').read_text())['saved_foundation']
    assert save['source_sha256'] == origin['sha256'] == digest(directory / origin['file'])
    before, after = origin['reopened_geometry'], source['reopened_geometry']
    assert all(after[metric] == before[metric] for metric in (
        'body_vertex_count', 'body_polygon_count', 'mouth_aperture', 'skin_finish', 'other_meshes',
    ))
    assert after['shape_keys'][:-1] == before['shape_keys']
    assert all(after['temple_uv'][name] == before['temple_uv'][name] for name in (
        'uv_layer_sha256', 'packed_image_sha256',
    ))
    assert all(source[field] == origin[field] for field in (
        'optics', 'orbital_rows_after_patch', 'collar_editability',
    ))
    selection, = save['study']['variants']
    assert selection['label'] in ('loft', 'plane') and selection['technical_pass']
    assert selection['checks']['unchanged_entire_nasal_silhouette']
    assert selection['checks']['retained_visible_iris_and_neutral_gaze']
    assert source['review_sha256'] == digest(directory / 'native-c140-cheek-sections-blind-review/independent-review.json')
elif skin_sheen:
    source_scene = json.loads((directory / 'saved-c140-temple-uv-validation.json').read_text())
    geometry = json.loads((directory / 'saved-c140-refined-face-foundation-validation.json').read_text())
    assert geometry['source_sha256'] == checkpoint.sha256
    assert source_scene['source_sha256'] == geometry['saved_foundation']['sha256']
    before = source_scene['saved_foundation']
    assert before['sha256'] == save['source_sha256']
    assert before['sha256'] == digest(directory / before['file'])
    assert all(source['reopened']['material'][name] == value for name, value in before['reopened'].items())
    assert len(source['reopened']['material']['body_shape_keys']) == 44
    assert save['study']['variants'][0]['technical_pass']
elif primary_planes or dorsal_lower_planes or jaw_fold or iris_edge or lid_relief:
    previous_file = directory / ('saved-c140-iris-edge-validation.json' if lid_relief
                                 else 'saved-c140-jaw-fold-validation.json' if iris_edge
                                 else 'saved-c140-dorsal-lower-planes-validation.json' if jaw_fold
                                 else 'saved-c140-malar-nasal-muzzle-validation.json' if dorsal_lower_planes
                                 else 'saved-c140-support-ring-validation.json')
    origin = json.loads(previous_file.read_text())['saved_foundation']
    assert save['source_sha256'] == origin['sha256'] == digest(directory / origin['file'])
    proof = source['reopened_geometry']
    before = origin['reopened_geometry']
    assert proof['body_vertex_count'] == before['body_vertex_count']
    assert proof['body_polygon_count'] == before['body_polygon_count']
    assert proof['shape_keys'][:-1] == before['shape_keys']
    assert proof['skin_finish'] == before['skin_finish'] and proof['other_meshes'] == before['other_meshes']
    assert all(proof['temple_uv'][name] == before['temple_uv'][name]
               for name in ('uv_layer_sha256', 'packed_image_sha256'))
    assert save['study']['variants'][0]['technical_pass']
    if lid_relief:
        retained_lids, = save['study']['variants']
        assert all(retained_lids['checks'].values())
        assert proof['mouth_aperture'] == before['mouth_aperture']
        assert source['orbital_rows_after_patch'] == origin['orbital_rows_after_patch']
        assert source['optics'] == origin['optics']
    elif iris_edge:
        retained_fit, = save['study']['variants']
        assert proof['mouth_aperture'] == before['mouth_aperture']
        assert retained_fit['checks']['recovered_iris_coverage_at_three_times_profile_ray_density']
        assert retained_fit['checks']['iris_uv_changed_with_original_pupil_and_good_triangles']
        assert all(source['optics'][side]['uv'] == retained_fit['uv_evidence'][side]['uv_sha256'] for side in ('L', 'R'))
    else:
        assert save['study']['variants'][0]['mouth_aperture'] == proof['mouth_aperture']
    if jaw_fold:
        assert proof['mouth_aperture'] == before['mouth_aperture']
        assert save['study']['frozen_orbital_vertices'] == 1661
elif support_ring:
    retained_proof = directory / 'saved-c140-facial-reblock-foundation-validation.json'
    retained = json.loads(retained_proof.read_text())
    origin = retained['saved_foundation']
    assert retained['source_sha256'] == checkpoint.sha256
    assert save['source_sha256'] == origin['sha256'] == digest(directory / origin['file'])
    proof = source['reopened_geometry']
    before = origin['reopened_geometry']
    assert proof['body_vertex_count'] == before['body_vertex_count']-3
    assert len(proof['shape_keys']) == len(before['shape_keys']) == 45
    assert proof['skin_finish'] == before['skin_finish']
    assert proof['mouth_aperture'] == before['mouth_aperture'] and proof['other_meshes'] == before['other_meshes']
    assert proof['temple_uv']['packed_image_sha256'] == before['temple_uv']['packed_image_sha256']
    assert save['study']['variants'][0]['technical_pass']
else:
    assert len(source['reopened_geometry']['shape_keys']) == (45 if lower_orbit or orbital_frame or facial_reblock else
                                                             44 if refined else 42 if midface else 41)
    assert save['measurements']['variants'][0]['technical_pass']
    assert checkpoint.sha256 == save['source_sha256']
model = 'openai/gpt-6.2-sol'
design_spec = base / 'design-spec.md'
references = json.loads((production / 'references/delivery.json').read_text())
assert len(references) == 4 and all(digest(Path(ref['review_copy'])) == ref['copy_sha256'] for ref in references)
producer_sessions = {save['model_author_session']}
oral_source = json.loads((directory / 'saved-c140-oral-foundation-validation.json').read_text())
producer_sessions.add(oral_source['model_author_session'])
if midface or refined:
    orbital_source = json.loads((directory / 'saved-c140-lid-foundation-validation.json').read_text())
    producer_sessions.add(orbital_source['model_author_session'])
if refined:
    for name in ('saved-c140-midface-foundation-validation.json', 'saved-c140-ear-integration-validation.json'):
        producer_sessions.add(json.loads((directory / name).read_text())['model_author_session'])
if lower_orbit or orbital_frame or skin_sheen or facial_reblock:
    path = directory / 'saved-c140-refined-face-foundation-validation.json'
    producer_sessions.add(json.loads(path.read_text())['model_author_session'])
if orbital_frame or skin_sheen or facial_reblock:
    path = directory / 'saved-c140-temple-uv-validation.json'
    producer_sessions.add(json.loads(path.read_text())['model_author_session'])
if facial_reblock:
    selected_skin = json.loads((directory / 'saved-c140-skin-sheen-validation.json').read_text())
    skin = selected_skin['saved_foundation']
    assert save['editable_neutral_foundation_sha256'] == skin['sha256'] == digest(directory / skin['file'])
    snapshot = source['reopened_geometry']
    assert snapshot['shape_keys'][:-1] == skin['reopened']['material']['body_shape_keys']
    assert snapshot['skin_finish']['principled'] == skin['reopened']['principled']
    producer_sessions.add(selected_skin['model_author_session'])
    producer_sessions.add(save['initial_reblock_author_session'])
    assert None not in producer_sessions
if support_ring:
    prior_face = json.loads((directory / 'formal-facial-reblock-review/face-gate-report.json').read_text())
    assert prior_face['candidate_sha256'] == origin['sha256']
    producer_sessions.update(prior_face['producer_sessions'])
    assert None not in producer_sessions
if primary_planes or dorsal_lower_planes or jaw_fold or iris_edge or lid_relief:
    prior_directory = ('formal-iris-edge-review' if lid_relief else
                       'formal-jaw-fold-review' if iris_edge else
                       'formal-dorsal-lower-planes-review' if jaw_fold else
                       'formal-primary-planes-review' if dorsal_lower_planes else 'formal-support-ring-review')
    prior_face = json.loads((directory / prior_directory / 'face-gate-report.json').read_text())
    assert prior_face['candidate_sha256'] == origin['sha256'] and not prior_face['face_gate_passed']
    producer_sessions.update(prior_face['producer_sessions'])
    if iris_edge:
        eyelid_proof = directory / 'native-c140-palpebral-diagnostic-validation.json'
        assert digest(eyelid_proof) == save['lid_geometry_validation_sha256']
        producer_sessions.add(json.loads(eyelid_proof.read_text())['model_author_session'])
    assert None not in producer_sessions
if collar_rim:
    prior_face = json.loads((directory / 'formal-lid-relief-review/face-gate-report.json').read_text())
    assert prior_face['candidate_sha256'] == earlier['sha256'] and not prior_face['face_gate_passed']
    producer_sessions.update(prior_face['producer_sessions'])
    producer_sessions.add(collar_study['model_author_session'])
    assert None not in producer_sessions
if cheek_sections:
    prior_face = json.loads((directory / 'formal-collar-rim-review/face-gate-report.json').read_text())
    assert prior_face['candidate_sha256'] == origin['sha256'] and not prior_face['face_gate_passed']
    producer_sessions.update(prior_face['producer_sessions'])
    assert None not in producer_sessions
out.mkdir(exist_ok=False)
tmp = Path(tempfile.mkdtemp(prefix='tarin-c140-formal-face-gate-'))
with socket.socket() as listener:
    listener.bind(('127.0.0.1', 0))
    port = listener.getsockname()[1]
executor = BlenderExecutor(
    project_root=root, scene_name='SCENE_Tarin_Vey', run_dir=tmp, checkpoints=manager, rpc_timeout_sec=240,
    ledger=ProvenanceLedger(validate_model_roles(model, model, profile=GPT_FIRST_PROFILE)),
    mcp_env={'BLENDER_HOST': '127.0.0.1', 'BLENDER_PORT': str(port),
             'BLENDER_MCP_RUNTIME_DIR': str(tmp / 'runtime'), 'BLENDER_MCP_AUTO_RESTORE': 'false',
             'BLENDER_MCP_MANAGE_EXTERNAL': 'false', 'BLENDER_RENDER_DEVICE': 'CPU',
             'BLENDER_CPU_SOFTWARE_VIEWPORT': 'true'},
)
try:
    result = executor.util(
        f'bpy.ops.wm.open_mainfile(filepath={str(current)!r}, use_scripts=False, load_ui=False)\n'
        "print('__ORCH_JSON__:' + json.dumps({'opened': bpy.data.filepath}))",
        label='reopen_the_C140_candidate_for_nine_production_views',
    )
    assert Path(result['opened']) == current and digest(current) == source['sha256']
    measurement = executor.measure()
    write_json_atomic(out / 'measurement.json', measurement)
    renders = executor.render(out / 'renders', 'face', mode='clay', res=(480, 600), samples=8,
                              comparison_bounds=Production.body_review_frame(1.79),
                              landmarks=measurement.get('anatomy'))['render']['renders']
    material = executor.render(
        out / 'renders', 'face_material', mode='lookdev', res=(480, 600), samples=8, face=False,
        body_views=('face_front', 'face_three_quarter'),
    )['render']['renders']
    renders.extend(record | {'view': record['view'] + '_material'} for record in material)
    assert len(renders) == 9
    renders = [record | {'sha256': digest(Path(record['path']))} for record in renders]
    verify_render_evidence(renders, full_body=True)
    write_json_atomic(out / 'renders/evidence.json', renders)
finally:
    executor.close()
    BlenderSessionResetter(project_root=root, runtime_dir=tmp / 'runtime', blender_port=port).reset_for_next_model(
        start_fresh_blender=False,
    )

candidate_id = uuid4().hex[:12]
benchmark = design_spec.read_text()

def run_review(index):
    session_dir = out / f'blind_review_{index:02d}'
    def invoke(model_id, prompt, **options):
        response = invoke_opencode_gpt(model_id, prompt, **options)
        write_json_atomic(session_dir / 'native-review-receipt.json', {'prompt': prompt, 'response': response})
        return response

    reviewer = IndependentReviewer(model, invoke, timeout_sec=420, blind=True)
    review = reviewer.review(
        phase='face', renders=renders, reference_copies=references, goal_excerpt='', plan_excerpt='',
        out_dir=session_dir, producer_session_ids=producer_sessions, benchmark_spec=benchmark, candidate_id=candidate_id,
    )
    write_json_atomic(session_dir / 'review.json', review)
    return review

with ThreadPoolExecutor(max_workers=3) as pool:
    reports = list(pool.map(run_review, range(1, 4)))
aggregate = aggregate_blind_reviews(reports, candidate_id)
findings = [f for f in measurement.get('face', {}).get('findings', [])
            if f['code'] in ('REVERSED_FACE', 'EMBEDDED_EYE')]
summary = {
    'candidate': current.name, 'candidate_sha256': source['sha256'], 'reopen_proof_sha256': digest(saved_file),
    'design_spec_sha256': digest(design_spec), 'producer_sessions': sorted(producer_sessions),
    'reviews': [str((out / f'blind_review_{i:02d}/review.json').relative_to(base)) for i in range(1, 4)],
    'technical_passed': not findings, 'visual_verdict': aggregate['verdict'],
    'face_gate_passed': not findings and aggregate['passed'],
    'technical_findings': findings, 'aggregate': aggregate,
}
write_json_atomic(out / 'face-gate-report.json', summary)
print({key: summary[key] for key in ('technical_passed', 'visual_verdict', 'face_gate_passed')}, aggregate.get('scores'))
