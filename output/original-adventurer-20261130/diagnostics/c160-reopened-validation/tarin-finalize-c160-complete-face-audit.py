from datetime import datetime, timezone
import ast
from hashlib import sha256
import json
from pathlib import Path
import sys
from statistics import median

from PIL import Image, ImageChops
from blender_orchestration.v3.script_validator import extract_python_block

base = Path('output/original-adventurer-20261130')
run = base/'production-02'
candidate_number = 148
seed_id = 'ckpt_159'
trial_id = sys.argv[1]
candidate = run/f'candidates/face/{candidate_number}'
prior = run/'candidates/face/147'
order = 'face-native-apply-the-exact-composite-eyelid-and-material.md'
source_scan = 'face-native-c159-composite-eye-production-selection.json'
measurements_file = 'face-native-c160-actual-composite-eye-validation.json'
resume_log = 'production-02-resume-158.log'
audit_name = 'production-review-continuation-107.json'

def read(path):
    return json.loads(path.read_text())

def rel(path):
    return str(Path(path).resolve().relative_to(base.resolve()))

def sha(path):
    return sha256(Path(path).read_bytes()).hexdigest()

def save_exclusive(path, value):
    with path.open('x') as handle:
        json.dump(value, handle, indent=2)
        handle.write('\n')

last = read(base/'production-review-continuation-106.json')
registry = read(run/'checkpoints/registry.json')
state = read(run/'production_state.json')
entries = {e['checkpoint_id']:e for e in registry['entries']}
seed, entry = entries[seed_id], entries[trial_id]
assert sha(seed['path'])==seed['sha256']
assert sha(entry['path'])==entry['sha256']
assert Path(entry['review_path']).resolve()==(candidate/'review.json').resolve()
retained = state['best_reviewed']['face']
assert registry['best_reviewed']['face']==retained
face_status = state['ledger']['stages']['face']['status']
review = read(candidate/'review.json')
receipts = [read(path) for path in sorted(candidate.glob('producer_*/mcp.json'))]
assert receipts and receipts[-1]['ok'] and receipts[-1]['world_health']['ok']
assert all(d.get('scene_unchanged') and (d.get('rolled_back') or d.get('mcp_executed') is False) for d in receipts[:-1])
receipt_paths=sorted(candidate.glob('producer_*/mcp.json'))
producer=read(receipt_paths[-1].with_name('response.json'))
producer_provenance=receipts[-1]['provenance']
assert producer['model_id']=='openai/gpt-6.2-sol' and producer['effective_model_id']=='openai/gpt-6.2-sol#high'
assert producer['session_id']==producer_provenance['session_id']
assert set(producer['native_skills_loaded']) == set(producer['native_skills_required']) == {'character-artist','sculpting','retopology'}
assert producer['native_skill_reads']
assert sha(receipt_paths[-1].with_name('asset.py'))==producer_provenance['code_sha256']
pinned_operation=extract_python_block((base/order).read_text())
producer_operation=receipt_paths[-1].with_name('asset.py').read_text()
assert ast.dump(ast.parse(pinned_operation))==ast.dump(ast.parse(producer_operation))
assert 'FINAL MEASURED TRANSFER CONTRACT' in receipt_paths[-1].with_name('prompt.txt').read_text()

scoped_meshes = receipts[-1]['scoped_face_meshes_changed']
protected_mesh_count = len(receipts[-1]['protected_meshes'])
assert sorted(scoped_meshes)==['SM_BaseBody']
assert read(base/source_scan)['native_scope']==['SM_BaseBody','SM_Eye_Seated_L','SM_Eye_Seated_R']
assert protected_mesh_count==40 and review['technical_passed']

views = read(candidate/'renders/evidence.json')
prior_views = {a['view']:a for a in read(prior/'renders/evidence.json')}
assert len(views)==9 and len(prior_views)==9
changed_views = []
frames = []
for view in views:
    previous = prior_views[view['view']]
    assert sha(view['path'])==view['sha256']
    assert sha(previous['path'])==previous['sha256']
    assert view.get('camera')==previous.get('camera')
    assert view['resolution']==previous['resolution'] and view['mode']==previous['mode']
    with Image.open(previous['path']) as a, Image.open(view['path']) as b:
        cropped = ImageChops.difference(a.convert('RGB'),b.convert('RGB')).getbbox()
    frames.append({'name':view['view'],'file':rel(view['path']),'sha256':view['sha256'],
                   'camera_metadata_matches_source':view.get('camera')==previous.get('camera') if 'camera' in view else None,'pixel_difference_bbox':list(cropped) if cropped else None})
    if cropped:
        changed_views.append(Path(view['path']).name)
assert changed_views

history11 = read(base/'production-review-continuation-11.json')
earlier = list(history11['review_evidence_recheck']['newly_audited_checkpoints'].values())
earlier.extend(read(base/f'production-review-continuation-{n}.json')['latest_reviewed_face'] for n in range(12,107))
known = {session for ref in earlier for session in read(base/ref['aggregate'])['reviewer_session_ids']}
assert len(known)==300
session_ids = review['reviewer_session_ids']
assert len(set(session_ids))==3 and not set(session_ids)&known
assert producer['session_id'] not in session_ids
review_paths = []
score_details = []
for index, sid in enumerate(session_ids,1):
    folder = candidate/f'blind_review_{index:02d}'
    report = read(folder/'review.json')
    request = read(folder/'review_request.json')
    response = read(folder/'review_response.json')
    assert report['reviewer_session_id']==response['session_id']==sid
    assert request['images']==report['evidence']==review['evidence']
    assert all(sha(item['path'])==item['sha256'] for item in request['images'])
    assert response['model_id']==request['model_id']==report['reviewer_model_id']=='openai/gpt-6.2-sol'
    review_paths.append(rel(folder/'review.json'))
    score_details.append({'session_id':sid,'score':report['score'],'verdict':report['verdict'],
                          'major_defects':[d for d in report['defects'] if d['severity']=='MAJOR']})
assert sorted(d['score'] for d in score_details)==sorted(review['scores'])

order_sha = sha256((base/order).read_text().strip().encode()).hexdigest()
archive = next(p for p in (run/'resume_history').glob('*/stage_extension.json')
               if read(p).get('repair_analysis_sha256')==order_sha)
assert read(archive)['diagnostic_checkpoint']['checkpoint_id']==seed_id


native=read(base/measurements_file)
assert [native['source_sha256'],native['candidate_sha256']]==[seed['sha256'],entry['sha256']]
study=read(base/source_scan)
assert study['source_checkpoint']==seed_id and study['source_sha256']==seed['sha256']
variants_path=base/'face-native-c159-complete-face-study.json'
control_path=base/'face-native-c159-composite-eye-production-controls.json'
assert sha(variants_path)==study['study_sha256'] and sha(control_path)==study['control_sha256']
assert read(control_path)['source_sha256']==seed['sha256'] and not read(control_path)['eye_world_matrices']
comparison_path=Path(study['independent_diagnostic_comparison'])
comparison=read(comparison_path)
assert comparison['diagnostic_only'] and not comparison['failure']
assert comparison['results']['session_id']==study['comparison_session_id']
assert study['comparison_session_id'] not in {*session_ids,*known,producer['session_id']}
assert comparison['results']['model_id']=='openai/gpt-6.2-sol'
assert comparison['variants'][study['candidate_panel']]==study['selection']
matched={}
for records in comparison['comparison_images'].values():
    for datum in records:
        matched[datum['source']]=datum['sha256']
        assert sha(base/datum['source'])==datum['sha256']
for name,digest in comparison['submitted_images'].items():
    actual=comparison_path.parent/name
    if name=='zelda_face_hair.png':actual=Path('references/zelda')/name
    assert sha(actual)==digest
proof=native['verification']
selected=next(r for r in read(variants_path)[seed_id]['form']['variants'] if r['label']==study['selection'])
key,controls=next(iter(read(control_path)['SM_BaseBody'].items()))
assert controls==selected['offsets_world_um']
assert proof['exact_editable_controls']==len(controls)==study['body_controls'] and proof['retained_original_shape_keys']==53
assert proof['source_topology_uv_groups_preserved'] and not proof['added_body_triangle_overlaps']
assert proof['gate']=='PASS' and len(proof['mouth_validation'])==6
assert not any(v['new_deep_openings'] for v in proof['mouth_validation'].values())
assert all(v['matches_verified_preview'] for v in proof['mouth_validation'].values())
assert len(proof['all_outer_meshes_unchanged'])==protected_mesh_count==40
assert proof['edited_triangle_quality']['new_degenerate_triangles']==0 and proof['edited_triangle_quality']['newly_inverted_triangles']==0
assert set(proof['protected_optics'])=={'SM_Eye_Seated_L','SM_Eye_Seated_R'}
assert all(all(v.values()) for v in proof['protected_optics'].values())
materials=proof['active_eye_materials_verified']
assert set(materials)==set(proof['protected_optics'])
component=base/'face-native-c159-complete-face-selected-components.json'
assert sha(component)==study['component_sha256']
parts=read(component)
for name,val in parts['validated_components'].items():
    assert sha(base/val['source_study'])==val['study_sha256']
    assert sha(base/val['review_file'])==val['review_sha256']
    assert val['review_session_id'] not in {*session_ids,producer['session_id']}
material=parts['material']
assert sha(base/material['review'])==material['review_sha256']
assert sha(base/material['study'])==material['study_sha256']
assert sha(Path(material['packed_png']))==material['png_sha256']
assert all(v['archived_original_image_verified'] and v['image']['packed_png_sha256']==material['png_sha256'] for v in materials.values())

surface_validation={
   'independent_reopened_geometry_gate':proof['gate'],
   'verified_all_other_meshes_unchanged':sorted(proof['all_outer_meshes_unchanged']),
   'technical_oral_clearance_verified':last['surface_validation']['technical_oral_clearance_verified'],
   'actual_saved_closed_mouth_lattice':sum(x['reference_surface_hits'] for x in proof['mouth_validation'].values()),
   'matched_diagnostic_modeling_views':matched,
   'independent_visual_status':review['verdict'],
   'original_design_target_mm':last['surface_validation']['original_design_target_mm'],
   'native_reopened_exact_cheek_eye_and_lid_contours_and_packed_material':proof,
}
same_camera_name='face-native-c160-orbital-seam-camera-evidence.json'
saved_seams=read(base/same_camera_name)[trial_id]
assert saved_seams['sha256']==entry['sha256']
surface_validation['protected_optic_meshes_and_gaze']=proof['protected_optics']
surface_validation['active_packed_eyes_verified_on_reopen']=materials
surface_validation['saved_render_seam_validation_file']=same_camera_name
latest = {'checkpoint_id':trial_id,'file':rel(entry['path']),'sha256':entry['sha256'],'candidate':candidate_number,
          'scores':review['scores'],'score':review['score'],'verdict':review['verdict'],'critical_defects':review['critical_defects'],
          'technical_passed':review['technical_passed'],'independent_reopened_geometry_gate':'PASS','aggregate':rel(candidate/'review.json'),
          'review_reports':review_paths,'render_evidence':rel(candidate/'renders/evidence.json')}
iteration = read(run/'iteration_report.json')
resume_exit = base/resume_log.replace('.log','.exit')
repair = {
    'active_stage':{'name':'face','status':face_status},'candidate':candidate_number,'checkpoint_id':trial_id,
    'working_checkpoint':seed_id,'retained_checkpoint':retained,'status':review['verdict'],
    'exit_code':int(resume_exit.read_text().strip()) if resume_exit.is_file() else None,
    'work_order':order,'log':resume_log,'resume_archive':rel(archive),
    'verified_protected_mesh_count':protected_mesh_count,'scoped_meshes_changed':scoped_meshes,
    'producer_attempts':len(receipts),'rendered_views_with_pixel_differences':changed_views,
    'retained_checkpoint_native_baseline':source_scan,'saved_native_validation':measurements_file,
    'preceding_verified_mouth_production_audit':'production-review-continuation-53.json',
    'native_opencode_producer':{'session_id':producer['session_id'],'model_id':producer['effective_model_id'],
        'verified_loaded_skills':producer['native_skills_loaded'],'supporting_skill_documents_read':producer['native_skill_reads'],
        'asset_sha256':producer_provenance['code_sha256'],'mcp_evidence':rel(receipt_paths[-1])},
}
data = {
    'status':f'FACE_GATE_{face_status}','recorded_utc':datetime.now(timezone.utc).isoformat(),
    'recovered_preflight':read(base/'preflight-status.json')['recovered_preflight']['status'],'production_workflow':'Native OpenCode GPT-6.2 Sol and Blender MCP',
    'stages':{k:v['status'] for k,v in state['ledger']['stages'].items()},
    'latest_reviewed_face':latest,
    'retained_reviewed_face':latest if retained==trial_id else last['retained_reviewed_face'],
    'repair':repair,'surface_validation':surface_validation,'fixed_renders':frames,
    'reviews':score_details,
    'review_evidence_recheck':{'new_distinct_sessions':3,'new_production_views':9,
        'render_attachment_hashes_verified':True, 'total_sessions_since_ckpt_060':303,
        'total_views_since_ckpt_060':909},
    'independent_diagnostic_selection':{'variant':study['selection'],'model':'openai/gpt-6.2-sol',
        'session_id':study['comparison_session_id'],'report':rel(comparison_path),
        'exact_control_sha256':study['control_sha256'],'exact_control_count':len(controls)},
    'transfer_execution':{'state':'EXACT_NATIVE_TRANSFER','preexecution_code_contract_verified':True,'native_pinned_selection':study['selection']},
    'comparison':{'sculpt_source_score':seed['score'],'trial_median_score':review['score'],'changed_visual_iteration':True,
        'remaining_major_regions':sorted({d['region'] for d in review['defects'] if d['severity']=='MAJOR'})},
    'approved_release':iteration.get('approved_release') if iteration.get('export_approved') else None,
}
save_exclusive(base/audit_name,data)
preflight_path = base/'preflight-status.json'
preflight = read(preflight_path)
preflight['current_run']['active_stage'] = repair['active_stage']
preflight['current_run']['latest_resume'] = repair
preflight['current_run']['face_recovery'].update({'latest_repair':repair,'latest_review':latest,
    'face_attempts_recorded':candidate_number+1})
preflight_path.write_text(json.dumps(preflight,indent=2)+'\n')
print(json.dumps({'comparison':data['comparison'],'reopened_orbital_triangle_overlaps':proof['added_body_triangle_overlaps'],
    'preserved_protected_mesh_count':protected_mesh_count},indent=2))
