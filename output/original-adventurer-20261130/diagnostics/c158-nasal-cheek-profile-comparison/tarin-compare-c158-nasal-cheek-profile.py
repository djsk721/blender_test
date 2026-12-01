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
study_path=base/'face-native-c158-nasal-cheek-profile-study.json'
record=json.loads(study_path.read_text())['ckpt_158']
assert record['sha256']==source_hash
choices={'A':'continuous_dorsum_and_filled_cheek_transition','B':'defined_nasal_contour_with_suborbital_support',
         'C':'saved_checkpoint_158_face'}
views=[('face_side','clay','fixed_renders',[480,600]),('nasal_profile','clay','detail_renders',[672,624]),
       ('face_front','lookdev','fixed_renders',[480,600]),('face_three_quarter','lookdev','fixed_renders',[480,600]),
       ('muzzle_three_quarter','clay','detail_renders',[672,624])]
options={r['label']:r for r in record['form']['variants']}
output=base/'diagnostics/c158-nasal-cheek-profile-comparison'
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
prompt="""Compare the matched native Blender renders of a single original stylized adventurer. The identity of the source is withheld. Rank the variations on the broad, shallow-bumped nose with a smoother root-to-tip line, a human alar and columella outline, and the cheek-to-muzzle support. Use the front to check alar width and any new asymmetry, the large nasal profile to locate a root notch or a beak-like shape, and the complete side and oblique head to judge the young adult facial proportions and the eye integration across the comparison. In the clay oblique, verify a legible lip roll and its connection to the cheek. The supplied reference is a quality benchmark only. Choose which variation offers a meaningful improvement at full-head scale and warn about any overly flat or harsh transition near the nose, eye, or mouth. Diagnostic only. Return JSON with preferred_candidate, second_choice, visibly_meaningful_difference, evidence_by_view, and remaining_defect."""
reply=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title='Tarin Vey nasal root and cheek plane comparison')
problem=response_failure(reply,model)
with (output/'independent-comparison.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_158','source_sha256':record['sha256'],'variants':choices,
               'comparison_images':evidence,'prompt':prompt,'diagnostic_only':True,'failure':problem,'results':reply,
               'submitted_images':{a.name:sha256(a.read_bytes()).hexdigest() for a in attachments}},f,indent=2)
    f.write('\n')
if problem:
    raise RuntimeError(problem)
print(reply['session_id'])
