from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
source=base/'production-02/checkpoints/171_face_candidate_159.blend'
source_sha=sha256(source.read_bytes()).hexdigest()
study=base/'face-native-c171-nasal-patch-support-verified-study.json'
record=json.loads(study.read_text())['ckpt_171']
assert record['sha256']==source_sha
form=record['form']
choices={'A':'saved_c171','B':'curvature_supported_refinement','C':'piecewise_exact_support'}
options={'saved_c171':form['baseline_renders']}
options.update({row['mode']:row['renders'] for row in form['variants'] if row.get('technical_pass') and row.get('renders')})
choices={panel:mode for panel,mode in choices.items() if mode in options}
assert len(choices)>=2
out=base/'diagnostics/c171-nasal-patch-support-verified-comparison'
attachments=[]
images={}
views=('face_front','face_side','face_three_quarter','nose_profile','nose_left_quarter','nose_right_quarter')
for view in views:
    selections=[]
    for panel,mode in choices.items():
        entry=next(r for r in options[mode] if r['view']==view and r['mode']=='clay')
        path=Path(entry['path'])
        assert path.stat().st_size==entry['bytes']
        selections.append((panel,path))
    sheet=compose_sheet(selections,out/f'{view}.png',tile=600,cols=len(choices))
    assert sheet is not None
    attachments.append(sheet)
    images[view]=[{'panel':panel,'source':str(path.relative_to(base)),'sha256':sha256(path.read_bytes()).hexdigest()}
                 for panel,path in selections]
attachments.append(Path('references/zelda/zelda_face_hair.png').resolve())
prompt=('Blindly compare the local nose form in these genuine fixed clay Blender renders of one original young male character. '
        'The final image is only a quality benchmark for deliberate stylized form transitions. '
        'Compare the shape of the same broad nose tip and its connection into wings and bridge. Does one nose show visibly softer '
        'facets, an unchanged natural broad underside, and no new pinch, notch or hollow? Compare both close quarters and the matched full-head profile. '
        'Do not infer polygon count or a tool change. A tie is acceptable. Return strict JSON with preferred_candidate, '
        'second_choice, visibly_meaningful_difference, evidence_by_view, and remaining_defect.')
model='openai/gpt-6.2-sol'
response=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=300,title='Tarin Vey matching local nose support visual comparison')
failure=response_failure(response,model)
with (out/'independent-comparison.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_171','source_sha256':source_sha,'diagnostic_only':True,'variants':choices,'failure':failure,
               'prompt':prompt,'results':response,'comparison_images':images,
               'submitted_images':{a.name:sha256(a.read_bytes()).hexdigest() for a in attachments}},f,indent=2)
    f.write('\n')
if failure:
    raise RuntimeError(failure)
print(response['session_id'])
