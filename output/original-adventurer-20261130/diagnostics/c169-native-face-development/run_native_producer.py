from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

root=Path.cwd()
base=root/'output/original-adventurer-20261130'
out=base/'diagnostics/c169-native-face-development'
out.mkdir(exist_ok=True)
locations={'A':157,'B':122}
evidence={}
attachments=[]
for name in ('face_face_front.png','face_face_side.png','face_face_three_quarter.png','face_material_face_three_quarter.png'):
    panels=[(key,base/f'production-02/candidates/face/{number}/renders'/name) for key,number in locations.items()]
    sheet=compose_sheet(panels,out/name,tile=600,cols=2)
    assert sheet is not None
    attachments.append(sheet)
    evidence[name]={label:{'path':str(path.relative_to(root)),'sha256':sha256(path.read_bytes()).hexdigest()}
                    for label,path in panels}
for name in ('eyes_three_quarter','eyes_far_quarter','muzzle_front','muzzle_profile'):
    path=base/f'diagnostics/c169-donor-lid-retarget/saved_checkpoint_169_face_detail_clay_{name}.png'
    attachments.append(path)
    evidence[name]={label:{'path':str(path.relative_to(root)),'sha256':sha256(path.read_bytes()).hexdigest()} for label in ('A',)}
benchmark=root/'references/zelda/zelda_face_hair.png'
attachments.append(benchmark)
fbase=base/'production-02/candidates/face/157'
failures=[]
for p in sorted(fbase.glob('blind_review_*/review.json')):
    packet=json.loads(p.read_text())
    failures.append([{'region':q['region'],'observed':q['observed'],'expected_correction':q['expected_correction']} for q in packet['defects'] if q['severity']=='MAJOR'])
brief=(base/'design-spec.md').read_text()
prompt=(
    'You are the native Blender modeling producer for the original stylized character Tarin Vey. Call the three native skills first. '
    'This is a production design review for a material change to C169 (A). B is an earlier version of the same original character whose thicker rim and lower lip read more clearly but whose ears and orbital folds regress. '
    'The last image is solely a studio stylization quality benchmark. No visual elements or character may be reproduced. '
    'Start from actual images. You need to solve the weak inner and outer eye corner connections and the closed mouth that looks like a narrow seam in the full 480x600 clay head images. '
    'Previous targeted corrections succeeded numerically but multiple paired and whole-face independent comparisons kept the original. These included dry ring reach changes of 2mm, softening a 3.95mm brow trough to 1.8mm, local nose and cheek field edits, thin lip projects that keep the old seam shape, and forward eyeball shifts by .76–1.35mm. The 2.1mm forward globe shift crossed a wet lid and was rejected. '
    'Do not prescribe another list of unrelated submillimeter offsets. Design a coordinated surface change with clearly legible major forms. You may deliberately change the projected wet aperture contour and the orientation of the sealed mouth seam while keeping eye alignment, facial expression and eyes fixed in space. '
    'The editable connected body has 13102 vertices. Each eye has 64 angular columns with thirteen rails. Rail 0 is the fully integrated face boundary, 1 through 6 the exterior eyelid, 7 the actual globe boundary with .05–.08mm positive normal clearance, rail 8 tracks beneath it, and 9 through 12 roll back inside. '
    'Typical eyes at Z=1.655 have 23mm wide frontal aperture and 10mm height. The world coordinates of the central mouth seam are about (0,-.079,1.5823) with corner landmarks near |X|=.020. +Z is world up and -Y toward the viewer. '
    'Use the wet surface projected on the existing globe and aligned oral boundary rings for a genuine variation in eyelid and mouth section shapes. Preserve the healed brow scar, rounded ears, broad nasal base, nose tip and tapered-square jaw. '
    'Return strict JSON only with source_setup, shape_intent, per_angle_landmarks, coordinated_orbital_sections, closed_mouth_surface, how_to_implement_in_Blender, measured_rejection_checks, and what_would_count_as_visibly_better. '
    'Provide two practically different shape treatments with plausible millimeter offsets, boundary conditions, and a way to diagnose whether feature scale fails at the actual production cameras. No production approval.\n\n' + brief +
    '\n\nThree latest independent observations, no prior scores:\n' + json.dumps(failures)
)
model='openai/gpt-6.2-sol'
role=('character-artist','sculpting','retopology')
response=invoke_opencode_gpt(model,prompt,files=attachments,skill_root=root/'.opencode/skills',skill_ids=role,
                             producer_variant='high',timeout_sec=300,title='Tarin Vey sculpture of connected eye and mouth forms')
failure=response_failure(response,model)
with (out/'native-structural-work-order.json').open('x') as f:
    json.dump({'purpose':'native surface design, not visual acceptance','failure':failure,
               'panels':locations,'evidence':evidence,'benchmark_sha256':sha256(benchmark.read_bytes()).hexdigest(),
               'prompt':prompt,'receipt':response},f,indent=2);f.write(chr(10))
if failure:raise RuntimeError(failure)
print(response['session_id'])
