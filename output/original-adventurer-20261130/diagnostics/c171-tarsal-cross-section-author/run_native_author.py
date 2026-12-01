import json
from hashlib import sha256
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt

root=Path.cwd()
base=root/'output/original-adventurer-20261130'
out=base/'diagnostics/c171-tarsal-cross-section-author'
out.mkdir(exist_ok=True)
check=base/'production-review-continuation-118.json'
m=json.loads(check.read_text())
assert m['latest_reviewed_face']['checkpoint_id']=='ckpt_171'
candidate=base/'production-02/candidates/face/159/renders'
eyes=base/'diagnostics/c134-orbit-transfer-registered-exact'
files=[candidate/f'{name}.png' for name in ('face_face_front','face_face_side','face_face_three_quarter','face_material_face_three_quarter')]
files.extend(eyes/f'restored_c134_connected_orbital_unit_detail_{v}.png' for v in ('eyes_three_quarter','eyes_far_quarter'))
files.append(root/'references/zelda/zelda_face_hair.png')
prompt=(
    'Use the three named native Blender skills. You are the sculpt author for original young male fantasy game character Tarin Vey. '
    'The attached camera-matched images show saved C171 in clay and color plus both closer orbital angles. Use the final image only as a quality benchmark. '
    'The definitive broad placement in C171 is established and verified. Each eye is one 834-vertex globe seated in a connected 64-column, 13-rail unit, '
    'the active wet rail is 7, contacting interior rail 8, exterior rails 0 through 6. The two existing globe matrices, UVs, texture, gaze and wet rail must stay fixed. '
    'Three independent formal eyes reviews retained the defect of thin upper eyelid hoods, visibly pinched taper at both corners and little transition into the upper cheek. '
    'Actual C171 upper middle measured medians as XYZ offsets from rail 7 in millimeters are R3=[1.832,-2.090,3.007], R4=[1.121,-3.000,1.849], '
    'R5=[.578,-3.633,.915], R6=[.034,-2.070,.048]. Lower middle R3=[-.589,-2.586,-3.508], R4=[-.364,-3.557,-2.159], '
    'R5=[-.185,-4.124,-1.103], R6=[-.007,-1.665,-.104]. These suspiciously shallow R6 vertical offsets make the lid curl down the eye depth without '
    'making a visibly convex exterior hood. C171 has already verified the best combined registered optical placement. C170 tint, a simple half-loop extrusion and an under-eye groove were rejected. '
    'Author a distinct linked cross section for the whole exterior lid, preserving every wet vertex. Make the authored top-side volume clearly readable '
    'along the upper iris and outer third, and taper width and projection smoothly into the real canthi and brow. Keep a subordinate lower lid with '
    'a convex cross section and cheek transition while preventing a second uniform orbital ring. Work the relative Z rise of upper rails 4–6 and dry Y roll, '
    'with meaningful motion up to 2.6 mm where appropriate. Use the available columns and their connected shape, not a new mesh, gauge, material or painted line. '
    'Keep cheek, scar, global body, broad nose, eyes and all optical materials, oral seal, existing polygons and skin maps. Explicitly guard the active canthal endpoint/rail boundaries. '
    'Return strict JSON with operation_code, design_intent, shape_targets, pins, and visual_disproof. operation_code is a single executable Blender '
    'Python function def plan_lid_relief(points, orbit_rows, adjacency, scale) returning (edits,labels). points is actual evaluated C171 world Vector coordinates for the whole body, '
    'orbit_rows maps side L/R to a list of 64 ordered lists of 13 native int vertex indices, adjacency maps int to neighboring IDs, scale 1.0 or .72. '
    'edits maps native int vertex ID to World Vector meters (X to character left, Y rear, Z up), labels maps every edited vertex to one anatomical region label. '
    'Scope to dry rails 2 through 6 only. For any medial and lateral column where the dry rails turn back to the contiguous face, taper the change in at least '
    'three neighboring columns. Exclude movement beyond the aperture cradle and behind the wet boundary. Avoid a strong bright crescent at the same offset all around.'
)
model='openai/gpt-6.2-sol'
skills=('character-artist','sculpting','retopology')
answer=invoke_opencode_gpt(model,prompt,files=files,skill_root=root/'.opencode/skills',skill_ids=skills,
                         producer_variant='high',timeout_sec=350,title='Tarin Vey native production of pronounced exterior eyelid cross sections')
failure=response_failure(answer,model)
with (out/'native-author-response.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_171','purpose':'native Blender geometry operation author','failure':failure,
               'candidate_sha256':m['latest_reviewed_face']['sha256'],'prompt':prompt,'response':answer,
               'attachments':{str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest() for p in files}},f,indent=2)
    f.write('\n')
if failure:
    raise RuntimeError(failure)
print(answer['session_id'])
