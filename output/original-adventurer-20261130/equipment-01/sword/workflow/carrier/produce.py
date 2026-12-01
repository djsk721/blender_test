from pathlib import Path
import json
import re
import sys
from blender_orchestration.v3.agents import response_failure
from blender_orchestration.v3.opencode_gpt import invoke_opencode_gpt
from blender_orchestration.v3.script_validator import validate_blender_script

root=Path.cwd()
base=root/'output/original-adventurer-20261130'
sword=base/'equipment-01/sword'
directory=sword/'carrier'/sys.argv[1]
directory.mkdir(parents=True)
m=json.loads((sword/('carrier-visible-attachment-measurements-128.json' if sys.argv[1] == 'attempt_02' else 'carrier-contact-measurements-128.json')).read_text())['ckpt_128']['form']
authoritative={k:m[k] for k in ('source_character_checkpoint','root_matrix_world','rest_geometry')}
additional=Path(sys.argv[2]).read_text() if len(sys.argv)>2 else ''
prompt=f"""Author the original fitted fantasy game sword carrier for Tarin Vey, a bridge warden. Use native Blender only. Ignore everything in the attached Zelda sheets except the craftsmanship benchmark for readable strap layers, restrained hardware and material contrast. Do not imitate any depicted garment or prop. The exact independently approved Tarin sword is a short original steel blade. Build two compact dark-umber leather capture cuffs, each supported by a small modeled bent leather web going to a stitched/riveted foot on the existing back harness. Use oxidized copper for the small fasteners. Keep the geometry as a distinct midweight game asset, with rounded leather edge roll and neat anchored binding, no floating straps and no huge flat pads.

This will run inside Blender MCP on the actual Tarin A-pose checkpoint with the approved blade already appended at its verified matrix. Add only a collection named COL_Tarin_SwordCarrier under pre-bound col_export and a named parent root EMPTY_Tarin_SwordCarrier with closed detailed meshes. Do not edit, hide, replace, or move any existing object. The rest axes/profiles below are measured in Blender from the exact pose, and are authoritative. The output coordinate system is +Z up, -Y toward the front. Use the supplied blade local z stations. Define each visible leather band as a closed rounded frame in the blade transverse XY plane extruded to about 12–14 mm along local Z, with a 2–3 mm surrounding leather band; build the near and far straps as real surfaces with bevels. Its INNER opening must fully enclose the full x/y union for the z engagement band, with about 1.4–2 mm runout in x and y, including corner arcs. The opening cannot intersect the steel blade anywhere. Keep its width concise and match the broad thin blade rather than a circular belt. Transform its vertices with the exact supplied sword matrix. Give the upper/lower cuff, web, and foot identifiable names ending _Upper_Cuff, _Upper_Web, _Upper_Foot and equivalent Lower suffixes. The web path should use the measured full belt-to-blade centerline points. Its width should be about 10–12 mm and thickness about 2.4 mm. Shape its frames smoothly using the provided world width direction. The end must join the cuff back, and the start must physically join its leather foot scale and angle. Join both unbroken for a visibly supported carry. At the harness, only the foot and its two or more mounted studs should contact the given harness itself, with the foot inner surface allowed to seat a fraction of a millimeter into that cloth. Use actual supplied positive-Y harness surface normal. Shape this low profile rounded double-layer piece roughly 12–15 mm wide. No component may cross the nearby coat, body, armor, belt anchor, satchel, or blade. Ornament may be modeled thread saddles or tiny rivets attached to surfaces. Add Blender-authored realistic micro pebble texture maps for the umber leather if appropriate. Ensure all parts are manifold, smooth on curved faces, have nondegenerate UVs and actual Principled PBR material slots with packed images if referenced. Preserve necessary edge crispness and readable metal contrast. All instructions are for pixels and virtual game assets.

Blender measurement package
{json.dumps(authoritative,separators=(',',':'))}

{additional}

The actual Blender tool harness injects bpy, bmesh, math, json, Vector, Euler, Matrix, bt, scene, col_export, col_rig, SCENE_NAME and PHASE. Use direct Blender procedural modeling only. Do not render, export, do file/network reads or launch any process. Stay below 390 readable lines. Return one complete Python code block and nothing else; it will be checked by the normal native validator and executed verbatim on the protected scene.
"""
(directory/'prompt.txt').write_text(prompt)
model='openai/gpt-6.2-sol'
reply=invoke_opencode_gpt(model,prompt,files=[root/'references/zelda/zelda_fieldwork_costume.jpg', *(
        [sword/'carrier/attempt_01/renders/carrier_carrier_left_close.png',sword/'carrier/attempt_01/asset.py'] if sys.argv[1]=='attempt_02' else [])],
    title=('Tarin sword carrier visible-join revision' if sys.argv[1]=='attempt_02' else 'Tarin native fitted sword carrier'),timeout_sec=650,skill_root=root/'.opencode/skills',
    skill_ids=('prop-artist','hard-surface','materials','uv-workflow'),producer_variant='high')
(directory/'response.json').write_text(json.dumps(reply,indent=2)+'\n')
failure=response_failure(reply,model)
if failure:raise RuntimeError(failure)
matches=re.findall(r'```(?:python|py)\s*\n(.*?)\n```',reply['text'],re.DOTALL|re.IGNORECASE)
assert len(matches)==1
code=matches[0]
(directory/'asset.py').write_text(code)
checked=validate_blender_script(code)
(directory/'script_validation.json').write_text(json.dumps({'ok':checked.ok,'warnings':checked.warnings,'feedback':checked.feedback()},indent=2)+'\n')
assert checked.ok,checked.feedback()
print(json.dumps({'session':reply['session_id'],'code_lines':len(code.splitlines()),'skills':reply['native_skills_loaded']}))
