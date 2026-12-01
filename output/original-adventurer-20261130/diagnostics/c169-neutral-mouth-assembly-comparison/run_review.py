from hashlib import sha256
import json
from pathlib import Path
from sys import argv

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
kind='neutral-mouth-assembly'
choices={'A':'wrapped_eyes_with_preserved_mouth_planes_and_precise_contact','B':'saved_checkpoint_169_face','C':'verified_eyelid_and_original_mouth'}
view_modes=[('face_front','lookdev'),('face_side','clay'),('face_three_quarter','lookdev'),
            ('face_three_quarter','clay'),('eyes_three_quarter','clay'),('eyes_far_quarter','clay'),('nose_profile','clay'),('muzzle_front','clay'),('muzzle_three_quarter','clay'),('muzzle_profile','clay')]
specific=('Compare the overall face shape of this original neutral adventurer. Prioritize replacement only for readable lower and upper lid wrap into both corners, '
          'natural gaze, and an equally or more convincing closed neutral mouth. Confirm in the profile and both eye quarters. '
          'A mouth with no new defect can be tied when both its eye and the head read better. '
          'Explain if two genuinely acceptable versions tie on appearance, especially any equivalent versions whose lower lips retain a continuous outline in the close-ups. '
          'Reject increased sclera, extra ledge, visibly open or pinched oral seam, loss of identity or new shading interruption.')
source=base/'production-02/checkpoints/169_face_candidate_157.blend'
source_hash=sha256(source.read_bytes()).hexdigest()
study_file=base/f'face-native-c169-{kind}-study.json'
record=json.loads(study_file.read_text())['ckpt_169']
assert record['sha256']==source_hash
options={r['label']:r for r in record['form']['variants'] if r.get('fixed_renders')}
choices={k:v for k,v in choices.items() if v in options}
assert 'B' in choices and len(choices)>=2
output=base/f'diagnostics/c169-{kind}-comparison'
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
    sheet=compose_sheet(panels,output/f'{label}.png',tile=600,cols=len(choices))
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
    json.dump({'checkpoint':'ckpt_169','source_sha256':source_hash,'variants':choices,
               'comparison_images':evidence,'prompt':prompt,'diagnostic_only':True,'failure':failure,'results':reply,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},out,indent=2);out.write('\n')
if failure:raise RuntimeError(failure)
print(reply['session_id'])
