from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
source=base/'production-02/checkpoints/159_face_candidate_147.blend'
source_hash='b6c11f3ec7e4922f7dc8ba98ca58559dffb8cd179aa018c84cb353c0507c094e'
assert sha256(source.read_bytes()).hexdigest()==source_hash
study_path=base/'face-native-c159-complete-face-study.json'
record=json.loads(study_path.read_text())['ckpt_159']
assert record['sha256']==source_hash
choices={'A':'integrated_cheek_rounded_canthus_and_packed_eye_material','B':'saved_checkpoint_159_face',
         'C':'integrated_cheek_and_packed_eye_material'}
views=[('face_front','lookdev','fixed_renders',[480,600]),('face_three_quarter','lookdev','fixed_renders',[480,600]),
       ('eyes_front','lookdev','detail_renders',[672,624]),('eyes_three_quarter','lookdev','detail_renders',[672,624]),
       ('eyes_other_three_quarter','clay','detail_renders',[672,624]),
       ('muzzle_three_quarter','clay','detail_renders',[672,624])]
options={r['label']:r for r in record['form']['variants']}
output=base/'diagnostics/c159-complete-face-comparison'
output.mkdir(exist_ok=True)
evidence={}
attachments=[]
for view,tone,kind,resolution in views:
    panels=[]
    for k,n in choices.items():
        row=next(v for v in options[n][kind] if v['view']==view and v['mode']==tone)
        assert row['resolution']==resolution
        panels.append((k,Path(row['path'])))
    name=f'{view}_{tone}'
    sheet=compose_sheet(panels,output/f'{name}.png',tile=600,cols=3)
    assert sheet is not None
    attachments.append(sheet)
    evidence[name]=[{'panel':k,'source':str(p.relative_to(base)),'sha256':sha256(p.read_bytes()).hexdigest()} for k,p in panels]
reference=Path('references/zelda/zelda_face_hair.png').resolve()
attachments.append(reference)
model='openai/gpt-6.2-sol'
prompt="""Compare the actual matched Blender renders of three variations of an original stylized fantasy adventurer. The existing source label is withheld. Rank the upper eyelid roll, joined canthi, lower lid’s transition into the cheek, and under-cheekbone continuity toward the muzzle. Identify any loss of cheek definition, unnatural swelling, or distracting triangular scleral opening in the near eye. Check clear amber pupils and same-coordinated gaze in both eyes. Use the clay crop to separate form from material and identify which changes remain legible at full-head scale. List any regression in contour, gaze, shine or lost iris area. The last reference only benchmarks readable stylized form. Diagnostic only. Return JSON with preferred_candidate, second_choice, visibly_meaningful_difference, evidence_by_view, and remaining_defect."""
reply=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title='Tarin Vey integrated cheek transition, eyelids and packed eye material')
problem=response_failure(reply,model)
with (output/'independent-comparison.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_159','source_sha256':record['sha256'],'variants':choices,
               'comparison_images':evidence,'prompt':prompt,'diagnostic_only':True,'failure':problem,'results':reply,
               'submitted_images':{a.name:sha256(a.read_bytes()).hexdigest() for a in attachments}},f,indent=2)
    f.write('\n')
if problem:
    raise RuntimeError(problem)
print(reply['session_id'])
