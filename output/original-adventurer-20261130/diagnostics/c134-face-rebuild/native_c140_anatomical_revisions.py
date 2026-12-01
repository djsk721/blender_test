from hashlib import sha256
import json
from pathlib import Path
import sys

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json

root = Path.cwd()
directory = Path(__file__).resolve().parent
base = directory.parent.parent
task, = sys.argv[1:]
assert task in ('globe-seating', 'ear-cartilage', 'ear-integration')
formal_path = directory / 'formal-midface-review/face-gate-report.json'
saved_path = directory / 'saved-c140-midface-foundation-validation.json'
formal = json.loads(formal_path.read_text())
saved = json.loads(saved_path.read_text())
scene = directory / saved['saved_foundation']['file']

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

assert formal['candidate_sha256'] == saved['saved_foundation']['sha256'] == digest(scene)
assert formal['technical_passed'] and not formal['face_gate_passed']
reports = [json.loads((base / name).read_text()) for name in formal['reviews']]
assert len({r['reviewer_session_id'] for r in reports}) == 3
if task == 'globe-seating':
    orbit_path = directory / 'c140-orbital-sections.json'
    lid_path = directory / 'saved-c140-lid-foundation-validation.json'
    attachments = json.loads((formal_path.parent / 'renders/evidence.json').read_text())
    wanted = ['face_front_material', 'face_three_quarter_material', 'face_side', 'face_three_quarter']
    evidence = {r['view']: r for r in attachments}
    selections = [evidence[name] for name in wanted]
    sampled = json.loads(orbit_path.read_text())['measurements']['registered_rails']['L']
    keys = [next(r['offsets_world_um'] for r in payload['measurements']['variants'])
            for payload in (json.loads(lid_path.read_text()), saved)]
    rows = {}
    for i in (0, 7, 13, 20, 27, 30, 42, 47, 55, 62):
        row = sampled[i]
        wet = row['rails'][7]
        anchor = [round(a+sum(k.get(str(wet['id']), [0, 0, 0])[j] for k in keys)/1000, 3)
                  for j, a in enumerate(row['anchor_mm'])]
        rows[i] = [anchor, [
            [round(a+sum((k.get(str(key['id']), [0, 0, 0])[j] - k.get(str(wet['id']), [0, 0, 0])[j])
                         for k in keys)/1000, 3) for j, a in enumerate(key['relative_mm'])]
            for key in row['rails']
        ]]
    findings = [finding['expected_correction'] for review in reports for finding in review['defects']
                if finding['severity'] == 'MAJOR' and finding['region'] == 'eyes']
    provenance = (saved_path, formal_path, orbit_path, lid_path)
    prompt = (
        'Load native character-artist, sculpting, retopology and stylized-style. Rebuild original fantasy warden Tarin Vey’s '
        'orbit as a seated pair of eyes. These are actual Blender renders of the current scoped edit, with the final image '
        'solely an anatomy and form quality benchmark. Decide a coherent shape change visible at portrait scale. Prior passes '
        'added dry-lid volume and refined points at the corners. All three fresh production reviewers still see convex inserts '
        'and an overly projecting upper shelf. Two independently recommended seating globes rearward by about 2 to 4 mm. '
        'For this trial, the Blender harness rigidly translates both eye objects in +Y only, by setback_m=0.0018 or 0.0028. '
        'The model code supplies the companion mesh displacement. Preserve iris diameter, optical mesh, current gaze, both eye '
        'center X/Z, and original aperture X/Z. The first two wet rails 7 and 8 on each orbit must translate in +Y by exactly '
        'setback_m, preserving their existing signed globe clearance. The rear rows 9–12 are connected internal support, may '
        'taper in depth to reinforce the posterior transition, and must stay clean. Retarget the surrounding dry cartilage '
        'and skin to the new eye seat. In particular recess the outer upper shelf, ensure a thorough weighted mapping of the '
        'lower lid and canthi, and carry the near cheek into the posterior setting without restoring the separate raised ring. '
        'Keep the scar, eyeball aperture projected X/Z, original identity and youthful relaxed alert expression, ear and scalp '
        'coverage, mouth clearance, cheeks outside the periocular neighborhood, and nose silhouette. Use spatially coherent '
        'depth stations on the existing connected topology. Do not change hair, nose, mouth or rest of the character. '
        'Return only JSON with operation_code defining plan_c140_reseat(points, orbits, adjacency, visible, locked, setback_m), '
        'returning (dict of vertex to world-meter Vector displacement, diagnostics dict). points maps native vertex IDs to world '
        'Vector in meters, orbits[side][column][rail] maps the native 64x13 registered points on each side, adjacency gives actual '
        'edge neighbors. visible is an approved scope including registered support. locked identifies the preserved scar, nasal '
        'line and other fixed skin. Set appropriate wet deltas exactly as specified. Keep dry deltas within 5.5 mm. '
        'Pure Python and mathutils, no I/O or Blender scene access or magic methods. Current underlying millimeter sections from '
        'the reopened face give Anchor XYZ and r0–12 XYZ relative to it, mirror X for right. ' +
        json.dumps({'review_findings': findings, 'left_orbital_sections': rows}, separators=(',', ':'))
    )
    entry = 'plan_c140_reseat'
else:
    atlas_path = directory / 'c140-ear-surface-atlas.json'
    atlas = json.loads(atlas_path.read_text())
    assert atlas['source_sha256'] == formal['candidate_sha256']
    data = atlas['measurements']
    selections = data['renders']
    provenance = (saved_path, formal_path, atlas_path)
    external = data['ears']['L']['outward_mm_grid_at_y_z']
    stations = {label: [round(x, 3), round(h, 3), round(nx, 3)] for label, (x, h, nx, _) in external.items()
                if int(label.split(',')[0]) % 4 == 0}
    prompt = (
        'Load native character-artist, sculpting, retopology and stylized-style workflows. Rebuild the visible ear cartilage '
        'of original adult fantasy warden Tarin Vey. The first four Blender render closeups show both current ears in profile '
        'and oblique; the last image is a form benchmark only. The three independent reviews agreed that both current visible '
        'outer ears read as plain cups, with poorly differentiated inner folds, tragus and lobe. Earlier work fixed the roots '
        'but worked on the body surface. The verified new atlas shows the visible actual parts are the two separate closed '
        'SM_Ear_ConchaHelix meshes. Use their native coordinates and edges. Create purposeful continuous relief of the antihelix '
        'and a modest bifurcation, an integrated tragus, and a clearly rounded lower lobule. Let the broad clean rim transition '
        'over the inner concha. Preserve overall rounded human ear silhouette, current attachment and position, hair clearance '
        'and warm skin. Plan a meaningful change with about 1–2.4 mm exterior relief. Both ear meshes remain closed and editable. '
        'Only move visible vertices outside the exact locked root; spread into the remaining visible surface at a smooth falloff '
        'so neither independent folds float nor head skin reappears through the ear. Do not author body changes. '
        'Return strict JSON with operation_code defining plan_c140_ear(points, adjacency, visible, locked, side, strength), '
        'returning (dict of native vertex IDs to world-meter Vector offsets, diagnostics dict). points is int to Blender '
        'Vector in world meters, X toward the current side exterior (negative for R), -Y forward, +Z upward, side is "L" or '
        '"R", adjacency is actual mesh edges. visible and locked are int sets. Strengths .7 and 1.0. Up to 3.3 mm total movement. '
        'No file I/O, scene access or magic methods. Use mathutils and meters. Current left profile section coordinates Y,Z '
        'are keyed in mm; readings list outward X of ear, X of body, and outward surface normal X. Right is substantially '
        'mirrored. ' + json.dumps(stations, separators=(',', ':'))
    )
    entry = 'plan_c140_ear'
    if task == 'ear-integration':
        prior_file = directory / 'native-c140-ear-exterior-validation.json'
        prior_review = directory / 'native-c140-ear-exterior-blind-review/independent-review.json'
        ear_review = json.loads(prior_review.read_text())
        assert ear_review['source_sha256'] == formal['candidate_sha256']
        assert not ear_review['failure'] and ear_review['validation_sha256'] == digest(prior_file)
        assert _extract_json(ear_review['response']['text'])['visual_tie']
        provenance += (prior_file, prior_review)
        exposure = {label: round(x-h, 3) for label, (x,h,_,_) in external.items()
                    if 20 <= int(label.split(',')[0]) <= 36 and 1637 <= int(label.split(',')[1]) <= 1661}
        prompt = (
            'Load native character-artist, sculpting, retopology and stylized-style. Rebuild the visible inner ear and cheek '
            'attachment for Tarin Vey, an original adult fantasy warden. Four Blender images show each ear in profile and '
            'oblique. The final image is a form benchmark only. An independent review found two outer-shell-only trials '
            'essentially tied with the source. The user needs visible connected anatomy. The actual side-ray atlas explains '
            'why the previous cartilage work barely appeared: the host head is in front of the separate ear shell over much of '
            'the concha. On the given grid, negative numbers mean the separate ear is behind the visible body skin by that '
            'many mm, up to about 6.4 mm. Use both existing surfaces, with a narrow controlled zone on the visible body under '
            'the rim and the safe visible ear strip. Form the rounded concha within the visible skin, a connected curved inner '
            'fold and a small tragus, then ease the existing abrupt lower rim into one rounded attached lobule. Keep the '
            'outer helix silhouette and original ear placement, scalp fit, neck and jaw width. Allow a 1–2.5 mm meaningful '
            'surface change. Preserve old joint penetration as attachment without any new crossings or detached islands. '
            'Do not inflate a whole hidden shell six mm to make it visible. Use measured positive and negative exposure to '
            'choose which mesh supplies each visible form. Blend along actual mesh edges. '
            'Return strict JSON with operation_code defining plan_c140_ear_integration(head, ear, head_adjacency, ear_adjacency, '
            'head_visible, ear_visible, locked_head, locked_ear, side, strength). Return (head_world_offsets, '
            'ear_world_offsets, diagnostics). Each offsets dict uses stable int IDs and world Vector deltas in metres. The '
            'positions inputs are dicts of world metre Vector positions; *_visible and locked_* are sets. Side L means +X '
            'outward and R means -X outward. -Y is forward and +Z up. Keep scope around ear Y 17–42 mm, Z 1624–1670 mm, '
            'and |X| greater than 55 mm. Do not edit input geometry, I/O or call Blender scene APIs. Keep to 110 lines. '
            'The left atlas below gives ear minus head outward mm in Y,Z coordinates. The right ear is almost mirrored. '
            + json.dumps(exposure, separators=(',', ':'))
        )
        entry = 'plan_c140_ear_integration'

pictures = []
for row in selections:
    path = Path(row['path'])
    assert digest(path) == row['sha256']
    pictures.append(path)
pictures.append(root / 'references/zelda/zelda_face_hair.png')
model = 'openai/gpt-6.2-sol'
reply = invoke_opencode_gpt(
    model, prompt, files=pictures, skill_root=root / '.opencode/skills',
    skill_ids=('character-artist', 'sculpting', 'retopology', 'stylized-style'),
    producer_variant='high', timeout_sec=520, title=f'Tarin Vey native anatomy correction {task}',
)
failure = response_failure(reply, model)
operation = _extract_json(reply['text'])
with (directory / f'native-c140-{task}-response.json').open('x') as output:
    json.dump({'source_file': scene.name, 'source_sha256': digest(scene),
               'measurements': {f.name: digest(f) for f in provenance},
               'source_reviewer_sessions': [r['reviewer_session_id'] for r in reports],
               'attachments': {str(f.relative_to(root)): digest(f) for f in pictures},
               'entry_point': entry, 'prompt': prompt, 'failure': failure, 'response': reply}, output, indent=2)
    output.write('\n')
if failure or not operation or not isinstance(operation.get('operation_code'), str):
    raise RuntimeError(failure or 'Native author did not return a structured corrective sculpt')
print(reply['session_id'])
