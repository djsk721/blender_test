from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
record=json.loads((base/'face-native-c156-scleral-tones-study.json').read_text())['ckpt_156']
choices={'A':'muted_ivory','B':'warm_umber_bounce','C':'current_packed_optic'}
rows={trial['variant']:trial['renders'] for trial in record['form']['trials']}
out=base/'diagnostics/c156-scleral-tones-comparison'
out.mkdir(exist_ok=True)
files=[]
render_hashes={}
for view in ('eyes_front_detail','eyes_three_quarter_detail','face_three_quarter'):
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
prompt="""Rank three Blender eye material swatches on the same original stylized fantasy adventurer using the matched front and oblique eye close-ups and three-quarter face. All geometry is held fixed. One material is the existing version, with its label withheld. Choose the one that best reduces artificial scleral brightness and creates a settled, focused gaze while retaining both amber irises, believable white-to-iris contrast, and material clarity. Flag any beige, muddy, dark or over-glossy eye or loss of iris visibility. Say whether the difference is visually meaningful at character scale or confined to closeups. Diagnostic only. Return JSON with preferred_candidate, second_choice, visibly_meaningful_difference, evidence_by_view, and remaining_defect."""
reply=invoke_opencode_gpt(model,prompt,files=files,timeout_sec=360,title='Tarin Vey blinded eye material comparison')
problem=response_failure(reply,model)
with (out/'independent-comparison.json').open('x') as f:
    json.dump({'source_ckpt':'ckpt_156','source_sha256':record['sha256'],'diagnostic_only':True,'variants':choices,
               'render_hashes':render_hashes,'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in files},
               'prompt':prompt,'failure':problem,'results':reply},f,indent=2);f.write('\n')
if problem:raise RuntimeError(problem)
print(reply['session_id'])
