from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sys
from statistics import median

from PIL import Image, ImageChops

base = Path('output/original-adventurer-20261130')
run = base/'production-02'
candidate_number = 140
seed_id = 'ckpt_151'
trial_id = sys.argv[1]
candidate = run/f'candidates/face/{candidate_number}'
prior = run/'candidates/face/139'
order = 'face-native-align-the-healed-brow-scar-and-fair-the-dorsum.md'
source_scan = 'face-native-c151-scar-and-dorsum-selection.json'
measurements_file = 'face-native-c152-actual-nose-and-scar-validation.json'
resume_log = 'production-02-resume-149.log'
audit_name = 'production-review-continuation-99.json'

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

last = read(base/'production-review-continuation-98.json')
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
assert all(d.get('rolled_back') and d.get('scene_unchanged') for d in receipts[:-1])
receipt_paths=sorted(candidate.glob('producer_*/mcp.json'))
producer=read(receipt_paths[-1].with_name('response.json'))
producer_provenance=receipts[-1]['provenance']
assert producer['model_id']=='openai/gpt-6.2-sol' and producer['effective_model_id']=='openai/gpt-6.2-sol#high'
assert producer['session_id']==producer_provenance['session_id']
assert set(producer['native_skills_loaded']) == set(producer['native_skills_required']) == {'character-artist','sculpting','retopology'}
assert producer['native_skill_reads']
assert sha(receipt_paths[-1].with_name('asset.py'))==producer_provenance['code_sha256']

scoped_meshes = receipts[-1]['scoped_face_meshes_changed']
protected_mesh_count = len(receipts[-1]['protected_meshes'])
requested_meshes=sorted(read(base/source_scan)['changed_scope'])
assert requested_meshes==['SM_BaseBody','SM_Brow_HealedCut_R']
assert scoped_meshes==['SM_BaseBody'] and protected_mesh_count==42 and review['technical_passed']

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
earlier.extend(read(base/f'production-review-continuation-{n}.json')['latest_reviewed_face'] for n in range(12,99))
known = {session for ref in earlier for session in read(base/ref['aggregate'])['reviewer_session_ids']}
assert len(known)==276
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
for name,digest in {**study['artifact_sha256'],**study['matched_diagnostic_images']}.items():
    assert sha(base/name)==digest,name
proof=native['verification']
assert proof['gate']=='PASS' and proof['unchanged_mesh_count']==42
assert proof['missing_requested_scar_edit'] and proof['planned_scope']==requested_meshes
assert proof['verification_scope']=='saved_nose_edit_only'
assert 'SM_Brow_HealedCut_R' in proof['protected_mesh_fingerprints']
assert sorted(proof['scoped_changes'])==sorted(scoped_meshes)
assert proof['scar_skin_triangle_hits']==0 and proof['scar_contact_sample_count']==2048 and min(proof['scar_surface_clearance_mm'])>.075
assert study['scar_controls']==192 and 'SM_Brow_HealedCut_R' not in proof['scoped_changes']
assert all(r['identical_native_topology_uv_material_indices_and_weights'] and not r['newly_inverted_triangles'] and not r['newly_collapsed_triangles'] for r in proof['scoped_changes'].values())
assert not any(r['new_deep_openings'] for r in proof['mouth_validation'].values())
if 'SM_BaseBody' in scoped_meshes:
    assert proof['scoped_changes']['SM_BaseBody']['edited_controls']==study['body_controls'] and proof['mouth_validation']
else:
    assert proof['mouth_geometry_identical_if_body_held'] and study['body_controls']==0
surface_validation={
   'independent_reopened_geometry_gate':'PASS_SAVED_NOSE_SCOPE_ONLY',
   'verified_all_other_meshes_unchanged':sorted(proof['protected_mesh_fingerprints']),
   'technical_oral_clearance_verified':last['surface_validation']['technical_oral_clearance_verified'],
   'actual_saved_closed_mouth_lattice':sum(x['reference_surface_hits'] for x in proof['mouth_validation'].values()),
   'matched_diagnostic_modeling_views':study['matched_diagnostic_images'],
   'independent_visual_status':review['verdict'],
   'original_design_target_mm':last['surface_validation']['original_design_target_mm'],
   'native_reopened_actual_nose_geometry_and_confirmed_scar_unchanged':proof,
}
same_camera_name='face-native-c152-orbital-seam-camera-evidence.json'
saved_seams=read(base/same_camera_name)[trial_id]
assert saved_seams['sha256']==entry['sha256']
surface_validation['unchanged_orbital_mesh_fingerprints']={n:proof['protected_mesh_fingerprints'][n] for n in ('SM_Eye_Seated_L','SM_Eye_Seated_R')}
surface_validation['saved_render_seam_validation_file']=same_camera_name
latest = {'checkpoint_id':trial_id,'file':rel(entry['path']),'sha256':entry['sha256'],'candidate':candidate_number,
          'scores':review['scores'],'score':review['score'],'verdict':review['verdict'],'critical_defects':review['critical_defects'],
          'technical_passed':review['technical_passed'],'independent_reopened_geometry_gate':'PASS_SAVED_NOSE_SCOPE_ONLY','aggregate':rel(candidate/'review.json'),
          'review_reports':review_paths,'render_evidence':rel(candidate/'renders/evidence.json')}
iteration = read(run/'iteration_report.json')
resume_exit = base/resume_log.replace('.log','.exit')
repair = {
    'active_stage':{'name':'face','status':face_status},'candidate':candidate_number,'checkpoint_id':trial_id,
    'working_checkpoint':seed_id,'retained_checkpoint':retained,'status':review['verdict'],
    'exit_code':int(resume_exit.read_text().strip()) if resume_exit.is_file() else None,
    'work_order':order,'log':resume_log,'resume_archive':rel(archive),
    'verified_protected_mesh_count':protected_mesh_count,'scoped_meshes_changed':scoped_meshes,
    'requested_scoped_meshes':requested_meshes,'requested_meshes_missing_from_saved_candidate':['SM_Brow_HealedCut_R'],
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
        'render_attachment_hashes_verified':True, 'total_sessions_since_ckpt_060':279,
        'total_views_since_ckpt_060':837},
    'production_scope_mismatch':{'applied':['SM_BaseBody'],'requested_but_missing':['SM_Brow_HealedCut_R'],
        'explained_by':'The production launcher computed the requested scopes but passed a hard-coded body-only scope. Blender preserved the original scar.',
        'reviewed_images_represent':'Saved nose-only candidate.'},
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
print(json.dumps({'comparison':data['comparison'],'scar_skin_triangle_overlaps':proof['scar_skin_triangle_hits'],
    'preserved_protected_mesh_count':proof['unchanged_mesh_count']},indent=2))
