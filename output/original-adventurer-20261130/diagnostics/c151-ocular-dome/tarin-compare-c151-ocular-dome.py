from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
study_path=base/'face-native-c151-ocular-dome-study.json'
study=json.loads(study_path.read_text())['ckpt_151']
baseline=json.loads((base/'face-native-c151-orbital-closeup-study.json').read_text())['ckpt_151']
assert baseline['sha256']==study['sha256']
variants={r['label']:r for r in study['form']['variants'] if r['physical_scope_passed']}
labels={'A':'lightly_shallower_visible_dome','B':'profile_relieved_with_held_wet_margin',
        'C':'baseline','D':'controlled_aspheric_front'}
labels={k:s for k,s in labels.items() if s=='baseline' or s in variants}
assert len(labels)>=2
out=base/'diagnostics/c151-ocular-dome-comparison'
out.mkdir(exist_ok=False)
sources={}
attachments=[]
for view,tone in (('eyes_front_detail','lookdev'),('eyes_left_front_detail','clay'),
                  ('eyes_profile_detail','clay'),('eyes_left_front_detail','lookdev')):
    panels=[]
    for k,v in labels.items():
        views=baseline['form']['fixed_renders'] if v=='baseline' else variants[v]['detail_renders']
        frame=next(d for d in views if d['view']==view and d['mode']==tone)
        assert frame['resolution']==[768,672]
        path=Path(frame['path'])
        panels.append((k,path))
    name=f'{view}_{tone}'
    sheet=compose_sheet(panels,out/f'{name}.png',tile=455,cols=2)
    assert sheet is not None
    attachments.append(sheet)
    sources[name]=[{'label':k,'path':str(p.relative_to(base)),'sha256':sha256(p.read_bytes()).hexdigest()} for k,p in panels]
ref=Path('references/zelda/zelda_face_hair.png').resolve()
attachments.append(ref)
prompt=f"""Rank visibly different orbital shape options {', '.join(labels)} for original fantasy adventurer Tarin Vey. These are matched real Blender images. Identify which option makes the eyes look well seated and naturally rounded, without the exposed globe looking like a protruding bead in profile. In both material views check visible iris, natural gaze and whether the near white and iris look pinched or flat. Check lid wrap in clay, and do not infer physical gaps from shadows. Use Zelda only as a general quality benchmark, not as an identity or exact eye target. Cite view names and labels, and call a tie if the difference is inconclusive. Diagnostic only; do not assign acceptance. Return JSON with preferred_candidate, runner_up, meaningfully_improved, evidence, remaining_defect."""
model='openai/gpt-6.2-sol'
report=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title='Tarin Vey matched corneal projection')
failure=response_failure(report,model)
with (out/'independent-dome-comparison.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_151','source_sha256':study['sha256'],'cases':labels,'diagnostic_only':True,'provider':report,
               'failure':failure,'prompt':prompt,'comparison_images':sources,
               'submitted_images':{a.name:sha256(a.read_bytes()).hexdigest() for a in attachments}},f,indent=2)
    f.write('\n')
if failure:raise RuntimeError(failure)
print(report['session_id'])
