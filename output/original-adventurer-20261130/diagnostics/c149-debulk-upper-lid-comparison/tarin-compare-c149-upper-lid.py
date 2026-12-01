from hashlib import sha256
import json
from pathlib import Path
from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
trial=base/'diagnostics/c149-debulk-upper-lid'
baseline=base/'diagnostics/c149-orbital-closeup/ckpt_149'
study=json.loads((base/'face-native-c149-debulk-upper-lid-study.json').read_text())['ckpt_149']
control=json.loads((base/'face-native-c149-orbital-closeup-study.json').read_text())['ckpt_149']
assert study['sha256']==control['sha256']
available={v['label']:v for v in study['form']['variants'] if len(v.get('detail_renders',[]))==8}
labels={'A':'lighter_upper_rim','B':'quieter_upper_rim_and_lower_skin','C':'baseline','D':'upper_tissue_with_clear_held_crease'}
cases={k:v for k,v in labels.items() if v=='baseline' or v in available}
assert len(cases)>2
output=base/'diagnostics/c149-debulk-upper-lid-comparison'
output.mkdir(exist_ok=False)
inputs={}
attachments=[]
for view,tone in (('eyes_front_detail','clay'),('eyes_left_front_detail','clay'),
                  ('eyes_profile_detail','clay'),('eyes_left_front_detail','lookdev')):
    parts=[]
    for key,label in cases.items():
        if label=='baseline':
            path=baseline/f'orbital_{"material" if tone=="lookdev" else "clay"}_{view}.png'
            rows=control['form']['fixed_renders']
        else:
            path=trial/f'{label}_orbital_{tone}_{view}.png'
            rows=available[label]['detail_renders']
        match=next(x for x in rows if Path(x['path'])==path)
        assert match['mode']==tone and match['resolution']==[768,672]
        parts.append((key,path))
    name=f'{view}_{tone}'
    result=compose_sheet(parts,output/f'{name}.png',tile=430,cols=2)
    assert result is not None
    attachments.append(result)
    inputs[name]=[{'panel':k,'path':str(p.relative_to(base)),'sha256':sha256(p.read_bytes()).hexdigest()} for k,p in parts]
reference=Path('references/zelda/zelda_face_hair.png').resolve()
attachments.append(reference)
prompt=f"""Rank options {', '.join(cases)} for the eyelid geometry of the same original adult male fantasy adventurer, Tarin Vey, in matched Blender closeups. Use the Zelda image for quality of distinct stylized eyelid contours only. The actual decision is whether the upper lid looks like a broad continuous shelf over the eye versus skin that turns smoothly around it. Compare the softer crease, the skin-side convexity and the aperture edge. Verify whether the near lid loses structural definition, whether the far eye keeps its iris and enough sclera in material, and if the lower rim becomes a heavy border. Call out a tie if a meaningful difference is doubtful. Do not infer physical clearance or a hidden mesh defect. This is diagnostic selection only, with no production acceptance decision. Return a JSON object with preferred_candidate, second_choice, view_evidence, meaningfully_improved, strongest_remaining_visible_defect and proposed_local_edit."""
model='openai/gpt-6.2-sol'
reply=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title='Tarin Vey matched upper eyelid comparison')
failure=response_failure(reply,model)
with (output/'independent-upper-lid-comparison.json').open('x') as handle:
    json.dump({'checkpoint':'ckpt_149','model_role':'independent diagnostic comparison only','variants':cases,
          'source_renders':inputs,'prompt':prompt,'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments},
          'provider':reply,'failure':failure},handle,indent=2)
    handle.write('\n')
if failure:raise RuntimeError(failure)
print(reply['session_id'])
