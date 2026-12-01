from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
record=json.loads((base/'face-native-c159-optics-specular-study.json').read_text())['ckpt_159']
choices={'A':'muted_ivory_softer_catchlight','B':'original_amber_enamel','C':'muted_ivory_existing_catchlight'}
rows={trial['variant']:trial['renders'] for trial in record['form']['trials']}
out=base/'diagnostics/c159-optics-specular-comparison'
out.mkdir(exist_ok=True)
files=[]
render_hashes={}
for view in ('eyelids_front','eyelids_three_quarter','face_three_quarter'):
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
prompt="""Compare three Blender eye materials on the same original young adult fantasy adventurer. The geometry, view and lighting are identical. Rank which best softens the bright triangular scleral wedge and glassy catchlight without muddying the iris, suppressing the far eye, or making the glance read unfocused. Use both close crops and the full oblique face. State if any visible eyelid shape defect is shared despite changes in texture or highlights. Diagnostic only. Return JSON with preferred_candidate, second_choice, visibly_meaningful_difference, evidence_by_view, and remaining_defect."""
reply=invoke_opencode_gpt(model,prompt,files=files,timeout_sec=360,title='Tarin Vey packed ivory texture and catchlight comparison')
problem=response_failure(reply,model)
with (out/'independent-comparison.json').open('x') as f:
    json.dump({'source_ckpt':'ckpt_159','source_sha256':record['sha256'],'diagnostic_only':True,'variants':choices,
               'render_hashes':render_hashes,'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in files},
               'prompt':prompt,'failure':problem,'results':reply},f,indent=2);f.write('\n')
if problem:raise RuntimeError(problem)
print(reply['session_id'])
