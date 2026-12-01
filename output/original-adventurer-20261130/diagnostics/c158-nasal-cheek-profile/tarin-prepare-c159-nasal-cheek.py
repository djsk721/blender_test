from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130')
source=base/'production-02/checkpoints/158_face_candidate_146.blend'
verified=json.loads((base/'face-native-c158-actual-coordinated-face-validation.json').read_text())
study=base/'face-native-c158-nasal-cheek-profile-study.json'
comparison=base/'diagnostics/c158-nasal-cheek-profile-comparison/independent-comparison.json'
review=json.loads(comparison.read_text())
choice=json.loads(review['results']['text'])
panel=choice['preferred_candidate']
assert not review['failure'] and panel in {'A','B'}
label=review['variants'][panel]
doc=json.loads(study.read_text())['ckpt_158']
assert sha256(source.read_bytes()).hexdigest()==doc['sha256']==review['source_sha256']==verified['candidate_sha256']
assert verified['verification']['gate']=='PASS'
row=next(r for r in doc['form']['variants'] if r['label']==label)
assert doc['form']['original_eye_transform_mesh_and_gaze_preserved']
assert row['fixed_renders'] and row['detail_renders']
assert not row['edit_quality']['new_collapsed'] and not row['edit_quality']['new_inverted']
assert not row['new_nonadjacent_triangle_overlaps']
assert not any(v['new_deep_mouth_openings'] for v in row['exact_mouth_lattice'].values())
key='Tarin supported lower lid and continuous nasal and cheek contours | C159'
edits=row['offsets_world_um']; assert len(edits)==row['body_controls']
controls=base/'face-native-c158-nasal-cheek-production-controls.json'
selection=base/'face-native-c158-nasal-cheek-production-selection.json'
order=base/'face-native-apply-the-exact-nasal-cheek-and-lid-transfer.md'
transfer={'source_checkpoint':'ckpt_158','source_sha256':doc['sha256'],'selected_study_variant':label,
          'eye_world_matrices':{},'SM_BaseBody':{key:edits}}

def publish(path,payload):
    with path.open('x') as out:
        json.dump(payload,out,separators=(',',':'));out.write('\n')

publish(controls,transfer)
control_sha=sha256(controls.read_bytes()).hexdigest()
publish(selection,{'source_checkpoint':'ckpt_158','source_sha256':doc['sha256'],'native_scope':['SM_BaseBody'],
                   'comparison_session_id':review['results']['session_id'],'candidate_panel':panel,'selection':label,
                   'study_sha256':sha256(study.read_bytes()).hexdigest(),'control_sha256':control_sha,
                   'independent_diagnostic_comparison':str(comparison),'independent_findings':choice,
                   'formal_acceptance':'PENDING','exact_producer_code_checked_before_blender':True})
old_control=base/'face-native-c156-exact-coordinated-face-production-controls.json'
old_data=json.loads(old_control.read_text())
old_key,old_values=next(iter(old_data['SM_BaseBody'].items()))
old_order=base/'face-native-operator-apply-the-exact-coordinated-face-transfer.md'
body=old_order.read_text().split('```python\n',1)[1].split('```',1)[0].strip()
body=body.replace(old_control.name,controls.name).replace(sha256(old_control.read_bytes()).hexdigest(),control_sha)
body=body.replace(old_key,key).replace(str(len(old_values)),str(len(edits)))
with order.open('x') as out:
    out.write(f"""# Apply the independently selected nasal, cheek and eyelid sculpt

The producer is executing an exact measured transfer of the Blender profile and cheek study from `ckpt_158`, SHA-256 `{doc['sha256']}`. The fresh OpenCode comparison chose `{label}` from the actual Blender renders. Use the original design and the approved native character-artist, sculpting and retopology skills. Preserve the source eye geometry and transforms, mouth closure, topology, weights, UVs, materials and every other mesh. Apply the {len(edits):,} checked Blender control offsets with the enclosed Python verbatim. The stage invokes Blender MCP once the script matches the measured operation.

```python
{body}
```

The native workflow saves the checkpoint and renders nine fixed views for the three independent GPT-6.2 Sol reviews.
""")
wrapper=Path('/tmp/tarin-native-v3-exact-coordinated-transfer.py').read_text()
wrapper=wrapper.replace(old_order.name,order.name).replace("REPAIR_SOURCE='ckpt_156'","REPAIR_SOURCE='ckpt_158'")
p=Path('/tmp/tarin-native-v3-exact-nasal-cheek-transfer.py');compile(wrapper,str(p),'exec');p.write_text(wrapper)
launcher=Path('/tmp/tarin-run-native-exact-coordinated-face-resume-155.py').read_text()
launcher=launcher.replace('resume-155','resume-156').replace('resume-154.exit','resume-155.exit')
launcher=launcher.replace('tarin-native-v3-exact-coordinated-transfer.py',p.name).replace('ckpt_156','ckpt_158')
launcher=launcher.replace('face-native-c156-exact-coordinated-face-production-selection.json',selection.name).replace(old_order.name,order.name)
launcher=launcher.replace('coordinated lids, bridge and muzzle','nasal contour, cheek transition and supported eyelid')
p=Path('/tmp/tarin-run-native-exact-nasal-cheek-resume-156.py');compile(launcher,str(p),'exec');p.write_text(launcher)
