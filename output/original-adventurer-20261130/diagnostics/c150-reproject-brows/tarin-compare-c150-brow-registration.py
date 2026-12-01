from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
data=json.loads((base/'face-native-c150-reproject-brows-study.json').read_text())['ckpt_150']
scenes=data['form']['renders']
out=base/'diagnostics/c150-reproject-brows/comparison'
out.mkdir(exist_ok=False)
files={}
attachments=[]
labels={'A':'brow_projection_registered_to_saved_face','B':'source_brow_projection'}
for view in ['brows_front_detail','brows_left_front_detail','brows_right_front_detail']:
    paths=[(key,Path(next(v for v in scenes[label] if v['view']==view)['path'])) for key,label in labels.items()]
    captures=compose_sheet(paths,out/f'{view}.png',tile=490,cols=2)
    assert captures is not None
    files[view]=[{ 'panel':key,'path':str(p.relative_to(base)),'sha256':sha256(p.read_bytes()).hexdigest()} for key,p in paths]
    attachments.append(captures)
prompt="""Compare panels A and B of the same original adult male fantasy adventurer. These actual Blender look-development closeups show two versions of brow appearance over the same intended face. Rank the clarity of the brow contours, whether the brows stay on the intended anatomical arch, whether the pale cut through the character's right brow looks integrated or like a second independent mark, and whether the look is cleaner without losing the neutral-alert expression. Cite front and both oblique views and mention a meaningful difference only if visible. Do not make claims about underlying geometry or material implementation. This is a diagnostic comparison only. Return JSON with preferred_candidate, meaningfully_improved, evidence, remaining_defects."""
model='openai/gpt-6.2-sol'
reply=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title='Tarin Vey matched brow registration')
failure=response_failure(reply,model)
with (out/'independent-brow-comparison.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_150','source_sha256':data['sha256'],'comparison_images':files,'variants':labels,'diagnostic_only':True,
               'provider':reply,'failure':failure,'prompt':prompt,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},f,indent=2)
    f.write('\n')
if failure:raise RuntimeError(failure)
print(reply['session_id'])
