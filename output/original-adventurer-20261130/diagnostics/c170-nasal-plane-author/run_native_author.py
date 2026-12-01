import json
from hashlib import sha256
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt

base=Path('output/original-adventurer-20261130').resolve()
root=Path.cwd()
comparison=base/'diagnostics/c134-c170-registered-working-sources-comparison'
probe=base/'face-native-c134-c170-registered-surface-mapped-study.json'
source=json.loads(probe.read_text())['ckpt_170']
out=base/'diagnostics/c170-nasal-plane-author'
out.mkdir(exist_ok=True)
files=[comparison/(name+'.png') for name in ('face_face_front','face_face_side','face_face_three_quarter','face_material_face_three_quarter')]
files.append(root/'references/zelda/zelda_face_hair.png')
stations={}
for x in (0,6,10,14,18,22):
    stations[str(x)]={str(z):round(pair[0],3) for z in range(1608,1669,2)
                      if (pair:=source['form']['external_face_grid_2mm'].get(f'{x},{z}'))}
prompt=(
    'Use the three named native Blender skills. Author a Blender-native coordinated nasal volume correction for the original Tarin Vey. '
    'In the attached matched native renders, A is the editable C170 head to modify. B is an earlier production candidate for comparison. '
    'The last image is only a benchmark for a legible relationship between bridge, tip, wings and lower surface. Do not copy the benchmark shape. '
    'Independent blind comparison says both A and B merge bridge, tip and wings into a bulky continuous convex form. '
    'Preserve Tarin’s rounded human features, broad designed nose, almost unchanged alar outer width, neutral expression, upper brow and sculpted eye units, cheek, closed lips, ear, jaw, and identity. '
    'C170 center lies about Y=-91.1 mm at Z=1626, and high central dorsum continues around Y=-89.5 at Z=1642 rather than giving the tip and shallow bridge step separate silhouette breaks. '
    'Test a larger authored anatomical change, not broad uniform smoothing, with a readable shallow upper bridge bump, a distinct break above the tip and a shaped, broad lower tip. '
    'Reduce high root projection so the profile approaches the original specification. Create a tip front extremum nearer Z=1618-1622 with a connecting underside and separately readable wings. '
    'The orbit transfer is being tested separately. Keep this edit central and below the orbital arcs. Maintain protected actual inner vestibules and airway shape under the alae. '
    'Do not add or cut external meshes, counterchange the expression, or alter lighting and materials. '
    'World coordinates are X through character left, Y back (negative front), Z up, measured in mm. A contiguous stock-derived 13,102 vertex mesh has 61 prior controls. '
    'Named central and lateral skin ray station depths from actual Blender, with x and z in mm and values Y in mm: '+json.dumps(stations)+'\n'
    'Return strict JSON with operation_code, design_intent, shape_landmarks, constraints, and visual_disproof. operation_code is executable '
    'Python for def plan_nose(vertices, adjacency, surface, scale), returning (edits,labels). vertices is the actual evaluated sequence of world-metre mathutils Vector '
    'positions indexed by native int. adjacency maps vertex IDs to neighbors. surface maps str(index) to recorded facts world_m, outer_gap_mm and first_normal, and is '
    'no substitute for checking bounds. edits maps int source IDs to world metre Vector offsets and labels must map every moved ID to a specific anatomical area. '
    'Use a single complete correction at scale=1.0 with a single less pronounced variant at scale=.65. Preserve signed lateral symmetry of the projected form while retaining '
    'existing subtle asymmetry. Preserve nostril interior by verifying position/ray depth and minimum outer surface gap. Zero outside the connected nasal region X=±22 mm, '
    'Z=1608–1667 mm and outside the front skin. Keep <=8 mm max displacement. Supply numeric station controls and anatomically meaningful signed movement, not a rendering trick. '
    'Your code will be executed unchanged as a planning function inside Blender MCP, applied as an additive relative key by the harness, and reviewed independently.'
)
model='openai/gpt-6.2-sol'
skills=('character-artist','sculpting','retopology')
answer=invoke_opencode_gpt(model,prompt,files=files,skill_root=root/'.opencode/skills',skill_ids=skills,
                         producer_variant='high',timeout_sec=360,title='Tarin Vey authored bridge, tip and alar form')
failure=response_failure(answer,model)
with (out/'native-author-response.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_170','purpose':'native GPT Blender geometry operation author','failure':failure,
               'numeric_capture_sha256':sha256(probe.read_bytes()).hexdigest(),'prompt':prompt,'response':answer,
               'attachments':{str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest() for p in files}},f,indent=2)
    f.write('\n')
if failure:
    raise RuntimeError(failure)
print(answer['session_id'])
