"""Stage B: Procedural Su-47 original blockout for WOP 0.9.5 (2.61.0.11).

Recovered from DSH build_su47_blockout.py (seq=2067..4197) with four documented AGY fixes:
  1. Added y_centre to ellipse_ring so boom_l/r and engine1/2 sit side-by-side along Y
     (original DSH code mistakenly passed Y offset into z_centre, stacking nozzles vertically).
  2. Gave fin_l/r and ventral_l/r real Y-axis thickness instead of zero-thickness XZ sheets.
  3. Wired Principled BSDF image texture nodes for Blender Workbench preview alongside dagormat.
  4. Leveled all 3 wheels at z=-2.10, generated all 52 DamageParts from 2.61.0.11 stock su_27sm.blk,
     and added _ClipCGear/_ClipLGear/_ClipRGear collision nodes at the wheel contact points.

Coordinate convention: +X nose forward, +Y left, +Z up, meters, origin near CG.
Resource name: su47_orig (strictly isolated from su_47 and su47orig_cube).
"""
import math
import os
import re
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

STAGE_DIR = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-original\stage-b-blockout")
EXPORT_DIR = STAGE_DIR / "export"
TEX_DIR = STAGE_DIR / "tex"
BODY_TEX = TEX_DIR / "su47_orig_c.tga"
GLASS_TEX = TEX_DIR / "su47_orig_glass.tga"
STOCK_UNIT = STAGE_DIR / "stock/su_27sm_unit.txt"
BLEND_PATH = STAGE_DIR / "su47_orig_blockout.blend"
RES_NAME = "su47_orig"


def clear_scene():
    bpy.ops.wm.read_homefile(use_empty=True)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.objects):
        for item in list(block):
            block.remove(item)


def ellipse_ring(x, half_width, z_centre, half_height, count=16, exponent=3.0, y_centre=0.0):
    """Superellipse cross-section in YZ plane centered at (y_centre, z_centre)."""
    pts = []
    for i in range(count):
        a = 2.0 * math.pi * i / count
        c, s = math.cos(a), math.sin(a)
        y = y_centre + half_width * math.copysign(abs(c) ** (2.0 / exponent), c)
        z = z_centre + half_height * math.copysign(abs(s) ** (2.0 / exponent), s)
        pts.append(Vector((x, y, z)))
    return pts


def airfoil_ring(y, x_le, x_te, thickness, z=0.0, count=20):
    """A thin wing section in the XZ plane at a given Y."""
    chord = x_le - x_te
    pts = []
    for i in range(count):
        a = 2.0 * math.pi * i / count
        t = 0.5 * (1.0 - math.cos(a))
        x = x_le - chord * t
        thickness_here = thickness * math.sin(math.pi * t) ** 0.7
        z_off = thickness_here * (1.0 if i < count / 2 else -1.0)
        pts.append(Vector((x, y, z + z_off)))
    return pts


def add_planar_uv(mesh):
    """Triplanar UVs: pick the projection plane from each face normal."""
    uv_layer = mesh.uv_layers.new(name="UVMap")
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
    """Rounded rectangle ring in the YZ plane (intake ducts)."""
    cy, cz = (y0 + y1) / 2.0, (z0 + z1) / 2.0
    hy, hz = abs(y1 - y0) / 2.0, abs(z1 - z0) / 2.0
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
    faces = [
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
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


def _set_dm_dagorprops(obj):
    dp = obj.dagorprops
    dp["renderable:b"] = True
    dp["cast_shadows:b"] = False
    dp["collidable:b"] = True
    dp["collision:t"] = "mesh"
    dp["animated_node:b"] = True


def dm_box(name, centre, size, material=None):
    """Collision/DM box with local vertices centered at (0,0,0) and true 3D center in obj.location."""
    sx, sy, sz = (s / 2.0 for s in size)
    verts = [
        (-sx, -sy, -sz), (sx, -sy, -sz),
        (sx, sy, -sz), (-sx, sy, -sz),
        (-sx, -sy, sz), (sx, -sy, sz),
        (sx, sy, sz), (-sx, sy, sz),
    ]
    faces = [
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(centre)
    bpy.context.scene.collection.objects.link(obj)
    if material is not None:
        obj.data.materials.append(material)
    add_planar_uv(mesh)
    _set_dm_dagorprops(obj)
    return obj


def clip_marker(name, pos, radius=0.15, material=None):
    """6-vertex octahedron _Clip* contact marker matching CDK sample_i_185_m82_dm.dag."""
    r = radius
    verts = [
        (r, 0.0, 0.0), (-r, 0.0, 0.0),
        (0.0, r, 0.0), (0.0, -r, 0.0),
        (0.0, 0.0, r), (0.0, 0.0, -r),
    ]
    faces = [
        (0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4),
        (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5),
    ]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(pos)
    bpy.context.scene.collection.objects.link(obj)
    if material is not None:
        obj.data.materials.append(material)
    add_planar_uv(mesh)
    _set_dm_dagorprops(obj)
    return obj


def wheel_cyl(name, centre, radius, width, segments=16, material=None):
    """Cylinder wheel along Y axis centered at `centre`."""
    cx, cy, cz = centre
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=width,
    )
    # Default cone axis is Z; rotate 90 deg around X so axle is Y
    for v in bm.verts:
        x0, y0, z0 = v.co.x, v.co.y, v.co.z
        v.co = Vector((cx + x0, cy - z0, cz + y0))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    add_planar_uv(mesh)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if material is not None:
        obj.data.materials.append(material)
    return obj


def make_material(name: str, tex_path: Path):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf and tex_path.is_file():
        img = bpy.data.images.load(str(tex_path), check_existing=True)
        tex_node = nt.nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
    dm = mat.dagormat
    dm.textures.tex0 = str(tex_path)
    dm.use_shader_enum = True
    dm.shader_class_enum = "dynamic_simple"
    return mat


def build():
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    clear_scene()

    prefs = bpy.context.preferences.addons["dag4blend"].preferences
    prefs.projects.clear()
    project = prefs.projects.add()
    project.name = RES_NAME
    project.path = str(STAGE_DIR)
    prefs.project_active = "0"

    mat = make_material("su47_orig_body", BODY_TEX)
    glass = make_material("su47_orig_glass", GLASS_TEX)
    parts = []

    # Fuselage: length ~22.9 m, nose +X, wide flat aft deck for twin nozzles.
    # (x, half_width, z_centre, half_height) — recovered from DSH seq=2620+4197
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
    parts.append(loft("fuse", [ellipse_ring(*s) for s in fuselage_sections], material=mat))

    # Dorsal spine + separate glass canopy
    canopy_sections = [
        ellipse_ring(x, w, z, h, 14)
        for x, w, z, h in (
            (4.80, 0.24, 0.95, 0.06), (3.80, 0.40, 0.99, 0.14),
            (2.60, 0.46, 1.01, 0.20), (1.20, 0.48, 0.99, 0.22),
            (-0.60, 0.44, 0.94, 0.19), (-2.40, 0.36, 0.88, 0.15),
            (-4.00, 0.28, 0.80, 0.10),
        )
    ]
    parts.append(loft("blister1", canopy_sections, material=mat))

    glass_sections = [
        ellipse_ring(x, w, z, h, 14)
        for x, w, z, h in (
            (4.10, 0.30, 1.05, 0.16), (3.30, 0.38, 1.12, 0.22),
            (2.30, 0.40, 1.16, 0.24), (1.30, 0.36, 1.12, 0.20),
            (0.50, 0.28, 1.04, 0.14),
        )
    ]
    parts.append(loft("canopy_glass", glass_sections, material=glass))

    # Forward-swept main wings (recovered from DSH seq=2532+2725+2958)
    wing_plan = [
        (0.95, -0.60, -4.20, 0.24, 0.15),
        (2.80, 0.05, -3.45, 0.20, 0.10),
        (4.80, 0.91, -2.19, 0.13, 0.04),
        (6.80, 1.78, -0.62, 0.08, -0.06),
        (8.20, 2.40, 1.50, 0.05, -0.10),
        (8.35, 2.45, 1.85, 0.03, -0.10),
    ]
    for side, sign in (("wing_l", 1.0), ("wing_r", -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z) for y, x_le, x_te, t, z in wing_plan]
        parts.append(loft(side, sections, material=mat))

    # Wing-root fillets
    fillet_plan = [
        (0.85, -0.60, -4.20, 0.24, 0.10),
        (1.20, -0.50, -3.90, 0.30, 0.08),
        (1.60, -0.35, -3.40, 0.26, 0.06),
    ]
    for name, sign in (("fillet_l", 1.0), ("fillet_r", -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z) for y, x_le, x_te, t, z in fillet_plan]
        parts.append(loft(name, sections, material=mat))

    # Canards ahead of wing root
    canard_plan = [
        (1.00, 3.60, 1.60, 0.14, 0.34),
        (2.10, 3.45, 1.85, 0.11, 0.30),
        (3.20, 3.20, 2.10, 0.08, 0.26),
    ]
    for name, sign in (("canard_l", 1.0), ("canard_r", -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z) for y, x_le, x_te, t, z in canard_plan]
        parts.append(loft(name, sections, material=mat))

    # Nose pitot probe and dorsal spine antennas
    pitot_sections = [ellipse_ring(x, r, 0.10, r, 8) for x, r in ((11.30, 0.045), (11.90, 0.035), (12.45, 0.02))]
    parts.append(loft("pitot", pitot_sections, material=mat))
    for name, sign in (("antenna_l", 1.0), ("antenna_r", -1.0)):
        parts.append(box(name, (-3.20, sign * 0.30, 1.02), (0.5, 0.03, 0.22), mat))

    # Moveable control surfaces: recessed into the outer wing trailing edge with zero floating gap
    def wing_te(y):
        for (y0, _le0, te0, _t0, _z0), (y1, _le1, te1, _t1, _z1) in zip(wing_plan, wing_plan[1:]):
            if y0 <= y <= y1:
                return te0 + (te1 - te0) * (y - y0) / (y1 - y0)
        return wing_plan[-1][2]

    def wing_z(y):
        for (y0, _le0, _te0, _t0, z0), (y1, _le1, _te1, _t1, z1) in zip(wing_plan, wing_plan[1:]):
            if y0 <= y <= y1:
                return z0 + (z1 - z0) * (y - y0) / (y1 - y0)
        return wing_plan[-1][4]

    for name, sign, ys, chord in (
        ("aileron_l", 1.0, (5.0, 6.4, 7.8), 0.50),
        ("aileron_r", -1.0, (5.0, 6.4, 7.8), 0.50),
        ("flap_l", 1.0, (1.8, 3.2, 4.6), 0.60),
        ("flap_r", -1.0, (1.8, 3.2, 4.6), 0.60),
    ):
        sections = [
            airfoil_ring(sign * y, wing_te(y) + 0.08, wing_te(y) - chord, 0.055, wing_z(y), count=16)
            for y in ys
        ]
        parts.append(loft(name, sections, material=mat))

    # Rudders: flush against the aft hinge line of each trapezoidal vertical fin
    for name, sign in (("rudder0", 1.0), ("rudder1", -1.0)):
        rudder_sections = []
        for z, x_front, x_back in (
            (0.25, -9.15, -9.85),
            (1.20, -9.10, -9.75),
            (2.20, -9.05, -9.62),
            (3.05, -9.00, -9.45),
        ):
            y0 = sign * (1.50 + 0.08 * z)
            rudder_sections.append([
                Vector((x_front + 0.08, y0 - 0.04, z)),
                Vector((x_back, y0 - 0.015, z)),
                Vector((x_back, y0 + 0.015, z)),
                Vector((x_front + 0.08, y0 + 0.04, z)),
            ])
        parts.append(loft(name, rudder_sections, material=mat))

    # Side intake ducts under LERX
    for name, sign in (("intake_l", 1.0), ("intake_r", -1.0)):
        sections = [
            rect_ring(x, sign * y0, sign * y1, z0, z1)
            for x, y0, y1, z0, z1 in (
                (3.55, 0.80, 1.42, -0.40, 0.22),
                (2.60, 0.86, 1.44, -0.44, 0.20),
                (1.20, 0.94, 1.46, -0.48, 0.16),
                (0.10, 1.00, 1.48, -0.50, 0.12),
            )
        ]
        parts.append(loft(name, sections, material=mat))

    # AGY Fix #1: Tail booms outboard along Y (NOT Z!)
    for name, sign in (("boom_l", 1.0), ("boom_r", -1.0)):
        sections = [
            ellipse_ring(x, w, z, h, 12, y_centre=sign * 1.52)
            for x, w, z, h in (
                (-6.20, 0.24, 0.10, 0.20), (-8.00, 0.22, 0.12, 0.18),
                (-9.60, 0.18, 0.14, 0.15), (-11.20, 0.12, 0.15, 0.10),
            )
        ]
        parts.append(loft(name, sections, material=mat))

    # AGY Fix #2: Crisp trapezoidal twin vertical fins with real Y-axis airfoil thickness
    for name, sign in (("fin_l", 1.0), ("fin_r", -1.0)):
        fin_sections = []
        for z, chord_front, chord_back, thick in (
            (0.15, -5.90, -9.20, 0.14),
            (1.20, -6.65, -9.14, 0.12),
            (2.20, -7.40, -9.08, 0.09),
            (3.15, -8.15, -9.02, 0.07),
        ):
            y0 = sign * (1.50 + 0.08 * z)
            ht = thick * 0.5
            mid_x = chord_front * 0.65 + chord_back * 0.35
            fin_sections.append([
                Vector((chord_front, y0, z)),
                Vector((mid_x, y0 - ht, z)),
                Vector((chord_back, y0 - ht * 0.55, z)),
                Vector((chord_back, y0 + ht * 0.55, z)),
                Vector((mid_x, y0 + ht, z)),
            ])
        parts.append(loft(name, fin_sections, material=mat))

    # Horizontal stabilisers on the booms
    stab_plan = [
        (1.50, -8.30, -10.10, 0.12, 0.14),
        (2.20, -8.50, -10.00, 0.09, 0.11),
        (2.75, -8.70, -9.90, 0.06, 0.08),
    ]
    for name, sign in (("elevator0", 1.0), ("elevator1", -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z) for y, x_le, x_te, t, z in stab_plan]
        parts.append(loft(name, sections, material=mat))

    # AGY Fix #1: Twin converging-diverging nozzles side-by-side along Y (NOT stacked in Z!)
    for name, sign in (("engine1", 1.0), ("engine2", -1.0)):
        sections = [
            ellipse_ring(x, r, z, r * 0.95, 14, exponent=2.0, y_centre=sign * 0.80)
            for x, r, z in (
                (-8.60, 0.52, 0.02), (-10.10, 0.46, 0.02),
                (-10.90, 0.40, 0.02), (-11.45, 0.47, 0.02),
            )
        ]
        parts.append(loft(name, sections, material=mat))

    # AGY Fix #4: Landing gear with cylindrical wheels leveled at z_bottom = -2.10
    parts.append(box("gear_c", (7.40, 0.0, -1.02), (0.14, 0.14, 1.65), mat))
    parts.append(wheel_cyl("wheel_c", (7.40, 0.0, -1.86), radius=0.24, width=0.14, material=mat))
    for name, wname, sign in (("gear_l", "wheel_l", 1.0), ("gear_r", "wheel_r", -1.0)):
        parts.append(box(name, (-1.00, sign * 1.45, -1.02), (0.18, 0.18, 1.65), mat))
        parts.append(wheel_cyl(wname, (-1.00, sign * 1.45, -1.80), radius=0.30, width=0.20, material=mat))

    # Pilot attach node (tiny mesh so exporter writes a real node)
    parts.append(box("pilot1", (2.60, 0.0, 1.10), (0.06, 0.06, 0.06), mat))

    # AGY Fix #2: Ventral fins with real Y-axis thickness
    for name, sign in (("ventral_l", 1.0), ("ventral_r", -1.0)):
        sections = []
        for z, x_le, x_te in ((-0.95, -7.20, -9.30), (-0.62, -7.60, -9.10), (-0.30, -8.10, -8.90)):
            y0 = sign * 1.05
            sections.append([
                Vector((x_le, y0 - 0.03, z)),
                Vector((x_te, y0 - 0.03, z)),
                Vector((x_te, y0 + 0.03, z)),
                Vector((x_le, y0 + 0.03, z)),
            ])
        parts.append(loft(name, sections, material=mat))

    # Wing pylons for silhouette detail
    for name, x, y in (("pylon1", -1.4, 3.4), ("pylon2", -1.4, -3.4),
                       ("pylon3", -0.9, 5.4), ("pylon4", -0.9, -5.4)):
        parts.append(box(name, (x, y, -0.12), (1.20, 0.16, 0.30), mat))

    # One Catmull-Clark level on lofted body/spine/canopy/nozzles (keep airfoil & crisp parts unsubdivided so wing/fin planforms stay exact and control surfaces join flush)
    smooth_skip = ("gear_", "wheel_", "antenna_", "pitot", "aileron_", "flap_", "rudder", "elevator", "fin_", "ventral_", "wing_", "canard_", "fillet_", "pilot1", "pylon")
    for obj in [o for o in bpy.data.objects if o.type == "MESH"]:
        if any(obj.name.startswith(pre) for pre in smooth_skip):
            continue
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new(name="smooth", type="SUBSURF")
        mod.levels = 1
        mod.render_levels = 1
        bpy.ops.object.modifier_apply(modifier=mod.name)

    # Bounding box & triangle summary
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    tris = 0
    for obj in bpy.data.objects:
        if obj.type != "MESH":
            continue
        tris += sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons)
        for corner in obj.bound_box:
            world = obj.matrix_world @ Vector(corner)
            lo = Vector((min(lo[i], world[i]) for i in range(3)))
            hi = Vector((max(hi[i], world[i]) for i in range(3)))
    print(
        "BBOX min=%s max=%s size=%.2f x %.2f x %.2f"
        % (
            tuple(round(v, 2) for v in lo),
            tuple(round(v, 2) for v in hi),
            hi.x - lo.x,
            hi.y - lo.y,
            hi.z - lo.z,
        )
    )
    print("PARTS_COUNT", len([o for o in bpy.data.objects if o.type == "MESH"]))
    print("TRIANGLES_LOD0", tris)

    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH))
    print("SAVED_BLEND", BLEND_PATH, BLEND_PATH.stat().st_size)

    # Export LOD00
    lod0 = EXPORT_DIR / f"{RES_NAME}.lod00.dag"
    bpy.ops.export_scene.dag(filepath=str(lod0))
    print("EXPORTED", lod0.name, lod0.stat().st_size, "tris", tris)

    # Export LOD01..03 via progressive decimation (skip tiny boxes with <= 12 faces)
    for index, ratio in ((1, 0.45), (2, 0.16), (3, 0.06)):
        for obj in [o for o in bpy.data.objects if o.type == "MESH"]:
            if len(obj.data.polygons) <= 12:
                continue
            bpy.context.view_layer.objects.active = obj
            modifier = obj.modifiers.new(name="lod", type="DECIMATE")
            modifier.ratio = ratio
            bpy.ops.object.modifier_apply(modifier=modifier.name)
        path = EXPORT_DIR / f"{RES_NAME}.lod{index:02d}.dag"
        bpy.ops.export_scene.dag(filepath=str(path))
        t = sum(
            sum(max(0, len(p.vertices) - 2) for p in o.data.polygons)
            for o in bpy.data.objects
            if o.type == "MESH"
        )
        print("EXPORTED", path.name, path.stat().st_size, "tris", t)

    # Build DamageParts collision mesh from 2.61.0.11 stock su_27sm unit BLK
    blk_text = STOCK_UNIT.read_text(encoding="utf-8")
    dm_block = blk_text[blk_text.index("DamageParts"):]
    dm_block = dm_block[: dm_block.index("DamageEffects")]
    dm_names = sorted(set(re.findall(r"([a-z0-9_]+_dm)", dm_block)))

    def dm_box_spec(name: str):
        if name.startswith("cannon"):
            return ((4.5, 0.7, 0.2), (1.6, 0.3, 0.3))
        if name.startswith(("pilot", "cockpit_control", "cover")):
            return ((2.5, 0.0, 0.9), (1.4, 0.8, 0.7))
        if name.startswith("radar"):
            return ((9.5, 0.0, 0.15), (1.8, 0.7, 0.6))
        if name.startswith("electronic"):
            return ((5.5, 0.0, 0.3), (1.2, 0.9, 0.5))
        if name.startswith(("engine", "oil")):
            side = 1.0 if name.endswith("1_dm") else -1.0
            return ((-7.5, side * 0.80, 0.02), (3.8, 0.95, 0.95))
        if name.startswith(("elevator", "tail", "fin", "rudder")):
            side = -1.0 if name.endswith(("1_dm", "2_dm", "r_dm")) else 1.0
            if name in ("tail_dm", "tailcontrol_dm"):
                return ((-8.5, 0.0, 0.2), (3.2, 2.2, 1.0))
            return ((-8.6, side * 1.8, 0.8), (2.4, 0.8, 1.8))
        if name.startswith(("wing", "spar", "flaperon")):
            side = -1.0 if ("_r" in name) else 1.0
            if "wing2" in name or "spar2" in name:
                return ((1.5, side * 6.5, -0.05), (2.4, 3.0, 0.30))
            if "wing1" in name or "spar1" in name:
                return ((-0.5, side * 4.2, 0.05), (3.0, 2.6, 0.35))
            return ((-1.8, side * 2.2, 0.10), (3.6, 2.0, 0.40))
        if name.startswith("gear_c"):
            return ((7.40, 0.0, -1.2), (0.6, 0.5, 1.6))
        if name.startswith("gear_l"):
            return ((-1.00, 1.45, -1.2), (0.7, 0.6, 1.6))
        if name.startswith("gear_r"):
            return ((-1.00, -1.45, -1.2), (0.7, 0.6, 1.6))
        if name.startswith("tank"):
            return ((-1.5, 0.0, 0.1), (4.0, 1.6, 0.8))
        return ((0.0, 0.0, 0.1), (6.0, 2.2, 1.2))

    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for name in dm_names:
        pos, dims = dm_box_spec(name)
        dm_box(name, pos, dims, mat)

    # Wheel ground-clip contact markers at exact tire bottom z = -2.10 (true node.tm origin in obj.location)
    gear_clips = [
        ("_ClipCGear", (7.40, 0.00, -2.10)),
        ("_ClipLGear", (-1.00, 1.45, -2.10)),
        ("_ClipRGear", (-1.00, -1.45, -2.10)),
    ]
    # Airframe ground-clip contact markers (nose, belly, canopy, wingtips, fins, tailcone)
    airframe_clips = [
        ("_Clip", (0.00, 0.00, -0.60)),
        ("_Clip00", (10.60, 0.00, 0.05)),
        ("_Clip01", (3.50, 0.00, -0.62)),
        ("_Clip02", (-5.50, 0.00, -0.58)),
        ("_Clip03", (2.50, 0.00, 1.48)),
        ("_Clip_wing_l_00", (1.90, 8.20, -0.10)),
        ("_Clip_wing_r_00", (1.90, -8.20, -0.10)),
        ("_Clip_tail_00", (-9.50, 1.85, 2.35)),
        ("_Clip_tail_01", (-9.50, -1.85, 2.35)),
        ("_Clip_tail_02", (-9.90, 0.00, -0.35)),
    ]
    for cname, cpos in gear_clips + airframe_clips:
        clip_marker(cname, cpos, radius=0.15, material=mat)

    # Flush Blender depsgraph so obj.matrix_world reflects obj.location before dag4blend export!
    bpy.context.view_layer.update()

    dm_path = EXPORT_DIR / f"{RES_NAME}_dm.dag"
    bpy.ops.export_scene.dag(filepath=str(dm_path))
    print(
        "EXPORTED_DM",
        dm_path.name,
        dm_path.stat().st_size,
        "dm_parts",
        len(dm_names),
        "clips",
        len(gear_clips) + len(airframe_clips),
    )


if __name__ == "__main__":
    build()
