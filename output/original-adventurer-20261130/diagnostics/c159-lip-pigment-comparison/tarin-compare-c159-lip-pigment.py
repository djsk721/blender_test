from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
record=json.loads((base/'face-native-c159-lip-pigment-study.json').read_text())['ckpt_159']
choices={'A':'defined_warm_vermilion_with_soft_border','B':'saved_skin_color','C':'understated_warm_vermilion'}
rows={trial['variant']:trial['renders'] for trial in record['form']['trials']}
out=base/'diagnostics/c159-lip-pigment-comparison'
out.mkdir(exist_ok=True)
files=[]
render_hashes={}
for view in ('muzzle_front','muzzle_three_quarter','face_three_quarter'):
    panels=[]
    for k,variant in choices.items():
        f=next(v for v in rows[variant] if v['view']==view)
        assert f['mode']=='lookdev'
        panels.append((k,Path(f['path'])))
    sheet=compose_sheet(panels,out/f'{view}.png',tile=600,cols=3)
    assert sheet is not None
    files.append(sheet)
    render_hashes[view]={k:sha256(p.read_bytes()).hexdigest() for k,p in panels}
model='openai/gpt-6.2-sol'
prompt="""Compare three native Blender pigment swatches on fixed facial geometry for a young adult male original fantasy adventurer with warm umber skin. Pick the most natural separation of the upper and lower lip from the surrounding face and the most believable closed mouth corners. Check for unintended lipstick, harsh perimeter, oversaturated or muddy lips, banding from the mesh, and whether enough definition survives at full portrait scale. Mention which geometric lip issue persists across all variants. Diagnostic only. Return JSON with preferred_candidate, second_choice, visibly_meaningful_difference, evidence_by_view, and remaining_defect."""
reply=invoke_opencode_gpt(model,prompt,files=files,timeout_sec=360,title='Tarin Vey restrained sculpted lip pigment comparison')
problem=response_failure(reply,model)
with (out/'independent-comparison.json').open('x') as f:
    json.dump({'source_ckpt':'ckpt_159','source_sha256':record['sha256'],'diagnostic_only':True,'variants':choices,
               'render_hashes':render_hashes,'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in files},
               'prompt':prompt,'failure':problem,'results':reply},f,indent=2);f.write('\n')
if problem:raise RuntimeError(problem)
print(reply['session_id'])
