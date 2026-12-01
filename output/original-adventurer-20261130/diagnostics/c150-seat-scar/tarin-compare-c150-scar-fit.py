from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
data=json.loads((base/'face-native-c150-seat-scar-study.json').read_text())['ckpt_150']
scenes={v['label']:v['fixed_renders'] for v in data['form']['trials']}
out=base/'diagnostics/c150-seat-scar/comparison'
out.mkdir(exist_ok=False)
files={}
attachments=[]
labels={'A':'subtle_pale_scar_seated_in_brow_gap','B':'scar_after_brow_uv_only','C':'short_healed_brow_scar_with_fitted_ends'}
for view in ['brows_front_detail','brows_left_front_detail','brows_right_front_detail']:
    paths=[(key,Path(next(v for v in scenes[label] if v['view']==view)['path'])) for key,label in labels.items()]
    captures=compose_sheet(paths,out/f'{view}.png',tile=390,cols=3)
    assert captures is not None
    files[view]=[{ 'panel':key,'path':str(p.relative_to(base)),'sha256':sha256(p.read_bytes()).hexdigest()} for key,p in paths]
    attachments.append(captures)
prompt="""Compare panels A, B, and C of the same original adult male fantasy adventurer. Rank the small pale slash intended to mark a healed cut through the character's right brow. Check whether it reads as one real mark where it interrupts the brow, whether it appears raised or stuck over the skin, whether the shape stays small and clear in front and both obliques, and whether the neutral alert expression is preserved. Say when differences are too small. Cite the exact view names. This is diagnostic only, without a production acceptance score. Return JSON with preferred_candidate, meaningfully_improved, evidence and remaining_defects."""
model='openai/gpt-6.2-sol'
reply=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title='Tarin Vey healed brow scar registration')
failure=response_failure(reply,model)
with (out/'independent-scar-comparison.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_150','source_sha256':data['sha256'],'comparison_images':files,'variants':labels,'diagnostic_only':True,
               'provider':reply,'failure':failure,'prompt':prompt,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},f,indent=2)
    f.write('\n')
if failure:raise RuntimeError(failure)
print(reply['session_id'])
