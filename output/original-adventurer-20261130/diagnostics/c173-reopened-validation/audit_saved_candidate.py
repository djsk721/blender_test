from datetime import datetime, timezone
from hashlib import sha256
import ast
import json
import sys
from pathlib import Path

from PIL import Image, ImageChops
from blender_orchestration.v3.script_validator import extract_python_block

base=Path('output/original-adventurer-20261130').resolve()
run=base/'production-02'
candidate=run/'candidates/face/161'
prior=run/'candidates/face/159'
order=base/'face-native-apply-the-selected-face-foundation.md'
selection=base/'face-native-c171-foundation-reintegration-production-selection.json'
technical=base/'face-native-c173-actual-face-foundation-validation.json'

def read(path):
    return json.loads(Path(path).read_text())

def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()

def rel(path):
    return str(Path(path).resolve().relative_to(base))

state=read(run/'production_state.json')
registry=read(run/'checkpoints/registry.json')
entries={row['checkpoint_id']:row for row in registry['entries']}
source,trial=(entries[k] for k in ('ckpt_171','ckpt_173'))
assert digest(source['path'])==source['sha256'] and digest(trial['path'])==trial['sha256']
assert Path(trial['review_path']).resolve()==candidate/'review.json'
proof=read(technical)
assert proof['source_sha256']==source['sha256'] and proof['candidate_sha256']==trial['sha256']
assert proof['verification']['gate']=='PASS'
control=read(base/'face-native-c171-foundation-reintegration-production-controls.json')
assert proof['verification']['exact_editable_controls']==len(next(iter(control['SM_BaseBody'].values())))
assert proof['verification']['locked_orbital_rail_drift_mm']<.001
assert len(proof['verification']['registered_face_depth_stations_mm'])>=6
assert all(v['projected_gap_area_mm2']<=.04 for v in proof['verification']['absolute_oral_aperture'].values())
assert len(proof['verification']['all_outer_meshes_unchanged'])==40
assert len(proof['verification']['protected_optics'])==2
assert len(proof['verification']['mouth_validation'])==6

receipt_paths=sorted(candidate.glob('producer_*/mcp.json'))
assert receipt_paths and all(not read(p)['ok'] for p in receipt_paths[:-1])
executed=read(receipt_paths[-1])
assert executed['ok'] and executed['world_health']['ok']
assert executed['protected_meshes']
assert len(executed['protected_meshes'])==42
assert sorted(executed['scoped_face_meshes_changed'])==sorted(read(selection)['native_scope'])
response=read(receipt_paths[-1].with_name('response.json'))
assert response['effective_model_id']=='openai/gpt-6.2-sol#high'
assert set(response['native_skills_loaded'])=={'character-artist','sculpting','retopology'}
assert response['session_id']==executed['provenance']['session_id']
asset=receipt_paths[-1].with_name('asset.py')
assert digest(asset)==executed['provenance']['code_sha256']
assert ast.dump(ast.parse(asset.read_text()))==ast.dump(ast.parse(extract_python_block(order.read_text())))

views=read(candidate/'renders/evidence.json')
last={v['view']:v for v in read(prior/'renders/evidence.json')}
assert len(views)==len(last)==9
fixed=[]
for view in views:
    old=last[view['view']]
    assert digest(view['path'])==view['sha256'] and digest(old['path'])==old['sha256']
    assert view['resolution']==old['resolution'] and view['mode']==old['mode']
    assert view.get('camera')==old.get('camera')
    with Image.open(view['path']) as a, Image.open(old['path']) as b:
        differs=ImageChops.difference(a.convert('RGB'),b.convert('RGB')).getbbox()
    fixed.append({'view':view['view'],'image':rel(view['path']),'sha256':view['sha256'],
                  'changed_pixel_bounds':list(differs) if differs else None})
assert any(v['changed_pixel_bounds'] for v in fixed)

reviews=[]
sessions=set()
aggregate=read(candidate/'review.json')
assert aggregate['technical_passed']
prior_sessions=set(read(prior/'review.json')['reviewer_session_ids'])
original_sessions={read(selection)['native_author_session_id'],read(selection)['comparison_session_id'],response['session_id'],*prior_sessions}
for i in range(1,4):
    path=candidate/f'blind_review_{i:02d}'
    result=read(path/'review.json')
    request=read(path/'review_request.json')
    reply=read(path/'review_response.json')
    session=result['reviewer_session_id']
    assert session==reply['session_id'] and session not in sessions|original_sessions
    assert reply['model_id']==request['model_id']==result['reviewer_model_id']=='openai/gpt-6.2-sol'
    assert request['images']==result['evidence']==aggregate['evidence']
    assert all(digest(k['path'])==k['sha256'] for k in request['images'])
    sessions.add(session)
    reviews.append({'path':rel(path/'review.json'),'session_id':session,'score':result['score'],
                    'verdict':result['verdict'],'major_defects':[d for d in result['defects'] if d['severity']=='MAJOR']})
assert sessions==set(aggregate['reviewer_session_ids'])
assert sorted(r['score'] for r in reviews)==sorted(aggregate['scores'])
release=state.get('approved_release')
assert registry['best_reviewed']['face']==state['best_reviewed']['face']
status=state['ledger']['stages']['face']['status']
latest={'checkpoint_id':'ckpt_173','candidate':161,'file':rel(trial['path']),'sha256':trial['sha256'],
        'aggregate':rel(candidate/'review.json'),'score':aggregate['score'],'scores':aggregate['scores'],
        'verdict':aggregate['verdict'],'critical_defects':aggregate['critical_defects'],'technical_passed':True,'independent_reopened_geometry_gate':'PASS',
        'review_reports':[r['path'] for r in reviews],'render_evidence':rel(candidate/'renders/evidence.json')}
previous=read(base/'production-review-continuation-119.json')
geometry=proof['verification']
retained=latest if state['best_reviewed']['face']=='ckpt_173' else previous['retained_reviewed_face']
assert retained['checkpoint_id']==state['best_reviewed']['face']
saved={'status':f'FACE_GATE_{status}','recorded_utc':datetime.now(timezone.utc).isoformat(),
       'latest_reviewed_face':latest,'best_reviewed_face_checkpoint':state['best_reviewed']['face'],
       'stages':{k:v['status'] for k,v in state['ledger']['stages'].items()},
       'fixed_renders':fixed,'reviews':reviews,'approved_release':release,
       'recovered_preflight':read(base/'preflight-status.json')['recovered_preflight']['status'],
       'native_gpt_producer':{'session_id':response['session_id'],'model_id':response['effective_model_id'],
                       'native_skills':response['native_skills_loaded'],'mcp_evidence':rel(receipt_paths[-1])},
       'selected_diagnostic_transfer':rel(selection),'saved_geometry_verification':rel(technical),
       'saved_geometry_proof':geometry,'retained_reviewed_face':retained,
       'preceding_diagnostics':'face-native-c171-foundation-reintegration-verified-study.json',
       'production_workflow':'Native OpenCode GPT-6.2 Sol and Blender MCP',
       'surface_validation':{'independent_reopened_geometry_gate':geometry['gate'],
            'actual_saved_closed_mouth_lattice':sum(x['reference_surface_hits'] for x in geometry['mouth_validation'].values()),
            'original_design_target_mm':previous['surface_validation']['original_design_target_mm'],
            'technical_oral_clearance_verified':True,'protected_optic_meshes_and_gaze':geometry['protected_optics']}}
with (base/'production-review-continuation-120.json').open('x') as f:
    json.dump(saved,f,indent=2)
    f.write('\n')
