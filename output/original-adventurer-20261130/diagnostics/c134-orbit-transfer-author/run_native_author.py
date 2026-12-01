from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt

root=Path.cwd()
base=root/'output/original-adventurer-20261130'
comparison=base/'diagnostics/c134-c170-registered-working-sources-comparison'
surface=base/'face-native-c134-c170-registered-surface-mapped-study.json'
bench=root/'references/zelda/zelda_face_hair.png'
out=base/'diagnostics/c134-orbit-transfer-author'
out.mkdir(exist_ok=True)
review=json.loads((comparison/'independent-comparison.json').read_text())
decision=json.loads(review['results']['text'])
assert decision['preferred_face_baseline']['source']=='B' and review['panels']['B']['checkpoint']=='ckpt_134'
sources=json.loads(surface.read_text())
for row in review['panels'].values():
    assert sources[row['checkpoint']]['sha256']==row['sha256']
files=[comparison/(name+'.png') for name in ('face_face_front','face_face_side','face_face_three_quarter','face_material_face_three_quarter')]
files.append(bench)
prompt=(
    'Use the three named native Blender skills. You are the Blender production author for the original young adult fantasy adventurer Tarin Vey. '
    'A is C170, with a verified closed neutral mouth and tapered jaw. B is C134, independently preferred for substantially better shape around '
    'both eyes and a clearer immediate lower-lid to cheek connection. Benchmark image only for stylized readability. '
    'Both saved scenes were reopened in Blender MCP. C134 has 12,353 body vertices and C170 13,102 due to a preserved exact mapping after ear topology edits. '
    'Their corresponding orbital rings have stable column and rail IDs. Raw eye mesh geometry and both rotation and scale are byte-identical. '
    'Eye world Y is +1.44 mm in C134 and +5.46 mm in C170. Donor C134 upper wet border is about 4.3 mm anterior and 0.79 mm lower; '
    'lower wet border is about 3.97 mm anterior with near unchanged Z. Several dry rails have differing Y by more than 5 mm. '
    'C170 mouth gap is 0.025/0.035/0.010 square mm measured along the three actual rays. Preserve C170 mouth, nose, chin, ears, non-face meshes, '
    'body topology, slot assignments, UVs, old shape keys, lighting, and current packed eye maps. Author an actual Blender Python operation to restore '
    'B eye seating and both surrounding connected orbital regions onto A. Move each existing optic with the exact registered world matrix only. '
    'Transfer all actual available orbital rails from correspondent source geometry as a unit, rooted through rail 0 on the outside and rail 12 in the rear. '
    'Where the shape warrants, transfer a collar on the same stable vertices using the recorded adjacency, so the outside of the full orbital unit '
    'joins smoothly to unchanged C170 cheek and forehead. Do not simply drop a lid outline into the skin. In each candidate do not cut, create, or delete meshes. '
    'No materials authored in this geometry trial. Keep the sculpt within native shape controls, normally using one additive relative shape key on the base body. '
    'Make a primary direct registration treatment and one compatible boundary variant only if it corrects a concrete risk. Require exact center rail match and the registered C134 optic '
    'matrices for both candidates. Scope no transfer below Z=1.615 m or near the broad nasal tip. Never request validation loopholes.\n'
    'Return strict JSON with operation_code, design_intent, variant_labels, topology_constraints, and visual_disproof. operation_code is executable '
    'Python source for def plan_transfer(target, donor, points, adjacency, scale), which may import math and from mathutils import Vector but no files or Blender mutation. '
    'It must return (change_map, eye_matrices, region_labels), where change_map maps native C170 numeric int vertex indices to world meter Vector offsets, '
    'eye_matrices maps original object names to exact nested donor world matrices, and region_labels maps every moved vertex index to a string. '
    'points are the actual evaluated C170 world position sequence indexed by native int; adjacency maps indices to connectivity; scale is 1.0 for your primary '
    'version and 0.72 for the boundary smoothing alternative only. Do not attenuate the main lid or optic placement with scale. '
    'Both target and donor are recorded Blender JSON forms. Each has orbital_ring_rows[side][str(column)] with ids (native own int list) and world_m (13 three-vectors). '
    'Each has face_vertices[str(native_id)] with world_m, stable_c134_id (or null), and outer_gap_mm (or null). '
    'They have eye_shape[object_name].matrix_world. Use only direct stored stable IDs with a real per-index correspondence. '
    'The isolated Blender runner applies the offsets, diffs every edited region, sculpts and renders matched views for independent review. '
    'Reject changes which visually read as an orbital insert, an exposed eye shell, a groove along the orbital perimeter, a new scar separation, or a gaze change.'
)
model='openai/gpt-6.2-sol'
skills=('character-artist','sculpting','retopology')
answer=invoke_opencode_gpt(model,prompt,files=files,skill_root=root/'.opencode/skills',skill_ids=skills,
                         producer_variant='high',timeout_sec=350,title='Tarin Vey exact native orbital surface restoration author')
failure=response_failure(answer,model)
with (out/'native-author-response.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_170','donor':'ckpt_134','purpose':'native GPT Blender geometry operation author',
               'failure':failure,'prompt':prompt,'response':answer,'numeric_capture_sha256':sha256(surface.read_bytes()).hexdigest(),
               'independent_baseline_session_id':review['results']['session_id'],
               'attachments':{str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest() for p in files}},f,indent=2)
    f.write('\n')
if failure:
    raise RuntimeError(failure)
print(answer['session_id'])
