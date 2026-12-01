import json
from hashlib import sha256
from pathlib import Path
from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

root=Path.cwd()
base=root/'output/original-adventurer-20261130'
run=base/'production-02'
profiles={'A':('ckpt_172',160),'B':('ckpt_134',122),'C':('ckpt_171',159)}
out=base/'diagnostics/c171-full-head-foundation-comparison'
out.mkdir(exist_ok=True)
records={}
files=[]
for name in ('face_face_front','face_face_side','face_face_three_quarter','face_material_face_front',
             'face_material_face_three_quarter','face_three_quarter','face_rear'):
    source=[(label,run/f'candidates/face/{value[1]}/renders/{name}.png') for label,value in profiles.items()]
    sheet=compose_sheet(source,out/(name+'.png'),tile=600,cols=3)
    assert sheet is not None
    files.append(sheet)
    records[name]={label:{'path':str(p.relative_to(base)),'sha256':sha256(p.read_bytes()).hexdigest()} for label,p in source}
reference=root/'references/zelda/zelda_face_hair.png'
files.append(reference)
prompt=(
    'Blindly compare the production Blender face renders of three versions of this same original male action RPG adventurer. '
    'The final image is a quality benchmark for clear stylized form only. These characters share a young adult human design with a tapered square jaw, broad nose, '
    'amber eyes and a brow scar. Do not judge or score the provisional costume or hair. Inspect the full head as an integrated design in clay front, profile, three-quarter and material. '
    'Identify the strongest coherent head foundation for a materially different face revision. Are the most important changes still individual rim details, '
    'or a wider relationship between upper orbital mass, nasal root, lower rim, zygoma, cheeks, mouth and jaw? Identify two whole-head design changes that would actually '
    'be visible across the locked views. State which features are strongest and must remain and where the shadow or contour falls spatially. '
    'Evidence must visibly distinguish the panels, be specific by camera and use truthful uncertainty. No prior scores or code are available. '
    'Return JSON with preferred_candidate, regional_preferences, meaningful_visual_differences, whole_head_reconstruction_priorities, '
    'evidence_by_view, and confidence.'
)
model='openai/gpt-6.2-sol'
reply=invoke_opencode_gpt(model,prompt,files=files,timeout_sec=330,title='Tarin Vey full head foundation and form hierarchy')
failure=response_failure(reply,model)
with (out/'independent-comparison.json').open('x') as f:
    json.dump({'diagnostic_only':True,'model':model,'failure':failure,'panels':profiles,'prompt':prompt,
               'results':reply,'image_evidence':records,'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in files}},f,indent=2)
    f.write('\n')
if failure:
    raise RuntimeError(failure)
print(reply['session_id'])
