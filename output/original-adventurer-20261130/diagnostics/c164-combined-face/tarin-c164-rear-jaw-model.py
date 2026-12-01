def draft(enabled, corner, neck_turn, unused):
    if not enabled:
        return {}
    spatial_edits = json.loads(Path(component_path).read_text())['controls']
    controls = {int(i):Vector(q)*1e-6 for i,q in spatial_edits.items()}
    for i, p0 in enumerate(p):
        x, y, z = p0 * 1000
        width = abs(x)
        if not (37 < width < 70 and -28 < y < 23 and 1547 < z < 1605):
            continue
        sign = 1 if x > 0 else -1
        side, *_ = origin.ray_cast(Vector((.155*sign,p0.y,p0.z)),Vector((-sign,0,0)),.15)
        if side is None:
            continue
        skin = smooth((4.8-abs(width-abs(side.x)*1000))/3.9)
        new_angle = bell(y, 3.6, 8.7)*bell(z, 1578., 4.85)
        jaw_body = bell(y, -15, 13.0)*bell(z, 1571.6, 5.8)
        rear_rise = bell(y, 9.4, 5.9)*bell(z, 1588, 8.1)
        neck_plane = bell(y, 4.9, 9.85)*bell(z, 1565.2, 5.85)
        edge = smooth((23-y)/6.)*smooth((y+28)/7.)*smooth((z-1547)/8.0)*smooth((1605-z)/9.0)
        dx = sign*skin*edge*(corner*(1.76*new_angle+.41*jaw_body+.62*rear_rise) - neck_turn*1.55*neck_plane)
        dy = skin*edge*corner*(.33*new_angle+.31*rear_rise)
        dz = skin*edge*(-.54*corner*new_angle-.30*corner*jaw_body+.65*neck_turn*neck_plane)
        detailed = Vector((dx,dy,dz))*.001
        q = controls.get(i,Vector()) + detailed
        rounded = Vector(tuple(round(v*1e6)*1e-6 for v in q))
        if rounded.length:
            controls[i] = rounded
    return controls
