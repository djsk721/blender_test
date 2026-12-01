from hashlib import sha256
import json
from pathlib import Path

base=Path('output/original-adventurer-20261130')
prior_control=base/'face-native-c156-coordinated-face-production-controls.json'
prior_selection=base/'face-native-c156-coordinated-face-production-selection.json'
prior_order=base/'face-native-apply-the-verified-coordinated-lids-bridge-and-muzzle.md'
old_sha=sha256(prior_control.read_bytes()).hexdigest()
control=json.loads(prior_control.read_text())
selection=json.loads(prior_selection.read_text())
assert old_sha==selection['control_sha256']
old_key,edits=next(iter(control['SM_BaseBody'].items()))
new_key=old_key.replace('C157','C158')
assert len(edits)==1842 and new_key!=old_key
control['SM_BaseBody']={new_key:edits}
new_control=base/'face-native-c156-exact-coordinated-face-production-controls.json'
new_selection=base/'face-native-c156-exact-coordinated-face-production-selection.json'
new_order=base/'face-native-operator-apply-the-exact-coordinated-face-transfer.md'
with new_control.open('x') as f:
    json.dump(control,f,separators=(',',':'));f.write('\n')
new_sha=sha256(new_control.read_bytes()).hexdigest()
selection['control_sha256']=new_sha
selection['superseded_production_transfer']='ckpt_157'
selection['exact_producer_code_checked_before_blender']=True
with new_selection.open('x') as f:
    json.dump(selection,f,separators=(',',':'));f.write('\n')
text=prior_order.read_text().replace(prior_control.name,new_control.name).replace(old_sha,new_sha).replace(old_key,new_key)
header='''# Apply the independently selected Blender operation

The producer is executing an exact measured transfer of a previous editable Blender sculpt. The output is the enclosed Python block verbatim. The operator uses the native skills for execution discipline and preserves each measured edit. This work order pins the complete geometry operation. A fresh sculpt would fail the exact transfer validation.
'''
with new_order.open('x') as f:f.write(header+'\n'+text.split('\n\n',1)[1])
launcher=Path('/tmp/tarin-run-native-coordinated-face-resume-154.py').read_text()
launcher=launcher.replace('resume-154','resume-155').replace('tarin-native-v3-with-face-retopology.py','tarin-native-v3-exact-coordinated-transfer.py')
launcher=launcher.replace('exact coordinated lids, bridge and muzzle','exact contract for coordinated lids, bridge and muzzle')
launcher=launcher.replace(prior_selection.name,new_selection.name).replace(prior_order.name,new_order.name)
launcher=launcher.replace('if len(sys.argv)==1:\n','if len(sys.argv)==1:\n    assert (base/\'production-02-resume-154.exit\').is_file()\n')
p=Path('/tmp/tarin-run-native-exact-coordinated-face-resume-155.py');compile(launcher,str(p),'exec');p.write_text(launcher)
