from hashlib import sha256
import json
from pathlib import Path
from sys import argv

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
kind='orbit-transfer-conditioned'
choices={'A':'full_fold_transfer_with_preserved_host_cheek','B':'saved_checkpoint_161_face',
         'C':'larger_orbit_with_soft_host_skin_transition'}
view_modes=[('face_front','lookdev'),('face_three_quarter','lookdev'),('face_side','clay'),('eyes_front','lookdev'),
            ('eyes_other_three_quarter','clay'),('eyes_skimming_profile','clay')]
specific=('Compare the two-eye read, lid wrap and brow-to-cheek fit while preserving the full-head proportions, '
          'natural gaze, warm facial materials, rounded ear structure and nasal profile across the candidates. '
          'Identify any socket interruption, local crease, transplanted-looking outline, white wedge, or width change. '
          'Say which option is better for full-head stylized clarity and why, and whether additional local work is still needed.')
source=base/'production-02/checkpoints/161_face_candidate_149.blend'
source_hash=sha256(source.read_bytes()).hexdigest()
study_file=base/f'face-native-c163-to-c161-{kind}-study.json'
record=json.loads(study_file.read_text())['ckpt_161']
assert record['sha256']==source_hash
options={r['label']:r for r in record['form']['variants'] if r['fixed_renders']}
choices={k:v for k,v in choices.items() if v in options}
assert 'B' in choices and len(choices)>=2
output=base/f'diagnostics/c163-to-c161-{kind}-comparison'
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
prompt=('Compare the actual matched Blender render series of the same original stylized young adult fantasy adventurer. '
        'The source candidate is intentionally withheld. '+specific+' Use the final reference only as a quality benchmark for stylized clarity. '
        'This is a diagnostic comparison. Return JSON with preferred_candidate, second_choice, visibly_meaningful_difference, '
        'evidence_by_view, and remaining_defect. Compare what is actually visible rather than inferring which Blender operation occurred.')
reply=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title=f'Tarin Vey {kind.replace("-"," ")} comparison')
failure=response_failure(reply,model)
with (output/'independent-comparison.json').open('x') as out:
    json.dump({'checkpoint':'ckpt_161','source_sha256':source_hash,'variants':choices,
               'comparison_images':evidence,'prompt':prompt,'diagnostic_only':True,'failure':failure,'results':reply,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},out,indent=2);out.write('\n')
if failure:raise RuntimeError(failure)
print(reply['session_id'])
