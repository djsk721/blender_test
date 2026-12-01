from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
source=base/'production-02/checkpoints/171_face_candidate_159.blend'
source_sha=sha256(source.read_bytes()).hexdigest()
study=base/'face-native-c171-profile-transitions-on-two-cages-study.json'
record=json.loads(study.read_text())['ckpt_171']
assert record['sha256']==source_sha
form=record['form']
choices={'A':'profile_refined_nose_cage','B':'saved_c171','C':'profile_native_cage'}
options={'saved_c171':form['baseline_renders']}
options.update({row['label']:row['renders'] for row in form['variants'] if row.get('technical_pass') and row.get('renders')})
choices={panel:mode for panel,mode in choices.items() if mode in options}
assert len(choices)>=2
out=base/'diagnostics/c171-profile-transitions-on-two-cages-comparison'
attachments=[]
images={}
views=('face_front','face_side','face_three_quarter','nose_profile','nose_left_quarter','nose_right_quarter',
       'muzzle_front','muzzle_profile','muzzle_quarter')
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
prompt=('Blindly compare these genuine matched Blender renders of an original fantasy adventurer. '
        'The last image is a visual quality benchmark only. Look for smoother but still defined connected forms where the nose tip turns into its underside '
        'and where the lower lip slopes into the broad chin. Consider the broad established nose width, sharp breaks, overly rounded contour, stacked lips, '
        'neutral expression and any new ledge. Check actual side and both close quarter views, then confirm if the result matters at whole-head scale. '
        'Do not infer tool choice or polygon count. A tie is acceptable. Return JSON with preferred_candidate, second_choice, '
        'visibly_meaningful_difference, evidence_by_view, and remaining_defect.')
model='openai/gpt-6.2-sol'
response=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=300,title='Tarin Vey matched nose and lip-to-chin profile comparison')
failure=response_failure(response,model)
with (out/'independent-comparison.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_171','source_sha256':source_sha,'diagnostic_only':True,'variants':choices,'failure':failure,
               'prompt':prompt,'results':response,'comparison_images':images,
               'submitted_images':{a.name:sha256(a.read_bytes()).hexdigest() for a in attachments}},f,indent=2)
    f.write('\n')
if failure:
    raise RuntimeError(failure)
print(response['session_id'])
