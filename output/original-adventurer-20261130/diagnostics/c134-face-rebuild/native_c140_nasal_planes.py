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
proof = folder / 'saved-c140-iris-edge-validation.json'
atlas_path = folder / 'c140-iris-edge-nasal-planes-atlas.json'
gate = folder / 'formal-iris-edge-review/face-gate-report.json'
design = base / 'design-spec.md'
face_render = gate.parent / 'renders/face_material_face_three_quarter.png'
reference = root / 'references/zelda/zelda_face_hair.png'
retain_gaze = sys.argv[1:] == ['--retain-gaze']
assert not sys.argv[1:] or retain_gaze
inputs = [proof, atlas_path, gate, design]
suffix = '-retain-gaze' if retain_gaze else ''


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


saved = json.loads(proof.read_text())['saved_foundation']
source = folder / saved['file']
atlas = json.loads(atlas_path.read_text())
assert digest(source) == saved['sha256'] == atlas['candidate_sha256']
assert digest(proof) == atlas['source_reopen_sha256'] and digest(gate) == atlas['review_sha256']
measurements = atlas['measurements']
images = [Path(row['path']) for row in measurements['renders']] + [face_render, reference]
assert all(digest(Path(row['path'])) == row['sha256'] for row in measurements['renders'])
sections = measurements['front_sections']
columns = [str(x) for x in range(-24, 25, 4)]
prompt = (
    'Load the assigned native Blender skills. Author a form correction on this exact evaluated head of original adult '
    'Tarin Vey. The first four Blender renders show the front, side, and both three-quarter clay close-ups. The fifth is '
    'the full material portrait. The last attachment is a visual quality benchmark. The approved design specifies a '
    'broad nose with a shallow bridge bump. Three independent face reviewers read the current profile as a continuous '
    'round arc into the broad tip. The previous small isolated anterior rise exists in this exact geometry but did '
    'not solve the visual read. The full material portrait also shows a soft nose-to-cheek merge. '
    'Examine the measured centerline before deciding placement. Build a paired form with a gradual modest convex '
    'dorsal rise and a shallow supratip recess below it. Make the crest broad transversely and let it meet the '
    'visible oblique nose sidewall, so this reads as a single well-shaped broad nose from both sides. '
    'Use an effective paired difference about 2–3 mm at full strength. The approximate dorsum extends around '
    'z1643–1655 mm; establish the actual crest position using the existing native topology. The shallow saddle '
    'belongs around z1633–1642. Keep tip and nostrils intact. Let the nasal sidewall turn into the upper cheek with '
    'a shallow transition around |x| 10–23 mm, preserving volume and avoiding a crease, pinched bridge or separate '
    'lump. Retain the slight source asymmetry. Broad shapes must have smooth tails and preserve the character '
    'outside this small area. Pause the correction before the tear ducts; the locked orbital rows include some '
    'vertices at the sides of the bridge. The Blender guard holds the tip, alae and nostril perimeter z<=1630, '
    'all vertices outside |x|<28, y<-48, z<1670 mm, and all saved orbital rows. Coordinate ranges are world spaces '
    'in metres and negative Y is anterior. Maximum displacement 3.2 mm; keep lateral and vertical displacement '
    'under 0.8 mm. The strengths are .72 and 1.0. Blender will check real geometry and eye occlusion and render '
    'the two variants in all four detail views and full portraits. Return strict JSON with rationale and '
    'operation_code defining plan_tarin_nasal_planes(points, allowed, pinned, strength) -> (offsets, diagnostics). '
    'points maps native ID to world Vector. offsets maps native ID to a (dx,dy,dz) tuple in metres. '
    'Only use allowed unpinned IDs. Only math or mathutils imports and no filesystem or bpy calls. '
    'Measured frontal Y in mm by Z and X follows, plus native vertex positions around the nasal/cheek form. '
    + json.dumps({
        'x_mm': columns, 'y_values_by_z_mm': {
            z: [sections[str(z)][x]['y_mm'] for x in columns] for z in range(1618, 1669, 2)
        },
        'nearby_vertices_world_mm': measurements['nasal_and_malar_vertices_world_mm'],
    }, separators=(',', ':'))
)
if retain_gaze:
    previous = folder / 'native-c140-nasal-planes-validation.json'
    trace_path = folder / 'c140-nasal-far-gaze-ray-attribution.json'
    previous_author = folder / 'native-c140-nasal-planes-response.json'
    inputs.extend((previous, trace_path, previous_author))
    trace = json.loads(trace_path.read_text())
    assert trace['source_sha256'] == saved['sha256']
    assert trace['author_receipt_sha256'] == digest(previous_author)
    previous_recipe = _extract_json(json.loads(previous_author.read_text())['response']['text'])
    rejected = json.loads(previous.read_text())['study']['variants'][1:]
    assert all([k for k,v in row['checks'].items() if not v] == ['same_gaze'] for row in rejected)
    dominant = trace['study']['variants'][-1]
    faces = {
        side: sorted({tuple(row['face_vertices']) for row in entries})
        for side, entries in dominant['far_eye_iris_blockers'].items()
    }
    blockers = {str(i) for group in faces.values() for f in group for i in f}
    assert blockers
    prompt += (
        '\nMeasured iteration evidence supersedes the first design target where the two conflict. The operation below '
        'created real dorsal relief and left the tip and profile iris coverage exact. It occluded 15–22 far-eye iris '
        'samples on each of the two far three-quarters. Preserve the three-quarter iris and exposed eye counts within '
        'two samples of the original. The only failed check was far eye visibility. The rows below trace each actual '
        'lost iris ray to the triangle that blocked it. Analyze the triangles and their neighbor positions to place '
        'the shallow paired turn just below the blocking ray height or feather the upper extension/sidewalls back. '
        'Treat a physical lower crest and recessed lower saddle as acceptable if their combined form is visible. '
        'The Blender check measures above z1643; it accepts 0.40 mm crest plus 0.30 mm saddle if the form reads, '
        'and requires unchanged tip and gaze. Avoid reducing intensity uniformly on the whole edit if a localized '
        'support correction will protect the opening while preserving better profile relief. Do not change lids, '
        'iris UVs, or viewpoint. Return a complete replacement function to use on the original head. '
        + json.dumps({
            'previous_operation': previous_recipe['operation_code'],
            'blocker_triangles': faces,
            'blocker_vertex_positions_world_mm': {
                i: measurements['nasal_and_malar_vertices_world_mm'].get(i) for i in sorted(blockers)
            },
            'far_eye_iris_blockers_by_camera': dominant['far_eye_iris_blockers'],
        }, separators=(',', ':'))
    )
model = 'openai/gpt-6.2-sol'
response = invoke_opencode_gpt(
    model, prompt, files=images, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'stylized-style', 'sculpting', 'retopology'),
    producer_variant='medium', timeout_sec=450, title='Tarin Vey sculpt the nasal crest and cheek transition',
)
failure = response_failure(response, model)
recipe = _extract_json(response['text'])
with (folder / f'native-c140-nasal-planes{suffix}-response.json').open('x') as stream:
    json.dump({
        'source_file': source.name, 'source_sha256': saved['sha256'],
        'inputs': {str(path.relative_to(base)): digest(path) for path in inputs},
        'images': {str(path.relative_to(root)): digest(path) for path in images},
        'prompt': prompt, 'response': response, 'failure': failure,
    }, stream, indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'), str):
    raise RuntimeError(failure or 'Native producer did not return the nasal form operation')
print(response['session_id'])
