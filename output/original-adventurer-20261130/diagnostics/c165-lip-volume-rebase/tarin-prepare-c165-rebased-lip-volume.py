from hashlib import sha256
from pathlib import Path
import json

base=Path('output/original-adventurer-20261130')
s=base/'face-native-c164-lip-volume-transfer-study.json'
v=base/'diagnostics/c164-lip-volume-transfer-comparison/independent-comparison.json'
d=json.loads(s.read_text())['ckpt_164']
review=json.loads(v.read_text())
a=json.loads((base/'face-native-c165-actual-tarsal-lid-roll-validation.json').read_text())
assert not review['failure'] and review['source_sha256']==d['sha256']==a['source_sha256']
assert a['verification']['gate']=='PASS' and a['verification']['maximum_outside_change_m']==0
shape_name=review['variants'][json.loads(review['results']['text'])['preferred_candidate']]
row=next(q for q in d['form']['variants'] if q['label']==shape_name)
assert row['offsets_world_um'] and not row['new_nonadjacent_triangle_overlaps']
tarsal=json.loads((base/'face-native-c164-tarsal-lid-roll-production-controls.json').read_text())
tarsal_indices=set(next(iter(tarsal['SM_BaseBody'].values())))
assert not tarsal_indices&set(row['offsets_world_um'])
record=base/'face-native-c165-lip-volume-rebase-input.json'
with record.open('x') as out:
    json.dump({'donor_study':str(s),'donor_study_sha256':sha256(s.read_bytes()).hexdigest(),
               'review':str(v),'review_sha256':sha256(v.read_bytes()).hexdigest(),'selected':shape_name,
               'source_sha256':a['candidate_sha256'],'does_not_overlap_existing_lid_controls':True,
               'offsets_world_um':row['offsets_world_um']},out,separators=(',',':'));out.write('\n')
src=Path('/tmp/tarin-c164-muzzle-profile-loft-blender.py').read_text()
i=src.index('from bisect import');j=src.index('def triangle_quality(',i)
src=src[:i]+'''def draft(enabled,*unused):
    if not enabled:
        return {}
    table=json.loads(Path(rebase_input).read_text())
    return {int(i):Vector(v)*1e-6 for i,v in table['offsets_world_um'].items()}

'''+src[j:]
src=src.replace('saved_checkpoint_164_face','saved_checkpoint_165_face')
i=src.index("        ('swept_upper_lower_lip_and_chin_forms'")
j=src.index(':\n        moves',i)
src=src[:i]+"        ('selected_lip_volumes_preserving_new_lid_wrap',1.,0.,0.,0.))"+src[j:]
p=Path('/tmp/tarin-c165-lip-volume-rebase-blender.py');compile(src,str(p),'exec');p.write_text(src)
src=Path('/tmp/tarin-native-c164-muzzle-profile-loft.py').read_text()
src=src.replace('tarin-c164-muzzle-profile-loft','tarin-c165-lip-volume-rebase')
src=src.replace('c164-muzzle-profile-loft','c165-lip-volume-rebase')
src=src.replace('loft_the_closed_lips_and_labiomental_shape_against_actual_measured_sections','verify_selected_lip_volume_together_with_native_eyelid_sculpt')
src=src.replace('report_path=str(output),diagnostic_render_dir=',
         "report_path=str(output),rebase_input=str(base/'face-native-c165-lip-volume-rebase-input.json'),diagnostic_render_dir=")
p=Path('/tmp/tarin-native-c165-lip-volume-rebase.py');compile(src,str(p),'exec');p.write_text(src)
src=Path('/tmp/tarin-compare-c164-lip-volume-transfer.py').read_text()
src=src.replace("kind='lip-volume-transfer'","kind='lip-volume-rebase'").replace('164_face_candidate_152.blend','165_face_candidate_153.blend')
src=src.replace('c164-','c165-').replace('ckpt_164','ckpt_165')
a=src.index('choices=');b=src.index('view_modes=',a)
src=src[:a]+'''choices={'A':'selected_lip_volumes_preserving_new_lid_wrap','B':'saved_checkpoint_165_face'}
'''+src[b:]
src=src.replace('tile=600,cols=3','tile=600,cols=2')
p=Path('/tmp/tarin-compare-c165-lip-volume-rebase.py');compile(src,str(p),'exec');p.write_text(src)
