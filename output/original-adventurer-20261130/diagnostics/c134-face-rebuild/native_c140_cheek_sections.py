from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


folder = Path(__file__).resolve().parent
base = folder.parent.parent
root = Path.cwd()
proof = folder / 'saved-c140-collar-rim-validation.json'
atlas = folder / 'c140-collar-rim-midface-surface.json'
gate = folder / 'formal-collar-rim-review/face-gate-report.json'
comparison = folder / 'native-c140-midface-surface-refit-validation.json'
review_path = folder / 'native-c140-midface-surface-refit-blind-review/independent-review.json'
inputs = (proof, atlas, gate, comparison, review_path, base / 'design-spec.md')
saved = read(proof)['saved_foundation']
source = folder / saved['file']
source_hash = digest(source)
formal, measured, original, review = (read(p) for p in (gate, atlas, comparison, review_path))
assert source_hash == saved['sha256'] == measured['candidate_sha256'] == formal['candidate_sha256']
assert source_hash == original['source_sha256'] == review['source_sha256']
assert not formal['face_gate_passed'] and not review['failure']
assert measured['source_reopen_sha256'] == digest(proof) and measured['review_sha256'] == digest(gate)
assert review['validation_sha256'] == digest(comparison)
finding = _extract_json(review['response']['text'])
assert review['panels'][finding['preferred_candidate']] == 'source'
baseline, = (row for row in original['study']['variants'] if row['label'] == 'source')
views = {
    ('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay'),
    ('nose_left_quarter', 'clay'), ('nose_right_quarter', 'clay'), ('nose_front', 'clay'),
}
frames = [r for r in baseline['renders'] if (r['view'], r['mode']) in views]
assert len(frames) == len(views) and all(digest(Path(r['path'])) == r['sha256'] for r in frames)
images = [Path(r['path']) for r in frames] + [root / 'references/zelda/zelda_face_hair.png']
front = measured['measurements']['view_sections']['0']
sections = {
    side: {
        z: {
            x: [round(record['xyz_mm'][1], 2), [round(n, 3) for n in record['normal']]]
            for x in range(24, 64, 6) if (record := front.get(f'{sign * x},{z}')) is not None
        } for z in range(1608, 1649, 4)
    } for side, sign in (('L', 1), ('R', -1))
}
prompt = (
    'Load the assigned native Blender skills. Correct the segmented midface plane of original adult Tarin Vey. '
    'The first six Blender previews show the actual existing head. The last image is a form benchmark for coherent '
    'shadow shapes only. Maintain the original broad nose, eye spacing, warm complexion, scar, tapered jaw and alert '
    'neutral expression. Reviewers identified a concentrated bright wedge under the outer lower lid and a much darker '
    'area separating that wedge from the malar turn into the side of the face. Adding individual cheek bulges or '
    'moving the entire wedge amplified the isolated highlight. Previous cheek edits coupled to a bridge change; this '
    'step will freeze the entire nasal silhouette and keep both eye apertures and actual glaze/optics fixed. '
    'Use a different construction: reconstruct the cheek surface in absolute anterior depths from smooth cross-sections '
    'with two protected end tangents, evaluating a 2D spline, a smoothly weighted local polynomial surface fit, or a '
    'comparable continuous target. In front chart at Z1628, the left cheek triangle normal changes abruptly from '
    '[.22,-.97,-.02] at X42 to [.62,-.69,-.38] at X48. The smooth bend should start earlier medially, end later '
    'laterally, and loft from the lower cheek at Z1613 into the orbital support without a second dip. The lower orbital '
    'crease and malar presence should remain legible. The old bright wedge was around |X| 35–46, Z1626–1638. '
    'Reshape its connected plane and the lateral receiving shoulder simultaneously. Reconstruct the depth relative '
    'to actual available points on each side so residuals preserve deliberate identity and mild asymmetry. Derive your '
    'target from source chart gradients and blended measured station depths; avoid an arbitrary inflated Gaussian bump '
    'or a pointwise relaxation that follows the same faceted topology. Joint smoothing horizontally and vertically '
    'should yield clearly wider transitions in both near quarters. Feather low-spatial-frequency corrections near '
    'the original orbital, nasal, mouth and side anchors. This is a real form correction across the cheek, not a '
    'material effect. Compare two meaningful reads: "loft" aims for broader, continuous convex sweep; "plane" retains '
    'a clearer diagonal shoulder but extends it toward the side with a gradual bend. A regional intervention of '
    'about 2–4.8 mm depth can be appropriate where it reduces curvature concentration. Keep anchored controls '
    'and nasal section x<=.024 untouched, no X/Z moves in this stage, and no changes above Z1645 or below Z1603. '
    'The solver must be practical in Blender Python, work on real irregular native vertices, skip hidden/opposing '
    'surfaces and preserve circumferential support. Check physical taper around pinned orbit vertices. Report before/'
    'target depths in mm for both cheeks and predicted smoothing of the medial-lateral normal turn. '
    'Return strict JSON including rationale and operation_code defining '
    'plan_tarin_cheek_sections(points, adjacency, allowed, pinned, profile, variant), returning (offsets, diagnostics). '
    'points maps native mesh IDs to world Vectors in metres; adjacency maps native ID to actual connected neighbors. '
    'allowed already excludes attached parts, mouth, nose, orbit rows and all other frozen supports. pinned is a '
    'set of protected native IDs; profile is the unchanged central nose slices. offsets is sparse native-delta vectors '
    'in metres. Use only math/mathutils. X/Y/Z are lateral/anterior/up, world negative Y anterior. The following '
    'real profile data give [world Y in mm, triangle normal XYZ] and prior blind findings. '
    + json.dumps({'front_sections': sections, 'previous_findings': finding['unresolved_face_defects']}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=340, title='Tarin Vey loft measured malar sections into the cheek',
)
failure = response_failure(response, model)
answer = _extract_json(response['text'])
receipt = {
    'source_file': source.name, 'source_sha256': source_hash, 'response': response, 'prompt': prompt,
    'inputs': {str(p.relative_to(base)): digest(p) for p in inputs},
    'images': {str(p.relative_to(root)): digest(p) for p in images}, 'failure': failure,
}
with (folder / 'native-c140-cheek-sections-response.json').open('x') as stream:
    json.dump(receipt, stream, indent=2)
    stream.write('\n')
if failure or not answer or not isinstance(answer.get('operation_code'), str):
    raise RuntimeError(failure or 'The native production session returned no cheek surface construction')
print(response['session_id'])
