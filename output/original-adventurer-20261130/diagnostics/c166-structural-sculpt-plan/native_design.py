from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import compose_sheet

root=Path.cwd()
base=root/'output/original-adventurer-20261130'
out=base/'diagnostics/c166-structural-sculpt-plan'
out.mkdir(exist_ok=True)

for stem in ('165_face_candidate_153.blend','166_face_candidate_154.blend','134_face_candidate_122.blend'):
    assert (base/'production-02/checkpoints'/stem).exists()

locations={'A':153,'B':122,'C':154}
evidence={}
attachments=[]
for name in ('face_face_front.png','face_face_side.png','face_face_three_quarter.png','face_material_face_three_quarter.png'):
    panels=[(key,base/f'production-02/candidates/face/{number}/renders'/name) for key,number in locations.items()]
    sheet=compose_sheet(panels,out/name,tile=600,cols=3)
    assert sheet is not None
    attachments.append(sheet)
    evidence[name]={label:{'path':str(path.relative_to(root)),'sha256':sha256(path.read_bytes()).hexdigest()}
                    for label,path in panels}
benchmark=root/'references/zelda/zelda_face_hair.png'
attachments.append(benchmark)
failures=[]
for i in (153,154):
    packet=json.loads((base/f'production-02/candidates/face/{i}/review.json').read_text())
    failures.append([{'region':q['region'],'observed':q['observed']} for q in packet['defects'] if q['severity']=='MAJOR'])
brief=(base/'design-spec.md').read_text()
prompt=(
    'You are the native Blender design and sculpt producer for Tarin Vey. Use the three native skills first. '
    'This planning session does not approve any face. A is the current working head, B is an earlier candidate and C is a competing revision. '
    'The last image is a stylization quality benchmark whose shapes, identity and design must not be copied. '
    'The recurring concern is coherent full-scale anatomy, so select one coordinated editable sculpt approach with visibly useful changes, '
    'rather than a list of tiny competing tweaks. Begin with the actual matched clay and color images. '
    'Use C165 as the default starting point if it offers the cleanest route to the design. The body is an editable 13,102-vertex surface with '
    'existing orbital bands and eye meshes, +Z up, and -Y forward. Upper and lower dry eyelid rings can move, but preserve the wet opening and '
    'actual iris gaze unless an explicit mesh relationship demonstrates why they must change. Preserve the closed oral seam and the original '
    'scar, rounded ears, broad nasal base and tapered-square jaw. Map the strongest coherent edit to approximate actual X, Y, Z and a maximum '
    'safe displacement for the sculpt; include a topology alternative only if the existing surface cannot represent the needed forms. '
    'Identify silhouette anchors, landmarks, how the eye, cheek and mouth transitions work together, and the exact technical and visual '
    'checks that could disprove success. Return strict JSON only: {source_panel,form_diagnosis,sculpt_regions,anchors,implementation_order,'
    'production_checks,visual_rejection_conditions}. Kept benchmark-only references are permissible.\n\n' + brief +
    '\n\nMajor defect observations from the two recent formal runs, with score and identity data excluded:\n' + json.dumps(failures)
)
model='openai/gpt-6.2-sol'
role=('character-artist','sculpting','retopology')
response=invoke_opencode_gpt(model,prompt,files=attachments,skill_root=root/'.opencode/skills',skill_ids=role,
                             producer_variant='high',timeout_sec=300,title='Tarin Vey coherent structural sculpt work order')
failure=response_failure(response,model)
with (out/'native-structural-sculpt-plan.json').open('x') as f:
    json.dump({'purpose':'native sculpt planning, not visual acceptance','failure':failure,
               'panels':locations,'evidence':evidence,'benchmark_sha256':sha256(benchmark.read_bytes()).hexdigest(),
               'prompt':prompt,'receipt':response},f,indent=2);f.write('\n')
if failure:raise RuntimeError(failure)
print(response['session_id'])
