from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


folder = Path(__file__).resolve().parent
base = folder.parent.parent
root = Path.cwd()
proof = folder / 'saved-c140-collar-rim-validation.json'
atlas = folder / 'c140-collar-rim-orbital-visibility.json'
gate = folder / 'formal-collar-rim-review/face-gate-report.json'
prior_trial = folder / 'native-c140-orbital-architecture-refit-validation.json'
prior_review = folder / 'native-c140-orbital-architecture-refit-blind-review/independent-review.json'
inputs = (proof, atlas, gate, prior_trial, prior_review, base / 'design-spec.md')
saved = read(proof)['saved_foundation']
source = folder / saved['file']
trial, review, measurements, formal = (read(file) for file in (prior_trial, prior_review, atlas, gate))
source_hash = digest(source)
assert source_hash == saved['sha256'] == trial['source_sha256'] == review['source_sha256']
assert source_hash == measurements['source_sha256'] == formal['candidate_sha256']
assert review['validation_sha256'] == digest(prior_trial) and not review['failure']
verdict = _extract_json(review['response']['text'])
assert verdict['visual_tie'] is True and not formal['face_gate_passed']

baseline, = (row for row in trial['study']['variants'] if row['label'] == 'source')
requested = {
    ('face_front', 'lookdev'), ('face_three_quarter', 'lookdev'), ('face_side', 'clay'),
    ('eye_corners', 'clay'), ('eyes_three_quarter', 'clay'), ('orbital_profile', 'clay'),
}
frames = [render for render in baseline['renders'] if (render['view'], render['mode']) in requested]
assert len(frames) == len(requested)
assert all(digest(Path(render['path'])) == render['sha256'] for render in frames)
images = [Path(render['path']) for render in frames] + [root / 'references/zelda/zelda_face_hair.png']
stations = {
    side: {
        column: {
            'dry_R3_through_wet_R8_xyz_mm': [
                [round(value, 3) for value in vertex['world_mm']]
                for vertex in row['native_vertices'].values()
            ],
            'quarter_visible_R6_R7_samples_of_eight': row['views']['near_quarter']['visible_skin_strip_samples'],
        } for column, row in columns.items() if int(column) % 4 == 0
    } for side, columns in measurements['measurements']['eyelid_strip'].items()
}
prompt = (
    'Load the assigned native Blender skills. Author a measurable new eyelid construction for original adult Tarin Vey. '
    'The attached first six previews show the actual working Blender head, and the final image is a form-quality '
    'benchmark only. Do not borrow the reference eye shape, hues or character. Three formal reviewers see a pasted-in '
    'globe, ineffective lower rim, and indistinct corners. Skin contact and gaze preservation alone have not made them '
    'read correctly. The prior skin-turn drafts moved contact rails and adjusted individual bands; the stronger drafts '
    'shrank the far eye and folded the temporal band, while corrected drafts tied on visual quality. A prior extra lower '
    'support loop and separate low ridge also did not resolve the cheek merge and produced a second visible contour. '
    'Choose an alternative intervention. This time rebuild the whole dry cross-section using a constrained anterior-depth '
    'curve. Keep the true contact curve R7–R12 exactly fixed, including all aperture XZ coordinates, and hold existing '
    'globe, brow and scar. Use the native R0–R6 as shallow guide stations for a new depth envelope with stable endpoint '
    'tangents and smooth transitions around neighboring columns. Separate the tarsal pad from the outer orbit by '
    'controlling the surface outside the lip too. On the lower half, redistribute the over-projecting outer cheek '
    'support around R2–R4 as a broad continuous roll into the tarsal band, then return to the exact wet edge. Avoid adding '
    'a projected secondary ridge near R4/R5. On the upper half, create a readable moving tarsal plane and one broad '
    'subdued crease without raising a padded shelf. At both corners, taper the surface into the globe contacts with a '
    'shorter round medial and longer temporal turn. Work from existing front depth in negative world Y. Native left C48 '
    'R3 is nearly 2.9 mm anterior to the true contact, and R5 and R6 share depth with each other. The central upper '
    'R3–R6 read a uniform slab. Keep where the positions are justified by the globe and reallocate the depth so a tarsal '
    'roll is readable. Two materially different alternatives are required: "broad" emphasizes a load-bearing, lower '
    'orbicular-to-malar slope, while "crease" emphasizes the controlled upper fold and attached canthi with a slim lower '
    'return. Both should affect enough connected surface to be legible at portrait scale. Use smooth angular envelopes '
    'and actual irregular station distances instead of copying identical offsets around the ring. Treat both eyes '
    'symmetrically in local anatomical space. Some R0 IDs are absent and some R0–R6 vertices are locked for brow support. '
    'Maximum world Y displacement 3.5 mm and no X/Z changes. Preserve old boundary tangent by leaving R0 or its nearest '
    'locked support unchanged. Check signed globe clearance through the supplied callback and back off proposals that '
    'make existing clearance more negative or introduce old-free penetration. The Blender harness will independently '
    'compare exact aperture and wet vertices, sphere contacts, folds, UVs, old shape keys, iris visibility and fixed '
    'multi-view portraits. Return strict JSON with rationale and operation_code defining '
    'plan_tarin_lid_sections(points, orbits, allowed, signed_globe, variant). points maps native IDs to world Vectors '
    'in metres. orbits maps L and R to anatomical column-major rows (C0 temporal, C16 upper, C32 nasal, C48 lower), each '
    'row containing R0 through R12. allowed contains all eligible dry vertex IDs excluding protected support. '
    'signed_globe(side, point) returns outside-positive distance in metres. Output sparse native-ID world displacement '
    'dict and JSON diagnostics. Code may use math and mathutils. Do not mutate inputs. Below are measured source '
    'sections and the findings from the rejected orbital trial. '
    + json.dumps({'sections': stations, 'prior_findings': verdict['unresolved_face_defects']}, separators=(',', ':'))
)
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=330,
    title='Tarin Vey reconstruct the dry eyelid sections around the fixed globe contacts',
)
failure = response_failure(response, model)
answer = _extract_json(response['text'])
receipt = {
    'source_file': source.name, 'source_sha256': source_hash, 'response': response, 'prompt': prompt,
    'inputs': {str(path.relative_to(base)): digest(path) for path in inputs},
    'images': {str(path.relative_to(root)): digest(path) for path in images},
    'failure': failure,
}
with (folder / 'native-c140-lid-sections-response.json').open('x') as stream:
    json.dump(receipt, stream, indent=2)
    stream.write('\n')
if failure or not answer or not isinstance(answer.get('operation_code'), str):
    raise RuntimeError(failure or 'The native production session returned no eyelid construction operation')
print(response['session_id'])
