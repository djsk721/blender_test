from hashlib import sha256
import json
from pathlib import Path
from sys import argv

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
kind='c173-orbital-junction-supported'
choices={'A':'orbital_junction_surface_fit','B':'saved_c173','C':'orbital_junction_surface_fit_moderate','D':'orbital_junction_and_closed_profile'}
view_modes=[('face_front','lookdev'),('face_side','clay'),('face_three_quarter','lookdev'),('face_three_quarter','clay'),
            ('eyes_three_quarter','clay'),('eyes_far_quarter','clay'),('nose_profile','clay'),('cheek_far_quarter','clay'),('muzzle_profile','clay'),('muzzle_three_quarter','clay')]
specific=('Compare the unintentional short orbital seam marks in both close clay angles and in the full-head portraits. '
          'Preserve a visible intentional short right brow scar. Look at the small short forehead and outside cheek marks in one close '
          'quarter and the mark just to the side of the nose below the near eye and outer corner in the other. '
          'Judge whether the surrounding surfaces still read as connected orbital-to-cheek anatomy and keep the lower rim, upper hood, gaze, nose and brow. '
          'A new hollow or groove is a regression. Compare the distinction between the lip and chin and preserve the neutral expression. Choose a candidate only if the overall gain is real. State separately whether any gain is visible '
          'at full head scale. Do not infer mesh or tool properties from shading. A tie is acceptable.')
source=base/'production-02/checkpoints/173_face_candidate_161.blend'
source_hash=sha256(source.read_bytes()).hexdigest()
study_file=base/'face-native-c173-orbital-junction-supported-study.json'
record=json.loads(study_file.read_text())['ckpt_173']
assert record['sha256']==source_hash
options={r['label']:r for r in record['form']['variants'] if r.get('fixed_renders')}
choices={k:v for k,v in choices.items() if v in options}
assert 'B' in choices and len(choices)>=2
output=base/f'diagnostics/{kind}-comparison'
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
    json.dump({'checkpoint':'ckpt_173','source_sha256':source_hash,'variants':choices,
               'comparison_images':evidence,'prompt':prompt,'diagnostic_only':True,'failure':failure,'results':reply,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},out,indent=2);out.write('\n')
if failure:raise RuntimeError(failure)
print(reply['session_id'])
