from hashlib import sha256
import json
from pathlib import Path
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet
from blender_orchestration.v3.agents import response_failure

base=Path('output/original-adventurer-20261130').resolve()
root=Path.cwd()
folder=base/'diagnostics/face-blind-comparison-134-137-138-140'
folder.mkdir(exist_ok=False)
frames={
    'front_clay':'face_face_front.png','profile_clay':'face_face_side.png',
    'quarter_clay':'face_face_three_quarter.png','quarter_material':'face_material_face_three_quarter.png'}
sources={'A':125,'B':122,'C':128,'D':126}
thumbs=[]
inputs={}
for view,filename in frames.items():
    rows=[(key,base/f'production-02/candidates/face/{candidate}/renders'/filename) for key,candidate in sources.items()]
    f=compose_sheet(rows,folder/f'{view}.png',tile=450,cols=2)
    assert f is not None
    thumbs.append(f)
    inputs[view]={n:{'file':str(path.relative_to(base)),'sha256':sha256(path.read_bytes()).hexdigest()} for n,path in rows}
files=thumbs+[root/'references/zelda/zelda_face_hair.png',root/'references/zelda/zelda_front_side_back.png.jpg']
prompt='''You are a fresh, independent sculpt-design reviewer comparing Blender renders of the same original young adult fantasy adventurer Tarin Vey. This is a comparative design diagnostic. Never declare a production gate passed or supply code. The two Zelda images are only visual-quality benchmarks. All requirements are for the original man Tarin with an angular young face, gently broad nose with one shallow bridge bump, warm umber skin, dark amber eyes, square but tapered jaw, human ears, and a closed neutral mouth. Evaluate actual differences in the four same-camera grids labelled A, B, C, D. Color and lighting are fixed. Avoid extrapolating unmeasured millimeters. Report what looks best separately for inner eye corner, lower eyelid roll, globe depth, mouth, nasal profile, and ear attachment. Each observation must cite one specific comparative panel and a visible landmark that changes. Point out cases where appearances are indistinguishable. Give one ranked high-impact intervention for the eye region and one for the lower face that could meaningfully improve perception, keeping the original design. Say what new visible evidence would distinguish that intervention from these variants. Return JSON fields feature_rankings, indistinguishable_features, highest_impact_eye_intervention, and highest_impact_lower_face_intervention.'''
model='openai/gpt-6.2-sol'
answer=invoke_opencode_gpt(model,prompt,files=files,timeout_sec=360,title='Tarin Vey comparative face design diagnostic')
failure=response_failure(answer,model)
with (folder/'comparative-review-receipt.json').open('x') as f:
    json.dump({'provider':answer,'failure':failure,'role':'design diagnostic outside acceptance gate','blind_labels_to_face_candidates':sources,
               'native_source_renders':inputs,'prompt':prompt,'review_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in files}},f,indent=2)
    f.write('\n')
if failure:raise RuntimeError(failure)
print(answer['session_id'])
