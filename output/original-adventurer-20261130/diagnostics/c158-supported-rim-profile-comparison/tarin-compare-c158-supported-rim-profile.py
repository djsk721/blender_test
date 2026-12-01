from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
source=base/'production-02/checkpoints/158_face_candidate_146.blend'
source_hash='9a57b24b271b772e551ec97ea9eceffcba87042b4fd140e51b981d19743c5612'
assert sha256(source.read_bytes()).hexdigest()==source_hash
study_path=base/'face-native-c157-supported-rim-profile-study.json'
record=json.loads(study_path.read_text())['ckpt_158']
assert record['sha256']==source_hash
choices={'A':'continuous_lower_lid_with_stronger_chin_transition','B':'saved_checkpoint_157_face',
         'C':'continuous_lower_lid_and_rounded_lip_transition'}
views=[('face_three_quarter','lookdev','fixed_renders',[480,600]),('eyes_three_quarter','lookdev','detail_renders',[672,624]),
       ('muzzle_front','clay','detail_renders',[672,624]),('muzzle_profile','clay','detail_renders',[672,624])]
options={r['label']:r for r in record['form']['variants']}
output=base/'diagnostics/c158-supported-rim-profile-comparison'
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
prompt="""Compare labeled render sets of the same original young adult fantasy adventurer in neutral pose. One set is the current source with its identity withheld. Compare the lower eyelid’s supported volume and whether it eases naturally into the cheek. Check both the near eye and the far amber iris, and any glare, apparent pinching, or loss of lid structure. Judge whether the step below the lower lip eases toward the chin while preserving closed neutral lips, a credible mentolabial groove, and a tapered square jaw. Reference image serves only as a stylized anatomical quality benchmark. Rank the variations based on differences visible across the matched views, and state whether the best is visibly distinct when seen in the entire head or only in the large crops. Name any remaining defect specific to the areas under comparison. This is diagnostic comparison, not production acceptance. Return JSON with preferred_candidate, second_choice, visibly_meaningful_difference, evidence_by_view, and remaining_defect."""
reply=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title='Tarin Vey supported lower lid and lip to chin comparison')
problem=response_failure(reply,model)
with (output/'independent-comparison.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_158','baseline_label_note':'The Blender diagnostic label retained 157 from its initial draft. The actual opened baseline is verified ckpt_158, as bound by the SHA-256.','source_sha256':record['sha256'],'variants':choices,
               'comparison_images':evidence,'prompt':prompt,'diagnostic_only':True,'failure':problem,'results':reply,
               'submitted_images':{a.name:sha256(a.read_bytes()).hexdigest() for a in attachments}},f,indent=2)
    f.write('\n')
if problem:
    raise RuntimeError(problem)
print(reply['session_id'])
