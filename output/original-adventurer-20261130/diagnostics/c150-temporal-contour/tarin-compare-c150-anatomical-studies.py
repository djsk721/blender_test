from hashlib import sha256
import json
from pathlib import Path
import sys

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
mode=sys.argv[1]
if mode in ('lower-canthus','medial-taper','temporal-contour'):
    labels={
        'A':'connected_medial_corner_and_lower_rim',
        'B':'supported_lower_lid_with_held_opening',
        'C':'baseline',
        'D':'defined_corner_and_tapered_sclera',
    } if mode=='lower-canthus' else {
        'A':'shaped_temporal_junction_and_mild_inner_return',
        'B':'long_outer_turn_and_relaxed_nose_side_canthal_fold',
        'C':'baseline',
        'D':'tapered_temporal_corner_original_inner_lid',
    } if mode=='temporal-contour' else {
        'A':'baseline',
        'B':'direct_medial_taper_and_quiet_lower_shelf',
        'C':'subtle_medial_taper_with_held_tearline',
        'D':'clean_lower_inner_lid_into_cheek',
    }
    final_views=(
        ('eyes_front_detail','clay'),
        ('eyes_left_front_detail','clay'),
        ('eyes_profile_detail','clay'),
        ('eyes_left_front_detail','lookdev'),
    )
    baseline_input='orbital-closeup'
    baseline_owner='orbital-closeup'
    compare_resolution=[768,672]
    variant_views='detail_renders'
    prompt="""Compare actual matched Blender close-ups of the same original male fantasy adventurer Tarin Vey. Rank eyelid-to-globe wrap, the clean turn into the lower cheek, the inner and outer corner junctions, iris visibility and neutral alert expression. Check whether the lower shelf looks like a continuous strip or the near medial end is too rounded. Look particularly at the two visible iris silhouettes in material, and the profile upper and lower edges. Call a tie if differences are not clearly visible, and say whether the preferred variant is a meaningful improvement. Use Zelda only for quality of stylized facial anatomy, not as an identity to match. Do not infer physical gaps from cast shadows. Cite view names and labels. Diagnostic selection only. Return JSON with preferred_candidate, second_choice, meaningfully_improved, view_evidence, remaining_defect and proposed_blender_edit."""
elif mode=='lower-face-planes':
    labels={
        'A':'stronger_malar_break_and_softened_lip_profile',
        'B':'baseline',
        'C':'clear_lip_planes_and_muzzle_transition',
        'D':'broader_cheek_plane_and_quiet_bridge',
    }
    final_views=(('face_front','lookdev'),('face_three_quarter','clay'),
                 ('face_three_quarter','lookdev'),('face_side','clay'))
    baseline_input='neutral-face-baseline'
    baseline_owner='neutral-face-baseline'
    compare_resolution=[480,600]
    variant_views='fixed_renders'
    prompt="""Compare actual matched Blender renders of the same original male fantasy adventurer Tarin Vey. Rank them for a cleanly defined cheek-to-muzzle turn, readable upper and lower lip planes and mouth corners, and shallow nasal bridge bump with a broad tip and alae, checking the original tapered square chin. Favor a grounded neutral alert expression and an integrated face. Compare the profile against the oblique clay and material. Say when a difference is too small to determine from the views, or if an option makes the chin or nose stronger at the cost of the rest of the face. The Zelda image is a caliber benchmark for stylized anatomy only. Cite view names and labels. Diagnostic selection only. Return JSON with preferred_candidate, second_choice, meaningfully_improved, view_evidence, remaining_defect and proposed_blender_edit."""
else:
    raise ValueError(mode)
study=json.loads((base/f'face-native-c150-{mode}-study.json').read_text())['ckpt_150']
seed=json.loads((base/f'face-native-c150-{baseline_input}-study.json').read_text())['ckpt_150']
assert seed['sha256']==study['sha256']
available={r['label']:r for r in study['form']['variants'] if r.get(variant_views)}
labels={a:b for a,b in labels.items() if b=='baseline' or b in available}
assert len(labels)>=2
out=base/f'diagnostics/c150-{mode}-comparison'
out.mkdir(exist_ok=False)
attachments=[]
provenance={}
for view,tone in final_views:
    captures=[]
    for letter,label in labels.items():
        if label=='baseline':
            files=seed['form']['fixed_renders']
        else:
            files=available[label][variant_views]
        record=next(v for v in files if v['view']==view and v['mode']==tone)
        assert record['resolution']==compare_resolution,record
        source=Path(record['path'])
        assert source.is_file()
        assert source.is_relative_to(base/f'diagnostics/c150-{baseline_owner if label=="baseline" else mode}')
        captures.append((letter,source))
    name=f'{view}_{tone}'
    sheet=compose_sheet(captures,out/f'{name}.png',tile=448,cols=2)
    assert sheet is not None
    attachments.append(sheet)
    provenance[name]=[{'panel':label,'source':str(p.relative_to(base)),'sha256':sha256(p.read_bytes()).hexdigest()} for label,p in captures]
reference=Path('references/zelda/zelda_face_hair.png').resolve()
attachments.append(reference)
model='openai/gpt-6.2-sol'
result=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title=f'Tarin Vey matched {mode}')
failure=response_failure(result,model)
with (out/'independent-comparison.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_150','diagnostic_only':True,'variants':labels,'comparison_images':provenance,'prompt':prompt,
               'results':result,'failure':failure,
               'submitted_images':{a.name:sha256(a.read_bytes()).hexdigest() for a in attachments}},f,indent=2)
    f.write('\n')
if failure:
    raise RuntimeError(failure)
print(result['session_id'])
