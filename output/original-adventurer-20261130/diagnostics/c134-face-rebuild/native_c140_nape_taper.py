from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
sections_path = folder / 'c140-refined-nape-sections.json'
source_path = folder / 'saved-c140-refined-face-foundation-validation.json'
gate_path = folder / 'formal-refined-review/face-gate-report.json'
scalp_path = folder / 'scalp-contact-validation.json'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


sections = json.loads(sections_path.read_text())
saved = json.loads(source_path.read_text())['saved_foundation']
gate = json.loads(gate_path.read_text())
assert saved['sha256'] == sections['source_sha256'] == gate['candidate_sha256'] == digest(folder / saved['file'])
assert sections['source_snapshot_sha256'] == digest(source_path)
assert gate['technical_passed'] and not gate['face_gate_passed']
present = json.loads(scalp_path.read_text())['study']
skin = 'SM_BaseBody'
scalp = 'SM_Hair_CroppedScalp'
assert present['hair_validation'][scalp]['fingerprint'] == saved['reopened_geometry']['other_meshes'][scalp]
earlier_rear = next(row for row in present['variants']['seated'] if row['view'] == 'face_rear')
side = next(row for row in json.loads((gate_path.parent / 'renders/evidence.json').read_text())
            if row['view'] == 'face_side')
files = [Path(earlier_rear['path']), Path(side['path']), root / 'references/zelda/zelda_face_hair.png']
assert digest(files[0]) == earlier_rear['sha256'] and digest(files[1]) == side['sha256']
local = sections['measurements']['nape_vertices'][scalp]
profiles = {}
for x, rows in sections['measurements']['rear_profiles'].items():
    if abs(int(x)) > 56 or int(x) % 8:
        continue
    lower = [row for row in rows if row['visible'] == scalp and skin in row['surface_y_mm']]
    if lower:
        profiles[x] = [[row['z_mm'], row['surface_y_mm'][skin], row['surface_y_mm'][scalp]] for row in lower[:7]]
examples = [r for _, r in sorted(local.items(), key=lambda item: item[1]['world_mm'][2])
            if abs(r['world_mm'][0]) < 43 and r['world_mm'][2] < 1660 and r['exposed_to_rear']][::8]

prompt = (
    'Load native character-artist, sculpting, retopology and stylized-style. Improve only the close-cropped '
    'scalp-to-skin transition at the nape of Tarin Vey, an original adult fantasy warden, as part of the ongoing head '
    'sculpt. Image 1 is a prior scalp fit test with the identical evaluated CroppedScalp used on the current source. '
    'Image 2 is the current head profile. Image 3 is a form-quality benchmark only. The broad dark oval remains in the '
    'rear view. Actual Blender sections show close skin attachment near the lower edge, with center edge 18 mm below '
    'the edge at X ±40 mm. Shape a softer, shallower nape edge and thickness transition. Keep a genuine low tapered '
    'short-hair coverage and retain the broad asymmetrical crown sweep, existing nape curl, material and sideburns. '
    'Blend the localized lift to zero toward the behind-ear side. Aim to raise the exposed lower center contour by '
    'roughly 6–10 mm while keeping the silhouette above Z 1.690 m and around the ears. Preserve the closed shell, '
    'existing topology, skin and other meshes. Do not add separate bands or change any shader. '
    'Return JSON with rationale and operation_code implementing '
    'plan_nape_edge(points, adjacency, visible, locked, rear_skin, strength). '
    'Return (dict[int, Vector world-metre offsets], diagnostics dict). points is the full evaluated cropped scalp by stable '
    'vertex ID. Masks restrict changes to Y > .035 m, |X| < .052 m and 1.615 < Z < 1.690 m. visible denotes the whole '
    'wrapped shell in that region, including buried vertices; translate the local shell continuously to avoid a fold '
    'or reversing face. rear_skin(x,z) returns Y in world metres of the topmost rear skin or None. Make resulting Y '
    'follow the local curved skin on both shell sides so continuous outer shell clearance is retained and hidden return '
    'points remain hidden. Avoid hard cutoffs or leaving points lighter than the mask edge. No scene access, I/O, or magic '
    'methods. Use stdlib and mathutils only. Total vertex moved distance <= .012 m. Two strengths .7 and 1.0. Actual '
    'rear sections values are x columns, then [z, skin y, scalp y] in mm. Sample shell vertices include adjacency and local '
    'distance to the underlying skull. '
    + json.dumps({'rear_sections': profiles, 'example_vertices': examples}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=files, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'sculpting', 'retopology', 'stylized-style'),
    producer_variant='high', timeout_sec=530, title='Tarin Vey taper the current short scalp at the nape',
)
failure = response_failure(response, model)
operation = _extract_json(response['text'])
with (folder / 'native-c140-nape-taper-response.json').open('x') as output:
    json.dump({'source_file': saved['file'], 'source_sha256': saved['sha256'],
               'measurements': {p.name: digest(p) for p in (sections_path, source_path, gate_path, scalp_path)},
               'attachments': {str(p.relative_to(root)): digest(p) for p in files},
               'prompt': prompt, 'failure': failure, 'response': response}, output, indent=2)
    output.write('\n')
if failure or not operation or not isinstance(operation.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return a structured nape operation')
print(response['session_id'])
