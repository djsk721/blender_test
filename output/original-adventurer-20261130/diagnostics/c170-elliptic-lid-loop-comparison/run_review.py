from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
source=base/'production-02/checkpoints/170_face_candidate_158.blend'
source_hash=sha256(source.read_bytes()).hexdigest()
studies={name:json.loads((base/f'face-native-c170-{name}-study.json').read_text())['ckpt_170']
         for name in ('elliptic-lid-transferred-shapes','elliptic-lid-matched-baseline')}
assert all(d['sha256']==source_hash for d in studies.values())
options={r['label']:r['renders'] for r in studies['elliptic-lid-transferred-shapes']['form']['variants'] if r['technical_pass']}
options['saved_checkpoint_170_face']=studies['elliptic-lid-matched-baseline']['form']['renders']
choices={'A':'interpolated_additional_lid_loop','B':'rounded_supported_additional_lid_loop','C':'saved_checkpoint_170_face'}
views=('face_front','face_three_quarter','face_side','eyes_three_quarter','eyes_far_quarter')
comparison=base/'diagnostics/c170-elliptic-lid-loop-comparison'
attachments=[]
evidence={}
for view in views:
    panels=[]
    for key,label in choices.items():
        info=next(r for r in options[label] if r['view']==view and r['mode']=='clay')
        rendered=Path(info['path'])
        assert rendered.stat().st_size==info['bytes']
        panels.append((key,rendered))
    sheet=compose_sheet(panels,comparison/f'{view}.png',tile=600,cols=len(choices))
    assert sheet is not None
    attachments.append(sheet)
    evidence[view]=[{'panel':k,'source':str(p.relative_to(base)),'sha256':sha256(p.read_bytes()).hexdigest()} for k,p in panels]
attachments.append(Path('references/zelda/zelda_face_hair.png').resolve())
prompt=('Blindly compare these matched clay Blender renders of one original stylized young male fantasy adventurer. '
        'The last image is a visual-quality benchmark only. Assess the continuity and rounded flesh volume of the near and far lower rims, '
        'the readability of both eye corners, any banding or ridge against the cheek, gaze balance, and the unchanged mouth and profile. '
        'Compare at fixed head scale as well as both close angles. A meaningful improvement must be repeatable across matched angles and must '
        'avoid making the lid look like a strip or a cut. Look for readable form, not an inferred Blender technique. A tie is acceptable. '
        'Return JSON fields preferred_candidate, second_choice, visibly_meaningful_difference, evidence_by_view, remaining_defect.')
model='openai/gpt-6.2-sol'
reply=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title='Tarin Vey rounded lower eyelid topology comparison')
failure=response_failure(reply,model)
with (comparison/'independent-comparison.json').open('x') as out:
    json.dump({'checkpoint':'ckpt_170','source_sha256':source_hash,'variants':choices,'comparison_images':evidence,'prompt':prompt,
               'diagnostic_only':True,'failure':failure,'results':reply,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},out,indent=2)
    out.write('\n')
if failure:
    raise RuntimeError(failure)
print(reply['session_id'])
