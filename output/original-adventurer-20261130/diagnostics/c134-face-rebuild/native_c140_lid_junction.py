from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
files_by_role = {
    'save': folder / 'saved-c140-orbital-frame-foundation-validation.json',
    'rails': folder / 'c140-refined-orbital-sections.json',
    'lower': folder / 'c140-orbital-frame-lower-sections.json',
    'gate': folder / 'formal-orbital-frame-review/face-gate-report.json',
    'comparison': folder / 'native-c140-orbital-frame-stabilized-blind-review/independent-review.json',
}

def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {role: json.loads(path.read_text()) for role, path in files_by_role.items()}
proof = data['save']['saved_foundation']
gate = data['gate']
assert proof['sha256'] == data['lower']['source_sha256'] == gate['candidate_sha256'] == digest(folder / proof['file'])
assert gate['technical_passed'] and not gate['face_gate_passed']
assert not data['comparison']['failure'] and digest(files_by_role['comparison']) == proof['review_sha256']
formal = [json.loads((base / r).read_text()) for r in gate['reviews']]
issues = [item['observed'] for reviewer in formal for item in reviewer['defects']
          if item['severity'] == 'MAJOR' and item['region'] in ('eyes', 'face')]
variant, = data['save']['measurements']['variants']
assert variant['technical_pass'] and variant['label'] == 'moderate'
offsets = variant['offsets_world_um']
rail_sections = {}
for side, rows in data['rails']['measurements']['registered_rails'].items():
    rail_sections[side] = {}
    for row in rows[1::4]:
        entries = row['rails']
        anchor_delta = offsets[str(entries[7]['id'])]
        relative = []
        for r in entries[:8]:
            shift = offsets.get(str(r['id']), [0, 0, 0])
            relative.append([round(x+(a-b)*.001, 4) for x, a, b in zip(r['relative_mm'], shift, anchor_delta, strict=True)])
        rail_sections[side][row['column']] = relative
profiles = {}
for side, rows in data['lower']['measurements']['surface_sections'].items():
    profiles[side] = {
        str(row['x_mm']): [[p['z_mm'], p['surface_y_mm'], round(p['normal'][2], 4)]
                           for p in row['profile'][-8:]]
        for row in rows if round(abs(row['x_mm'])) in (27, 31, 35, 39)
    }
render_records = json.loads((files_by_role['gate'].parent / 'renders/evidence.json').read_text())
want = ('face_front_material', 'face_three_quarter_material', 'face_side', 'face_three_quarter')
images = [Path(next(row['path'] for row in render_records if row['view'] == v)) for v in want]
assert all(digest(p) == next(r['sha256'] for r in render_records if r['path'] == str(p)) for p in images)
images.append(root / 'references/zelda/zelda_face_hair.png')

prompt = (
    'Load native character-artist, sculpting, retopology and stylized-style. Sculpt anatomically joined eyelid '
    'returns on this actual original adult warden. The current broader orbital frame passed geometry checks and removed '
    'the old puffy rings, but the formal review found exposed-looking globes, thin rims and soft corner turns. The '
    'source is the attached moderate frame, with both eyes set back .875 mm and exact original frontal XZ. Relative to '
    'the old face the new dry lower R5 and R6 moved back an average of 2.14 and 1.74 mm, and upper R5 and R6 moved '
    'back 2.59 and 1.79 mm. Keep the existing globes, contact band, skull, brow scar, aperture, mouth and gaze. '
    'Model a defined but narrow rounded lower-roll and upper edge on dry rails 4–6 and carry them through the '
    'inner and outer corner turns. Recover about .7–1.3 mm of forward relief on the appropriate compact lower '
    'and upper lid surfaces without restoring the prior swollen shelf. The raised upper cheek should gently turn '
    'into that roll rather than remain a lump. Soften its most projecting local support by roughly 1–2 mm where a '
    'measured bump interrupts continuity. Keep the two rim slopes continuous. The final image is a quality '
    'benchmark only. Maintain the original broad masculine warden expression and stylization. '
    'Return STRICT JSON with rationale and operation_code defining '
    'plan_c140_lid_junction(points, orbits, adjacency, editable, locked, signed_globe, strength). Return '
    '(dict[int, world-metre Vector offset], diagnostics dict). points maps native IDs, orbits maps L/R to 64x13 '
    'cyclic registered rows, adjacency is the native edge graph, editable and locked are sets. signed_globe(side, '
    'point) queries the current world globe signed distance. Positive outside. Sculpt dry 0–6 and visibly adjacent '
    'cheek only, zero movement on wet 7–12. Max total movement 3.6 mm, max XZ 1.0 mm. Use .7 and 1.0 strengths. '
    'Do not mutate meshes, access Blender state, I/O or external modules. Evaluate both sides and acknowledge '
    'if inadequate safe coverage, do not invent any render or validation result. Current orbital and lower-face '
    'measurements below in mm. '
    + json.dumps({'dry_profiles_relative_to_wet': rail_sections, 'lower_sections': profiles,
                  'independent_formal_findings': issues}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'sculpting', 'retopology', 'stylized-style'),
    producer_variant='high', timeout_sec=530, title='Tarin Vey join the eyelid returns on the revised orbital structure',
)
failure = response_failure(response, model)
result = _extract_json(response['text'])
with (folder / 'native-c140-lid-junction-response.json').open('x') as stream:
    json.dump({'source_file': proof['file'], 'source_sha256': proof['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not result or not isinstance(result.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the fitted lid-junction operation')
print(response['session_id'])
