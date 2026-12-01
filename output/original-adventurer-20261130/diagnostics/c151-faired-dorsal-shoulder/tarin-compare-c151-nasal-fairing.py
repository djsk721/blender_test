from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

project=Path('output/original-adventurer-20261130').resolve()
run=json.loads((project/'face-native-c151-faired-dorsal-shoulder-study.json').read_text())['ckpt_151']
labels={'A':'softened_dorsal_shoulder','B':'saved_nasal_baseline','C':'smooth_continuous_lower_dorsum'}
options={r['label']:r['detail_renders'] for r in run['form']['variants'] if r.get('detail_renders')}
labels={letter:label for letter,label in labels.items() if label in options}
assert 'B' in labels and len(labels)>1
output=project/'diagnostics/c151-faired-dorsal-shoulder-comparison'
output.mkdir(exist_ok=False)
attachments=[]
sources={}
for view,tone in (('nose_front','lookdev'),('nose_three_quarter','clay'),('nose_three_quarter','lookdev'),('nose_profile','clay')):
    chosen=[]
    for marker,label in labels.items():
        details=next(v for v in options[label] if v['view']==view and v['mode']==tone)
        assert details['resolution']==[768,672]
        chosen.append((marker,Path(details['path'])))
    name=f'{view}_{tone}'
    sheet=compose_sheet(chosen,output/f'{name}.png',tile=420,cols=3)
    assert sheet is not None
    attachments.append(sheet)
    sources[name]=[{'panel':label,'source':str(p.relative_to(project)),'sha256':sha256(p.read_bytes()).hexdigest()} for label,p in chosen]
ref=Path('references/zelda/zelda_face_hair.png').resolve()
attachments.append(ref)
prompt="""Compare the close-up matched Blender options for original male fantasy adventurer Tarin Vey. Seek a readable yet shallow nasal bridge bump rolling naturally into his broad rounded tip. Check the definition of the lower dorsal shoulder in the profile, the front alar width, and whether the transition into the original cheeks and eye sockets stays coherent in both oblique modes. Penalize a sharp kink, a separate beak-like tip, or loss of breadth. Compare only visible differences and use the Zelda image as a general benchmark for stylized anatomy. Say if the gain is meaningful relative to the other actual renders or if the options tie. Diagnostic comparison only. Cite each relevant view. Return one JSON with preferred_candidate, second_choice, meaningfully_improved, evidence and remaining_defect."""
model='openai/gpt-6.2-sol'
report=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title='Tarin Vey matched nasal shoulder comparison')
failure=response_failure(report,model)
with (output/'independent-comparison.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_151','source_sha256':run['sha256'],'variants':labels,'comparison_images':sources,
               'results':report,'failure':failure,'diagnostic_only':True,'prompt':prompt,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},f,indent=2)
    f.write('\n')
if failure:
    raise RuntimeError(failure)
print(report['session_id'])
