from collections import defaultdict, deque
from hashlib import sha256
from heapq import heappop, heappush
from math import hypot, isfinite, pi
from pathlib import Path
from statistics import median

from mathutils import Vector
from mathutils.geometry import barycentric_transform


def cheek_sections(tree):
    readings = {}
    direction = Vector((0.,1.,0.))
    for side,sign in (('L',1),('R',-1)):
        rows = {}
        for z in (1588,1600,1612,1624,1636):
            row = {}
            for x in (24,32,40,48,56,64):
                origin = Vector((sign*x*.001,-.24,z*.001))
                hit,normal,_,_ = tree.ray_cast(origin,direction,.29)
                if hit is not None:
                    row[x] = {'y_mm':round(hit.y*1000.,6),'normal':list(normal)}
            rows[z] = row
        readings[side] = rows
    return readings


def contour_witnesses(sections, station_reversed):
    def depth(row, radius_mm):
        return row['y_mm'][int(2 * radius_mm) - 1]

    lower = {}
    upper = {}
    outer = {}
    for raw_tag, row in sections.items():
        side, raw_column = raw_tag.split('/')
        column = (-int(raw_column) if station_reversed[side] else int(raw_column)) % 64
        tag = f'{side}/{column}'
        if column in (44, 48, 52):
            first, last = depth(row, 2.), depth(row, 7.)
            radii = (2.5, 3., 3.5, 4., 4.5, 5., 5.5, 6., 6.5)
            recess = [depth(row, radius) - (first + (last - first) * (radius - 2.) / 5.) for radius in radii]
            lower[tag] = sum(max(0., y) for y in recess) / len(radii)
        elif column in (8, 12, 16, 20):
            upper[tag] = sum(depth(row, radius) for radius in (2., 2.5, 3., 3.5, 4.)) / 5.
        outer[tag] = [depth(row, radius) for radius in (16., 17., 18., 19.)]
    return {'sub_lid_recess_mm': lower, 'upper_shelf_depth_mm': upper, 'outer_depth_mm': outer}


body = scene.objects['SM_BaseBody']
source = ear_foundation_snapshot(scene)
assert source == expected_geometry and temple_uv_snapshot(scene) == expected_uv
assert skin_finish_snapshot(scene,expected_skin) == expected_skin
original = measure_mesh(body)
points,triangles,_,polygons,surface = original
ids = list(range(len(points)))
assert len(points) == 13099
lanes = station_table(points)
station_reversed = {side: stations[16][1].z < stations[48][1].z for side, stations in lanes.items()}
registered = {i:(side,c,r) for side,rows in orbits.items()
              for c,row in enumerate(rows) for r,i in enumerate(row) if i is not None}
wet = {i for i,tag in registered.items() if tag[2]>=7}
dry = {i for i,tag in registered.items() if tag[2]<=6}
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
pinned = set(wet) | {
    i for i,p in enumerate(points)
    if abs(p.x) <= .014 or (abs(p.x) <= .023 and 1.610 < p.z < 1.638)
    or (abs(p.x) <= .027 and p.z < 1.604)
}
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
eligible = set()
for i in (dry | outside_scope)-pinned:
    p = points[i]
    if not .014 < abs(p.x) < .071 or not 1.576 < p.z < 1.688 or not -.102 < p.y < -.023:
        continue
    if i in registered:
        side,c,_ = registered[i]
        site = surface_coordinates(p,side,c)
    else:
        side = 'L' if p.x>0 else 'R'
        site = surface_coordinates(p,side)
    in_socket = site is not None and .20 < site[2] < min(24.,site[3]+11.)
    in_broad_cheek = .023 < abs(p.x) < .069 and 1.577 < p.z < 1.652
    if (in_socket or in_broad_cheek) and visible(points,i,surface):
        eligible.add(i)
        if in_socket:
            if lid_flow and station_reversed[site[0]]:
                side, angle, radius, outer = site
                site = (side, -angle, radius, outer)
            sites[i] = site
assert len(eligible & dry)>430 and len(eligible-dry)>180, (len(eligible & dry),len(eligible-dry))
sides = {i:('L' if points[i].x>0 else 'R') for i in eligible}
dry_depth = {i:signed_clearance(source_eyes[side][-1],points[i])[0] for i,side in sides.items()}
transition_radius = .0021 if lid_flow else .0038
distance = boundary_distances(points,eligible,adjacency,transition_radius)
focus = bc.face_focus_boxes(scene)
frame = {'min':[-.537,-.2685,0.], 'max':[.537,.2685,1.79], 'center':[0.,0.,.895], 'size':[1.074,.537,1.79]}
detail = {
    'eyes_three_quarter':{'target':[0.,-.054,1.655],'offset':[.145,-.265,.012],'lens':78.},
    'eyes_far_quarter':{'target':[0.,-.053,1.655],'offset':[-.178,-.231,.008],'lens':78.},
    'orbital_profile':{'target':[.033,-.055,1.657],'offset':[.32,-.028,.01],'lens':77.},
    'malar_oblique':{'target':[.033,-.062,1.619],'offset':[.180,-.261,.013],'lens':73.},
    'malar_other_quarter':{'target':[-.033,-.062,1.619],'offset':[-.180,-.261,.013],'lens':73.},
}
baseline_sight = sight(surface,source_eyes)
baseline_sections = sample_surfaces(surface)
baseline_contours = contour_witnesses(baseline_sections, station_reversed) if lid_flow else {}
baseline_cheek = cheek_sections(surface)
basis = body.data.shape_keys.reference_key
key_name = 'Tarin Vey continuous dry lid contours' if lid_flow else 'Tarin Vey unified orbital and malar planes'
key = body.shape_key_add(name=key_name,from_mix=False)
key.relative_key = basis
key.value = 1.
inverse = body.matrix_world.to_3x3().inverted()
results = []
try:
    for label,strength in (('moderate',.68 if lid_flow else .72),('full',1.)):
        if lid_flow:
            offsets, diagnostics = plan_tarin_lid_flow(dict(enumerate(points)), sites, eligible, pinned, profiles, strength)
            assert offsets and set(offsets) <= sites.keys()
            offsets = {i: Vector(offset) for i, offset in offsets.items()}
            assert all(all(map(isfinite, d)) and abs(d.y) <= .003601 and d.x == d.z == 0. for d in offsets.values())
            corrected_zones = defaultdict(set)
            for i, offset in offsets.items():
                side, angle, _, _ = sites[i]
                column = round(angle * (32. / pi if side == 'L' else -32. / pi)) % 64
                native_column = (-column if station_reversed[side] else column) % 64
                upper = lanes[side][native_column][1].z > 0.
                assert (offset.y > 0.) == upper
                corrected_zones[side].add('upper_seating' if upper else 'lower_fill')
            assert all(corrected_zones[side] == {'upper_seating', 'lower_fill'} for side in orbits)
        else:
            targets,diagnostics = plan_tarin_socket_cheek(dict(enumerate(points)),sites,eligible,pinned,strength)
            assert targets and set(targets) <= eligible and set(targets).isdisjoint(pinned)
            # The socket and cheek author provided absolute world positions.
            offsets = {i:Vector(position)-points[i] for i,position in targets.items()}
            assert all(all(map(isfinite,d)) and d.length <= .007001 and hypot(d[0],d[2]) <= .002601
                       for d in offsets.values())
        assert offsets and set(offsets) <= eligible and set(offsets).isdisjoint(pinned)
        moves = {}
        for i,offset in offsets.items():
            ratio = min(1.,distance.get(i,transition_radius)/transition_radius)
            weight = ratio*ratio*(3.-2.*ratio)
            moves[i] = Vector(offset)*weight
        assert max(d.length for d in moves.values()) >= (.0004 if lid_flow else .002), diagnostics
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
        clearances = {i:signed_clearance(source_eyes[sides[i]][-1],measured[i])[0] for i in moves}
        loss = {i:(dry_depth[i]*1000.,v*1000.) for i,v in clearances.items()
                if v<min(-.00004,dry_depth[i]-.000075)}
        iris = sight(updated[-1],source_eyes)
        iris_checks = remains_visible(iris,baseline_sight)
        if side_exposure:
            # A seated globe can expose less sclera in profile while retaining the iris.
            for name in (side+'/side' for side in source_eyes):
                view, before = iris[name], baseline_sight[name]
                iris_checks[name] = (.80*before['samples'] <= view['samples'] <= 1.07*before['samples']+2
                                     and view['iris'] >= before['iris']
                                     and max(view['components'][1:],default=0)<=3)
        current_uv = temple_uv_snapshot(scene)
        assert current_uv['body_shape_keys'][:-1] == source['shape_keys']
        checks = {
            'same_mesh_and_fixed_aperture':updated[3] == polygons and all(measured[i]==points[i] for i in pinned),
            'outside_meshes_and_globes_exact':all(bc.evaluated_mesh_fingerprint(scene.objects[n])==v
                                                  for n,v in source['other_meshes'].items()),
            'skin_and_brow_uv_exact':all(current_uv[n]==expected_uv[n] for n in ('packed_image_sha256','uv_layer_sha256'))
                                     and skin_finish_snapshot(scene,expected_skin)==expected_skin,
            'preserved_mouth':oral_counts(updated[-1]) == source['mouth_aperture'],
            'no_new_skin_or_component_intersections':not overlaps and not any(attachments.values()),
            'no_new_dry_globe_penetration_or_flipped_normals':not loss and alignment>.20,
            'preserved_visible_irises_and_globes':all(iris_checks.values()),
        }
        broad = {side:sum(sides[i]==side and i not in dry and d.length>.001
                          for i,d in moves.items()) for side in orbits}
        lateral_max = max(hypot(d.x,d.z) for d in moves.values())*1000.
        depths = sample_surfaces(updated[-1])
        result = {'label':label,'strength':strength,'technical_pass':all(checks.values()),'checks':checks,
                  'moved_vertices':len(moves),'malar_vertices_moved_more_than_one_mm':broad,
                  'max_transverse_move_mm':lateral_max,
                  'max_edit_mm':max(d.length for d in moves.values())*1000.,'native_diagnostics':diagnostics,
                  'minimum_normal_alignment':alignment,'new_globe_penetrations_mm':loss,'new_skin_overlaps':overlaps,
                  'new_part_contacts':{n:v for n,v in attachments.items() if v},'iris_checks':iris_checks,
                  'visibility':iris,'sections':depths,'depth_change_snapshots_mm':slope_report(depths),
                  'malar_sections':cheek_sections(updated[-1]),
                  'moves_mm':{i:list(d*1000.) for i,d in moves.items()}}
        if lid_flow:
            contours = contour_witnesses(depths, station_reversed)
            result['contour_witnesses'] = contours
            result['median_lower_recess_reduction_mm'] = median(
                before - contours['sub_lid_recess_mm'][tag]
                for tag, before in baseline_contours['sub_lid_recess_mm'].items()
            )
            result['median_upper_shelf_seating_mm'] = median(
                contours['upper_shelf_depth_mm'][tag] - before
                for tag, before in baseline_contours['upper_shelf_depth_mm'].items()
            )
        if result['technical_pass']:
            result['renders'] = render_views(label)
        results.append(result)
finally:
    body.shape_key_remove(key)
    bpy.context.view_layer.update()
assert shape_key_fingerprint(body)==source['shape_keys'] and measure_mesh(body)[0]==points
results.insert(0,{'label':'source','technical_pass':True,'visibility':baseline_sight,'sections':baseline_sections,
                      'depth_change_snapshots_mm':slope_report(baseline_sections),'malar_sections':baseline_cheek,
                      'renders':render_views('source')})
if lid_flow:
    results[0]['contour_witnesses'] = baseline_contours
report = {'source_restored':True,'eligible':len(eligible),'outside_eligible':len(eligible-dry),
          'fixed_wet_vertices':len(wet),'protected_source_vertices':len(pinned),
          'native_coordinate_convention': 'world depth offsets' if lid_flow else 'absolute world positions converted to offsets',
          'boundary_ramp_mm':transition_radius*1000.,'variants':results}
if lid_flow:
    report['reoriented_atlas_and_site_table'] = station_reversed
with open(report_path,'x') as stream:
    json.dump(report,stream)
print('__ORCH_JSON__:'+json.dumps({'source_restored':True,'passing_variants':[r['label'] for r in results if r['technical_pass']]}))
