from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130').resolve()
source=base/'production-02/checkpoints/160_face_candidate_148.blend'
source_hash=sha256(source.read_bytes()).hexdigest()
proven=json.loads((base/'face-native-c160-actual-composite-eye-validation.json').read_text())
assert proven['candidate_sha256']==source_hash and proven['verification']['gate']=='PASS'
selected={}
for kind in ('anatomical-tip-profile','readable-aperture','closed-lip-rhythm'):
    study_path=base/f'face-native-c160-{kind}-study.json'
    review_path=base/f'diagnostics/c160-{kind}-comparison/independent-comparison.json'
    record=json.loads(study_path.read_text())['ckpt_160']
    review=json.loads(review_path.read_text())
    assert not review['failure'] and review['source_sha256']==record['sha256']==source_hash
    response=json.loads(review['results']['text'])
    panel=response['preferred_candidate']
    label=review['variants'][panel]
    mesh=next(v for v in record['form']['variants'] if v['label']==label)
    assert not mesh['new_nonadjacent_triangle_overlaps'] and not mesh['edit_quality']['new_inverted'] and not mesh['edit_quality']['new_collapsed']
    assert not any(r['new_deep_mouth_openings'] for r in mesh['exact_mouth_lattice'].values())
    selected[kind]={'source_study':str(study_path.relative_to(base)),'study_sha256':sha256(study_path.read_bytes()).hexdigest(),
        'review_file':str(review_path.relative_to(base)),'review_sha256':sha256(review_path.read_bytes()).hexdigest(),
        'review_session_id':review['results']['session_id'],'selected':label,'selected_panel':panel,'offsets_world_um':mesh['offsets_world_um']}
assert any(p['offsets_world_um'] for p in selected.values())
all_offsets={}
for part in selected.values():
    assert not (all_offsets.keys() & part['offsets_world_um'].keys()),'Independent sculpt controls overlap; assess the shared surface explicitly.'
    all_offsets.update(part['offsets_world_um'])
components=base/'face-native-c160-selected-subregion-controls.json'
with components.open('x') as out:
    json.dump({'source_checkpoint':'ckpt_160','source_sha256':source_hash,'validated_components':selected,
               'total_disjoint_controls':len(all_offsets)},out,separators=(',',':'));out.write('\n')

folder=Path('/tmp')
s=(folder/'tarin-c160-anatomical-tip-profile-blender.py').read_text()
a=s.index('from bisect import');b=s.index('def triangle_quality(',a)
s=s[:a]+'''measured=json.load(open(selection_path))
selected={}
for name,part in measured['validated_components'].items():
    values={int(i):Vector(v)*1e-6 for i,v in part['offsets_world_um'].items()}
    assert not (selected.keys()&values.keys())
    selected.update(values)
assert len(selected)==measured['total_disjoint_controls']

def draft(amount,_unused_a,_unused_b,_unused_c):
    return {i:v.copy() for i,v in selected.items()} if amount else {}

'''+s[b:]
a=s.index("('saved_checkpoint_160_face'");b=s.index(':\n        moves=',a)
s=s[:a]+'''('saved_checkpoint_160_face',0.,0.,0.,0.),
        ('independently_selected_orbit_nasal_tip_and_lip_form',1.,0.,0.,0.))'''+s[b:]
s=s.replace("all_details=dict(local_views)","all_details=dict(local_views)\n            all_details['eyes_front']={'target':[0.,-.052,1.655],'offset':[0.,-.275,.006],'lens':86.}")
p=folder/'tarin-c160-integrated-subregions-blender.py';compile(s,str(p),'exec');p.write_text(s)
s=(folder/'tarin-native-c160-anatomical-tip-profile.py').read_text()
for a,b in [('tarin-c160-anatomical-tip-profile-blender.py',p.name),('tarin-c160-anatomical-tip-profile-','tarin-c160-integrated-subregions-'),('distinguish_the_cartilaginous_tip_from_the_bony_bridge','validate_the_selected_aperture_nasal_tip_and_lips_as_one_blender_face'),('diagnostics/c160-anatomical-tip-profile','diagnostics/c160-integrated-subregions'),('face-native-c160-anatomical-tip-profile-study.json','face-native-c160-integrated-subregions-study.json')]:
    s=s.replace(a,b)
s=s.replace('report_path=str(output),diagnostic_render_dir=',"report_path=str(output),selection_path=str(base/'face-native-c160-selected-subregion-controls.json'),diagnostic_render_dir=")
p=folder/'tarin-native-c160-integrated-subregions.py';compile(s,str(p),'exec');p.write_text(s)
