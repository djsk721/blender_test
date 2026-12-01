import json
from hashlib import sha256
from pathlib import Path
from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
study=base/'face-native-c148-profile-and-corners-closed-mouth-study.json'
baseline_study=base/'face-native-c148-neutral-face-baselines-study.json'
row=json.loads(study.read_text())['ckpt_148']
baselines=json.loads(baseline_study.read_text())
assert baselines['ckpt_148']['sha256']==row['sha256']
labels={'A':'calm_corners_and_continuous_bridge','B':'restrained_corner_turn_with_full_facial_planes',
        'C':'ckpt_134','D':'stronger_canthus_and_guarded_nasal_profile','E':'ckpt_148'}
eligible={r['label']:r for r in row['form']['variants'] if len(r.get('fixed_renders',[]))==6}
cases={k:v for k,v in labels.items() if v in eligible or v in baselines}
assert len(cases)>2
output=base/'diagnostics/c148-profile-and-corners-comparison'
output.mkdir(exist_ok=False)
inputs={}
attachments=[]
for view,tone in (('front','material'),('three_quarter','material'),('three_quarter','clay'),('side','clay')):
    parts=[]
    for key,label in cases.items():
        label_baseline=label in baselines
        folder=(base/'diagnostics/c148-neutral-face-baselines'/label if label_baseline else
                base/'diagnostics/c148-profile-and-corners-closed-mouth')
        stub='saved_checkpoint' if label_baseline else label
        path=folder/f'{stub}{"_material" if tone=="material" else ""}_face_{view}.png'
        path_rows=baselines[label]['form']['fixed_renders'] if label_baseline else eligible[label]['fixed_renders']
        meta=next(r for r in path_rows if Path(r['path'])==path)
        assert meta['resolution']==[480,600] and meta['mode']==('lookdev' if tone=='material' else 'clay')
        parts.append((key,path))
    name=f'{view}_{tone}'
    result=compose_sheet(parts,output/f'{name}.png',tile=390,cols=3)
    assert result is not None
    attachments.append(result)
    inputs[name]=[{'panel':key,'path':str(path.relative_to(base)),'sha256':sha256(path.read_bytes()).hexdigest()} for key,path in parts]
reference=Path('references/zelda/zelda_face_hair.png').resolve()
attachments.append(reference)
prompt=f"""Compare the {len(cases)} labeled versions {', '.join(cases)} of the same original adult male fantasy adventurer Tarin Vey. These are actual Blender renders. Each grid uses the same diagnostic camera, lighting and render mode. Use the included Zelda image for the execution quality of stylized anatomy only. Give the ranking in order of advancing this original design as a young neutral-alert male adventurer with broad nose and shallow bridge bump, amber irises, tapered square jaw and rounded human ears. Both lids need an integrated wrap with tapered corners. Distinguish lower lid, cheek, muzzle and chin, checking the nose shape in the side clay. Note when tightening the eye corners hurts the far-eye visibility. Cite labels and exact views. Identify any visually meaningful candidate improvement that can guide production selection. Do not assume any measurements, code or techniques. This is diagnostic selection only. Return one JSON object with preferred_candidate, second_choice, specific_rank_reasons, strongest_remaining_defect, what_to_change_in_blender."""
model='openai/gpt-6.2-sol'
answer=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title='Tarin Vey face profile and eye corners comparison')
failure=response_failure(answer,model)
with (output/'comparative-profile-and-corners-receipt.json').open('x') as handle:
    json.dump({'roles':'independent diagnostic comparison only','provider':answer,'failure':failure,'variants':cases,
               'source_renders':inputs,'prompt':prompt,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},handle,indent=2)
    handle.write('\n')
if failure:raise RuntimeError(failure)
print(answer['session_id'])
