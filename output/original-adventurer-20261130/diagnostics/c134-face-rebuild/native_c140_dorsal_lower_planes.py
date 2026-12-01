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
    'reopened': folder / 'saved-c140-malar-nasal-muzzle-validation.json',
    'planes': folder / 'c140-primary-planes-face-sections.json',
    'gate': folder / 'formal-primary-planes-review/face-gate-report.json',
    'renders': folder / 'formal-primary-planes-review/renders/evidence.json',
    'design': base / 'design-spec.md',
    'tie': folder / 'native-c140-orbital-transition-blind-review/independent-review.json',
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {role: json.loads(path.read_text()) for role, path in files_by_role.items() if role != 'design'}
source = data['reopened']['saved_foundation']
assert digest(folder / source['file']) == source['sha256']
assert data['planes']['candidate_sha256'] == source['sha256']
assert data['planes']['source_reopen_sha256'] == digest(files_by_role['reopened'])
assert data['planes']['review_sha256'] == digest(files_by_role['gate'])
assert data['gate']['candidate_sha256'] == source['sha256'] and not data['gate']['face_gate_passed']
assert data['gate']['design_spec_sha256'] == digest(files_by_role['design'])
assert _extract_json(data['tie']['response']['text'])['visual_tie'] is True
render_names = {'face_face_front.png', 'face_face_three_quarter.png', 'face_face_side.png',
                'face_material_face_three_quarter.png'}
renders = [r for r in data['renders'] if Path(r['path']).name in render_names]
assert len(renders) == len(render_names)
renders += data['planes']['measurements']['renders']
images = [Path(r['path']) for r in renders]
assert all(digest(p) == r['sha256'] for p, r in zip(images, renders, strict=True))
images.append(root / 'references/zelda/zelda_face_hair.png')
grid = data['planes']['measurements']['front_y_by_z_and_x_mm']
columns = ('0', '4', '8', '12', '18', '24', '30', '36', '42', '48', '55')
stations = {z: [row.get(x, {}).get('mm') for x in columns] for z, row in grid.items()}
prompt = (
    'Load the named Blender skills. Finish the distinct nasal bridge and lower-face turns of original adult Tarin Vey. '
    'The actual Blender portraits and matched close-ups show the current editable source. The last image is a form '
    'benchmark only. Three formal independent reviewers said the broad nose still reads as one continuous rounded '
    'arc; they explicitly call for an ANTERIOR 1–2 mm mid-bridge rise while holding broad alae and tip. '
    'The accepted cheek/lip sculpt also improved texture of the cheek planes, so it stays outside new local edits. '
    'Add a broad, shallow anterior rise around z1643–1650 mm, generally x within 0–8 mm, with a gradual taper at '
    'the dorsal sides and over the tip and nasion. The current central Y is -84.414 at z1637, -82.711 at z1642, '
    '-79.559 at z1647, and -76.165 at z1652. Build an earlier convex turn smoothly, no hooked ridge, bump bead, '
    'narrow nose, nostril intrusion, altered eyelid, or far iris obstruction. Preserve central tip near z1627. '
    'Independently refine the philtrum and upper lip peaks very locally around x plus/minus 4–7 mm, z1587–1591, '
    'clarify the lower lip roll and gentle sublabial break around z1569–1575, and make the lower cheek turn quietly '
    'into the side jaw. Keep the restrained neutral expression; keep the visible sealed mouth contact, commissures '
    'and distinct tapered square chin. The current profile remains close between lip forms; use a roughly 0.6–1.4 mm '
    'target for central lip details and a larger smooth 2–3 mm for a broader cheek-to-jaw plane where indicated. '
    'Do not recreate the old stacked lips or produce a neck K-line. All iris, eyelids, orbital planes, ear shape, '
    'hair silhouette, skin shader and brow scar are fixed. Return strict JSON with rationale and operation_code '
    'implementing plan_tarin_dorsal_lower_planes(points, allowed, pinned, strength) and return (dict offsets '
    'by native vertex ID in world metres, diagnostics). points maps all native IDs to world Vectors. Only unpinned '
    'IDs in allowed may move. The Blender validator uses a protected nasal-tip group, all orbital rails, occlusion, '
    'inner lip guard and contour limits. Maximum vector 3.4 mm; XZ shift beneath 1.1mm, preferably Y. '
    'The strengths are .72 and 1. The scope must include the mid-bridge rise. Measured positive X front Y by z in '
    'mm and current facial surfaces follow. Negative Y is anterior. '
    + json.dumps({'x_mm': columns, 'y_mm_by_z_mm': stations}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey shape the anterior dorsal rise and refined lower face',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / 'native-c140-dorsal-lower-planes-response.json').open('x') as stream:
    json.dump({'source_file': source['file'], 'source_sha256': source['sha256'],
               'inputs': {p.name: digest(p) for p in files_by_role.values()},
               'images': {str(p.relative_to(root)): digest(p) for p in images},
               'prompt': prompt, 'response': response, 'failure': failure}, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the shallow dorsal rise and lower facial relief operation')
print(response['session_id'])
