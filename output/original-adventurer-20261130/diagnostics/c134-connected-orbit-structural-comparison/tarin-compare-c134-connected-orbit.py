from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
record=json.loads((base/'face-native-c134-connected-orbit-structural-study.json').read_text())['ckpt_134']
source=base/'production-02/checkpoints/134_face_candidate_122.blend'
assert sha256(source.read_bytes()).hexdigest()==record['sha256']
review_dir=base/'diagnostics/c161-structural-seed-comparison'
seed_finding=json.loads((review_dir/'structural-design-comparison.json').read_text())
assert not seed_finding['failure'] and seed_finding['source_sha256']['ckpt_134']==record['sha256']
old_alternative=base/'production-02/candidates/face/149/renders/evidence.json'
old_views={(v['view'],v['mode']):v for v in json.loads(old_alternative.read_text())}
alternatives={'A':'connected_orbits_and_closed_mouth_planes','B':'saved_checkpoint_134_face',
              'C':'connected_brow_lid_cheek_orbital_patch','D':'ckpt_161 unchanged full-head control'}
variants={r['label']:r for r in record['form']['variants'] if r['fixed_renders']}
labels={k:v for k,v in alternatives.items() if v in variants or k=='D'}
assert len(labels)>=3
views=[('face_front','lookdev'),('face_three_quarter','lookdev'),('face_side','clay'),
       ('eyes_other_three_quarter','clay'),('eyes_skimming_profile','clay'),('muzzle_three_quarter','clay')]
fixed_views={v for v in views if v[0].startswith('face_')}
output=base/'diagnostics/c134-connected-orbit-structural-comparison'
output.mkdir(exist_ok=True)
attachments=[]
render_evidence={}
for view,mode in views:
    panels=[]
    for label,v in labels.items():
        if label=='D':
            if (view,mode) not in fixed_views:continue
            native_view=view+'_material' if mode=='lookdev' else view
            row=old_views[native_view,mode]
        else:
            kind='fixed_renders' if (view,mode) in fixed_views else 'detail_renders'
            row=next(r for r in variants[v][kind] if r['view']==view and r['mode']==mode)
        path=Path(row['path'])
        assert row['resolution']==([480,600] if (view,mode) in fixed_views else [672,624])
        if label=='D':assert sha256(path.read_bytes()).hexdigest()==row['sha256']
        else:assert path.stat().st_size==row['bytes']
        panels.append((label,path))
    title=f'{view}_{mode}'
    sheet=compose_sheet(panels,output/f'{title}.png',tile=600,cols=min(4,len(panels)))
    assert sheet is not None
    attachments.append(sheet)
    render_evidence[title]=[{'panel':k,'source':str(p.relative_to(base)),'sha256':sha256(p.read_bytes()).hexdigest()} for k,p in panels]
benchmark=Path('references/zelda/zelda_face_hair.png').resolve()
attachments.append(benchmark)
model='openai/gpt-6.2-sol'
prompt='''Compare actual Blender render sets for Tarin Vey, the same original fantasy adventurer. A, B, and C share the same starting head while one is its unchanged control; D is a separate retained head seed shown only in the full-head views. The identities of A, B, and C are withheld. Rank the sets by visible brow-to-upper lid roll, eye wrapping and canthus transition into the cheek, full-head gaze and preserved far iris, and connected cheek/lip/chin planes. Prefer a coherent rounded lid and dry slope over a cutout, outlined ledge, dominant overhang or swollen band. Use the clay close-up and side to state where a change holds at full-head scale, and be specific about any regression in eyelid clarity, scalp/eye/gaze shape, lip closure, scar or jaw. Compare D as a control for current character scale. The final image is a quality benchmark only. Diagnostic only. Return JSON with preferred_candidate, second_choice, visibly_meaningful_difference, evidence_by_view, and remaining_defect.'''
reply=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=400,title='Tarin Vey connected orbital reconstruction comparison')
failure=response_failure(reply,model)
with (output/'independent-comparison.json').open('x') as out:
    json.dump({'checkpoint':'ckpt_134','source_sha256':record['sha256'],'seed_comparison_session_id':seed_finding['results']['session_id'],
               'variants':labels,'comparison_images':render_evidence,'prompt':prompt,'diagnostic_only':True,'failure':failure,'results':reply,
               'submitted_images':{p.name:sha256(p.read_bytes()).hexdigest() for p in attachments}},out,indent=2);out.write('\n')
if failure:raise RuntimeError(failure)
print(reply['session_id'])
