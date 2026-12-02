from hashlib import sha256
import json
from pathlib import Path
import sys

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


directory = Path(__file__).resolve().parent
base = directory.parent.parent
root = Path.cwd()
outer = sys.argv[1:] == ['--outer']
assert not sys.argv[1:] or outer
proof = directory / 'saved-c140-collar-rim-validation.json'
atlas = directory / 'c140-collar-rim-mouth-seam.json'
gate = directory / 'formal-collar-rim-review/face-gate-report.json'
comparison = directory / 'native-c140-lip-chin-refit-blind-review/independent-review.json'
prior_trial = directory / 'native-c140-lip-chin-refit-validation.json'
inputs = (proof, atlas, gate, comparison, prior_trial, base / 'design-spec.md')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


retained = read(proof)['saved_foundation']
source = directory / retained['file']
probe, blind, prior = read(atlas), read(comparison), read(prior_trial)
assert digest(source) == retained['sha256'] == probe['candidate_sha256'] == blind['source_sha256']
formal = read(gate)
assert not blind['failure'] and not formal['face_gate_passed'] and formal['candidate_sha256'] == retained['sha256']
assert probe['review_sha256'] == digest(comparison) and blind['validation_sha256'] == digest(prior_trial)
original, = (row for row in prior['study']['variants'] if row['label'] == 'source')
views = {('face_front','lookdev'), ('face_three_quarter','lookdev'), ('muzzle_frontal','lookdev'),
         ('muzzle_frontal','clay'), ('muzzle_profile','lookdev')}
frames = [row for row in original['renders'] if (row['view'], row['mode']) in views]
assert len(frames) == 5 and all(digest(Path(row['path'])) == row['sha256'] for row in frames)
images = [Path(row['path']) for row in frames] + [root / 'references/zelda/zelda_face_hair.png']
pairs = {'image_left': [[8653,8652], [8650,8649]], 'image_right': [[9491,9490], [9488,9487]]}
geometry = probe['measurements']
coordinates = {}
for side, supports in pairs.items():
    coordinates[side] = {i: geometry['witness_vertices_mm'][str(i)] for pair in supports for i in pair}
profile = {
    name: [[column['x_mm'], column['sampling_thickness_mm'],
            column['upper_front_boundary']['triangle'], column['lower_front_boundary']['triangle']]
           for column in view['opening_columns']
           if round(column['x_mm'] * 10) % 5 == 0 and column['upper_front_boundary'] and column['lower_front_boundary']]
    for name, view in geometry['views'].items()
}
prompt = (
    'Use the assigned native Blender skills. Correct a real submillimeter defect in original adult Tarin Vey. '
    'The first five attachments are the exact retained master, last is a form-quality benchmark. Prior lip-volume '
    'drafts either changed the profile undesirably or were visually tied. The latest independent reviewer found '
    'a shared darker notch along the image-left portion of the relaxed lip seam. Longitudinal Blender ray '
    'sampling found a small slit concentrated near X=-7.2 mm, up to .20mm at the sampled columns. Its upper '
    'native face is [8848,8653,8650]; lower [8906,8649,8652]. The actual inner paired points 8653 and 8652 '
    'have source Z separation .16475mm. Pair 9491 and 9490 at the opposite side has .144mm. Adjacent medial '
    'pairs have only .014–.021mm separation, and must not move. Keep normal slight closure shadow, '
    'expression, exterior lip crest, corners, facial profile and chin; preserve height of the line at rest. '
    'Use constrained paired vertical convergence on the inner contact points. For "focal" move left only, '
    'with a roughly .095–.115mm net convergence. For "paired" also harmonize the visible opposite side, '
    'with about .07–.095mm net convergence there and about .105–.125mm at the left. Split between upper and '
    'lower so the seam center stays stable. Leave a positive native Z margin >=.025mm at the edited pairs '
    'and avoid opposite overlapping faces. Leave the adjacent inner supports and external rails fixed. '
    'Keep the two lip volumes distinct. '
    'Only exact witness IDs {8653,8652,9491,9490} are eligible. Upper points move down, lower points up. '
    'No XY movement. Maximum absolute per-vertex Z displacement .085mm. Return strict JSON with rationale '
    'and operation_code defining plan_tarin_seam_contact(points, allowed, pairs, variant). points maps '
    'native vertex ID to evaluated world Vector in metres; allowed is the four IDs above; pairs is '
    '{image_left: (upper_id, lower_id), image_right: (upper_id, lower_id)}; variants focal and paired. '
    'Return (displacements by ID in metres, diagnostics). Use math/mathutils only, preserve input points, '
    'make no claims about rendered outcome. Three coordinate-matched Blender scans will verify the '
    'same sampled boundaries, lower gap without increasing elsewhere, retained overlap checks and fixed face. '
    'Measured millimetre witnesses follow. '
    + json.dumps({'pairs_xyz_mm': coordinates, 'column_witnesses': profile,
                  'review': _extract_json(blind['response']['text'])['unresolved_face_defects']}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
if outer:
    first_author = directory / 'native-c140-seam-contact-response.json'
    first_trial = directory / 'native-c140-seam-contact-validation.json'
    first_review = directory / 'native-c140-seam-contact-blind-review/independent-review.json'
    pixel_atlas = directory / 'c140-collar-rim-seam-render-attribution.json'
    topology = directory / 'c140-collar-rim-mouth-topology.json'
    inputs += (first_author, first_trial, first_review, pixel_atlas, topology)
    trial, verdict, pixels, topo = (read(p) for p in (first_trial, first_review, pixel_atlas, topology))
    assert trial['author_receipt_sha256'] == digest(first_author) and verdict['validation_sha256'] == digest(first_trial)
    assert pixels['validation_sha256'] == digest(first_trial) and topo['candidate_sha256'] == retained['sha256']
    assert pixels['candidate_sha256'] == verdict['source_sha256'] == retained['sha256']
    assert _extract_json(verdict['response']['text'])['visual_tie']
    source_frame = pixels['measurements']['render']
    image = Path(source_frame['path'])
    assert digest(image) == source_frame['sha256']
    images.insert(-1, image)
    paired, = (row for row in trial['study']['variants'] if row['label'] == 'paired')
    assert paired['technical_pass']
    points_by_id = {}
    for i, row in topo['measurements']['patch'].items():
        x, y, z = row['xyz_mm']
        if 10 <= abs(x) <= 21 and -83 <= y <= -61 and 1580.5 <= z <= 1587:
            points_by_id[i] = row
    witnesses = {
        side: sorted(pixels['measurements']['screen_regions'][side], key=lambda row: row['relative_luminance'])[:5]
        for side in ('left_outer_notch', 'right_outer_notch')
    }
    prompt = (
        'Use the assigned native Blender skills to repair the visible mouth seam on original adult Tarin Vey. '
        'The first five images and extra tight render are the exact current master. Last is a form-quality '
        'benchmark. The previous technical correction halved an inner gap around X±7mm but did not visibly '
        'change the outer crease. The new camera-calibrated rays prove the larger dark triangles at X approximately '
        '±14–17mm HIT the front contact surface at Y about -69mm. They are a recessed shadowed outer lower-lip '
        'contact rail, not the small inner geometric opening. On the negative side the pierced triangle is '
        '[8903,8661,8647]; on the positive side [9743,9485,9499]. '
        'Resolve the faceted shadow by giving the recessed contact point 8661 and its opposite 9499 modest '
        'smooth anterior support. Base the neighboring offsets on the actual topology and paired section. '
        'Think about the station between the lip opening and plain cheek, and leave a small natural continuous '
        'dark line. Relieve the V-shaped dark wedge without completely filling the notch or flattening the '
        'mouth into a weld. Do not change lip width, external crown, nose, outside silhouette or expression. '
        'None of the 15 central mouth closure controls may move in this pass. No external tools or new mesh. '
        'Author "soft_wall" using mainly depth across outer floor and sparse neighboring row, peaking roughly '
        '.5-.8mm at the depressed inner support. "rounded_wall" coordinates a slightly stronger '
        '.8-1.1mm central fill and a lesser corresponding adjustment to the directly opposing upper row '
        'if the real positions support it, with an optional very restrained vertical fairing. '
        'Both variants must fade across adjacent stations and keep outer corners stable. Negative Y anterior. '
        'Allowed IDs correspond to |X|10..21mm, Y -83..-61mm, Z1580.5..1587mm and are included in measured table. '
        'Motion limits: X=0, |Y|<=1.2mm, |Z|<=.18mm. Prefer concentrated floor motions that do not force '
        'any adjacent or opposing surface across another. Earlier generic lips moves produced actual '
        'crossings here, so geometry and closure will be checked by Blender. Return strict JSON with rationale '
        'and operation_code defining refine_tarin_seam_contact(points, adjacency, allowed, variant). '
        'points maps all native IDs to world Vector metres. adjacency maps native ID to adjoining native IDs. '
        'Return a sparse displacement dict in metres and JSON diagnostics, using math/mathutils only. '
        'Some adjacent IDs are outside allowed and must stay still. The harness also replays the separately '
        'verified inner closure under each new variant. Do not move the inner pair yourself. Pixel-attributed '
        'surface and actual native topology follow. '
        + json.dumps({'attributed_pixels': witnesses, 'mouth_surface_world_mm': points_by_id}, separators=(',', ':'))
    )
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=300,
    title='Tarin Vey soften the visible outer mouth contact' if outer else 'Tarin Vey fit the paired native mouth contacts',
)
failure = response_failure(response, model)
answer = _extract_json(response['text'])
name = 'native-c140-seam-contact-outer' if outer else 'native-c140-seam-contact'
with (directory / f'{name}-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': retained['sha256'], 'response': response, 'prompt': prompt,
        'inputs': {str(path.relative_to(base)): digest(path) for path in inputs},
        'images': {str(path.relative_to(root)): digest(path) for path in images},
        'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not answer or not isinstance(answer.get('operation_code'), str):
    raise RuntimeError(failure or 'The native modeling session returned no paired mouth-contact operation')
print(response['session_id'])
