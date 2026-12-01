from hashlib import sha256
import json
from pathlib import Path
from sys import argv

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

base=Path('output/original-adventurer-20261130').resolve()
kind=argv[1]
if kind=='seated-optic-depth':
    choices={'A':'matched_orbital_fit_and_supported_lower_rim','B':'original',
             'C':'recessed_profile_with_fixed_aperture_width','D':'subtle_seat_and_fixed_nose_root'}
    views=[('eyes_front_detail','lookdev'),('eyes_left_front_detail','lookdev'),
           ('eyes_left_front_detail','clay'),('eyes_profile_detail','clay')]
    source=json.loads((base/'face-native-c154-orbital-closeup-study.json').read_text())['ckpt_154']
    baseline=source['form']['fixed_renders']
    view_records='detail_renders'
    resolution=[768,672]
    prompt="""Compare the same original young adult fantasy adventurer in matched real Blender renders. Judge the globe recessed within the eyelids, readability of both canthi and a natural lid-to-cheek turn. Use the profile to identify protruding bead-like globe exposure, both material views to judge the near and foreshortened far iris and natural gaze. Rank visible alternatives, flag excessive depth or loss of visible iris, and say if the best improves the source at a useful scale. The reference is a general quality benchmark for stylized anatomy only. Cite labeled views. Do not infer physical overlap from shadow. Diagnostic only. Return JSON with preferred_candidate, second_choice, meaningfully_improved, evidence and remaining_defect."""
elif kind=='cheek-jaw-transition':
    choices={'A':'sculpted_cheek_turn_with_mouth_corner_transition','B':'saved_face_without_cheek_taper',
             'C':'earlier_cheek_taper_and_readable_jaw'}
    views=[('face_front','lookdev'),('face_three_quarter','clay'),('face_three_quarter','lookdev'),('face_side','clay')]
    baseline=[]
    view_records='fixed_renders'
    resolution=[480,600]
    prompt="""Compare the same original young adult male fantasy adventurer in matched actual Blender views. Rank the visible transition from the cheekbone into the cheek, lower jaw and tapered square chin. Prefer a clearer turn and earlier believable taper over long parallel sides, while retaining an athletic young-adult character. Check neutral mouth corners, the distinction between cheek and muzzle, and the side projection of the chin. Say if the best meaningfully improves the others. Zelda is a quality benchmark for clear stylized forms only. Cite front, oblique and profile panels. Diagnostic only. Return JSON with preferred_candidate, second_choice, meaningfully_improved, evidence and remaining_defect."""

else:
    raise ValueError(kind)
path=base/f'face-native-c154-{kind}-study.json'
record=json.loads(path.read_text())['ckpt_154']
if baseline:assert record['sha256']==source['sha256']
options={r['label']:r[view_records] for r in record['form']['variants'] if r.get(view_records)}
labels={k:v for k,v in choices.items() if v in options or v=='original'}
assert len(labels)>1
output=base/f'diagnostics/c154-{kind}-comparison'
output.mkdir(exist_ok=False)
evidence={}
attachments=[]
for view,tone in views:
    panels=[]
    for k,n in labels.items():
        rows=baseline if n=='original' else options[n]
        record_view=next(v for v in rows if v['view']==view and v['mode']==tone)
        assert record_view['resolution']==resolution
        panels.append((k,Path(record_view['path'])))
    name=f'{view}_{tone}'
    sheet=compose_sheet(panels,output/f'{name}.png',tile=440,cols=2)
    assert sheet is not None
    attachments.append(sheet)
    evidence[name]=[{'panel':k,'source':str(p.relative_to(base)),'sha256':sha256(p.read_bytes()).hexdigest()} for k,p in panels]
reference=Path('references/zelda/zelda_face_hair.png').resolve()
attachments.append(reference)
model='openai/gpt-6.2-sol'
reply=invoke_opencode_gpt(model,prompt,files=attachments,timeout_sec=360,title=f'Tarin Vey {kind} shape comparison')
problem=response_failure(reply,model)
with (output/'independent-comparison.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_154','source_sha256':record['sha256'],'variants':labels,
               'comparison_images':evidence,'prompt':prompt,'diagnostic_only':True,'failure':problem,'results':reply,
               'submitted_images':{a.name:sha256(a.read_bytes()).hexdigest() for a in attachments}},f,indent=2)
    f.write('\n')
if problem:
    raise RuntimeError(problem)
print(reply['session_id'])
