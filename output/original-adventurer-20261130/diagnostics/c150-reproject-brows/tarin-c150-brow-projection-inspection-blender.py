m=body.data
data={'uv_names':list(m.uv_layers.keys()),'materials':{}}
for mat in m.materials:
    if mat is None or not mat.use_nodes:continue
    data['materials'][mat.name]=[
        {'name':n.name,'type':n.type,'uv_name':getattr(n,'uv_map',None),
         'image':n.image.name if n.type=='TEX_IMAGE' and n.image else None,
         'inputs':{sock.name:[(link.from_node.name,link.from_socket.name) for link in sock.links] for sock in n.inputs if sock.is_linked}}
        for n in mat.node_tree.nodes]
projection=m.uv_layers.get('P2_BrowProjection')
if projection is not None:
    differences=[]
    for loop in m.loops:
        q=p[loop.vertex_index]
        if abs(q.x)>.071 or not 1.650<q.z<1.700 or q.y>-.027:continue
        uv=projection.uv[loop.index].vector
        u=.5+q.x/.16
        v=(q.z-1.656)/.038
        differences.append({'loop':loop.index,'vertex':loop.vertex_index,'world_mm':list(q*1000),
            'stored':list(uv),'projected':[u,v],'difference_uv':hypot(u-uv.x,v-uv.y)})
    data['brow_projection_offset_samples_count']=len(differences)
    data['max_brow_projection_errors']=sorted(differences,key=lambda d:-d['difference_uv'])[:24]
with open(report_path,'x') as f:json.dump(data,f,separators=(',',':'))
print('__ORCH_JSON__:'+json.dumps({'vertices':len(p),'faces':len(faces),'materials':len(data['materials'])}))
