from pathlib import Path
import json
import re
import sys

from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.script_validator import validate_blender_script

root=Path.cwd()
base=root/'output/original-adventurer-20261130'
prop=base/'equipment-01/sword'
attempt=prop/str(sys.argv[1])
attempt.mkdir()
refs=[root/'references/zelda/zelda_front_side_back.png.jpg',root/'references/zelda/zelda_fieldwork_costume.jpg']
skills=('prop-artist','hard-surface','materials','uv-workflow')
design=(prop/'design-work-order.md').read_text()
original=(base/'design-spec.md').read_text()
details=json.loads((base/'production-02/handoffs/plan.json').read_text())
equipment=[x for x in details['accessories'] if 'HookedSword' in x['object'] or 'SwordCarrier' in x['object']]
revision=Path(sys.argv[2]).read_text() if len(sys.argv)>2 else ''
prompt=f"""You are the independent GPT modeling worker for Tarin Vey's original fantasy game sword. Blender and Blender MCP are the only modeling/UV/material environment. The attached reference sheets are benchmarks for shape clarity, restrained ornament and material separation only. Do not reproduce any reference design.

Project original specification
{original}

Standalone prop work order
{design}

Existing production equipment handoff
{json.dumps(equipment)}

{revision}

Write the complete asset creation code to be run verbatim through the existing verified Blender MCP producer executor. There is already a clean target Blender scene with COL_Export, COL_Rig and COL_Studio. Your task is geometry, UVs and material setup. The harness will add review lights and cameras after your code. No external files, downloads, background work, add-ons, render/save/export commands or placeholder bodies. Blender Python has pre-bound bpy, bmesh, math, json, Vector, Euler, Matrix, bt, scene, col_export, col_rig, SCENE_NAME and PHASE. Use direct bpy mesh, node and collection APIs. Keep the script compact and under 400 clear lines (the native validator rejects more than 420 total lines, including comments and blank lines).

Each visible object must use actual mesh geometry and real material slots. UVs should be nondegenerate and appropriate for parts. Use packed PBR textures or Blender-authored UV-compatible normal, color or roughness maps where the variation exceeds the scale of vertex or material segmentation. Favor glTF-compatible Principled settings and texture nodes rather than procedural nodes that disappear on export. Distinguish leather braid geometry from shader-only wear. Keep authored contact at the grip, guard, hilt and attached ornaments. The production wrapper checks real changed mesh topology and actual file provenance. The blade and crescent guard must have a modeled freeform profile, not simply beveled boxes, and the hilt must have readable paired braid detail. Recalculate outward normals after creating custom closed forms. All new meshes must be linked to COL_Tarin_HookedSword, a child of col_export, with root empty parent where appropriate. Make materials and UV placement deliberate and report optional LANDMARKS in the script. Keep all original naming explicit.

Use the allowed native skill and skill reference tools first, as configured by the caller. Your final answer is exactly one fenced python code block containing the complete bpy asset script.
"""
(attempt/'prompt.txt').write_text(prompt)
model='openai/gpt-6.2-sol'
response=invoke_opencode_gpt(model,prompt,files=refs,title='Tarin Vey prop model and materials',
    timeout_sec=650,skill_root=root/'.opencode/skills',skill_ids=skills,producer_variant='high')
(attempt/'response.json').write_text(json.dumps(response,indent=2)+'\n')
if error:=response_failure(response,model):raise RuntimeError(error)
blocks=re.findall(r'```(?:python|py)\s*\n(.*?)\n```',response['text'],re.DOTALL|re.IGNORECASE)
assert len(blocks)==1,'Expected a single native Python code block'
code=blocks[0]
(attempt/'asset.py').write_text(code)
check=validate_blender_script(code)
(attempt/'script_validation.json').write_text(json.dumps({'ok':check.ok,'feedback':check.feedback(),'warnings':check.warnings},indent=2)+'\n')
assert check.ok,check.feedback()
print(json.dumps({'session':response['session_id'],'skills':response['native_skills_loaded'],'source':str(attempt/'asset.py')}))
