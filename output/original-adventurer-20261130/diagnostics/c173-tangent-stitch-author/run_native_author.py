from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt

root = Path.cwd()
base = root / 'output/original-adventurer-20261130'
fan_path = base / 'face-native-c173-orbital-stitch-fans-study.json'
analysis_path = base / 'face-native-c173-orbital-junction-supported-study.json'
record = json.loads(fan_path.read_text())['ckpt_173']
scene = base / 'production-02/checkpoints/173_face_candidate_161.blend'
assert sha256(scene.read_bytes()).hexdigest() == record['sha256']
images = [
    base / 'diagnostics/c173-orbital-junction-supported/saved_c173_detail_eyes_three_quarter.png',
    base / 'diagnostics/c173-orbital-junction-supported/saved_c173_detail_eyes_far_quarter.png',
    base / 'production-02/candidates/face/161/renders/face_material_face_three_quarter.png',
    root / 'references/zelda/zelda_face_hair.png',
]
fans = record['form']['stitch_fans']
actual = {}
for label, fan in fans.items():
    actual[label] = {
        'triangle': fan['central_face'],
        'ids': fan['central_vertices'],
        'reference_normal': fan['neighbor_area_weighted_normal'],
        'shared_edges': fan['shared_edges'],
        'local_faces': fan['local_faces'],
        'vertices': {i: [*[round(n, 3) for n in info['world_mm']], info['locked']]
                     for i, info in fan['vertices'].items()},
    }

prompt = (
    'Use native OpenCode skills character-artist, sculpting and retopology. Author a focused Blender geometry operation for original '
    'stylized adult Tarin Vey, C173. Three visible unrelated join marks next to the eye are origination triangles at the stitch between '
    'the native body and the rebuilt orbit. In each of their 3 shared edges the opposite vertices project to the SAME side of the edge '
    'in the area-weighted nearby tangent plane. The triangle normals depart from the nearby good surface by 91 to 121 degrees. '
    'The fourth mark above the eye is a thin upright ridge with CORRECT tangent side relationships and a 73 degree normal. '
    'Ordinary local normal-height quadratic fitting improved the brow but actually took the flipped cheek triangle to 173 degrees, '
    'so first repair the signed tangential layout of the connectivity, then gently recover the mean surface normal if needed. '
    'The exact Blender-measured fans in millimetres are given below. The first two images show the marks and an additional short right '
    'brow scar which must not move. The fourth image is a style benchmark only. Neutral eye contact, pupil position, expression, scar, '
    'mouth and adjoining body volume are protected. Keep exact vertex IDs, connectivity, material slots, UVs and existing relative shape keys. '
    'No face reversal by index changes, topology replacement, or global remesh. Use positive signed tangent face orientation, robust signed '
    'opposite-side constraints, thickness recovered independently from tangent spacing, and penalize unnecessary displacement. Identify an actual '
    'planar stencil for each of the three folded triangles, free to shift the middle knot tangentially with blending over other unlocked neighbors '
    'if enough support exists. In an irregular stitch fan resolve the *most constrained tangent one-ring*; explicitly handle initial inverted '
    'triangles and reject solutions that flip any initially outward neighboring triangles. Near folds may need to be explicitly unfolded and can '
    'rotate through more than 90 degrees, which is permitted for only the originally inverted triangle, with a positive final signed area floor. '
    'Do not include the already understood upright brow in the same math if it worsens it. The runner can layer a previous verified brow-only field. '
    'Return strict JSON with technical_rationale, initial_inversion_treatment, local_validation, visual_disproof and operation_code. '
    'operation_code defines plan_stitch_fan(points, polygons, fan_data, locked, strength), returning (offsets, diagnostics). '
    'points is dict[int, Vector] of evaluated coordinates in meters; polygons dict[int, tuple[int,...]] of consistently wound native faces. '
    'fan_data is dict[str, dict] with central_face (int), central_vertices (tuple), local_face_ids (list[int]), '
    'neighbor_normal (unit Vector), and local_vertex_ids (list[int]). locked is set[int]. strength 1.0 for full correction and 0.8 for an '
    'alternative if it remains geometrically valid. offsets is dict[int, Vector] of world-length metre offsets, at most 2.4 mm per vertex, '
    'never include locked vertices. Remember to enforce masks and broad-surface recovery. diagnostics is JSON-serializable and reports per-zone '
    'baseline vs final signed area/altitude, neighbors and feasibility. Return no offsets for infeasible zones or a constrained reliable partial '
    'correction with an explicit explanation. Use only pure Python and mathutils Vector, no Blender data handles, global mutations, I/O, numpy or scipy. '
    'Blender MCP harness runs the true geometry validations and independent matched visual review. Exact actual triangle and first-ring coordinates '
    'in millimetres; vertex entries are [x,y,z,locked].\n'
    + json.dumps(actual, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
skills = ('character-artist', 'sculpting', 'retopology')
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills', skill_ids=skills,
    producer_variant='high', timeout_sec=350, title='Tarin Vey unfold the three orbital stitch triangles',
)
failure = response_failure(response, model)
destination = Path(__file__).with_name('native-author-response.json')
with destination.open('x') as handle:
    json.dump({
        'checkpoint': 'ckpt_173', 'source_sha256': record['sha256'],
        'fan_analysis_sha256': sha256(fan_path.read_bytes()).hexdigest(),
        'support_fit_analysis_sha256': sha256(analysis_path.read_bytes()).hexdigest(),
        'failure': failure, 'response': response,
        'attachments': {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest() for p in images},
        'prompt': prompt,
    }, handle, indent=2)
    handle.write('\n')
if failure:
    raise RuntimeError(failure)
print(response['session_id'])
