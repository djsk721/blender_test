from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root = Path.cwd()
folder = Path(__file__).resolve().parent
base = folder.parent.parent
inputs = {
    'saved': folder/'saved-c140-dorsal-lower-planes-validation.json',
    'repaired': folder/'saved-c140-support-ring-validation.json',
    'atlas': folder/'c140-facial-reblock-orbital-sections.json',
    'formal': folder/'formal-dorsal-lower-planes-review/face-gate-report.json',
    'renders': folder/'formal-dorsal-lower-planes-review/renders/evidence.json',
    'previous': folder/'native-c140-orbital-transition-blind-review/independent-review.json',
    'joined': folder/'native-c140-joined-lid-retune-blind-review/independent-review.json',
    'design': base/'design-spec.md',
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


data = {name:json.loads(path.read_text()) for name,path in inputs.items() if name!='design'}
source = data['saved']['saved_foundation']
assert digest(folder/source['file']) == source['sha256'] == data['formal']['candidate_sha256']
assert source['orbital_rows_after_patch'] == data['repaired']['saved_foundation']['orbital_rows_after_patch']
assert data['repaired']['saved_foundation']['orbital_registration_source_sha256']==digest(inputs['atlas'])
assert data['formal']['design_spec_sha256']==digest(inputs['design']) and not data['formal']['face_gate_passed']
assert all(_extract_json(data[k]['response']['text'])['visual_tie'] is True for k in ('previous','joined'))
render_names = {'face_face_front.png','face_face_three_quarter.png','face_face_side.png',
                'face_material_face_front.png','face_material_face_three_quarter.png'}
views = [r for r in data['renders'] if Path(r['path']).name in render_names]
assert len(views)==len(render_names) and all(digest(Path(r['path']))==r['sha256'] for r in views)
images = [Path(r['path']) for r in views]+[root/'references/zelda/zelda_face_hair.png']
atlas = data['atlas']['measurements']
stations = {col['column']:[col['anchor_mm'],[r['relative_mm'] for r in col['rails'][2:10]]]
            for col in atlas['registered_rails']['L'] if col['column']%4==0}
observations = {'left_eye':atlas['eyes']['L'],'left_rails':stations}
prompt = (
    'Load the named Blender skills. Rebuild the connected upper and lower eyelid shell of original adult Tarin Vey. '
    'The Blender renders show the actual current checkpoint. Last is a form benchmark only. Independent formal '
    'reviewers agree that the lower rim is weak and disappears, the corners do not anchor a joined wrap, and the globe '
    'forms an exposed slice in profile. Prior isolated one-loop lower displacement tied visually. Broader orbit shaping '
    'and uniform globe seating also tied. This time rebuild both rims and both corner turns together with actual new '
    'connected topology. Use two new circumferential quad support loops. One is a midpoint between rails 4 and 5 '
    '(shoulder_control) for upper crease and lower-roll blending. The other is a midpoint between rails 6 and 7 '
    '(edge_control) for a thin moving wet return and visible front rim. Both run past the medial and lateral joins. '
    'Keep the existing eyeball objects completely fixed. The measured eye opening is 25.74 by 9.71 mm. Sculpt a clear '
    'upper rim folded down over the globe around 0.65–1.15 mm near its middle, with a slightly stronger descending '
    'temporal arc if it supports the outer corner. Narrow the lower opening by lifting it locally about .40–.75 mm '
    'to get the lower rim over the sclera while retaining enough iris, steady gaze and a relaxed adult expression. '
    'Seat both corner turns into the globe with a defined medial convergence and a joined lateral taper. Use the '
    'new lower dry front contour for a 0.9–1.6 mm fleshy roll with visible depth and an earlier cheekward fade. '
    'Keep a thinner upper moving lip and separate it physically from a short upper crease near R4–5. Avoid a '
    'ledge, deep cut, eye bag, tubular rim, notch, fake tear duct, or puffy expression. Give the two new rows distinct '
    'anatomical profiles and make all shape changes vary continuously along the arcs. Keep nose, mouth, brow scar, '
    'and skull unchanged. Maximum move 3.8 mm dry, 2.15 mm wet. Allowed old rails 2 through 9; anchors 0,1 and deep '
    'posterior fold 10–12 fixed. Always solve changed wet rails 7–9 with fit_contact(side, point, dx, dz), '
    'which returns an absolute projected point preserving the source signed globe clearance or None. Smoothly reduce '
    'an infeasible target in neighboring columns. Keep skin outside the globe using signed_globe(side, point), metres. '
    'Return strict JSON with rationale and operation_code implementing plan_tarin_lid_shell(points, orbits, '
    'loops, fit_contact, signed_globe, strength) returning (offsets dict by native vertex ID in world metres, '
    'diagnostics dict). points includes exact source coordinates plus 256 initialized edge midpoints. '
    'orbits maps L/R to 64 ordered columns each with 13 native source IDs. loops maps L/R to 64 dictionaries '
    'with keys shoulder_control and edge_control marking the new point IDs. Negative Y is anterior. '
    'Strength .72 and 1. Only math and mathutils. No scene access. The harness transfers all old shape keys and '
    'UVs, uses the returned offsets in a separate editable key, and verifies mouth closure, iris exposure, contact, '
    'overlap, and rendered shape. Data are world rim XYZ and relative rails 2–9, in mm. '
    +json.dumps(observations,separators=(',',':'))
)
model='openai/gpt-6.2-sol'
response=invoke_opencode_gpt(
    model,prompt,files=images,skill_root=root/'.opencode/skills',
    skill_ids=('character-artist','stylized-style','sculpting','retopology'),
    producer_variant='medium',timeout_sec=450,title='Tarin Vey rebuild the eyelid shell and joined canthi',
)
failure=response_failure(response,model)
recipe=_extract_json(response['text'])
with (folder/'native-c140-lid-shell-response.json').open('x') as stream:
    json.dump({'source_file':source['file'],'source_sha256':source['sha256'],
               'inputs':{str(p.relative_to(base)):digest(p) for p in inputs.values()},
               'images':{str(p.relative_to(root)):digest(p) for p in images},
               'prompt':prompt,'response':response,'failure':failure},stream,indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'),str):
    raise RuntimeError(failure or 'Native producer did not return the eyelid shell sculpt')
print(response['session_id'])
