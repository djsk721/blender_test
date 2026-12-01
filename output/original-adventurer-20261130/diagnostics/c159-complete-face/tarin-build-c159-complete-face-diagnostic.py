from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130').resolve()
prior=base/'face-native-c159-composite-selected-components.json'
selected=json.loads(prior.read_text())
old=selected['validated_components']['cheek']; assert not old['offsets_world_um']
study=base/'face-native-c159-continuous-cheek-section-study.json'
review_path=base/'diagnostics/c159-continuous-cheek-section-comparison/independent-comparison.json'
record=json.loads(study.read_text())['ckpt_159']
review=json.loads(review_path.read_text())
assert not review['failure'] and review['source_sha256']==record['sha256']==selected['source_sha256']
outcome=json.loads(review['results']['text'])
panel=outcome['preferred_candidate']
variant=review['variants'][panel]
assert variant=='stronger_cheek_contour_with_softened_bone_ridge'
row=next(r for r in record['form']['variants'] if r['label']==variant)
assert len(row['offsets_world_um'])==row['body_controls']>0
assert not row['new_nonadjacent_triangle_overlaps'] and not any(v['new_deep_mouth_openings'] for v in row['exact_mouth_lattice'].values())
selected['validated_components']['cheek']={'source_study':str(study.relative_to(base)),
    'study_sha256':sha256(study.read_bytes()).hexdigest(),'review_file':str(review_path.relative_to(base)),
    'review_sha256':sha256(review_path.read_bytes()).hexdigest(),'review_session_id':review['results']['session_id'],
    'selected':variant,'selected_panel':panel,'offsets_world_um':row['offsets_world_um']}
selected['prior_components_sha256']=sha256(prior.read_bytes()).hexdigest()
selected['replaced_cheek_trial']=old
folder=Path('/tmp')
parts=base/'face-native-c159-complete-face-selected-components.json'
with parts.open('x') as f:json.dump(selected,f,separators=(',',':'));f.write('\n')
src=(folder/'tarin-c159-composite-eye-cheek-study-blender.py').read_text()
src=src.replace('integrated_shape_with_selected_material','integrated_cheek_and_packed_eye_material')
src=src.replace('integrated_shape_with_rounded_outer_corner','integrated_cheek_rounded_canthus_and_packed_eye_material')
p=folder/'tarin-c159-complete-face-diagnostic-blender.py';compile(src,str(p),'exec');p.write_text(src)
src=(folder/'tarin-native-c159-composite-eye-cheek-study.py').read_text()
for a,b in [('tarin-c159-composite-eye-cheek-study-blender.py',p.name),('tarin-c159-composite-eye-cheek-','tarin-c159-complete-face-'),('verify_integrated_cheek_lid_outer_canthus_and_packed_eye_material','verify_the_independently_selected_cheek_lid_canthus_and_packed_eye_material'),('diagnostics/c159-composite-eye-cheek','diagnostics/c159-complete-face'),('face-native-c159-composite-eye-cheek-study.json','face-native-c159-complete-face-study.json'),(prior.name,parts.name)]:
    src=src.replace(a,b)
p=folder/'tarin-native-c159-complete-face-diagnostic.py';compile(src,str(p),'exec');p.write_text(src)
src=(folder/'tarin-prepare-c160-eye-composite.py').read_text()
for a,b in [('face-native-c159-composite-eye-cheek-study.json','face-native-c159-complete-face-study.json'),('face-native-c159-composite-selected-components.json',parts.name),('diagnostics/c159-composite-eye-cheek-comparison','diagnostics/c159-complete-face-comparison'),('Tarin integrated lid banks and canthi | C160','Tarin integrated facial planes and eyelids | C160'),('applies the independently selected muted eye whites','applies the independently selected cheek shape, muted eye whites')]:
    src=src.replace(a,b)
p=folder/'tarin-prepare-c160-complete-face.py';compile(src,str(p),'exec');p.write_text(src)
p=folder/'tarin-c160-reopen-composite-eye-blender.py'
src=p.read_text().replace('face-native-c159-composite-eye-cheek-study.json','face-native-c159-complete-face-study.json');compile(src,str(p),'exec');p.write_text(src)
