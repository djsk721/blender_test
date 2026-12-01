from collections import defaultdict, deque
from hashlib import sha256
from heapq import heappop, heappush
from math import hypot, isfinite, pi
from pathlib import Path

from mathutils import Vector
from mathutils.geometry import barycentric_transform


def station_table(points):
    table = {}
    for side, rows in orbits.items():
        stations = []
        for ids in rows:
            anchor = points[ids[7]]
            outward = points[ids[2]] - anchor
            outward.y = 0.
            outward.normalize()
            outer = (points[ids[0]]-anchor).dot(outward) if ids[0] is not None else None
            stations.append((anchor,outward,outer))
        for column,(anchor,outward,outer) in enumerate(stations):
            if outer is None:
                assert all(stations[(column+j)%64][2] is not None for j in (-1,1))
                mean = sum(stations[(column+j)%64][2] for j in (-1,1))*.5
                stations[column] = (anchor,outward,mean)
        table[side] = stations
    return table


def surface_coordinates(point, side, own_column=None):
    stations = lanes[side]
    sample = point.copy()
    sample.y = 0.

    def closest(column):
        anchor,outward,outer = stations[column]
        relative = sample - anchor
        relative.y = 0.
        distance = relative.dot(outward)
        rejection = (relative-outward*max(0.,distance)).length
        return (rejection,distance,outer)

    direction = 1. if side=='L' else -1.
    if own_column is not None:
        _,radial,outer = closest(own_column)
        return (side, direction*pi*own_column/32., radial*1000., outer*1000.)

    probes = [closest(i) for i in range(64)]
    column = min(range(64), key=lambda i:probes[i][0])
    error,distance,outer = probes[column]
    next_column = min(((column-1)%64,(column+1)%64),key=lambda i:probes[i][0])
    next_error,next_distance,next_outer = probes[next_column]
    weight = error/(next_error+error) if next_error+error else 0.
    offset = weight if (next_column-column)%64==1 else -weight
    radial = distance + weight*(next_distance-distance)
    limit = outer + weight*(next_outer-outer)
    if error > .0025 or distance < .001:
        return None
    return (side,direction*pi*(column+offset)/32.,radial*1000.,limit*1000.)


def sample_surfaces(tree):
    sections = {}
    for side, stations in lanes.items():
        for c in (8,12,16,20,24,40,44,48,52,56):
            anchor,axis,outer = stations[c]
            heights = []
            for step in range(1,39):
                q = anchor+axis*(step*.0005)
                hit = tree.ray_cast(Vector((q.x,-.23,q.z)),Vector((0.,1.,0.)),.29)[0]
                heights.append(round(hit.y*1000.,6) if hit is not None else None)
            sections[f'{side}/{c}'] = {'outer_mm':outer*1000.,'y_mm':heights}
    return sections


def slope_report(samples):
    output = {}
    for name,row in samples.items():
        depths = row['y_mm']
        output[name] = {f'{r}-{r+2}mm':round(depths[(r+2)*2-1]-depths[r*2-1],5)
                        for r in (2,4,6,8,10,12,14,16)
                        if depths[(r+2)*2-1] is not None and depths[r*2-1] is not None}
    return output


def remains_visible(after, before):
    return {name:state['samples'] >= .94*before[name]['samples']
                 and state['samples'] <= 1.07*before[name]['samples'] + 2
                 and state['iris'] >= .94*before[name]['iris']
                 and max(state['components'][1:],default=0) <= 3
            for name,state in after.items()}


body = scene.objects['SM_BaseBody']
source = ear_foundation_snapshot(scene)
assert source == expected_geometry and temple_uv_snapshot(scene) == expected_uv
assert skin_finish_snapshot(scene,expected_skin) == expected_skin
original = measure_mesh(body)
points,triangles,_,polygons,surface = original
ids = list(range(len(points)))
assert len(points) == 13099
lanes = station_table(points)
registered = {i:(side,c,r) for side,rows in orbits.items()
              for c,row in enumerate(rows) for r,i in enumerate(row) if i is not None}
wet = {i for i,tag in registered.items() if tag[2]>=7}
narrow_tip = {i for i,tag in registered.items() if tag[2]==6}
dry = {i for i,tag in registered.items() if tag[2]<=5}
assert len(registered) == 1661 and len(wet) == 768
eyes = {side:scene.objects['SM_Eye_Seated_'+side] for side in orbits}
source_eyes = {side:measure_mesh(obj) for side,obj in eyes.items()}
eye_uv = {side:triangle_texture_coordinates(obj,source_eyes[side][1]) for side,obj in eyes.items()}
part_names = ('SM_Brow_','SM_Ear_','SM_Hair_')
parts = {name:measure_mesh(scene.objects[name]) for name in source['other_meshes'] if name.startswith(part_names)}
parts.update({obj.name:source_eyes[side] for side,obj in eyes.items()})
part_contacts = {name:component_pairs(original,sample) for name,sample in parts.items()}
source_overlaps = geometrical_overlap(original,ids)
adjacency = defaultdict(set)
for face in polygons:
    for a,b in zip(face,face[1:]+face[:1],strict=True):
        adjacency[a].add(b)
        adjacency[b].add(a)
pinned = set(wet) | narrow_tip
brow_clearances = [sample[-1] for name,sample in parts.items() if name.startswith('SM_Brow_')]
for i,p in enumerate(points):
    if 1.656 < p.z < 1.696 and p.y < -.026 and abs(p.x)<.070:
        if any(part.find_nearest(p,.00165)[0] is not None for part in brow_clearances):
            pinned.add(i)
for name,pairs in part_contacts.items():
    if name.startswith(('SM_Brow_','SM_Ear_','SM_Hair_')):
        pinned.update(i for face,_ in pairs for i in polygons[face])
sight_directions = [Vector((dx,1.,0.)).normalized() for dx in (0.,-.60,.60)]
outside_scope = set(atlas_exterior)
outside_scope.update(i for j in atlas_exterior for i in adjacency[j])
sites = {}
for i in (dry | outside_scope)-pinned:
    p = points[i]
    if not .010 < abs(p.x) < .067 or not 1.626 < p.z < 1.679 or not -.099 < p.y < -.026:
        continue
    if i in registered:
        side,c,r = registered[i]
        site = surface_coordinates(p,side,c)
    else:
        side = 'L' if p.x>0 else 'R'
        site = surface_coordinates(p,side)
    if site is None or not .62 < site[2] < min(19.5,site[3]+8.):
        continue
    if visible(points,i,surface):
        sites[i] = site
eligible = set(sites)
assert len(eligible & dry)>450 and len(eligible-dry)>35, (len(eligible & dry),len(eligible-dry))
dry_depth = {}
for i in eligible:
    side = sites[i][0]
    dry_depth[i] = signed_clearance(source_eyes[side][-1],points[i])[0]
transition_radius = .0024
distance = boundary_distances(points,eligible,adjacency,transition_radius)
focus = bc.face_focus_boxes(scene)
frame = {'min':[-.537,-.2685,0.], 'max':[.537,.2685,1.79], 'center':[0.,0.,.895], 'size':[1.074,.537,1.79]}
detail = {
    'eyes_three_quarter':{'target':[0.,-.054,1.655],'offset':[.145,-.265,.012],'lens':78.},
    'eyes_far_quarter':{'target':[0.,-.053,1.655],'offset':[-.178,-.231,.008],'lens':78.},
    'orbital_profile':{'target':[.033,-.055,1.657],'offset':[.32,-.028,.01],'lens':77.},
}
baseline_sight = sight(surface,source_eyes)
baseline_sections = sample_surfaces(surface)
basis = body.data.shape_keys.reference_key
key = body.shape_key_add(name='Tarin Vey broad orbital support planes',from_mix=False)
key.relative_key = basis
key.value = 1.
inverse = body.matrix_world.to_3x3().inverted()
results = []
try:
    for label,strength in (('moderate',.72),('full',1.)):
        offsets,diagnostics = plan_tarin_orbital_transition(dict(enumerate(points)),sites,eligible,pinned,strength)
        assert offsets and set(offsets) <= eligible and set(offsets).isdisjoint(pinned)
        assert all(all(map(isfinite,d)) and abs(d[1]) <= .003801 and hypot(d[0],d[2]) < 1e-9 for d in offsets.values())
        moves = {}
        for i,offset in offsets.items():
            ratio = min(1.,distance.get(i,transition_radius)/transition_radius)
            weight = ratio*ratio*(3.-2.*ratio)
            moves[i] = Vector(offset)*weight
        assert max(d.length for d in moves.values()) >= .001, diagnostics
        for i,vertex in enumerate(key.data):
            vertex.co = basis.data[i].co + inverse@moves.get(i,Vector())
        body.update_tag(refresh={'DATA'})
        bpy.context.view_layer.update()
        updated = measure_mesh(body)
        measured = updated[0]
        assert max((a-b-moves.get(i,Vector())).length for i,(a,b) in enumerate(zip(measured,points,strict=True))) < 7e-7
        assert all(measured[i] == points[i] for i in ids if i not in moves)
        alignment = normal_alignment(points,measured,triangles,set(moves))
        attachments = {name:sorted(component_pairs(updated,sample)-part_contacts[name])
                       for name,sample in parts.items()}
        overlaps = sorted(geometrical_overlap(updated,ids)-source_overlaps)
        clearances = {i:signed_clearance(source_eyes[sites[i][0]][-1],measured[i])[0] for i in moves}
        loss = {i:(dry_depth[i]*1000.,v*1000.) for i,v in clearances.items()
                if v<min(-.00004,dry_depth[i]-.000075)}
        iris = sight(updated[-1],source_eyes)
        iris_checks = remains_visible(iris,baseline_sight)
        current_uv = temple_uv_snapshot(scene)
        assert current_uv['body_shape_keys'][:-1] == source['shape_keys']
        checks = {
            'same_mesh_and_fixed_aperture':updated[3] == polygons and all(measured[i]==points[i] for i in wet | narrow_tip),
            'outside_meshes_and_globes_exact':all(bc.evaluated_mesh_fingerprint(scene.objects[n])==v
                                                  for n,v in source['other_meshes'].items()),
            'skin_and_brow_uv_exact':all(current_uv[n]==expected_uv[n] for n in ('packed_image_sha256','uv_layer_sha256'))
                                     and skin_finish_snapshot(scene,expected_skin)==expected_skin,
            'preserved_mouth':oral_counts(updated[-1]) == source['mouth_aperture'],
            'no_new_skin_or_component_intersections':not overlaps and not any(attachments.values()),
            'no_new_dry_globe_penetration_or_flipped_normals':not loss and alignment>.20,
            'preserved_visible_irises_and_globes':all(iris_checks.values()),
        }
        widths = {side:sum(sites[i][0]==side and sites[i][2]>sites[i][3] and d.length>.00010
                           for i,d in moves.items()) for side in orbits}
        depths = sample_surfaces(updated[-1])
        result = {'label':label,'strength':strength,'technical_pass':all(checks.values()),'checks':checks,
                  'moved_vertices':len(moves),'outside_edited_more_than_point_one_mm':widths,
                  'max_edit_mm':max(d.length for d in moves.values())*1000.,'native_diagnostics':diagnostics,
                  'minimum_normal_alignment':alignment,'new_globe_penetrations_mm':loss,'new_skin_overlaps':overlaps,
                  'new_part_contacts':{n:v for n,v in attachments.items() if v},'iris_checks':iris_checks,
                  'visibility':iris,'sections':depths,'depth_change_snapshots_mm':slope_report(depths),
                  'moves_mm':{i:list(d*1000.) for i,d in moves.items()}}
        if result['technical_pass']:
            result['renders'] = render_views(label)
        results.append(result)
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
assert shape_key_fingerprint(body)==source['shape_keys'] and measure_mesh(body)[0]==points
results.insert(0,{'label':'source','technical_pass':True,'visibility':baseline_sight,'sections':baseline_sections,
                      'depth_change_snapshots_mm':slope_report(baseline_sections),'renders':render_views('source')})
with open(report_path,'x') as stream:
    json.dump({'source_restored':True,'eligible':len(eligible),'outside_eligible':len(eligible-dry),
               'fixed_tip_vertices':len(narrow_tip),'fixed_wet_vertices':len(wet),
               'boundary_ramp_mm':transition_radius*1000.,'variants':results},stream)
print('__ORCH_JSON__:'+json.dumps({'source_restored':True,'passing_variants':[r['label'] for r in results if r['technical_pass']]}))
