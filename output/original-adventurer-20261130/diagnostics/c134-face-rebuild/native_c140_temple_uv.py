from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
proof_path = folder / 'saved-c140-refined-face-foundation-validation.json'
pigment_path = folder / 'c140-refined-temple-pigment.json'
ray_path = folder / 'c140-refined-surface-mark-rays.json'
render_path = folder / 'native-c140-contacting-lids-validation.json'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


proof = json.loads(proof_path.read_text())['saved_foundation']
pigment = json.loads(pigment_path.read_text())
assert proof['sha256'] == pigment['source_sha256'] == digest(folder / proof['file'])
assert pigment['surface_mark_rays_sha256'] == digest(ray_path)
marks = pigment['measurements']['pixels']
dark = ['269,237', '271,237', '274,237', '265,239', '266,240']
assert {marks[key]['face'] for key in dark} == {257, 258}
assert all(marks[key]['direct_mask_samples']['Image Texture']['sample_rgba'][3] > .85 for key in dark)
rows = json.loads(render_path.read_text())
assert rows['editable_neutral_foundation_sha256'] == proof['sha256']
renders = next(row['renders'] for row in rows['measurements']['variants'] if row['label'] == 'source')
views = [row for row in renders if row['view'] == 'face_three_quarter']
files = [Path(row['path']) for row in views]
assert len(files) == 2 and all(digest(p) == row['sha256'] for p, row in zip(files, views, strict=True))
prompt = (
    'Load native character-artist, uv-workflow and texture-workflow. Correct an unintended dark brow texture '
    'projection on the otherwise clean temple of original adult fantasy adventurer Tarin Vey. Use the attached actual '
    'matching Blender portraits. The short dark zigzag below the temple hairline originates from native skin '
    'faces 257 and 258. Both polygons are well beyond the intended left brow. The mesh is smooth at this mark. '
    'Camera ray and UV probes prove it samples the packed Tarin_BrowArcs_Scar alpha texture through the secondary '
    'AnteriorBrowProjection UV layer. Sampled alpha on the mark is 0.86–1.0, with nearby unaffected samples at 0. '
    'Fix the mapping in AnteriorBrowProjection of just those two polygons by placing their loop UVs in an '
    'existing clear portion of the packed mask. Preserve their shared-edge UV consistency and keep a generous '
    'fully transparent margin for bilinear sampling. Do not alter the packed texture, other UVs, body geometry, '
    'material graph, brow shapes, or intentional brow scar. No other polygon may be changed. '
    'Return strict JSON with rationale and operation_code defining '
    'plan_c140_temple_uv(face_loops, coordinates, transparent_alpha). face_loops maps polygon IDs to loop IDs in '
    'native winding order. coordinates maps those loop IDs to current uv float pairs. transparent_alpha is a '
    'function accepting normalized u and v and returning the packed alpha value at that texel. Return a tuple '
    '(dict[int, tuple[float,float]], diagnostics dict). Give the area explicit padded alpha verification and '
    'place both quads in a small nondegenerate patch with an unbroken shared edge, using face_loops[257] and '
    'face_loops[258]. The harness provides face_vertices indexed by face through a global if needed or you may '
    'use original loop coordinates to detect common edges. No bpy access, I/O, network, magic methods or external '
    'libraries. The genuine measured marks follow. '
    + json.dumps({k: marks[k] for k in dark}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=files, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'uv-workflow', 'texture-workflow'),
    producer_variant='high', timeout_sec=420, title='Tarin Vey correct isolated secondary brow texture bleed',
)
failure = response_failure(response, model)
operation = _extract_json(response['text'])
with (folder / 'native-c140-temple-uv-response.json').open('x') as output:
    json.dump({'source_file': proof['file'], 'source_sha256': proof['sha256'],
               'measurements': {p.name: digest(p) for p in (proof_path, pigment_path, ray_path, render_path)},
               'attachments': {str(p.relative_to(root)): digest(p) for p in files},
               'prompt': prompt, 'failure': failure, 'response': response}, output, indent=2)
    output.write('\n')
if failure or not operation or not isinstance(operation.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return a scoped UV correction')
print(response['session_id'])
