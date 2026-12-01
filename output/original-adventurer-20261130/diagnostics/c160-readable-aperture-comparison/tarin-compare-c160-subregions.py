from hashlib import sha256
import json
from pathlib import Path
from sys import argv

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
kind=argv[1]
configs={
  'anatomical-tip-profile':(
      {'A':'distinct_nasal_tip_and_shallow_dorsal_break','B':'saved_checkpoint_160_face','C':'defined_tip_below_the_bony_bridge'},
      [('face_side','clay'),('nasal_profile','clay'),('face_front','lookdev'),('face_three_quarter','lookdev'),('muzzle_profile','clay')],
      'Judge whether the actual nasal tip reads as a distinct form beneath a shallow bridge bump. Check brow-to-root smoothness, tip-to-alar flow and nostril placement in profile. Preserve the broad frontal alar span, natural young adult proportions and an original recognizable nose. Flag a sharp, drooping or pinched tip or a long single convex curve. Say whether the change holds at full-head profile scale.'),
  'readable-aperture':(
      {'A':'saved_checkpoint_160_face','B':'more_open_gaze_with_preserved_outer_corners','C':'readable_aperture_and_supported_lower_eyelid'},
      [('face_front','lookdev'),('face_three_quarter','lookdev'),('eyes_front','lookdev'),('eyes_other_three_quarter','clay'),('eyes_skimming_profile','clay')],
      'Judge whether the lids and canthi visibly wrap the convex globes instead of clipping or masking the eyes in clay. Prefer a more readable aperture only if the gaze stays natural, the far amber iris remains visible, and the lower rim has a real transition into the cheek. Compare overall expression, pupil visibility, whether the outer scleral wedge has become too conspicuous, and any loss of face character. Say whether the distinction holds at full-head scale.'),
  'closed-lip-rhythm':(
      {'A':'defined_cupid_bow_and_rounded_closed_lip_curve','B':'continuous_lip_lobes_with_supported_chin_transition','C':'saved_checkpoint_160_face'},
      [('face_front','lookdev'),('face_three_quarter','lookdev'),('muzzle_front','clay'),('muzzle_three_quarter','clay'),('muzzle_profile','clay')],
      'Judge a dimensional, anatomically consistent, neutral closed mouth. Prefer clearly separate upper and lower lip volumes, a softly curved lip contact line, a believable Cupid bow and a graceful corner as it turns into the cheek. Check for a local gap, lip shelf, sharp crease before the chin, or a newly posed expression. Say if the improvement survives full-head scale.'),
}
choices,view_modes,specific=configs[kind]
source=base/'production-02/checkpoints/160_face_candidate_148.blend'
source_hash=sha256(source.read_bytes()).hexdigest()
study_file=base/f'face-native-c160-{kind}-study.json'
record=json.loads(study_file.read_text())['ckpt_160']
assert record['sha256']==source_hash
options={r['label']:r for r in record['form']['variants'] if r['fixed_renders']}
assert set(options)==set(choices.values())
output=base/f'diagnostics/c160-{kind}-comparison'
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
    json.dump({'checkpoint':'ckpt_160','source_sha256':source_hash,'variants':choices,
               'comparison_images':evidence,'prompt':prompt,'diagnostic_only':True,'failure':failure,'results':reply,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},out,indent=2);out.write('\n')
if failure:raise RuntimeError(failure)
print(reply['session_id'])
