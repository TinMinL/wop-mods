"""Procedural Su-47 blockout for War Thunder.

Builds a first-pass exterior in Blender with WT naming and metric scale:
X forward (nose +X), Y left, Z up, origin near the centre of gravity.

Run headless:
  blender.exe -b --python tools/build_su47_blockout.py
It saves work/su47/model/su_47_blockout.blend and exports
work/su47/model/export/su_47.lod00.dag.
"""
import math
import os

import bmesh
import bpy
from mathutils import Vector

ROOT = r'D:\WarThunderOffline'
MODEL_DIR = os.path.join(ROOT, 'work', 'su47', 'model')
EXPORT_DIR = os.path.join(MODEL_DIR, 'export')
TEXTURE = os.path.join(ROOT, 'work', 'su47', 'probe', 'assets', 'mod_su47_probe_wedge_c.tga')
os.makedirs(EXPORT_DIR, exist_ok=True)

# ---------------------------------------------------------------- helpers

def clear_scene():
    bpy.ops.wm.read_homefile(use_empty=True)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.objects):
        for item in list(block):
            block.remove(item)


def ellipse_ring(x, half_width, z_centre, half_height, count=16):
    """Points of a rounded cross-section in the YZ plane at a given X."""
    pts = []
    for i in range(count):
        a = 2.0 * math.pi * i / count
        pts.append(Vector((x, half_width * math.cos(a), z_centre + half_height * math.sin(a))))
    return pts


def airfoil_ring(y, x_le, x_te, thickness, z=0.0, count=12):
    """A thin wing section in the XZ plane at a given Y."""
    chord = x_le - x_te
    pts = []
    for i in range(count):
        a = 2.0 * math.pi * i / count
        # cosine spacing looks closest to a real section at this level of detail
        t = 0.5 * (1.0 - math.cos(a))
        x = x_le - chord * t
        thickness_here = thickness * math.sin(math.pi * t) ** 0.7
        z_off = thickness_here * (1.0 if i < count / 2 else -1.0)
        pts.append(Vector((x, y, z + z_off)))
    return pts


def loft(name, sections, cap_start=True, cap_end=True, material=None):
    """Build a closed mesh by connecting equal-length rings."""
    count = len(sections[0])
    verts = []
    for ring in sections:
        verts.extend(ring)
    faces = []
    for s in range(len(sections) - 1):
        base = s * count
        nxt = (s + 1) * count
        for i in range(count):
            j = (i + 1) % count
            faces.append((base + i, base + j, nxt + j, nxt + i))
    if cap_start:
        faces.append(tuple(range(count - 1, -1, -1)))
    if cap_end:
        offset = (len(sections) - 1) * count
        faces.append(tuple(offset + i for i in range(count)))

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in verts], [], faces)
    mesh.validate()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if material is not None:
        obj.data.materials.append(material)
    # consistent outward normals
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return obj


def box(name, centre, size, material=None):
    cx, cy, cz = centre
    sx, sy, sz = (s / 2.0 for s in size)
    verts = [
        (cx - sx, cy - sy, cz - sz), (cx + sx, cy - sy, cz - sz),
        (cx + sx, cy + sy, cz - sz), (cx - sx, cy + sy, cz - sz),
        (cx - sx, cy - sy, cz + sz), (cx + sx, cy - sy, cz + sz),
        (cx + sx, cy + sy, cz + sz), (cx - sx, cy + sy, cz + sz),
    ]
    faces = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
             (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if material is not None:
        obj.data.materials.append(material)
    return obj


def make_material():
    mat = bpy.data.materials.new('su47_body')
    mat.use_nodes = True
    dm = mat.dagormat
    dm.textures.tex0 = TEXTURE
    dm.use_shader_enum = True
    dm.shader_class_enum = 'dynamic_simple'
    return mat


# ---------------------------------------------------------------- geometry

def build():
    clear_scene()
    prefs = bpy.context.preferences.addons['dag4blend'].preferences
    prefs.projects.clear()
    project = prefs.projects.add()
    project.name = 'su47'
    project.path = os.path.join(ROOT, 'work', 'su47', 'model')
    prefs.project_active = '0'

    mat = make_material()
    parts = []

    # Fuselage: length 22.6 m, nose +X. Centre of gravity near origin.
    # (x, half width, centre z, half height)
    fuselage_sections = [
        (-11.30, 0.30, 0.05, 0.22),
        (-10.40, 0.55, 0.02, 0.36),
        (-9.00, 0.85, 0.00, 0.50),
        (-7.20, 1.15, 0.00, 0.60),
        (-5.00, 1.45, 0.02, 0.68),
        (-3.00, 1.70, 0.05, 0.72),
        (-1.00, 1.85, 0.10, 0.78),
        (1.50, 1.85, 0.16, 0.82),
        (3.50, 1.70, 0.22, 0.80),
        (5.50, 1.40, 0.26, 0.72),
        (7.50, 1.00, 0.24, 0.58),
        (9.50, 0.62, 0.18, 0.42),
        (10.90, 0.34, 0.12, 0.28),
        (11.30, 0.10, 0.10, 0.12),
    ]
    fuse = loft('fuse', [ellipse_ring(*s) for s in fuselage_sections], material=mat)
    parts.append(fuse)

    # Cockpit spine / canopy fairing.
    canopy_sections = []
    for x, w, z in ((4.2, 0.55, 0.95), (3.2, 0.62, 1.18), (2.0, 0.60, 1.30),
                    (0.6, 0.52, 1.22), (-0.6, 0.38, 1.05)):
        canopy_sections.append(ellipse_ring(x, w, z, 0.22, 12))
    parts.append(loft('blister1', canopy_sections, material=mat))

    # Forward-swept wings: root LE +2.0, TE -4.5; tip LE +4.4, TE +1.9.
    wing_plan = [
        (1.55, 2.00, -4.50, 0.40, 0.30),
        (3.40, 2.60, -3.90, 0.34, 0.24),
        (5.60, 3.40, -2.90, 0.26, 0.16),
        (7.40, 4.00, -1.90, 0.20, 0.10),
        (8.35, 4.40, 1.90, 0.16, 0.06),
    ]
    for side, sign in (('wing_l', 1.0), ('wing_r', -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z)
                    for y, x_le, x_te, t, z in wing_plan]
        parts.append(loft(side, sections, material=mat))

    # Canards ahead of the wing.
    canard_plan = [(1.30, 5.10, 3.40, 0.22, 0.32),
                   (2.10, 5.20, 3.95, 0.18, 0.26),
                   (3.20, 5.30, 4.30, 0.12, 0.18)]
    for name, sign in (('canard_l', 1.0), ('canard_r', -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z)
                    for y, x_le, x_te, t, z in canard_plan]
        parts.append(loft(name, sections, material=mat))

    # Tail booms outboard of the nozzles.
    for name, sign in (('boom_l', 1.0), ('boom_r', -1.0)):
        sections = []
        for x, w, z, h in ((-6.40, 0.26, 0.15, 0.22), (-8.20, 0.24, 0.20, 0.20),
                           (-9.80, 0.20, 0.24, 0.17), (-10.90, 0.14, 0.26, 0.12)):
            sections.append(ellipse_ring(x, w, sign * 2.55, h, 10))
        parts.append(loft(name, sections, material=mat))

    # Twin vertical fins, canted outboard.
    for name, sign in (('fin_l', 1.0), ('fin_r', -1.0)):
        sections = []
        for i, (scale, z) in enumerate(((1.0, 0.0), (0.92, 1.2), (0.78, 2.2), (0.55, 3.0))):
            sections.append([
                Vector((-6.60, sign * (2.55 + 0.10 * z), z * 0.6)),
                Vector((-6.10, sign * (2.55 + 0.10 * z + 0.05), z * 0.6)),
                Vector((-6.40, sign * (2.55 + 0.10 * z + 0.11), z * 0.6)),
            ])
        # simple 4-point fin: build as a thin box lofted along Z instead
        fin_sections = []
        for z, chord_front, chord_back, thick in ((0.0, -6.05, -9.40, 0.16),
                                                  (1.2, -6.35, -9.30, 0.14),
                                                  (2.2, -6.90, -9.10, 0.11),
                                                  (3.05, -7.60, -8.80, 0.08)):
            y0 = sign * (2.55 + 0.30 * z)
            fin_sections.append([
                Vector((chord_front, y0, z)),
                Vector((chord_front - 0.02, y0, z + thick)),
                Vector((chord_back, y0, z + thick)),
                Vector((chord_back, y0, z)),
            ])
        parts.append(loft(name, fin_sections, material=mat))

    # Horizontal stabilisers.
    stab_plan = [(2.30, -8.10, -10.10, 0.20, 0.10),
                 (3.60, -8.40, -9.95, 0.14, 0.06),
                 (4.40, -8.70, -9.80, 0.10, 0.02)]
    for name, sign in (('elevator0', 1.0), ('elevator1', -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z)
                    for y, x_le, x_te, t, z in stab_plan]
        parts.append(loft(name, sections, material=mat))

    # Engine nacelles and nozzles.
    for name, sign in (('engine1', 1.0), ('engine2', -1.0)):
        sections = []
        for x, r, z in ((-6.20, 0.62, 0.05), (-8.60, 0.60, 0.05),
                        (-10.20, 0.52, 0.05), (-11.00, 0.44, 0.05)):
            sections.append(ellipse_ring(x, r, sign * 1.25, r * 0.92, 14))
        parts.append(loft(name, sections, material=mat))

    # Landing gear (fixed down for the blockout).
    parts.append(box('gear_c', (8.20, 0.0, -1.05), (0.16, 0.16, 1.55), mat))
    parts.append(box('wheel_c', (8.20, 0.0, -1.85), (0.42, 0.12, 0.42), mat))
    for name, sign in (('gear_l', 1.0), ('gear_r', -1.0)):
        parts.append(box(name, (-1.40, sign * 1.90, -1.10), (0.18, 0.18, 1.75), mat))
        parts.append(box(('wheel_l' if sign > 0 else 'wheel_r'),
                         (-1.40, sign * 1.90, -1.95), (0.55, 0.16, 0.55), mat))

    # Report the bounding box for sanity (length 22.6, span 16.7, height 6.4).
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    tris = 0
    for obj in bpy.data.objects:
        if obj.type != 'MESH':
            continue
        tris += sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons)
        for corner in obj.bound_box:
            world = obj.matrix_world @ Vector(corner)
            lo = Vector((min(lo[i], world[i]) for i in range(3)))
            hi = Vector((max(hi[i], world[i]) for i in range(3)))
    print('BBOX min=%s max=%s size=%.2f x %.2f x %.2f' % (
        tuple(round(v, 2) for v in lo), tuple(round(v, 2) for v in hi),
        hi.x - lo.x, hi.y - lo.y, hi.z - lo.z))
    print('PARTS', [o.name for o in bpy.data.objects if o.type == 'MESH'])
    print('TRIANGLES', tris)

    blend_path = os.path.join(MODEL_DIR, 'su_47_blockout.blend')
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print('SAVED', blend_path)

    dag_path = os.path.join(EXPORT_DIR, 'su_47.lod00.dag')
    bpy.ops.export_scene.dag(filepath=dag_path)
    print('EXPORTED', dag_path, os.path.getsize(dag_path))


build()
