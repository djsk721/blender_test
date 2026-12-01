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
attempt=prop/'carrier'/sys.argv[1]
model='openai/gpt-6.2-sol'
validation=json.loads((attempt/'validation.json').read_text())
producer=json.loads((attempt/'response.json').read_text())
project=json.loads((base/'production-02/production_state.json').read_text())
prior_sessions=set(project['producer_sessions'])|set(project['reviewer_sessions'])|{producer['session_id']}
for p in [*prop.glob('attempt_*/blind_review_*/response.json'),*prop.glob('carrier/attempt_*/blind_review_*/response.json')]:
    prior_sessions.add(json.loads(p.read_text())['session_id'])
assert validation['status']=='PASS'
references=[root/'references/zelda/zelda_front_side_back.png.jpg',root/'references/zelda/zelda_fieldwork_costume.jpg']
view_names=[r['view'] for r in validation['render_views']]
images=[Path(v['path']) for v in validation['render_views']]
files=[*images,*references]

def digest(p):return sha256(p.read_bytes()).hexdigest()

def save(p,v):
    with p.open('x') as f:json.dump(v,f,indent=2);f.write('\n')

save(attempt/'review_input_hashes.json', {'validation_sha256':digest(attempt/'validation.json'),'views':[{'view':v,'path':str(p),'sha256':digest(p)} for v,p in zip(view_names,images)]})
assert len(view_names)==len(set(view_names))==5
prompt=f"""Evaluate a young bridge warden’s sword carrier in five actual independent Blender views of Tarin Vey in a neutral pose. Form your own judgment from only these attachments. Do not call tools. The subject of this visual gate is the mounted carrier and its visible integration with the approved sword and existing costume. Judge the character and sword wherever they interact visually with the carrier. The separate face and whole-character approval stages remain outside the scope of this report.

The proposed design is a broad hooked bronze and steel sword carried diagonally at the rear by two compact, shaped dark leather rests. Each cuff should partially enclose the correct blade section, read as physically attached by a short web to the crossbody harness, provide sensible clearance from the coat, and carry limited copper anchors and edge decoration. A restrained amount of weathering should help the leather, fabric and metal read separately. Visibility may vary naturally when the blade occludes a rest. Use the two final Zelda reference attachments only as quality benchmarks in material definition, silhouette clarity and consistency. The design is original.

The first five images are {', '.join(view_names)} in that order. Discuss each one using the exact view name. Evaluate scale and silhouette, modeled junctions, material and texture definition, modeled mechanical details, front-facing side and rear consistency, apparent fit and clearance in this neutral pose, and visible game-prop quality. Identify any alignment, visual gap, clipping, or conspicuously unfinished detail when visible. For each major or critical flaw give location, precise change, and verification view. Label improvements that leave a believable component as MINOR. Do not infer internals, UV quality, animation clearance or rigging from still images. Provide a reasoned 0–100 score and an independent pass/fail for the demonstrated neutral-pose carrier assembly.

Return exactly one JSON object with score, passed, summary, observations_by_view (view name keys with non-empty strings), and defects (a list of objects with severity, view, observation, correction, and verify fields)."""
request=[{'path':str(p),'sha256':digest(p)} for p in files]

def single(i):
    d=attempt/f'blind_review_{i:02d}'
    d.mkdir()
    save(d/'request.json',{'model':model,'images':request,'prompt':prompt})
    raw=invoke_opencode_gpt(model,prompt,files=files,timeout_sec=480,title='Independent Blender sword carrier review')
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
overview={'carrier_visual_verdict':'PASS' if verdict else 'FAIL','scores':numbers,'median':median(numbers),
    'reviewer_session_ids':[r['reviewer_session_id'] for r in reviews],
    'reports':[str(attempt/f'blind_review_{i:02d}'/'review.json') for i in range(1,4)],
    'critical_and_major_defect_counts':[len(r['critical_or_major']) for r in reviews],
    'visual_scope':'NEUTRAL_POSE_CARRIER','character_release':'PENDING','animation_clearance':'PENDING'}
save(attempt/'review.json',overview)
print(json.dumps(overview))
