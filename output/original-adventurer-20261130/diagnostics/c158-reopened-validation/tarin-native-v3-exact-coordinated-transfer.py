import ast
from functools import wraps
from hashlib import sha256
from pathlib import Path
import runpy
import sys

from blender_orchestration.v3.executor import BlenderExecutor
from blender_orchestration.v3.pipeline import Production, STAGE_SKILLS
from blender_orchestration.v3.script_validator import extract_python_block, validate_blender_script

ROOT=Path('/home/jhkim/tools/blender_test')
WORKSPACE=ROOT/'output/original-adventurer-20261130'
ORDER=WORKSPACE/'face-native-operator-apply-the-exact-coordinated-face-transfer.md'
REPAIR_SOURCE='ckpt_156'


def prepared_operation():
    operation=extract_python_block(ORDER.read_text())
    if not operation or not validate_blender_script(operation).ok:
        raise ValueError('The pinned Blender operation must pass the existing script validation.')
    return operation


def normalized_source(code):
    try:
        return ast.dump(ast.parse(code),include_attributes=False)
    except SyntaxError:
        return None


def apply_runtime_contract():
    operation=prepared_operation()
    expected=normalized_source(operation)
    expected_sha=sha256(operation.encode()).hexdigest()
    original_edit=Production.edit
    original_execute=BlenderExecutor.execute_producer_script

    @wraps(original_edit)
    def edit(self,ex,stage,prompt,files,parent,rollback,**options):
        if stage=='face' and rollback==REPAIR_SOURCE and self.repair_analysis==ORDER.read_text().strip():
            prompt+=('\n\nFINAL MEASURED TRANSFER CONTRACT\n'
                     'Your answer is a single fenced Python block identical to the enclosed operation. '
                     'Blender’s execution harness compares the syntax tree before it invokes Blender. '
                     'The prior images and corrections explain the selected option. Return the exact code below.\n\n'
                     f'```python\n{operation}\n```')
        return original_edit(self,ex,stage,prompt,files,parent,rollback,**options)

    @wraps(original_execute)
    def execute(self,code,record,*,phase,rollback_checkpoint_id,**options):
        if phase=='face' and rollback_checkpoint_id==REPAIR_SOURCE and normalized_source(code)!=expected:
            return {'ok':False,'stage':'exact_transfer_contract','scene_unchanged':True,
                    'rolled_back':False,'mcp_executed':False,'expected_operation_sha256':expected_sha,
                    'error':'Producer output differs from the pinned Blender operation. Return the exact code in the final work order block.'}
        return original_execute(self,code,record,phase=phase,rollback_checkpoint_id=rollback_checkpoint_id,**options)

    Production.edit=edit
    BlenderExecutor.execute_producer_script=execute


if __name__=='__main__':
    apply_runtime_contract()
    entry=ROOT/'scripts/run_harness_v3.py'
    STAGE_SKILLS['face']=[*STAGE_SKILLS['face'],'retopology']
    sys.argv[0]=str(entry)
    runpy.run_path(str(entry),run_name='__main__')
