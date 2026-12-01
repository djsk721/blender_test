from hashlib import sha256
import json
from pathlib import Path

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.reviewer import _extract_json


root=Path.cwd()
folder=Path(__file__).resolve().parent
base=folder.parent.parent
inputs=(
    folder/'saved-c140-dorsal-lower-planes-validation.json',
    folder/'saved-c140-support-ring-validation.json',
    folder/'c140-facial-reblock-orbital-sections.json',
    folder/'native-c140-lid-finish-validation.json',
    folder/'native-c140-lid-finish-blind-review/independent-review.json',
    folder/'native-c140-lid-shell-profile-fit-validation.json',
)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


saved,repaired,atlas,finish,compared,profile=[json.loads(path.read_text()) for path in inputs]
source=saved['saved_foundation']
assert digest(folder/source['file'])==source['sha256']==finish['source_sha256']==profile['source_sha256']
assert repaired['saved_foundation']['orbital_registration_source_sha256']==digest(inputs[2])
assert repaired['saved_foundation']['orbital_rows_after_patch']==source['orbital_rows_after_patch']
assert compared['validation_sha256']==digest(inputs[3])
decision=_extract_json(compared['response']['text'])
assert compared['panels'][decision['preferred_candidate']]=='source'
view_pairs={('eye_corners','clay'),('eye_corners','lookdev'),('eyes_three_quarter','clay'),
            ('eyes_far_quarter','lookdev'),('face_front','lookdev'),('orbital_profile','clay')}
renders=[r for r in finish['study']['variants'][0]['renders'] if (r['view'],r['mode']) in view_pairs]
assert len(renders)==6 and all(digest(Path(r['path']))==r['sha256'] for r in renders)
images=[Path(r['path']) for r in renders]+[root/'references/zelda/zelda_face_hair.png']
registered=atlas['measurements']['registered_rails']
sections={}
for side,rows in registered.items():
    medial=min(rows,key=lambda row:abs(row['anchor_mm'][0]))['column']
    sections[side]={str((medial+i)%64):[row['anchor_mm'],[r['relative_mm'] for r in row['rails'][2:10]]]
                    for i in range(-8,9,2) for row in [rows[(medial+i)%64]]}
prompt=(
    'Load the named native Blender skills. Rebuild the actual nasal canthal taper in the original adult Tarin Vey '
    'on both sides. The six Blender images show the unchanged working face. The final reference is a sculpt quality '
    'benchmark only. Very similar dry volumes and restrained color have tied or lost. Evidence specifically calls out '
    'the blunt medial shape in the eye opening and the lower rim disappearing into the cheek. A dry-only concave basin '
    'on an earlier scene also lost. Use a genuinely distinct, a little longer triangular medial turn that forms the '
    'actual opening, plus the continuous matching lower and upper skin attachments. At the apex extend the wet rail '
    'toward the nose around 0.65 to 1.05 mm and down 0.12 to 0.28 mm. Broaden the turn only carefully and converge the '
    'upper and lower arcs steadily within the medial 4–7 mm. Taper to zero before the globe center. Keep original height '
    'across the iris, both centers and gaze, all lateral corners, scar, eyebrows and nose silhouette. The source width '
    'is 25.74 mm and center height about 9.59 mm. Target the source alert expression. Adapt the radial rows 3–6 and the '
    'new shoulder and edge controls over the same medial arc into one short attached saddle. The lower branch should '
    'retain a firmer rolled rim behind the new medial tip and turn quietly into the nose and cheek. Avoid a narrow beak, '
    'shelf, fold spike, false tear-duct blob, obvious paint, squint or exposing isolated whites. The goal is a visible '
    'anatomical change in normal portraits without caricature. Keep fixed no changes to the globe objects themselves. '
    'Use existing connected support loop construction with 256 edge midpoints, same signature as before. Return strict '
    'JSON with rationale and operation_code implementing plan_tarin_lid_shell(points, orbits, loops, fit_contact, '
    'signed_globe, strength), returning (dict offsets keyed by actual ID in world metres, diagnostics). '
    'points maps stable IDs to world Vectors, orbits maps L/R to 64 ordered rows containing R0..R12 IDs, and loops maps '
    'L/R to 64 dictionaries with shoulder_control at the midpoint of current R4/R5 and edge_control midway R6/R7. '
    'Three R0 IDs do not exist and should never be read or moved. Only dry R2–6 plus controls and wet R7–9 may move. '
    'Change wet points only by fit_contact(side,point,dx,dz) which returns an absolute projected point at the source '
    'signed depth or None. If a column is limited reduce the field smoothly. Preserve exact wet R10–12. All edits '
    'remain in a continuous band around the nasal corner, peak <=3.8mm dry and <=2.15mm wet. Strength .72 or 1. '
    'Use only math and mathutils, no Blender scene access. Measured source sections are [rim world XYZ, relative '
    'row 2 to 9 XYZ], all in mm. Negative Y anterior. '
    +json.dumps(sections,separators=(',',':'))
)
model='openai/gpt-6.2-sol'
response=invoke_opencode_gpt(
    model,prompt,files=images,skill_root=root/'.opencode/skills',
    skill_ids=('character-artist','stylized-style','sculpting','retopology'),
    producer_variant='medium',timeout_sec=450,title='Tarin Vey rebuild the medial eye aperture and attached lid turn',
)
failure=response_failure(response,model)
recipe=_extract_json(response['text'])
with (folder/'native-c140-medial-canthus-response.json').open('x') as stream:
    json.dump({'source_file':source['file'],'source_sha256':source['sha256'],
               'inputs':{str(p.relative_to(base)):digest(p) for p in inputs},
               'images':{str(p.relative_to(root)):digest(p) for p in images},
               'prompt':prompt,'response':response,'failure':failure},stream,indent=2)
    stream.write('\n')
if failure or not recipe or not isinstance(recipe.get('operation_code'),str):
    raise RuntimeError(failure or 'Native producer did not return the medial eye-corner sculpt')
print(response['session_id'])
