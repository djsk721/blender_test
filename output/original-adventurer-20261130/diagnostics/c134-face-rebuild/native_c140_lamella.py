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
    'reblock_reopen': folder / 'saved-c140-facial-reblock-foundation-validation.json',
    'rails': folder / 'c140-facial-reblock-orbital-sections.json',
    'lower_sections': folder / 'c140-facial-reblock-lower-sections.json',
    'formal': folder / 'formal-facial-reblock-review/face-gate-report.json',
    'renders': folder / 'formal-facial-reblock-review/renders/evidence.json',
    'design': base / 'design-spec.md',
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {role: json.loads(path.read_text()) for role, path in files_by_role.items() if role != 'design'}
source = data['reblock_reopen']['saved_foundation']
assert digest(folder / source['file']) == source['sha256']
for role in ('rails', 'lower_sections'):
    assert data[role]['source_sha256'] == source['sha256']
    assert data[role]['source_snapshot_sha256'] == digest(files_by_role['reblock_reopen'])
assert data['formal']['candidate_sha256'] == source['sha256'] and not data['formal']['face_gate_passed']
assert data['formal']['design_spec_sha256'] == digest(files_by_role['design'])
render_names = {'face_face_front.png', 'face_face_side.png', 'face_face_three_quarter.png',
                'face_material_face_three_quarter.png'}
images = [Path(r['path']) for r in data['renders'] if Path(r['path']).name in render_names]
assert len(images) == len(render_names)
assert all(digest(image) == next(row['sha256'] for row in data['renders'] if row['path'] == str(image)) for image in images)
images.append(root / 'references/zelda/zelda_face_hair.png')
left_rows = data['rails']['measurements']['registered_rails']['L']
samples = {row['column']: [row['anchor_mm'], [r['relative_mm'] for r in row['rails'][:9]]]
           for row in left_rows if row['column'] in (2, 10, 16, 22, 29, 35, 42, 46, 54, 61)}
prompt = (
    'Load the requested native Blender skills. Sculpt anatomically connected eyelid margins for original young adult '
    'bridge warden Tarin Vey from his latest editable Blender scene. Its images are attached; final image is for form '
    'quality only. Independent review finds the eye still reads as a smooth insert, the lower moving rim vanishes, '
    'and both corners lack a joined fold. This is a new actual transverse cross-section reconstruction on the '
    'reblocked face, not another broad orbit displacement. The 64 registered rows are ordered orbital columns, each '
    'with rails 0 at adjacent skin through 7 at wet globe entry, 8–12 inside. On central lower rail 6, the visible '
    'dry width in frontal Z is only ~0.34 mm from rail 7 while it projects ~1.85 mm in Y, leaving an edge-on ramp. '
    'Re-aim its cross-section so it has a real visible width and controlled fold: e.g. rail 6 about 0.80–1.05 mm '
    'below rail 7 and ~1.15–1.5 mm forward, rail 5 about 1.65–1.95 mm below and ~1.9–2.25 mm forward. Use coherent '
    'signed rail positions, gradual transitions, and the actual width/local clearance in each column. Dial this '
    'toward the old form along the corners, then taper both arcs together around a defined medial and temporal fold. '
    'Use the upper lid to counter excessive roll while preserving a distinguishable rounded moving margin; '
    'use a thinner upper cross-section or dress its crease only where it supports both corner ends. Keep the '
    'globe, all rails 7–12, iris, neutral expression, lens fit, brow scar, cheek, nose, waist, and shirt fixed. '
    'Do not add lines, materials, separate geometry, or expand the aperture. Protect the world shape at pinned '
    'landmarks and blend rail 0 into untouched surrounding skin. No topology edits. Limit X/Z drift to 1.5 mm '
    'and total motion to 3.1 mm. Give a visually meaningful new curved lid cross-section that tests a clearer '
    'rim at portrait scale and no heavy ridge and no new intersections. Return strict JSON with rationale and '
    'operation_code. Implement plan_tarin_lamella(points, orbits, adjacency, editable, pinned, signed_globe, strength) '
    'returning dict[int, world-metre Vector offset] and diagnostics dict as a tuple. strength is .7 or 1. '
    'points and orbits map stable Blender mesh IDs, editable/pinned sets, signed_globe(side, point) gives signed '
    'distance in metres. mathutils and math only. Do not use Blender context or filesystem. Negative Y is anterior, '
    'X mirrored by side, +Z is taller. Left samples below are XYZ anchor and relative rails 0–8, all in mm. '
    'Right topology is mirrored with reversed column order. '
    + json.dumps(samples, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey reconstruct visible eyelid cross sections and both junctions',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-lamella-response.json').open('x') as stream:
    json.dump({'source_file': source['file'], 'source_sha256': source['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the eyelid lamella operation')
print(response['session_id'])
