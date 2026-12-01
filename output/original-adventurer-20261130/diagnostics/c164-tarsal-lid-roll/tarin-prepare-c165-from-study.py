from pathlib import Path
import json
import sys

kind=sys.argv[1]
work_orders={
    'tarsal-lid-roll':('Tarin rounded anatomical eyelid rolls | C165',
        'Apply the independently selected upper and lower lid volumes',
        'Form the measured upper and lower dry eyelid volumes with the preserved wet margins and eye placement. Keep the original gaze, scar, jaw and mouth.',
        'measured upper and lower eyelid roll and the established eye fit'),
    'lateral-face':('Tarin transverse cheek and jaw forms | C165',
        'Apply the independently selected transverse facial planes',
        'Build the measured lateral cheek and mandibular forms in the existing editable body. Preserve the sealed mouth, nasal profile, orbital fit and original character identity.',
        'verified transverse cheeks and jaw at the original gaze'),
    'combined-face':('Tarin matched lid and lateral face forms | C165',
        'Apply the verified eyelid and side-face volumes together',
        'Build the independently selected eyelid and transverse cheek forms together using the validated combined control map. Preserve the sealed mouth, nasal profile, wet margins, scar and the original gaze.',
        'verified combined lateral face and eyelid forms'),
}
key, title, work, description=work_orders[kind]
base=Path('output/original-adventurer-20261130')
comparison=json.loads((base/'diagnostics'/f'c164-{kind}-comparison'/'independent-comparison.json').read_text())
assert not comparison['failure']
choice=json.loads(comparison['results']['text'])
assert not comparison['variants'][choice['preferred_candidate']].startswith('saved_checkpoint_')
s=Path('/tmp/tarin-prepare-c165-muzzle-loft.py').read_text()
s=s.replace("panel in {'A','C'}","panel in review['variants'] and not review['variants'][panel].startswith('saved_checkpoint_')")
s=s.replace('muzzle-profile-loft',kind).replace('muzzle-loft',kind)
s=s.replace('Tarin closed lip volumes and chin plane | C165',key)
s=s.replace('Apply the independently selected lip and chin volumes',title)
s=s.replace('The matched comparison checks the form of both lips, the chin and the original closed seam. Preserve the head silhouette and the existing eye fit.',work)
s=s.replace('verified closed lip volumes and chin',description)
p=Path('/tmp/tarin-prepare-c165-'+kind+'.py')
compile(s,str(p),'exec');p.write_text(s)
exec(compile(s,str(p),'exec'))
