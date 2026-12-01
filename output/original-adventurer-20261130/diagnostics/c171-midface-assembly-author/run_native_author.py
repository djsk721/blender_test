import json
from hashlib import sha256
from pathlib import Path
from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt

root=Path.cwd()
base=root/'output/original-adventurer-20261130'
out=base/'diagnostics/c171-midface-assembly-author'
out.mkdir(exist_ok=True)
record=json.loads((base/'production-review-continuation-118.json').read_text())['latest_reviewed_face']
assert record['checkpoint_id']=='ckpt_171'
numeric=base/'face-native-c134-c170-registered-surface-mapped-study.json'
reference=json.loads(numeric.read_text())['ckpt_170']['form']['external_face_grid_2mm']
samples={}
for x in (0,8,16,24,34,44,54):
    samples[x]={z:round(reference[f'{x},{z}'][0],2) for z in range(1542,1667,4) if f'{x},{z}' in reference}
face=base/'production-02/candidates/face/159/renders'
close=base/'diagnostics/c134-orbit-transfer-registered-exact'
files=[face/(n+'.png') for n in ('face_face_front','face_face_side','face_face_three_quarter','face_material_face_three_quarter')]
files.extend(close/f'restored_c134_connected_orbital_unit_detail_{n}.png' for n in ('eyes_three_quarter','muzzle_three_quarter','nose_profile'))
files.append(root/'references/zelda/zelda_face_hair.png')
prompt=(
    'Load all three named native Blender skills. You are the actual sculpture code author for the original young adult Tarin Vey. '
    'The first images are fixed production renders of C171 and measured close-ups. The last Zelda image is a benchmark for clean stylized forms only. '
    'Make a coordinated new midface sculpt that reads at full head scale. Keep his established identity, warm umber skin, broad nose, square tapered jaw, '
    'recessed amber eyes, scar, human ears, and closed neutral expression. Current repeatedly confirmed defects: abrupt root notch, nose tip appearing as a continuous '
    'blob, cheek wall with no clear zygomatic-to-mouth plane change, and lips appearing as a line rather than rolls over a broad unsupported chin. '
    'A recent solo nasal trial shifted the anterior tip extremum down from 1626 to 1620 mm while removing up to 5.9 mm of near-bridge projection. '
    'It was rejected because it created a sharp projecting ledge across the tip. The new connected artwork needs a softer under-tip break, distinct wings with the same width, '
    'and a shallow dorsum accent without displacing the tip into a hook or sharp fold. Do not simply replay large centerline setback. '
    'Create enough cheek plane change to carry the under-eye support visibly onto the broad malar surface, then turn down into a quieter submalar and mouth plane without a slot or dimple. '
    'Treat the lower mouth envelope and chin together so the lips become distinct in three-quarter and profile without becoming pouty or narrowing the jaw. '
    'Protect all editable eye mesh coordinates and optic transforms, all orbital rails 4–12 and mouth aperture core; meet current lip gap of at most 0.04 square mm. '
    'The current p coordinate sequence is evaluated C171 Blender world metres. +Z up, -Y forward. The lip seam is around Z=1582.3 mm, tip near Z=1625 mm. '
    'The numeric donor table below contains first-hit front-surface C170 (pre-optical restoration); C171 lower face is registered to C170. Use actual points for local positions, and do not treat posterior optical ray hits as skin. '
    'One contiguous native surface, 13102 vertices, existing active shape stack. No non-Blender modeling, geometry add-ons, textures, camera change, new surfaces, rigging or prop changes. '
    'Return strict JSON with operation_code, anatomy_targets, reasoning, and rejection_conditions. operation_code must define plan_midface(points, adjacency, surface, locked, scale), '
    'returning (edits, labels). edits maps int native mesh IDs to actual WORLD METRE OFFSET vectors, NOT absolute locations; labels maps the same IDs to anatomy region strings. '
    'The world offset is added to the current point as-is and bounds checked. points is a sequence of mathutils.Vector. adjacency maps int to neighbors. surface maps int to '
    'small mappings containing front_gap_mm and front_normal (float tuple), collated by actual Blender anterior rays. locked is a set of existing IDs that must not move. '
    'Use those to keep posterior cavity skin and optical rims untouched. Two strengths 1.0 and 0.68 will evaluate the identical coordinated form. '
    'Keep displacement between 0 and 7 mm only on exposed continuous connected front skin, within |X|<58 mm and Z=1536–1668 mm. '
    'Use existing native coordinates, smoothly coupled broad changes with no abrupt hard bands in height and width, strict pins, and explain the geometry targets. '
    'Keep the Python under about 100 clear lines. The geometry will be applied verbatim by the Blender harness, independently rendered and visually reviewed. '
    'Selected actual world Y stations in mm by nonnegative X and Z:\n'+json.dumps(samples,separators=(',',':'))
)
model='openai/gpt-6.2-sol'
skills=('character-artist','sculpting','retopology')
answer=invoke_opencode_gpt(model,prompt,files=files,skill_root=root/'.opencode/skills',skill_ids=skills,
                         producer_variant='high',timeout_sec=360,title='Tarin Vey integrated cheek nose and muzzle sculpt')
failure=response_failure(answer,model)
with (out/'native-author-response.json').open('x') as handle:
    json.dump({'checkpoint':'ckpt_171','candidate_sha256':record['sha256'],'input_surface_sha256':sha256(numeric.read_bytes()).hexdigest(),
               'purpose':'native Blender geometry operation author','failure':failure,'prompt':prompt,'response':answer,
               'attachments':{str(p.relative_to(root)):sha256(p.read_bytes()).hexdigest() for p in files}},handle,indent=2)
    handle.write('\n')
if failure:
    raise RuntimeError(failure)
print(answer['session_id'])
