from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
files = {
    'source': folder / 'saved-c140-temple-uv-validation.json',
    'samples': folder / 'c140-temple-source-face-planes.json',
    'comparison': folder / 'formal-lower-orbit-review/face-gate-report.json',
}

def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {k: json.loads(p.read_text()) for k, p in files.items()}
source = data['source']['saved_foundation']
assert source['sha256'] == data['samples']['candidate_sha256'] == digest(folder / source['file'])
assert not data['comparison']['face_gate_passed']
study = data['samples']['measurements']
renders = study['renders']
images = [Path(r['path']) for r in renders]
assert all(digest(img) == r['sha256'] for img, r in zip(images, renders, strict=True))
images.append(root / 'references/zelda/zelda_face_hair.png')
findings = [d['observed'] for d in data['comparison']['aggregate']['defects']
            if d['region'] == 'face' and ('jaw' in d['observed'].lower() or 'chin' in d['observed'].lower())]
depths = (-64, -56, -48, -40, -32, -24, -16, -8, 0, 8, 16)
profile = {}
for side, heights in study['lateral_x_by_y_and_z_mm'].items():
    profile[side] = {z: [round(row.get(str(y), {}).get('mm', 0), 1) if str(y) in row else None for y in depths]
                     for z, row in heights.items() if 1542 <= int(z) <= 1606}
prompt = (
    'Load native character-artist, stylized-style, sculpting and retopology. Sculpt the broad transition from side cheek '
    'through the rear mandibular angle into the neck in the actual temple-corrected Blender scene of Tarin Vey, an original '
    'young adult fantasy warden. The first three attachments are current neutral clay, and the final image is only a form-quality '
    'benchmark. Preserve original identity, ear root, neck silhouette and squared chin. The near side reads as a broad '
    'soft slab in three-quarter and profile, with little distinction between side cheek, jaw and neck. Work across a '
    'connected lateral region to carve a clear rising jaw plane and a shallow restrained submandibular turn, preserving '
    'a young adult jaw with no harsh concave ditch. Drive the result from the current measured cross-sections rather '
    'than from the lip seam. Keep the entire front mouth and chin exact, no eye editing. The measured surface about Y '
    '−16 to +8 mm broadens abruptly from Z 1546 to Z 1570 mm and stays broad higher. Shape a connected transition '
    'with changes of 1.5–3.4 mm, retaining the outermost gonial angle overall (avoid flared or bulky jaw). '
    'Return STRICT JSON rationale and operation_code defining plan_c140_mandibular_turn(points, adjacency, visible, locked, '
    'strength), returning (dict[int, world-metre Vector offsets], diagnostics dict). Blender supplies points keyed by stable '
    'native IDs. Operate only on visible unlocked skin with 0.026<abs(X)<0.073, −0.058<Y<0.025 and 1.544<Z<1.612 m. '
    'Use a smooth regional field across real cheek, jaw and neck, not a single sculpt spot. Only X/Y motion, max total 4.2 mm. '
    'Deformations taper to zero above, below and at the boxed edges. Never touch lip or chin center, the separate ear or '
    'eye meshes and any mask-protected points. Strength .7 or 1.0. Do not mutate meshes, access Blender, use IO or import '
    'external modules. Measured X widths are absolute native positions, negative Y forward. '
    + json.dumps({'depths_mm': depths, 'measured_x_by_side_and_z_mm': profile, 'review_findings': findings}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='high', timeout_sec=530, title='Tarin Vey define the side jaw and neck transition',
)
failure = response_failure(response, model)
result = _extract_json(response['text'])
with (folder / 'native-c140-mandibular-turn-response.json').open('x') as stream:
    json.dump({'source_file': source['file'], 'source_sha256': source['sha256'],
               'inputs': {p.name: digest(p) for p in files.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not result or not isinstance(result.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return a structural mandibular operation')
print(response['session_id'])
