from array import array
from hashlib import sha256

from mathutils import Vector
from mathutils.bvhtree import BVHTree


def shape_key_fingerprint(obj):
    blocks = obj.data.shape_keys.key_blocks if obj.data.shape_keys else ()
    shapes = []
    position_buffer = array('f', [0.]) * (3*len(obj.data.vertices))
    for key in blocks:
        key.data.foreach_get('co', position_buffer)
        shapes.append({
            'name': key.name, 'value': key.value, 'mute': key.mute,
            'relative_key': key.relative_key.name if key.relative_key else None,
            'vertex_group': key.vertex_group, 'coordinates_sha256': sha256(position_buffer.tobytes()).hexdigest(),
        })
    return shapes


def oral_foundation_snapshot(scene):
    body = scene.objects['SM_BaseBody']
    mesh = measure_mesh(body)
    return {'body_vertex_count': len(mesh[0]), 'body_polygon_count': len(mesh[3]),
            'body_evaluated_geometry': bc.evaluated_mesh_fingerprint(body),
            'mouth_aperture': oral_counts(mesh[-1]), 'shape_keys': shape_key_fingerprint(body),
            'other_meshes': {obj.name: bc.evaluated_mesh_fingerprint(obj)
                             for obj in scene.objects if obj.type == 'MESH' and obj != body}}


def ear_foundation_snapshot(scene):
    return oral_foundation_snapshot(scene) | {
        'ear_shape_keys': {name: shape_key_fingerprint(scene.objects[name]) for name in
                           ('SM_Ear_ConchaHelix_L', 'SM_Ear_ConchaHelix_R')},
    }
