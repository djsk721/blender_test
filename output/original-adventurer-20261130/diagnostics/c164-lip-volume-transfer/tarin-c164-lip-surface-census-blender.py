from mathutils import Vector

profiles = {}
for x in range(-25, 26):
    values = []
    for z in range(1560, 1604):
        hit, normal, _, _ = origin.ray_cast(Vector((x*.001, -.22, z*.001)), Vector((0,1,0)), .21)
        values.append([round(hit.y*1e6), round(normal.z, 4)] if hit is not None else None)
    profiles[x] = values

with open(report_path, 'x') as f:
    json.dump({'profiles_x_mm':profiles,'first_z_mm':1560,'step_z_mm':1}, f, separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'profiles':len(profiles)}))
