from hashlib import sha256
import json
from pathlib import Path
from sys import argv

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
kind='orbital-scale'
choices={'A':'larger_stylized_orbits_with_the_same_gaze','B':'saved_checkpoint_162_face',
         'C':'coordinated_larger_eye_and_supported_lid_roll'}
view_modes=[('face_front','lookdev'),('face_three_quarter','lookdev'),('face_side','clay'),('eyes_front','lookdev'),
            ('eyes_other_three_quarter','clay'),('eyes_skimming_profile','clay')]
specific=('Evaluate a deliberately more readable stylized orbital proportion for an original young adult. '
          'Rank physical lid wrap, readable dark amber iris, lower-band turn into the cheek, and the visible far iris at head scale. '
          'Reject exaggerated surprise, childlike proportions, exposed globes, expanded bright wedges or divergent gaze. '
          'Say whether the best eye size and lid character are visibly improved in the entire face or only in the crops.')
source=base/'production-02/checkpoints/162_face_candidate_150.blend'
source_hash=sha256(source.read_bytes()).hexdigest()
study_file=base/f'face-native-c162-{kind}-study.json'
record=json.loads(study_file.read_text())['ckpt_162']
assert record['sha256']==source_hash
options={r['label']:r for r in record['form']['variants'] if r['fixed_renders']}
assert set(options)==set(choices.values())
output=base/f'diagnostics/c162-{kind}-comparison'
output.mkdir(exist_ok=True)
attachments=[]
evidence={}
for view,mode in view_modes:
    kind_key='fixed_renders' if view.startswith('face_') else 'detail_renders'
    panels=[]
    for label,name in choices.items():
        actual=next(r for r in options[name][kind_key] if r['view']==view and r['mode']==mode)
        assert Path(actual['path']).stat().st_size==actual['bytes']
        panels.append((label,Path(actual['path'])))
    label=f'{view}_{mode}'
    sheet=compose_sheet(panels,output/f'{label}.png',tile=600,cols=3)
    assert sheet is not None
    attachments.append(sheet)
    evidence[label]=[{'panel':k,'source':str(p.relative_to(base)),'sha256':sha256(p.read_bytes()).hexdigest()} for k,p in panels]
reference=Path('references/zelda/zelda_face_hair.png').resolve()
attachments.append(reference)
model='openai/gpt-6.2-sol'
prompt=('Compare three actual matched Blender render series of the same original stylized young adult fantasy adventurer. '
        'The source candidate is intentionally withheld. '+specific+' Use the final reference only as a quality benchmark for stylized clarity. '
        'This is a diagnostic comparison. Return JSON with preferred_candidate, second_choice, visibly_meaningful_difference, '
        'evidence_by_view, and remaining_defect. Compare what is actually visible rather than inferring which Blender operation occurred.')
reply=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title=f'Tarin Vey {kind.replace("-"," ")} comparison')
failure=response_failure(reply,model)
with (output/'independent-comparison.json').open('x') as out:
    json.dump({'checkpoint':'ckpt_162','source_sha256':source_hash,'variants':choices,
               'comparison_images':evidence,'prompt':prompt,'diagnostic_only':True,'failure':failure,'results':reply,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},out,indent=2);out.write('\n')
if failure:raise RuntimeError(failure)
print(reply['session_id'])
