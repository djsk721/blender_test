from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130').resolve()
source=base/'production-02/checkpoints/159_face_candidate_147.blend'
source_sha=sha256(source.read_bytes()).hexdigest()
validated=json.loads((base/'face-native-c159-actual-nasal-cheek-validation.json').read_text())
assert validated['candidate_sha256']==source_sha and validated['verification']['gate']=='PASS'
selected={}
for kind,stem in (('lids','wet-margin-preserved-lid'),('cheek','cheek-muzzle-volume'),('outer_corner','outer-wedge')):
    raw=base/f'face-native-c159-{stem}-study.json'
    review=base/f'diagnostics/c159-{stem}-comparison/independent-comparison.json'
    study=json.loads(raw.read_text())['ckpt_159']
    diag=json.loads(review.read_text())
    assert not diag['failure'] and diag['checkpoint']=='ckpt_159'
    assert study['sha256']==diag['source_sha256']==source_sha
    outcome=json.loads(diag['results']['text'])
    panel=outcome['preferred_candidate']
    picked=diag['variants'][panel]
    variant=next(row for row in study['form']['variants'] if row['label']==picked)
    assert not variant['new_nonadjacent_triangle_overlaps']
    assert not any(row['new_deep_mouth_openings'] for row in variant['exact_mouth_lattice'].values())
    assert not variant['edit_quality']['new_inverted'] and not variant['edit_quality']['new_collapsed']
    assert ('saved_checkpoint_' in picked)==(kind=='cheek')
    selected[kind]={'source_study':str(raw.relative_to(base)),'study_sha256':sha256(raw.read_bytes()).hexdigest(),
                    'review_file':str(review.relative_to(base)),'review_sha256':sha256(review.read_bytes()).hexdigest(),
                    'review_session_id':diag['results']['session_id'],'selected':picked,'selected_panel':panel,
                    'offsets_world_um':variant['offsets_world_um']}
review=base/'diagnostics/c159-optics-specular-comparison/independent-comparison.json'
file=base/'face-native-c159-optics-specular-study.json'
swatch=json.loads(file.read_text())['ckpt_159']
diag=json.loads(review.read_text())
assert not diag['failure'] and swatch['sha256']==diag['source_sha256']==source_sha
choice=diag['variants'][json.loads(diag['results']['text'])['preferred_candidate']]
assert choice=='muted_ivory_softer_catchlight'
row=next(item for item in swatch['form']['trials'] if item['variant']==choice)
png=base/'diagnostics/c156-scleral-tones/texture/Tarin_Painted_Amber_Muted_Ivory.png'
assert sha256(png.read_bytes()).hexdigest()==swatch['form']['packed_texture_sha256']
material={'selected':choice,'review':str(review.relative_to(base)),'review_session_id':diag['results']['session_id'],
    'review_sha256':sha256(review.read_bytes()).hexdigest(),'study':str(file.relative_to(base)),
    'study_sha256':sha256(file.read_bytes()).hexdigest(),'packed_png':str(png),'png_sha256':swatch['form']['packed_texture_sha256'],
    'pixel_sha256':swatch['form']['reopened_pixel_sha256'],'roughness':row['roughness'],'specular_IOR_level':row['specular_ior_level']}
with (base/'face-native-c159-composite-selected-components.json').open('x') as out:
    json.dump({'source_checkpoint':'ckpt_159','source_sha256':source_sha,'validated_components':selected,'material':material},out,separators=(',',':'));out.write('\n')
