from hashlib import sha256
import json
from pathlib import Path
import sys

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
arguments = sys.argv[1:]
assert arguments in ([], ['--jaw-fold'])
jaw_fold = bool(arguments)
name = 'jaw-fold' if jaw_fold else 'malar-jaw'
inputs = {
    'source': folder / 'saved-c140-dorsal-lower-planes-validation.json',
    'atlas': folder / 'c140-malar-jaw-surface-atlas.json',
    'gate': folder / 'formal-dorsal-lower-planes-review/face-gate-report.json',
    'render_evidence': folder / 'formal-dorsal-lower-planes-review/renders/evidence.json',
    'prior_socket_review': folder / 'native-c140-socket-cheek-side-exposure-blind-review/independent-review.json',
    'prior_muzzle_review': folder / 'native-c140-lip-structure-contact-corrected-blind-review/independent-review.json',
    'design': base / 'design-spec.md',
}
if jaw_fold:
    inputs.update({
        'fold_trace': folder / 'c140-jaw-fold-ray-attribution.json',
        'malar_jaw_validation': folder / 'native-c140-malar-jaw-validation.json',
        'malar_jaw_review': folder / 'native-c140-malar-jaw-blind-review/independent-review.json',
    })


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {name: json.loads(path.read_text()) for name, path in inputs.items() if name != 'design'}
saved = data['source']['saved_foundation']
source = folder / saved['file']
assert digest(source) == saved['sha256'] == data['atlas']['candidate_sha256'] == data['gate']['candidate_sha256']
assert data['atlas']['source_reopen_sha256'] == digest(inputs['source'])
assert data['atlas']['review_sha256'] == digest(inputs['gate'])
assert data['gate']['design_spec_sha256'] == digest(inputs['design']) and not data['gate']['face_gate_passed']
assert all(data[name]['source_sha256'] == saved['sha256'] for name in ('prior_socket_review', 'prior_muzzle_review'))
selected = {'face_face_front.png', 'face_face_side.png', 'face_material_face_three_quarter.png'}
renders = [r for r in data['render_evidence'] if Path(r['path']).name in selected] + data['atlas']['measurements']['renders']
assert len(renders) == 7 and all(digest(Path(r['path'])) == r['sha256'] for r in renders)
images = [Path(r['path']) for r in renders] + [root / 'references/zelda/zelda_face_hair.png']
chart_data = data['atlas']['measurements']['charts']
measurements = {}
for angle, table in chart_data['L'].items():
    rows = {}
    for grid_id, record in table.items():
        u, z = map(int, grid_id.split(','))
        if u % 6 == 0 and (z - 1548) % 9 == 0:
            rows.setdefault(z, {})[u] = [round(record['depth_mm'], 2), [round(v, 2) for v in record['normal']]]
    measurements[angle] = rows

prompt = (
    'Load the named native Blender skills. Resculpt the actual stylized face of Tarin Vey, an original young adult '
    'bridge warden. The first seven views depict his current verified Blender source and last is a quality benchmark '
    'only. Give the broad cheekbone a coherent run into the lateral face and onto the jaw, with a readable frontal '
    'tapered-square jaw. This is a whole cheek-to-jaw form correction over several centimetres. The face currently '
    'shows a narrow medial cheek highlight separate from the much darker hollow below, followed by a broad angular '
    'slab turning toward the chin. The preceding near-eye shell, dry eyelid and posterior high-cheek pass did not '
    'help: translating the high wedge backwards or sideways concentrated the narrow highlight and exposed the dip. '
    'The orbital aperture, globe, all registered lids, nose and lips and scar are frozen in this change. Preserve '
    'the young adult identity, visible cheekbone apex, established tapered jaw, outer silhouette and neck profile. '
    'Use the measured sectional curves to identify the depth slope into the shadow under and beside the medial ridge. '
    'Keep the apex within roughly 1.2 mm; add overlapping anterior and outward support across its lower and lateral '
    'flank and spread the change over 20–40 mm in Z and around the side, so the broad warm plane rolls into the '
    'side face with no secondary cheek line or loss of the under-eye edge. Do not create a puffy slab or drag the '
    'midface toward the mouth. Then fair the visible oblique turn at the front half of the mandibular edge broadly '
    'into outer chin and ramus, while preserving a deliberate lower jaw contour. The area below z1539, the central '
    'chin, collar and mouth commissures are pinned. A regional sculpt with 3–5.5 mm layer changes in the cheek and '
    '2–3.5 mm lateral or vertical changes guiding the jaw is appropriate; thin distributed changes do not suffice. '
    'Use a measured surface correction that distributes gradients across both front/oblique charts and uses the '
    'lateral chart to keep the jaw strongly connected. Ensure a C1 or smoother world-space deformation. Blender '
    'has no sculpt symmetry toggling during execution. Keep right and left appropriately coherent without mirroring '
    'vertices or reassigning existing asymmetry. Avoid new pinches, isolated bulges, wiped bone structure, deeper '
    'hollows, face crossings, brow contact, heavier mandible or profile drift. Evaluate in both obliques. '
    'Return strict JSON with rationale and operation_code implementing plan_tarin_malar_jaw(points, allowed, pinned, '
    'strength). points maps native IDs to original evaluated world vectors in metres. Return (offsets, diagnostics). '
    'offsets maps only allowed unpinned native IDs to DISPLACEMENT vectors in metres. Use only math and mathutils. '
    'Maximum vector 6.4 mm, transverse XZ magnitude <=4.1 mm. Strengths .72 and 1. Use the supplied data as '
    'inspiration for defining smooth operating shape, and specify expected deltas at your cheek and jaw landmarks. '
    'The 0 degree table gives depth -Y at U=|X|; for 48 degrees U=|X|cos(48)+Ysin(48) and depth '
    '=|X|sin(48)-Ycos(48); at 90 degrees U=Y and depth=|X|. Each sample gives [depth_mm, world_normal]. '
    'Z and U are mm. Negative Y is anterior. Across the face, the 48 degree table shows how depth and gradient '
    'turn from the malar plane into the tapering jaw. '
    + json.dumps({'left_surface_charts_by_angle_and_height': measurements}, separators=(',', ':'))
)
if jaw_fold:
    trace_record = data['fold_trace']
    assert trace_record['candidate_sha256'] == saved['sha256']
    assert trace_record['source_reopen_sha256'] == digest(inputs['source'])
    assert data['malar_jaw_validation']['source_sha256'] == data['malar_jaw_review']['source_sha256'] == saved['sha256']
    review = _extract_json(data['malar_jaw_review']['response']['text'])
    assert data['malar_jaw_review']['panels'][review['preferred_candidate']] == 'source'
    trace = trace_record['measurements']
    summary = {
        'face_native_vertices': trace['face_native_vertices'],
        'vertex_world_mm': trace['vertices_world_mm'],
        'fold_point_max_step_deg': {side: patches['fold_point']['strongest_neighbor_normal_steps_degrees'][0][0]
                                    for side, patches in trace['views'].items()},
        'right_lower_fold_max_step_deg': trace['views']['R']['lower_fold']['strongest_neighbor_normal_steps_degrees'][0][0],
    }
    prompt = (
        'Load the native Blender character sculpting skills. Resolve a visible angular triangular notch on both '
        'sides of the jaw-to-neck transition of original Tarin Vey. These actual Blender images show the current '
        'editable face. The last image is a benchmark only. A prior broad facial pass was independently rejected '
        'and missed the sharp notch completely. Maintain the original cheek, jaw silhouette, head shape, neck girth, '
        'attached collar, nose, mouth, eyes and scar. Fix the underside turn as an organic deliberate jaw surface. '
        'The exact camera-ray attribution confirmed the fold lies on original skin, concentrated on L faces '
        '5190/5202 and R 6028/6040. The two pairs share a matching edge at native L 10086–10087, R 9247–9248. '
        'The steps around the fold are up to 60 and 34 degrees respectively. The neighboring lower receiving faces '
        'are L 5212 and R 6050. The skin cross section has a severe sharp inward dip around the shared diagonal '
        'near [|X| 55–61, Y +16–23, Z1560–1575] mm. The old broad op stopped positive Y at +16mm, before the site. '
        'Use the exact vertices and adjacent anchors below. Solve a smoothly rounded outward support for that folded '
        'skin fan, both upper and lower portions, while maintaining adequate jaw-to-neck relief and collar distance. '
        'Estimate a fair X at the common edge from surfaces on both sides in the YZ plane or a comparable method. '
        'The shared edge and receiving fan can move coherently with smoother fade across their neighbors. Preserve '
        'the exterior corner of chin, active shape-key history, scalp and ear attachments. The vertices below the '
        'collar or at z1540 and below are not editable. Keep unintended second hard ridges from forming at the rim '
        'of the corrected patch. Aim to reduce the sharply visible block edge by at least one third from both sides. '
        'Retain actual asymmetry and the jaw silhouette from front as well as profile. Do not resculpt the broad '
        'cheek or prior eyelid trials. Do not change topology or materials. '
        'Return JSON with rationale and operation_code implementing plan_tarin_jaw_fold(points, allowed, pinned, '
        'strength) returning (offsets, diagnostics). points maps native IDs to source world Vector metres, offsets '
        'maps allowed unpinned native IDs to world metre displacement vectors. Use only math/mathutils. Max vector '
        '6.4 mm and max transverse XZ magnitude 4.1 mm. Moderate .72, full 1. Typical moves 2–4 mm, preserving '
        'adjacent support and field taper. Z and Y locations in the witness below are exact evaluated millimetres. '
        + json.dumps(summary, separators=(',', ':'))
    )
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450,
    title='Tarin Vey fair the traced jaw-to-neck fold' if jaw_fold else 'Tarin Vey sculpt the coherent cheek and jaw turn',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / f'native-c140-{name}-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': saved['sha256'],
        'inputs': {str(path.relative_to(base)): digest(path) for path in inputs.values()},
        'images': {str(path.relative_to(root)): digest(path) for path in images},
        'prompt': prompt, 'response': response, 'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the cheek and jaw sculpt')
print(response['session_id'])
