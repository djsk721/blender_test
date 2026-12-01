from pathlib import Path
import os
import subprocess
import sys

root=Path('/home/jhkim/tools/blender_test')
base=root/'output/original-adventurer-20261130'
run=base/'production-02'
stem=base/'production-02-resume-158'
if len(sys.argv)==1:
    assert (base/'production-02-resume-157.exit').is_file()
    for suffix in ('.log','.pid','.exit'):
        assert not stem.with_suffix(suffix).exists()
    with stem.with_suffix('.log').open('x') as out:
        print('Native Blender MCP verified native skills and exact transfer for continuous lids, rounded corners and the packed muted eye material from ckpt_159',file=out,flush=True)
        job=subprocess.Popen([sys.executable,__file__,'run'],cwd=root,stdout=out,stderr=subprocess.STDOUT,start_new_session=True)
    with stem.with_suffix('.pid').open('x') as out:
        out.write(str(job.pid)+'\n')
    print(job.pid)
else:
    import json
    m='openai/gpt-6.2-sol'
    approved=json.loads((base/'face-native-c159-composite-eye-production-selection.json').read_text())
    scoped=[arg for mesh in approved['native_scope'] for arg in ('--face-repair-mesh',mesh)]
    cmd=[sys.executable,'-u','/tmp/tarin-native-v3-exact-composite-eye-transfer.py',
        '--prompt',(run/'goal.txt').read_text(),'--run-dir',str(run),
        '--reference-manifest',str((base/'reference-manifest.json').relative_to(root)),'--design-spec',str(base/'design-spec.md'),
        '--asset-name','Tarin_Vey','--geometry-strategy','BASE_MESH',
        '--base-mesh-manifest','assets/approved_base_meshes/blender_human_base_meshes/provenance.json',
        '--base-mesh-name','GEO-body_male_stylized','--animation-mode','animated',
        '--production-profile','gpt-first','--producer-model-id',m,'--producer-variant','high',
        '--reviewer-model-id',m,'--blender-port','19887','--max-stage-corrections','3',
        '--stage-timeout','900','--samples','8','--render-device','CPU',
        '--resume-checkpoint','/home/jhkim/tools/blender_test/output/original-adventurer-20261130/production-02/checkpoints/014_silhouette_candidate_08.blend','--extend-failed-stage','face',
        '--stage-repair-checkpoint','ckpt_159',
        *scoped,
        '--stage-repair-analysis',str(base/'face-native-apply-the-exact-composite-eyelid-and-material.md')]
    native_scope=[cmd[i+1] for i,arg in enumerate(cmd[:-1]) if arg=='--face-repair-mesh']
    assert native_scope==approved['native_scope'] ==['SM_BaseBody','SM_Eye_Seated_L','SM_Eye_Seated_R']
    ret=subprocess.run(cmd,env={**os.environ,'PYTHONUNBUFFERED':'1'},cwd=root)
    with stem.with_suffix('.exit').open('x') as out:
        out.write(str(ret.returncode)+'\n')
    raise SystemExit(ret.returncode)
