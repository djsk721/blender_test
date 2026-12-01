import json
from hashlib import sha256
from pathlib import Path
from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
output=base/'diagnostics/c147-stable-lid-roll-matched-comparison'
output.mkdir(exist_ok=False)
variants=base/'diagnostics/c147-stable-lid-roll'
baseline=base/'diagnostics/c147-stable-lid-roll-matched-baseline'
cases={'A':'limited_tarsal_curve_and_full_midface','B':'firm_upper_edge_with_continuous_midface','C':'baseline','D':'defined_tarsal_curve_and_lower_roll'}
inputs={}
attachments=[]
for view,tone in (('front','material'),('three_quarter','material'),('three_quarter','clay'),('side','clay')):
    rows=[]
    for letter,label in cases.items():
        if label=='baseline':
            path=baseline/f'unchanged_checkpoint_147{"_material" if tone=="material" else ""}_face_{view}.png'
        else:
            path=variants/f'{label}{"_material" if tone=="material" else ""}_face_{view}.png'
        assert path.is_file(),path
        rows.append((letter,path))
    name=f'{view}_{tone}'
    result=compose_sheet(rows,output/f'{name}.png',tile=470,cols=2)
    assert result is not None
    attachments.append(result)
    inputs[name]=[{'panel':letter,'path':str(path.relative_to(base)),'sha256':sha256(path.read_bytes()).hexdigest()} for letter,path in rows]
reference=Path('references/zelda/zelda_face_hair.png').resolve()
attachments.append(reference)
prompt="""Compare four versions A through D of the same original adult male fantasy adventurer Tarin Vey. Each grid uses the same Blender camera and lighting. Use the separate Zelda image as a benchmark for readable stylized anatomy and eye construction only. Do not reward resemblance. Select the version with the clearest actual curved upper and lower lid contact around the globes, realistic corners and most readable stylized facial profile. Examine whether the added roll casts a useful visual boundary or looks heavy, whether the eyes are over-open, and whether the side projection of nose, lid, lips and chin reads naturally. Preserve neutral alert attitude, eyes in natural scale, broad nose and square chin. Cite labels, view names and observable differences. This is diagnostic selection, with no production acceptance decision and no code. Return one JSON object with preferred_candidate, second_choice, specific_rank_reasons, close_ties, strongest_remaining_defect, what_to_change_in_blender."""
model='openai/gpt-6.2-sol'
answer=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title='Tarin Vey eyelid and midface comparison')
failure=response_failure(answer,model)
with (output/'comparative-lid-roll-receipt.json').open('x') as handle:
    json.dump({'roles':'independent diagnostic comparison only','provider':answer,'failure':failure,'variants':cases,
               'source_renders':inputs,'prompt':prompt,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},handle,indent=2)
    handle.write('\n')
if failure:raise RuntimeError(failure)
print(answer['session_id'])
