import json
from hashlib import sha256
from pathlib import Path
from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
output=base/'diagnostics/c143-reconstructed-aperture-comparison'
output.mkdir(exist_ok=False)
variants=base/'diagnostics/c143-reconstructed-eye-contours'
baseline=base/'production-02/candidates/face/131/renders'
cases={'A':'tilted_canthi_and_smooth_arch','B':'baseline','C':'confident_broader_almond','D':'subtle_lateral_lift_and_tissue_contact'}
inputs={}
attachments=[]
for view,tone in (('front','material'),('three_quarter','material'),('three_quarter','clay'),('side','clay')):
    rows=[]
    for letter,label in cases.items():
        if label=='baseline':
            path=baseline/(f'face_material_face_{view}.png' if tone=='material' else f'face_face_{view}.png')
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
prompt="""Compare four versions A through D of the same original adult male fantasy adventurer Tarin Vey. Each grid uses the same Blender camera and lighting. The separate Zelda image is a benchmark for readable stylized anatomy and eye construction only. Keep the man original and evaluate the visible eye geometry against his own expression and design. In material and clay, choose which pair of lids most convincingly wraps the globe, which canthi look joined, and which version reads alert and confident with a neutral mouth. Check for an over-open surprised stare and for loss of natural contact in profile. Cite comparative labels, view names and observable differences. Evaluate only the head and especially the eye openings. This is diagnostic selection, with no production acceptance decision and no code. Return one JSON object with preferred_candidate, second_choice, specific_rank_reasons, close_ties, strongest_remaining_defect and what_to_change_in_blender."""
model='openai/gpt-6.2-sol'
answer=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title='Tarin Vey eye contour comparison')
failure=response_failure(answer,model)
with (output/'comparative-eye-contour-receipt.json').open('x') as handle:
    json.dump({'roles':'independent diagnostic comparison only','provider':answer,'failure':failure,'variants':cases,
               'source_renders':inputs,'prompt':prompt,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},handle,indent=2)
    handle.write('\n')
if failure:raise RuntimeError(failure)
print(answer['session_id'])
