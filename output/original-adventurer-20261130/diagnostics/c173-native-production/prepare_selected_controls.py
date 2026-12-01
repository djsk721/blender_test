import ast
import json
from hashlib import sha256
from pathlib import Path

base=Path('output/original-adventurer-20261130')
source=base/'production-02/checkpoints/171_face_candidate_159.blend'
study=base/'face-native-c171-foundation-reintegration-verified-study.json'
comparison=base/'diagnostics/c171-foundation-reintegration-verified-comparison/independent-comparison.json'
receipt=base/'diagnostics/c171-foundation-reintegration-author/native-author-response.json'
raw=json.loads(study.read_text())['ckpt_171']
review=json.loads(comparison.read_text())
answer=json.loads(review['results']['text'])
panel=answer['preferred_candidate']
panels=[panel] if isinstance(panel,str) and panel in review['variants'] else panel if isinstance(panel,list) else []
assert not review['failure'] and answer['visibly_meaningful_difference'] not in (False,None)
assert panels and all(review['variants'][p]!='saved_c171' for p in panels), repr(panel)
choices=[row for row in raw['form']['variants'] if row['label'] in {review['variants'][p] for p in panels}]
assert choices
pick=min(choices,key=lambda row:row['body_controls'])
panel=next(p for p in panels if review['variants'][p]==pick['label'])
assert pick['technical_pass'] and pick['neutral_mouth_closure_preserved']
assert pick['maximum_locked_orbital_change_mm']<.001 and pick['fixed_renders'] and pick['detail_renders']
assert not pick['new_nonadjacent_polygon_overlaps'] and not pick['new_dry_lid_globe_penetrations']
assert sha256(source.read_bytes()).hexdigest()==raw['sha256']==review['source_sha256']
model_receipt=json.loads(receipt.read_text())['response']
assert raw['form']['model_author_session']==model_receipt['session_id']
assert model_receipt['effective_model_id']=='openai/gpt-6.2-sol#high'
assert raw['form']['model_author_session']!=review['results']['session_id']
active_keys=[]
name='Tarin registered brow cheek and jaw | C173'
controls=base/'face-native-c171-foundation-reintegration-production-controls.json'
selection=base/'face-native-c171-foundation-reintegration-production-selection.json'
order=base/'face-native-apply-the-selected-face-foundation.md'
cue={'source_checkpoint':'ckpt_171','source_sha256':raw['sha256'],
     'selected_study_variant':pick['label'],
     'eye_world_matrices':{},'SM_BaseBody':{name:pick['offsets_world_um']}}
assert len(cue['SM_BaseBody'][name])==pick['body_controls']
with controls.open('x') as f:
    json.dump(cue,f,separators=(',',':'))
    f.write('\n')
control_sha=sha256(controls.read_bytes()).hexdigest()
with selection.open('x') as f:
    json.dump({'source_checkpoint':'ckpt_171','source_sha256':raw['sha256'],'native_scope':['SM_BaseBody',*active_keys],
               'candidate_panel':panel,'selection':pick['label'],'selection_basis':'The independent comparison found a repeatable visual gain and the selected Blender variant passed geometry validation.','comparison_session_id':review['results']['session_id'],
               'native_author_session_id':raw['form']['model_author_session'],
               'study_sha256':sha256(study.read_bytes()).hexdigest(),'control_sha256':control_sha,
               'review_report':str(comparison.relative_to(base)),'independent_findings':answer,
               'actual_technical_geometry_verified':True,'formal_acceptance':'PENDING'},f,indent=2)
    f.write('\n')
template=(base/'face-native-apply-the-selected-neutral-mouth-assembly.md').read_text()
fence=chr(96)*3
body=template.split(fence+'python\n',1)[1].split(fence,1)[0].strip()
body=body.replace('face-native-c169-neutral-mouth-assembly-production-controls.json',controls.name)
body=body.replace('6ead31dd5174bb9384bee3af4a55ddfe04603cd75d341ebf83e69957bf40d0cd',control_sha)
body=body.replace('Tarin connected eyelid and oral contact reconstruction | C170',name)
body=body.replace('assert len(values) == 1167',f'assert len(values) == {pick["body_controls"]}')
ast.parse(body)
with order.open('x') as f:
    f.write(f"""# Restore the independently selected facial structure

Use the editable ckpt_171 with SHA-256 {raw['sha256']}. Apply all {pick['body_controls']:,} sampled offsets inside one named relative shape key while keeping the two existing eye matrices and contact rails fixed. Preserve Tarin’s verified mouth closure, original eye materials and local meshes, broad nose identity, tapered jaw, scar, topology, skin weights, UVs, old shape keys, cameras, lighting, and all other objects. The isolated Blender validation found no new intersections and preserved the closed oral contour across all three measured apertures and six depth checks.

The native OpenCode producer loads character-artist, sculpting and retopology. The stage saves a fresh checkpoint and its nine fixed review images for the three independent Sol review sessions.

{fence}python
{body}
{fence}
""")
wrapper=Path('/tmp/tarin-native-v3-exact-neutral-mouth-assembly-transfer.py').read_text()
wrapper=wrapper.replace('face-native-apply-the-selected-neutral-mouth-assembly.md',order.name)
wrapper=wrapper.replace("REPAIR_SOURCE='ckpt_169'","REPAIR_SOURCE='ckpt_171'")
native=Path('/tmp/tarin-native-v3-exact-face-foundation-transfer.py')
ast.parse(wrapper)
native.write_text(wrapper)
launcher=Path('/tmp/tarin-run-native-neutral-mouth-assembly-resume-168.py').read_text()
for old,new in (('production-02-resume-168','production-02-resume-171'),('production-02-resume-167.exit','production-02-resume-170.exit'),
                ('ckpt_169','ckpt_171'),('face-native-c169-neutral-mouth-assembly-production-selection.json',selection.name),
                ('face-native-apply-the-selected-neutral-mouth-assembly.md',order.name),
                ('tarin-native-v3-exact-neutral-mouth-assembly-transfer.py',native.name),
                ('verified connected eyelid and oral contact reconstruction','verified brow, nasal root, cheek, and side jaw')):
    launcher=launcher.replace(old,new)
p=Path('/tmp/tarin-run-native-face-foundation-resume-171.py')
ast.parse(launcher)
p.write_text(launcher)
