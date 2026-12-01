from collections import Counter
from math import floor,ceil

m=body.data
m.calc_loop_triangles()
D=next(r['transfer'] for r in json.load(open(transfer_file))['ckpt_132']['form']['trials'] if r['config']['name']=='faired_30')
retained=set(D['retained_source_polygon_ids'])
vertices=set(D['retained_source_vertex_ids'])
uv_layout={}
for s in m.materials:
    fabric=[]
    if s and s.use_nodes:
        for n in s.node_tree.nodes:
            if n.type in ('TEX_IMAGE','UVMAP','TEX_COORD','VERTEX_COLOR'):
                channels={o.name:[l.to_node.name for l in o.links] for o in n.outputs if o.is_linked}
                fabric.append({'type':n.type,'name':n.name,'uv':getattr(n,'uv_map',None),'image':n.image.name if n.type=='TEX_IMAGE' and n.image else None,
                   'coordinates_in':[{'source':l.from_node.name,'socket':l.from_socket.name} for i in n.inputs for l in i.links],'links_out':channels})
    uv_layout[s.name]=fabric
N=128
used=[[False]*N for i in range(N)]
uv=m.uv_layers['UVMap']
for t in m.loop_triangles:
    if t.polygon_index not in retained:continue
    u=[uv.uv[i].vector.copy() for i in t.loops]
    x1=max(0,floor(min(a.x for a in u)*N)-1);x2=min(N-1,ceil(max(a.x for a in u)*N)+1)
    y1=max(0,floor(min(a.y for a in u)*N)-1);y2=min(N-1,ceil(max(a.y for a in u)*N)+1)
    for y in range(y1,y2+1):
        for x in range(x1,x2+1):used[y][x]=True

def smallest_free(w,h):
    # Start from the atlas edge so a compact available tile leaves a contiguous interior.
    for y in range(1,N-h-1):
        for x in range(1,N-w-1):
            if all(not used[j][i] for j in range(y,y+h) for i in range(x,x+w)):
                for j in range(y,y+h):
                    for i in range(x,x+w):used[j][i]=True
                return [(x+1)/N,(y+1)/N,(w-2)/N,(h-2)/N]
    return None
rectangles=[smallest_free(13,9),smallest_free(13,9)]
figs={}
for layer in m.uv_layers:
    records=[]
    for f in m.polygons:
        if f.index not in retained:continue
        for loop in f.loop_indices:
            vi=m.loops[loop].vertex_index
            x,y,z=p[vi]
            if abs(x)>.065 or not 1.627<z<1.679 or y>-.033:continue
            u=layer.uv[loop].vector
            records.append([vi,x,y,z,u.x,u.y])
    figs[layer.name]=records
with open(report_path,'x') as f:json.dump({'materials':uv_layout,'active_uv':uv.name,'projected_texture_samples':figs,'candidate_uv_rectangles':rectangles},f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'regions':rectangles,'material_nodes':uv_layout}))
