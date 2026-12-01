from pathlib import Path
import sys

kind=sys.argv[1]
assert kind in {'lip-volume-rebase','integrated-face'}
s=Path('/tmp/tarin-prepare-c165-tarsal-lid-roll.py').read_text()
changes=(
    ('164_face_candidate_152.blend','165_face_candidate_153.blend'),
    ('face-native-c164-actual-local-lid-validation.json','face-native-c165-actual-tarsal-lid-roll-validation.json'),
    ('c164-tarsal-lid-roll',f'c165-{kind}'),
    ('ckpt_164','ckpt_165'),
    ('Tarin rounded anatomical eyelid rolls | C165','Tarin repaired mouth and facial transitions | C166'),
    ('Apply the independently selected upper and lower lid volumes','Apply the independently selected facial anatomy'),
    ('Form the measured upper and lower dry eyelid volumes with the preserved wet margins and eye placement. Keep the original gaze, scar, jaw and mouth.',
     'Apply the selected face correction without changing the neutral expression, broad nostril base, closed seam, seated eyes, scar, or original character silhouette.'),
    ('tarin-native-v3-exact-tarsal-lid-roll-transfer.py',f'tarin-native-v3-exact-{kind}-transfer.py'),
    ('tarin-run-native-tarsal-lid-roll-resume-163.py',f'tarin-run-native-{kind}-resume-164.py'),
    ("'resume-157','resume-163'","'resume-157','resume-164'"),
    ("'resume-156.exit','resume-162.exit'","'resume-156.exit','resume-163.exit'"),
    ('measured upper and lower eyelid roll and the established eye fit','verified new lip and facial planes with the established expression'),
    ('face-native-apply-the-selected-tarsal-lid-roll.md',f'face-native-apply-the-selected-{kind}.md'),
)
for a,b in changes:
    assert a in s,a
    s=s.replace(a,b)
p=Path('/tmp/tarin-prepare-c166-'+kind+'.py');compile(s,str(p),'exec');p.write_text(s)
exec(compile(s,str(p),'exec'))
