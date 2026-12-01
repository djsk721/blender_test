import json
from hashlib import sha256
from pathlib import Path
from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
study=base/'face-native-c148-lid-cheek-shoulder-study.json'
baseline_study=base/'face-native-c148-neutral-face-baselines-study.json'
row=json.loads(study.read_text())['ckpt_148']
baselines=json.loads(baseline_study.read_text())
assert baselines['ckpt_148']['sha256']==row['sha256']
labels={'A':'gentle_lower_lid_taper','B':'ckpt_148',
        'C':'soft_medial_turn_and_wide_lower_socket','D':'continuous_lower_lid_and_malar_plane'}
eligible={r['label']:r for r in row['form']['variants'] if len(r.get('fixed_renders',[]))==6}
cases={k:v for k,v in labels.items() if v in eligible or v in baselines}
assert len(cases)>2
output=base/'diagnostics/c148-lid-cheek-shoulder-comparison'
output.mkdir(exist_ok=False)
inputs={}
attachments=[]
for view,tone in (('front','material'),('three_quarter','material'),('three_quarter','clay'),('side','clay')):
    parts=[]
    for key,label in cases.items():
        label_baseline=label in baselines
        folder=(base/'diagnostics/c148-neutral-face-baselines'/label if label_baseline else
                base/'diagnostics/c148-lid-cheek-shoulder')
        stub='saved_checkpoint' if label_baseline else label
        path=folder/f'{stub}{"_material" if tone=="material" else ""}_face_{view}.png'
        path_rows=baselines[label]['form']['fixed_renders'] if label_baseline else eligible[label]['fixed_renders']
        meta=next(r for r in path_rows if Path(r['path'])==path)
        assert meta['resolution']==[480,600] and meta['mode']==('lookdev' if tone=='material' else 'clay')
        parts.append((key,path))
    name=f'{view}_{tone}'
    result=compose_sheet(parts,output/f'{name}.png',tile=460,cols=2)
    assert result is not None
    attachments.append(result)
    inputs[name]=[{'panel':key,'path':str(path.relative_to(base)),'sha256':sha256(path.read_bytes()).hexdigest()} for key,path in parts]
reference=Path('references/zelda/zelda_face_hair.png').resolve()
attachments.append(reference)
prompt=f"""Compare {len(cases)} labeled options {', '.join(cases)} for the same adult male fantasy adventurer Tarin Vey. Inspect the Blender contact sheets, where all panels use the same camera and lighting. Use the Zelda image as a benchmark for readable anatomy and lids only. Rank the options by the visible continuity from lower lid into cheek, taper of the lower inner and outer corners, visible amber iris in both eyes, and whether both lids visibly wrap the globe in three-quarter clay. Penalize a raised inner wound, loose scleral edge or a lower contour disappearing into the cheek. Assess only differences you can see. Preserve the original warm face, broad nose and square jaw. Cite the labeled views. This is a comparative diagnostic, without any production pass decision. Return one JSON object with preferred_candidate, second_choice, specific_rank_reasons, strongest_remaining_defect, what_to_change_in_blender."""
model='openai/gpt-6.2-sol'
answer=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title='Tarin Vey lower orbital cheek comparison')
failure=response_failure(answer,model)
with (output/'comparative-lid-cheek-shoulder-receipt.json').open('x') as handle:
    json.dump({'roles':'independent diagnostic comparison only','provider':answer,'failure':failure,'variants':cases,
               'source_renders':inputs,'prompt':prompt,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},handle,indent=2)
    handle.write('\n')
if failure:raise RuntimeError(failure)
print(answer['session_id'])
