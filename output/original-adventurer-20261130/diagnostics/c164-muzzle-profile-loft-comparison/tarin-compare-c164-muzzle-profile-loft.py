from hashlib import sha256
import json
from pathlib import Path
from sys import argv

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
kind='muzzle-profile-loft'
choices={'A':'clear_lip_lobes_with_subtle_chin_recess','B':'saved_checkpoint_164_face',
         'C':'swept_upper_lower_lip_and_chin_forms'}
view_modes=[('face_front','lookdev'),('face_side','clay'),('face_three_quarter','lookdev'),
            ('muzzle_front','clay'),('muzzle_three_quarter','clay'),('muzzle_profile','clay')]
specific=('Judge whether the closed lips are two sculpted volumes carried into a defined chin plane while keeping the '
          'same young-adult expression, neutral mouth width, and jaw. The head-scale views matter more than the magnifications. '
          'Look for a readable cupid bow and lower roll, believable support at both corners, an intact contact line, and '
          'a clean lip-to-chin transition without shelving or a new depression. State which change is visibly structural '
          'at full-head scale and whether the lower face still reads as a cut line.')
source=base/'production-02/checkpoints/164_face_candidate_152.blend'
source_hash=sha256(source.read_bytes()).hexdigest()
study_file=base/f'face-native-c164-{kind}-study.json'
record=json.loads(study_file.read_text())['ckpt_164']
assert record['sha256']==source_hash
options={r['label']:r for r in record['form']['variants'] if r.get('fixed_renders')}
choices={k:v for k,v in choices.items() if v in options}
assert 'B' in choices and len(choices)>=2
output=base/f'diagnostics/c164-{kind}-comparison'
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
prompt=('Compare these actual matched Blender render series of the same original stylized young adult fantasy adventurer. '
        'The source candidate is intentionally withheld. '+specific+' Use the final reference only as a quality benchmark for stylized clarity. '
        'This is a diagnostic comparison. Return JSON with preferred_candidate, second_choice, visibly_meaningful_difference, '
        'evidence_by_view, and remaining_defect. Compare what is actually visible rather than inferring which Blender operation occurred.')
reply=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title=f'Tarin Vey {kind.replace("-"," ")} comparison')
failure=response_failure(reply,model)
with (output/'independent-comparison.json').open('x') as out:
    json.dump({'checkpoint':'ckpt_164','source_sha256':source_hash,'variants':choices,
               'comparison_images':evidence,'prompt':prompt,'diagnostic_only':True,'failure':failure,'results':reply,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},out,indent=2);out.write('\n')
if failure:raise RuntimeError(failure)
print(reply['session_id'])
