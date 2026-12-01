from hashlib import sha256
import json
from pathlib import Path
from sys import argv

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
kind=argv[1]
if kind=='connected-lids':
    choices={'A':'wrapped_lower_lid_and_tapered_corners','B':'original',
             'C':'subtle_lid_to_cheek_continuity','D':'higher_lower_lid_with_shallow_return'}
    views=[('eyes_front_detail','lookdev'),('eyes_left_front_detail','lookdev'),
           ('eyes_left_front_detail','clay'),('eyes_profile_detail','clay')]
    source=json.loads((base/'face-native-c154-orbital-closeup-study.json').read_text())['ckpt_154']
    baseline=source['form']['fixed_renders']
    prompt="""Compare these matched real Blender close-ups of Tarin Vey, the same original young adult fantasy adventurer in all panels. Judge whether the lower lid wraps the globe and follows a coherent contour into both corner junctions and the cheek. Check the side view for a shelf or protruding bead, the near and far iris visibility and the neutral-alert expression. Rank all visible variants, and say if the best is a meaningful improvement over the others. A shadow is not proof of a physical gap. The reference is only a quality benchmark for stylized eyelid anatomy. Cite views and panel letters. Diagnostic only. Return JSON with preferred_candidate, second_choice, meaningfully_improved, evidence and remaining_defect."""
elif kind=='mouth-corner-fit':
    choices={'A':'rounded_left_commissure_and_closed_seam','B':'saved_mouth_corner','C':'integrated_commissure_with_neutral_expression'}
    views=[('muzzle_front','lookdev'),('muzzle_three_quarter','clay'),
           ('muzzle_three_quarter','lookdev'),('muzzle_profile','clay')]
    baseline=[]
    prompt="""Compare the mouth corners of the same original young adult adventurer in the matched real Blender renders. B is the saved version. Determine if A or C reduces the small dark-looking pinch at the image-left mouth corner in three-quarter without changing the original closed, neutral expression or losing the natural turn of both lips into the cheek. The material and clay options can show a deeper or lighter shadow, but do not infer a physical hole from darkness. Note whether there is a meaningful useful-scale improvement. Use the separate image only for quality of stylized mouth anatomy. Cite the actual labeled views. Return one diagnostic JSON object with preferred_candidate, second_choice, meaningfully_improved, evidence and remaining_defect."""
else:
    raise ValueError(kind)
path=base/f'face-native-c154-{kind}-study.json'
record=json.loads(path.read_text())['ckpt_154']
if baseline:assert record['sha256']==source['sha256']
options={r['label']:r['detail_renders'] for r in record['form']['variants'] if r.get('detail_renders')}
labels={k:v for k,v in choices.items() if v in options or v=='original'}
assert len(labels)>1
output=base/f'diagnostics/c154-{kind}-comparison'
output.mkdir(exist_ok=False)
evidence={}
attachments=[]
for view,tone in views:
    panels=[]
    for k,n in labels.items():
        rows=baseline if n=='original' else options[n]
        record_view=next(v for v in rows if v['view']==view and v['mode']==tone)
        assert record_view['resolution']==[768,672]
        panels.append((k,Path(record_view['path'])))
    name=f'{view}_{tone}'
    sheet=compose_sheet(panels,output/f'{name}.png',tile=440,cols=2)
    assert sheet is not None
    attachments.append(sheet)
    evidence[name]=[{'panel':k,'source':str(p.relative_to(base)),'sha256':sha256(p.read_bytes()).hexdigest()} for k,p in panels]
reference=Path('references/zelda/zelda_face_hair.png').resolve()
attachments.append(reference)
model='openai/gpt-6.2-sol'
reply=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title=f'Tarin Vey {kind} shape comparison')
problem=response_failure(reply,model)
with (output/'independent-comparison.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_154','source_sha256':record['sha256'],'variants':labels,
               'comparison_images':evidence,'prompt':prompt,'diagnostic_only':True,'failure':problem,'results':reply,
               'submitted_images':{a.name:sha256(a.read_bytes()).hexdigest() for a in attachments}},f,indent=2)
    f.write('\n')
if problem:
    raise RuntimeError(problem)
print(reply['session_id'])
