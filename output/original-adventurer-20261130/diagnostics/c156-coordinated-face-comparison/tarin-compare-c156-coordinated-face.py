from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
source=base/'production-02/checkpoints/156_face_candidate_144.blend'
source_hash='4e160ca8c6984204e59d91b64515f8ab352845a9ae3a720b63f14c3d81b48ec1'
assert sha256(source.read_bytes()).hexdigest()==source_hash
study_path=base/'face-native-c156-coordinated-face-study.json'
if not study_path.exists():
    runtime=Path('/tmp/tarin-c156-coordinated-face-oaohnmzj')
    source_form=runtime/'ckpt_156-form.json'
    native_log=runtime/'runtime/logs/blender.log'
    assert source.name in native_log.read_text()
    form=json.loads(source_form.read_text())
    images=[v for row in form['variants'] for key in ('fixed_renders','detail_renders') for v in row[key]]
    assert len(images)==42 and all(Path(v['path']).stat().st_size==v['bytes'] for v in images)
    with study_path.open('x') as out:
        json.dump({'ckpt_156':{'sha256':source_hash,'form':form,'report_recovery':{
            'detail':'Blender saved the diagnostic report and 42 renders before the outer control process exited with status 143. The report was recovered directly from the Blender MCP working path.',
            'native_report_sha256':sha256(source_form.read_bytes()).hexdigest(),
            'native_render_log_sha256':sha256(native_log.read_bytes()).hexdigest()}}},out,separators=(',',':'))
        out.write('\n')
record=json.loads(study_path.read_text())['ckpt_156']
choices={'A':'defined_orbital_rim_and_muzzle_planes','B':'saved_checkpoint_156_face',
         'C':'coordinated_shallow_bridge_and_joined_lids'}
views=[('face_front','lookdev','fixed_renders',[480,600]),('face_three_quarter','lookdev','fixed_renders',[480,600]),
       ('eyes_three_quarter','lookdev','detail_renders',[672,624]),('muzzle_three_quarter','clay','detail_renders',[672,624]),
       ('muzzle_profile','clay','detail_renders',[672,624])]
options={r['label']:r for r in record['form']['variants']}
output=base/'diagnostics/c156-coordinated-face-comparison'
output.mkdir(exist_ok=True)
evidence={}
attachments=[]
for view,tone,kind,resolution in views:
    panels=[]
    for k,n in choices.items():
        row=next(v for v in options[n][kind] if v['view']==view and v['mode']==tone)
        assert row['resolution']==resolution
        panels.append((k,Path(row['path'])))
    name=f'{view}_{tone}'
    sheet=compose_sheet(panels,output/f'{name}.png',tile=600,cols=3)
    assert sheet is not None
    attachments.append(sheet)
    evidence[name]=[{'panel':k,'source':str(p.relative_to(base)),'sha256':sha256(p.read_bytes()).hexdigest()} for k,p in panels]
reference=Path('references/zelda/zelda_face_hair.png').resolve()
attachments.append(reference)
model='openai/gpt-6.2-sol'
prompt="""Compare labeled variations of the same original young adult fantasy adventurer in matching actual Blender renders. One variation is the current source. Its identity is intentionally withheld. Establish which face has the most integrated eyefold and lower rim, reading of the foreshortened far amber iris and natural gaze, a nasal bridge flowing into a credible broad tip, a structured but naturally closed mouth and visible transition from midface cheek to muzzle and square jaw. Look separately at the face front, oblique eyes, oblique clay muzzle, and profile, with particular attention to any flat, stepped, overly thick or overly pinched shapes. Rank by the quality improvement that is visible across the views, distinguish meaningful differences from subtle ones, name the best option for Blender production and say whether a specific mix would be better. The last reference is a quality benchmark for stylized anatomy only. Diagnostic comparison with no formal acceptance authority. Return JSON with preferred_candidate, second_choice, visibly_meaningful_difference, evidence_by_view, and remaining_defect."""
reply=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title='Tarin Vey coordinated eyelid and facial profile comparison')
problem=response_failure(reply,model)
with (output/'independent-comparison.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_156','source_sha256':record['sha256'],'variants':choices,
               'comparison_images':evidence,'prompt':prompt,'diagnostic_only':True,'failure':problem,'results':reply,
               'submitted_images':{a.name:sha256(a.read_bytes()).hexdigest() for a in attachments}},f,indent=2)
    f.write('\n')
if problem:
    raise RuntimeError(problem)
print(reply['session_id'])
