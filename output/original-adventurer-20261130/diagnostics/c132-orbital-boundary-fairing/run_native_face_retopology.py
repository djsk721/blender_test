from pathlib import Path
import runpy
import sys

from blender_orchestration.v3.pipeline import STAGE_SKILLS

root=Path('/home/jhkim/tools/blender_test')
entry=root/'scripts/run_harness_v3.py'
STAGE_SKILLS['face']=[*STAGE_SKILLS['face'],'retopology']
sys.argv[0]=str(entry)
runpy.run_path(str(entry),run_name='__main__')
