from hashlib import sha256
import json
from pathlib import Path
from sys import argv

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
kind='orbit-fold'
choices={'A':'resculpted_exterior_orbital_junction','B':'saved_checkpoint_165_face','C':'relaxed_exterior_orbital_folds'}
view_modes=[('face_front','lookdev'),('face_side','clay'),('face_three_quarter','lookdev'),
            ('face_three_quarter','clay'),('eyes_three_quarter','clay'),('eyes_far_quarter','clay'),('nose_profile','clay'),('nose_opposite_profile','clay')]
specific=('Identify whether any panel resolves shallow crease or pinhole defects outside the orbital aperture. '
          'In the high resolution views compare the faint slit on the nose-side of the near eye, the tiny mark just outside the outer canthus, '
          'and the short under-eye line in profile on both sides. Check that lid wrapping, gaze, eye opening, nose, brow scar, and cheek volume remain consistent. '
          'The winner needs a visible improvement and no visible new surface defect. Leave preference null for a tie. '
          'Report if the larger eyelid wrapping issue remains even after small exterior marks are removed.')
source=base/'production-02/checkpoints/165_face_candidate_153.blend'
source_hash=sha256(source.read_bytes()).hexdigest()
study_file=base/f'face-native-c165-{kind}-study.json'
record=json.loads(study_file.read_text())['ckpt_165']
assert record['sha256']==source_hash
options={r['label']:r for r in record['form']['variants'] if r.get('fixed_renders')}
choices={k:v for k,v in choices.items() if v in options}
assert 'B' in choices and len(choices)>=2
output=base/f'diagnostics/c165-{kind}-comparison'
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
    json.dump({'checkpoint':'ckpt_165','source_sha256':source_hash,'variants':choices,
               'comparison_images':evidence,'prompt':prompt,'diagnostic_only':True,'failure':failure,'results':reply,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},out,indent=2);out.write('\n')
if failure:raise RuntimeError(failure)
print(reply['session_id'])
