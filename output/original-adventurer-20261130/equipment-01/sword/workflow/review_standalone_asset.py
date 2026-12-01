from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json

root=Path.cwd()
base=root/'output/original-adventurer-20261130'
prop=base/'equipment-01/sword'
attempt=prop/sys.argv[1]
model='openai/gpt-6.2-sol'
validation=json.loads((attempt/'validation.json').read_text())
producer=json.loads((attempt/'response.json').read_text())
project=json.loads((base/'production-02/production_state.json').read_text())
prior_sessions=set(project['producer_sessions'])|set(project['reviewer_sessions'])|{producer['session_id']}
references=[root/'references/zelda/zelda_front_side_back.png.jpg',root/'references/zelda/zelda_fieldwork_costume.jpg']
view_names=[r['view'] for r in validation['images']]
images=[Path(v['path']) for v in validation['images']]
files=[*images,*references]

def digest(p):return sha256(p.read_bytes()).hexdigest()

def save(p,v):
    with p.open('x') as f:json.dump(v,f,indent=2);f.write('\n')

assert [digest(p) for p in images]==[v['sha256'] for v in validation['images']]
assert len(view_names)==len(set(view_names))==5
prompt=f"""You are reviewing an original stylized Action RPG prop in five actual Blender renders. Form your own judgment from the images. Do not call tools. No other reviewer findings are available. This is a standalone asset review and the character mounting and animation fit are outside scope.

The original requirement is Tarin Vey's compact broad sword for a young bridge warden. Look for one main bevel, a broad asymmetrically clipped tip, the crescent hook guard, a graphite braided grip, aged copper medallion, and restrained bottle-green inset. It should be a polished stylized game prop with a distinctive silhouette, restrained original bridge-inspired ornament and attached material regions. Use the two final Zelda attachments only as visual benchmarks for overall silhouette legibility, color harmony, material handling, and consistent finish. Do not reward resemblance to any reference asset.

The first five images are {', '.join(view_names)} in that order. Discuss each one by the exact view name. Evaluate silhouette and proportions, physical modeling and junctions, material and texture definition, guard and grip details, consistency across views, and standalone game asset polish. Critical or major defects must cite what is visible, where it appears, a specific change to make, and how to verify it. Do not infer UVs or rigging from an image. Report MINOR where a detail could improve without materially hurting the asset. Provide a reasoned 0–100 score and a passed flag for the demonstrated standalone prop.

Return exactly one JSON object with score, passed, summary, observations_by_view (view name keys with non-empty strings), and defects (a list of objects with severity, view, observation, correction, and verify fields)."""
request=[{'path':str(p),'sha256':digest(p)} for p in files]

def single(i):
    d=attempt/f'blind_review_{i:02d}'
    d.mkdir()
    save(d/'request.json',{'model':model,'images':request,'prompt':prompt})
    raw=invoke_opencode_gpt(model,prompt,files=files,timeout_sec=480,title='Independent Blender hero prop review')
    save(d/'response.json',raw)
    if failure:=response_failure(raw,model):raise RuntimeError(failure)
    sid=raw['session_id']
    assert sid not in prior_sessions
    assert raw['attached_files']==[entry['path'] for entry in request]
    assert [digest(p) for p in files]==[r['sha256'] for r in request]
    review=_extract_json(raw.get('text',''))
    assert isinstance(review,dict) and isinstance(review.get('passed'),bool) and review.get('summary')
    assert 0<=float(review['score'])<=100
    assert all(isinstance(review['observations_by_view'].get(v),str) and review['observations_by_view'][v].strip() for v in view_names)
    for defect in review['defects']:
        assert defect['severity'] in {'CRITICAL','MAJOR','MINOR'}
        assert all(defect.get(k) for k in ('observation','correction','verify','view'))
    review.update(reviewer_session_id=sid,reviewer_model_id=model,actual_render_evidence=request,
        critical_or_major=[q for q in review['defects'] if q['severity'] in {'MAJOR','CRITICAL'}])
    save(d/'review.json',review)
    return review

with ThreadPoolExecutor(max_workers=3) as pool:
    reviews=list(pool.map(single,range(1,4)))
assert len({r['reviewer_session_id'] for r in reviews})==3
numbers=[r['score'] for r in reviews]
verdict=sum(r['passed'] for r in reviews)>=2 and not any(r['critical_or_major'] for r in reviews)
overview={'standalone_visual_verdict':'PASS' if verdict else 'FAIL','scores':numbers,'median':median(numbers),
    'reviewer_session_ids':[r['reviewer_session_id'] for r in reviews],
    'reports':[str(attempt/f'blind_review_{i:02d}'/'review.json') for i in range(1,4)],
    'critical_and_major_defect_counts':[len(r['critical_or_major']) for r in reviews],
    'standalone_asset_only':True,'full_character_fit':'PENDING_ASSEMBLY','animation_clearance':'PENDING_ASSEMBLY'}
save(attempt/'review.json',overview)
print(json.dumps(overview))
