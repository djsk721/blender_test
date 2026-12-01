from collections import Counter

mouth={}
for i,q in enumerate(p):
    if not (.156e1<q.z<1.610 and abs(q.x)<.034 and -.112<q.y<-.042):
        continue
    station,normal,idx,_=origin.ray_cast(Vector((q.x,-.223,q.z)),Vector((0,1,0)),.225)
    if station is None or station.y>-.044:
        continue
    # Direct surface and adjoining fold coordinates are recorded. The
    # donor can only drive a measured current forward surface.
    if abs(station.y-q.y)>.006:
        continue
    mouth[i]={'world_m':[float(a) for a in q],
              'y_outside_error_mm':1000*abs(station.y-q.y),'front_normal':[float(a) for a in normal],
              'first_skin_triangle':int(idx),'source_poly':tri_ids[idx]}
report={'vertices':len(p),'faces':len(faces),'mouth_surface_vertices':mouth,
        'source_front_surface_selection':'first body ray hit no more than 6 mm in depth from the vertex'}
assert len(mouth)>150
with open(report_path,'x') as stream:
    json.dump(report,stream,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'recorded_mouth_vertices':len(mouth)}))
