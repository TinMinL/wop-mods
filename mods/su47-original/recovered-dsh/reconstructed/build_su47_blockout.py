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
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

ROOT = r'D:\WarThunderOffline'
ROOT_WORK = Path(ROOT)
MODEL_DIR = os.path.join(ROOT, 'work', 'su47', 'model')
EXPORT_DIR = os.path.join(MODEL_DIR, 'export')
TEXTURE = os.path.join(ROOT, 'work', 'su47', 'model', 'tex', 'su_47_c.tga')
os.makedirs(EXPORT_DIR, exist_ok=True)

# ---------------------------------------------------------------- helpers

def clear_scene():
    bpy.ops.wm.read_homefile(use_empty=True)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.objects):
        for item in list(block):
            block.remove(item)


def ellipse_ring(x, half_width, z_centre, half_height, count=16, exponent=3.0):
    """Superellipse cross-section: boxier than an ellipse, like a fighter body."""
    pts = []
    for i in range(count):
        a = 2.0 * math.pi * i / count
        c, s = math.cos(a), math.sin(a)
        y = half_width * math.copysign(abs(c) ** (2.0 / exponent), c)
        z = z_centre + half_height * math.copysign(abs(s) ** (2.0 / exponent), s)
        pts.append(Vector((x, y, z)))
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


def add_planar_uv(mesh):
    """Triplanar UVs: pick the projection plane from each face normal."""
    uv_layer = mesh.uv_layers.new(name='UVMap')
    for poly in mesh.polygons:
        nx, ny, nz = (abs(v) for v in poly.normal)
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            if nz >= nx and nz >= ny:
                u, v = co.x / 24.0 + 0.5, co.y / 18.0 + 0.5
            elif nx >= ny:
                u, v = co.y / 18.0 + 0.5, co.z / 7.0 + 0.5
            else:
                u, v = co.x / 24.0 + 0.5, co.z / 7.0 + 0.5
            uv_layer.data[li].uv = (u, v)


def rect_ring(x, y0, y1, z0, z1, count=8):
    """Rounded rectangle ring in the YZ plane (used for the intake ducts)."""
    cy, cz = (y0 + y1) / 2.0, (z0 + z1) / 2.0
    hy, hz = (y1 - y0) / 2.0, (z1 - z0) / 2.0
    pts = []
    for i in range(count):
        a = 2.0 * math.pi * i / count
        c, s_ = math.cos(a), math.sin(a)
        y = cy + hy * math.copysign(abs(c) ** 0.45, c)
        z = cz + hz * math.copysign(abs(s_) ** 0.45, s_)
        pts.append(Vector((x, y, z)))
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
    add_planar_uv(mesh)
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
    add_planar_uv(mesh)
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

def make_glass_material():
    mat = bpy.data.materials.new('su47_glass')
    mat.use_nodes = True
    dm = mat.dagormat
    dm.textures.tex0 = os.path.join(ROOT, 'work', 'su47', 'model', 'tex', 'su_47_glass.tga')
    dm.use_shader_enum = True
    dm.shader_class_enum = 'dynamic_simple'
    return mat


def build():
    clear_scene()
    prefs = bpy.context.preferences.addons['dag4blend'].preferences
    prefs.projects.clear()
    project = prefs.projects.add()
    project.name = 'su47'
    project.path = os.path.join(ROOT, 'work', 'su47', 'model')
    prefs.project_active = '0'

    mat = make_material()
    glass = make_glass_material()
    parts = []

    # Fuselage: length 22.6 m, nose +X. Wide flat aft deck for the twin nozzles.
    # (x, half width, centre z, half height)
    fuselage_sections = [
        (-11.30, 0.35, 0.10, 0.30),
        (-10.90, 0.90, 0.06, 0.40),
        (-9.80, 1.20, 0.02, 0.55),
        (-8.20, 1.38, 0.00, 0.68),
        (-6.20, 1.44, -0.02, 0.80),
        (-4.00, 1.40, 0.00, 0.92),
        (-1.00, 1.34, 0.05, 1.00),
        (1.50, 1.34, 0.10, 1.02),
        (3.50, 1.24, 0.18, 0.95),
        (5.50, 0.90, 0.24, 0.80),
        (7.50, 0.58, 0.22, 0.60),
        (9.50, 0.44, 0.16, 0.46),
        (10.60, 0.34, 0.12, 0.34),
        (11.20, 0.22, 0.10, 0.22),
        (11.60, 0.10, 0.09, 0.11),
    ]
    parts.append(loft('fuse', [ellipse_ring(*s) for s in fuselage_sections], material=mat))

    # Canopy + dorsal spine as one continuous fairing that sinks into the fuselage.
    canopy_sections = []
    for x, w, z, h in ((4.80, 0.24, 0.95, 0.06), (3.80, 0.40, 0.99, 0.14),
                       (2.60, 0.46, 1.01, 0.20), (1.20, 0.48, 0.99, 0.22),
                       (-0.60, 0.44, 0.94, 0.19), (-2.40, 0.36, 0.88, 0.15),
                       (-4.00, 0.28, 0.80, 0.10)):
        canopy_sections.append(ellipse_ring(x, w, z, h, 14))
    parts.append(loft('blister1', canopy_sections, material=mat))
    glass_sections = []
    for x, w, z, h in ((4.10, 0.30, 1.05, 0.16), (3.30, 0.38, 1.12, 0.22),
                       (2.30, 0.40, 1.16, 0.24), (1.30, 0.36, 1.12, 0.20),
                       (0.50, 0.28, 1.04, 0.14)):
        glass_sections.append(ellipse_ring(x, w, z, h, 14))
    parts.append(loft('canopy_glass', glass_sections, material=glass))

    # Forward-swept wing, chord tapering to a pointed tip.
    # Planform measured off the public top-view silhouette: root leading edge at
    # roughly 52% of the fuselage length, chord 5.6 m at the root, 2.7 m at the tip.
    wing_plan = [
        (0.95, -0.60, -4.20, 0.24, 0.15),
        (2.80, 0.05, -3.45, 0.20, 0.10),
        (4.80, 0.91, -2.19, 0.13, 0.04),
        (6.80, 1.78, -0.62, 0.08, -0.06),
        (8.20, 2.40, 1.50, 0.05, -0.10),
        (8.35, 2.45, 1.85, 0.03, -0.10),
    ]
    for side, sign in (('wing_l', 1.0), ('wing_r', -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z)
                    for y, x_le, x_te, t, z in wing_plan]
        parts.append(loft(side, sections, material=mat))

    # Wing-root fillets so the wing does not meet the body at a hard edge.
    fillet_plan = [(0.85, -0.60, -4.20, 0.24, 0.10),
                   (1.20, -0.50, -3.90, 0.30, 0.08),
                   (1.60, -0.35, -3.40, 0.26, 0.06)]
    for name, sign in (('fillet_l', 1.0), ('fillet_r', -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z)
                    for y, x_le, x_te, t, z in fillet_plan]
        parts.append(loft(name, sections, material=mat))

    # Larger canards, moved forward next to the cockpit.
    canard_plan = [(1.00, 3.60, 1.60, 0.14, 0.34),
                   (2.10, 3.45, 1.85, 0.11, 0.30),
                   (3.20, 3.20, 2.10, 0.08, 0.26)]
    for name, sign in (('canard_l', 1.0), ('canard_r', -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z)
                    for y, x_le, x_te, t, z in canard_plan]
        parts.append(loft(name, sections, material=mat))

    # Nose pitot probe and spine antennas.
    pitot_sections = []
    for x, r in ((11.30, 0.045), (11.90, 0.035), (12.45, 0.02)):
        pitot_sections.append(ellipse_ring(x, r, 0.10, r, 8))
    parts.append(loft('pitot', pitot_sections, material=mat))
    for name, sign in (('antenna_l', 1.0), ('antenna_r', -1.0)):
        parts.append(box(name, (-3.20, sign * 0.30, 1.02), (0.5, 0.03, 0.22), mat))

    # Moveable surfaces (separate objects so animations can be added later).
    def wing_te(y):
        for (y0, _le0, te0, _t0, _z0), (y1, _le1, te1, _t1, _z1) in zip(wing_plan, wing_plan[1:]):
            if y0 <= y <= y1:
                return te0 + (te1 - te0) * (y - y0) / (y1 - y0)
        return wing_plan[-1][2]

    for name, sign, ys, chord in (('aileron_l', 1.0, (5.0, 6.4, 7.8), 0.50),
                                  ('aileron_r', -1.0, (5.0, 6.4, 7.8), 0.50),
                                  ('flap_l', 1.0, (2.2, 3.4, 4.6), 0.60),
                                  ('flap_r', -1.0, (2.2, 3.4, 4.6), 0.60)):
        sections = [airfoil_ring(sign * y, wing_te(y) + 0.06, wing_te(y) + 0.06 - chord, 0.05, -0.04)
                    for y in ys]
        parts.append(loft(name, sections, material=mat))

    # Rudders: the aft quarter of each vertical fin.
    for name, sign in (('rudder0', 1.0), ('rudder1', -1.0)):
        rudder_sections = []
        for z, x_front, x_back in ((0.20, -9.55, -9.95), (1.20, -9.45, -9.85),
                                   (2.20, -9.30, -9.68), (2.98, -8.88, -9.26)):
            y0 = sign * (1.50 + 0.12 * z)
            rudder_sections.append([
                Vector((x_front, y0 - 0.05, z)),
                Vector((x_front, y0 + 0.05, z)),
                Vector((x_back, y0 + 0.05, z)),
                Vector((x_back, y0 - 0.05, z)),
            ])
        parts.append(loft(name, rudder_sections, material=mat))

    # Side intake ducts under the LERX: visible lips blending into the body.
    for name, sign in (('intake_l', 1.0), ('intake_r', -1.0)):
        sections = []
        for x, y0, y1, z0, z1 in ((3.55, 0.80, 1.42, -0.40, 0.22),
                                  (2.60, 0.86, 1.44, -0.44, 0.20),
                                  (1.20, 0.94, 1.46, -0.48, 0.16),
                                  (0.10, 1.00, 1.48, -0.50, 0.12)):
            sections.append(rect_ring(x, sign * y0, sign * y1, z0, z1))
        parts.append(loft(name, sections, material=mat))

    # Tail booms outboard of the nozzles.
    for name, sign in (('boom_l', 1.0), ('boom_r', -1.0)):
        sections = []
        for x, w, z, h in ((-6.20, 0.22, 0.10, 0.18), (-8.00, 0.20, 0.14, 0.16),
                           (-9.60, 0.17, 0.18, 0.14), (-10.90, 0.11, 0.20, 0.09)):
            sections.append(ellipse_ring(x, w, sign * 2.05, h, 10))
        parts.append(loft(name, sections, material=mat))

    # Twin vertical fins, canted outboard.
    for name, sign in (('fin_l', 1.0), ('fin_r', -1.0)):
        fin_sections = []
        for z, chord_front, chord_back, thick in ((0.15, -6.60, -9.90, 0.11),
                                                  (1.20, -6.85, -9.75, 0.09),
                                                  (2.20, -7.30, -9.55, 0.09),
                                                  (3.00, -7.95, -9.20, 0.06)):
            y0 = sign * (1.50 + 0.12 * z)
            fin_sections.append([
                Vector((chord_front, y0, z)),
                Vector((chord_front - 0.02, y0, z + thick)),
                Vector((chord_back, y0, z + thick)),
                Vector((chord_back, y0, z)),
            ])
        parts.append(loft(name, fin_sections, material=mat))

    # Horizontal stabilisers on the booms.
    stab_plan = [(1.50, -8.30, -10.10, 0.12, 0.14),
                 (2.20, -8.50, -10.00, 0.09, 0.11),
                 (2.75, -8.70, -9.90, 0.06, 0.08)]
    for name, sign in (('elevator0', 1.0), ('elevator1', -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z)
                    for y, x_le, x_te, t, z in stab_plan]
        parts.append(loft(name, sections, material=mat))

    # Twin nozzles.
    for name, sign in (('engine1', 1.0), ('engine2', -1.0)):
        sections = []
        for x, r, z in ((-8.60, 0.52, 0.02), (-10.10, 0.46, 0.02),
                        (-10.90, 0.40, 0.02), (-11.45, 0.47, 0.02)):
            sections.append(ellipse_ring(x, r, sign * 0.85, r * 0.95, 14))
        parts.append(loft(name, sections, material=mat))

    # Landing gear (fixed down for the blockout).
    parts.append(box('gear_c', (7.40, 0.0, -0.95), (0.14, 0.14, 1.50), mat))
    parts.append(box('wheel_c', (7.40, 0.0, -1.80), (0.40, 0.12, 0.40), mat))
    for name, sign in (('gear_l', 1.0), ('gear_r', -1.0)):
        parts.append(box(name, (-1.00, sign * 1.35, -1.00), (0.16, 0.16, 1.65), mat))
        parts.append(box(('wheel_l' if sign > 0 else 'wheel_r'),
                         (-1.00, sign * 1.35, -1.90), (0.52, 0.16, 0.52), mat))

    # Pilot attach node: a tiny mesh so the exporter writes it as a real node.
    parts.append(box('pilot1', (2.60, 0.0, 1.10), (0.06, 0.06, 0.06), mat))

    # Ventral fins and wing pylons for silhouette detail.
    for name, sign in (('ventral_l', 1.0), ('ventral_r', -1.0)):
        sections = []
        for z, x_le, x_te in ((-0.95, -7.20, -9.30), (-0.62, -7.60, -9.10), (-0.30, -8.10, -8.90)):
            y0 = sign * 1.05
            sections.append([
                Vector((x_le, y0, z)),
                Vector((x_le, y0, z + 0.06)),
                Vector((x_te, y0, z + 0.06)),
                Vector((x_te, y0, z)),
            ])
        parts.append(loft(name, sections, material=mat))
    for name, x, y in (('pylon1', -1.4, 3.4), ('pylon2', -1.4, -3.4),
                       ('pylon3', -0.9, 5.4), ('pylon4', -0.9, -5.4)):
        parts.append(box(name, (x, y, -0.12), (1.20, 0.16, 0.30), mat))

    # Smooth the lofted surfaces with one Catmull-Clark level (boxes stay crisp).
    smooth_skip = ('gear_', 'wheel_', 'antenna_', 'pitot', 'aileron_', 'flap_', 'rudder', 'elevator')
    for obj in [o for o in bpy.data.objects if o.type == 'MESH']:
        if any(obj.name.startswith(pre) for pre in smooth_skip):
            continue
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new(name='smooth', type='SUBSURF')
        mod.levels = 1
        mod.render_levels = 1
        bpy.ops.object.modifier_apply(modifier=mod.name)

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

    # Coarse LODs: decimate the visible meshes progressively and export each level.
    for index, ratio in ((1, 0.45), (2, 0.16), (3, 0.06)):
        for obj in [o for o in bpy.data.objects if o.type == 'MESH']:
            bpy.context.view_layer.objects.active = obj
            modifier = obj.modifiers.new(name='lod', type='DECIMATE')
            modifier.ratio = ratio
            bpy.ops.object.modifier_apply(modifier=modifier.name)
        path = os.path.join(EXPORT_DIR, 'su_47.lod%02d.dag' % index)
        bpy.ops.export_scene.dag(filepath=path)
        tris = sum(sum(max(0, len(p.vertices) - 2) for p in o.data.polygons)
                   for o in bpy.data.objects if o.type == 'MESH')
        print('EXPORTED', path, os.path.getsize(path), 'tris', tris)

    # Damage-model collision: one box per damage part the unit config expects,
    # so every dmPart resolves instead of being treated as a destroyed surface.
    import re as _re
    blk = (ROOT_WORK / 'Mod' / 'su47_probe' / 'native' / 'wedge.blk').read_text(encoding='utf8')
    block = blk[blk.index('"DamageParts"'):]
    block = block[:block.index('"DamageEffects"')] if '"DamageEffects"' in block else block[:8000]
    dm_names = sorted(set(_re.findall(r'"([a-z0-9_]+_dm)"', block)))

    def dm_position(name):
        if name.startswith(('mgun',)):
            return (8.6, 0.0, 0.9)
        if name.startswith(('pilot', 'armor1', 'cover')):
            return (2.4, 0.0, 1.1)
        if name.startswith(('engine', 'oil')):
            return (-1.0, 0.0, 0.2)
        if name.startswith(('elevator', 'stab', 'tail', 'fin', 'rudder')):
            side = -1.0 if name.endswith(('1_dm', 'r_dm')) else 1.0
            return (-9.0, side * 2.0, 0.3)
        if name.startswith(('wing', 'spar', 'flaperon')):
            side = -1.0 if ('_r' in name) else 1.0
            return (-2.0, side * 4.5, 0.1)
        if name.startswith('gear'):
            return (-1.0, 1.35 if name.endswith('l_dm') else -1.35, -1.2)
        if name.startswith('tank'):
            return (0.0, 0.8, 0.2)
        return (0.0, 0.0, 0.1)

    for obj in [o for o in bpy.data.objects if o.type == 'MESH']:
        bpy.data.objects.remove(obj, do_unlink=True)
    for name in dm_names:
        pos = dm_position(name)
        box(name, pos, (0.9, 0.9, 0.5), mat)
    dm_path = os.path.join(EXPORT_DIR, 'su_47_dm.dag')
    bpy.ops.export_scene.dag(filepath=dm_path)
    print('EXPORTED', dm_path, os.path.getsize(dm_path), 'parts', len(dm_names))


build()
