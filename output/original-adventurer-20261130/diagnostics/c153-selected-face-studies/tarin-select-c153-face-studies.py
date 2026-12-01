from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130').resolve()
seed='ckpt_153'
source=base/'production-02/checkpoints/153_face_candidate_141.blend'
source_sha=sha256(source.read_bytes()).hexdigest()
all_moves={}
chosen={}
detail={}
hashes={}
for name in ('connected-lids','closed-lip-cheek-planes'):
    studypath=base/f'face-native-c153-{name}-study.json'
    matchpath=base/f'diagnostics/c153-{name}-comparison/independent-comparison.json'
    study=json.loads(studypath.read_text())[seed]
    review=json.loads(matchpath.read_text())
    assert review['failure'] is None and study['sha256']==review['source_sha256']==source_sha
    result=json.loads(review['results']['text'])
    hashes[str(studypath.relative_to(base))]=sha256(studypath.read_bytes()).hexdigest()
    hashes[str(matchpath.relative_to(base))]=sha256(matchpath.read_bytes()).hexdigest()
    option=review['variants'].get(result['preferred_candidate'])
    detail[name]={'best_variant':option or result['preferred_candidate'],
        'review_meaningfully_improved':result['meaningfully_improved'],'session_id':review['results']['session_id']}
    if option in (None,'original','original_muzzle_baseline'):continue
    chosen[name]=option
    row=next(r for r in study['form']['variants'] if r['label']==option)
    assert row['fixed_renders'] and not row['edit_quality']['new_collapsed'] and not row['edit_quality']['new_inverted']
    assert not row['new_nonadjacent_triangle_overlaps'] and not any(d['new_deep_mouth_openings'] for d in row['exact_mouth_lattice'].values())
    assert not all_moves.keys()&row['offsets_world_um'].keys(),name
    all_moves.update(row['offsets_world_um'])
    for sheet in review['comparison_images'].values():
        sample=next(x for x in sheet if x['panel']==result['preferred_candidate'])
        assert sha256((base/sample['source']).read_bytes()).hexdigest()==sample['sha256']
assert all_moves,detail
outfile=base/'face-native-c153-face-controls-preview.json'
with outfile.open('x') as f:
    json.dump({'source_checkpoint':seed,'source_sha256':source_sha,'selected_variants':chosen,'diagnostic_decisions':detail,
               'native_control_count':len(all_moves),'offsets_world_um':all_moves,'source_files_sha256':hashes},f,separators=(',',':'))
    f.write('\n')
print(chosen,len(all_moves))
