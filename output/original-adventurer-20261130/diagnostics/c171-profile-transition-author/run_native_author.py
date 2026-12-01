import json
from hashlib import sha256
from pathlib import Path
from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt

root=Path.cwd()
base=root/'output/original-adventurer-20261130'
comparison=base/'diagnostics/c171-midface-assembly-conditioned-comparison'
verdict=json.loads((comparison/'independent-comparison.json').read_text())
result=json.loads(verdict['results']['text'])
assert verdict['variants'][result['preferred_candidate']]=='saved_c171'
topology=base/'face-native-c171-nasal-patch-support-verified-study.json'
measure=base/'face-native-c171-midface-surface-resolution-study.json'
profiles=json.loads(measure.read_text())['ckpt_171']['form']['actual_projected_profiles']
section={}
for x in ('0','4','8','14','22'):
    section[x]={z:min(profiles[x],key=lambda row:abs(row['z_mm']-z))['y_mm'] for z in (*range(1549,1590,2),*range(1608,1637,2))}
out=base/'diagnostics/c171-profile-transition-author'
out.mkdir(exist_ok=True)
files=[comparison/(v+'.png') for v in ('muzzle_profile_clay','nose_profile_clay','face_three_quarter_lookdev')]
files.append(root/'references/zelda/zelda_face_hair.png')
prompt=(
    'Load character-artist, sculpting and retopology using native tools. Author a small, delineated corrective edit on the saved original Tarin Vey C171, center panel B. '
    'The blind comparator rejected A and C because they introduce a cut at the alar wing connection. Keep all alar-cheek, nostril, eye, width, iris, scar, and mouth-seal relationships in B. '
    'Correct two actual profile breaks in B: cushion the broad tip into its underside and soften the hollow between lower lip and chin. '
    'Keep the tip approximately Y=-91.1 mm near Z=1625 mm, and avoid lowering this peak or creating a ledge. Do not sculpt the cheeks, raise the lip bulge, or enlarge the nose. '
    'Preserve nose/cheek contact lateral to |X|=13 mm. Only small central changes in Z=1610–1634 mm (nose) or Z=1548–1580 mm (lower mouth and chin). '
    'Fill the fold at the top of the chin in a broad connected feature with mild recession of lower-lip volume if the measured shapes justify it. Keep the neutral slit physically closed. '
    'Nasal apex has six face polygons across the adjacent central profile. Blender can test your same smoothly interpolated offsets with both the native cage and a locally refined nose that preserves the old position anchors. '
    'These are actual C171 anterior Y positions in mm by |X| and Z, -Y is forward: '+json.dumps(section,separators=(',',':'))+'\n'
    'Return strict JSON with operation_code and correction_intent. Code is one short function plan_profile(points, adjacency, surface, locked, scale) returning (edits,labels). '
    'Each value in edits is a signed WORLD METRE OFFSET mathutils.Vector to add to the actual point. Never return positions. Each label is either nose underside or lip-to-chin. '
    'points is the actual C171 evaluated world geometry. surface[int] has front_gap_mm and front_normal. locked is an immutable set of contact, orbit and existing physical pin IDs. '
    'Work inside |X|<13 mm for the nose and |X|<27 mm for the lower muzzle, with max movement 3.1 mm and smooth root falloff. '
    'Use at most 65 clear lines with no network or mutation. Your function will be applied through Blender MCP and verified in blind sessions. '
    'The last image is a visual-quality benchmark only.'
)
model='openai/gpt-6.2-sol'
roles=('character-artist','sculpting','retopology')
reply=invoke_opencode_gpt(model,prompt,files=files,skill_root=root/'.opencode/skills',skill_ids=roles,
                          producer_variant='high',timeout_sec=320,title='Tarin Vey measured nose and chin profile transitions')
failure=response_failure(reply,model)
sha=lambda p:sha256(p.read_bytes()).hexdigest()
with (out/'native-author-response.json').open('x') as f:
    json.dump({'checkpoint':'ckpt_171','candidate_sha256':verdict['source_sha256'],'profile_probe_sha256':sha(measure),
               'topology_probe_sha256':sha(topology),'author_received_independent_diagnostic':verdict['results']['session_id'],
               'failure':failure,'prompt':prompt,'response':reply,'attachments':{str(p.relative_to(root)):sha(p) for p in files}},f,indent=2)
    f.write('\n')
if failure:
    raise RuntimeError(failure)
print(reply['session_id'])
