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
actual = {
    label: {
        'central_vertices': fan['central_vertices'],
        'normal_departure_degrees': fan['normal_departure_degrees'],
        'apex_and_neighbor_spacing_mm': [
            [edge['apex'], edge['tangent_apex_signed_offset_mm'], edge['tangent_neighbor_signed_offset_mm']]
            for edge in fan['shared_edges']
        ],
    }
    for label, fan in fans.items() if label != 'near_brow_step'
}
images = [images[1], images[3]]
prompt = (
    'Load native character-artist, sculpting and retopology. Write one compact pure Python operation to unfold 3 existing '
    'stitch triangle fans in Blender. We measured same-side projected apex/neighbor vertices across all three edges of each stitch. '
    'World point IDs and one-ring face IDs will be passed by the harness. Use an oriented 2D chart from the supplied unit normal. '
    'A good simple approach is projected gradient relaxation of signed tangent triangle area with a small positive floor; '
    'include nearby faces as constraints if their initial chart areas are positive, cap displacement at 2.4 mm, preserve the '
    'out-of-plane signed coordinate unless a small tested reduction is beneficial, and reject any unresolved zone. '
    'No changes to UVs, connectivity, mouth, scar or globe and no movement of locked vertices. '
    'Return strict JSON with operation_code and concise rationale. Define plan_stitch_fan(points, polygons, fan_data, locked, strength) '
    'and return (dict[int, Vector] of world-meter offsets, JSON-friendly diagnostics dict). points is dict[int, world-metre Vector], '
    'polygons is dict[int, ordered tuple of IDs], fan_data is dict[label, dict with central_face, central_vertices, local_face_ids, '
    'neighbor_normal as Vector, local_vertex_ids], locked is set[int], strength is 1 or .8. '
    'No Blender data access, file access, scipy or numpy. Use mathutils.Vector and Python. Keep it under 95 lines. Blender independently '
    'checks true shared-edge orientation, aperture, new collisions, and renders matched views. First image shows examples of the '
    'short fold marks on Tarin. Second is only a quality benchmark. Initial geometry evidence: '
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
