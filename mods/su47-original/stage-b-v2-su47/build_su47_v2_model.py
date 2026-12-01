"""Stage B v2.1: Studio-Polished High-Fidelity Original Sukhoi Su-47 (S-37 Berkut) 3D Builder.

Upgrades from v2.0 studio inspection:
  - Catmull-Rom spline upsampling on fuselage (58x48), wings (15x36), fins (12x32), booms (16x32),
    intakes (16x32), nozzles (48-seg w/ 16 distinct turkey-feather petals + turbine cone) -> ~28k-34k tris!
  - Open-bottom 18x32 smooth bubble canopy dome (`blister1`) + continuous lower sill frame so cockpit,
    green HUD glass, K-36DM seat, and white-helmeted pilot shine clearly through the glass.
  - Flush contoured dorsal speedbrake, dual-tone sculpted gear doors (dark exterior / blue-grey interior),
    and swept wing pylons shifted clear of lower wing red stars (`Y = ±4.55 m`).
  - True-hinge articulated ailerons, flaps, elevators (tailerons), canted rudders, spinning wheels,
    4 progressive LODs with identical skeleton, and 65-node centered-origin DM DAG (zero NaN).
"""
import math
import re
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).parent))
import uv_layout as uv

STAGE_DIR = Path(__file__).parent
EXPORT_DIR = STAGE_DIR / "export"
TEX_DIR = STAGE_DIR / "tex"
BODY_C = TEX_DIR / "su47_orig_c.tga"
BODY_N = TEX_DIR / "su47_orig_n.tga"
STOCK_UNIT = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-original\stage-b-blockout\stock\su_27sm_unit.txt")
BLEND_PATH = STAGE_DIR / "su47_orig_v2.blend"
RES_NAME = "su47_orig"


def clear_scene():
    bpy.ops.wm.read_homefile(use_empty=True)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.objects, bpy.data.images):
        for item in list(block):
            block.remove(item)


def ensure_dag4blend_project():
    prefs = bpy.context.preferences.addons["dag4blend"].preferences
    if len(prefs.projects) == 0:
        proj = prefs.projects.add()
        proj.name = "su47_v2"
        proj.path = str(STAGE_DIR)
    prefs.project_active = "0"


def catmull_rom_resample(rows, subdivs_per_span=2):
    """Smoothly upsample a list of equal-length numeric tuples using Catmull-Rom splines."""
    n = len(rows)
    if n < 2 or subdivs_per_span <= 1:
        return list(rows)
    dim = len(rows[0])
    out = []
    for i in range(n - 1):
        p0 = rows[max(0, i - 1)]
        p1 = rows[i]
        p2 = rows[i + 1]
        p3 = rows[min(n - 1, i + 2)]
        steps = subdivs_per_span
        for s in range(steps):
            t = s / float(steps)
            t2 = t * t
            t3 = t2 * t
            vals = []
            for d in range(dim):
                v = 0.5 * (
                    (2.0 * p1[d])
                    + (-p0[d] + p2[d]) * t
                    + (2.0 * p0[d] - 5.0 * p1[d] + 4.0 * p2[d] - p3[d]) * t2
                    + (-p0[d] + 3.0 * p1[d] - 3.0 * p2[d] + p3[d]) * t3
                )
                # Clamp non-negative params gently where endpoints are 0 (avoid overshoot on cockpit_cut/engine_bulge)
                if p1[d] == 0.0 and p2[d] == 0.0:
                    v = 0.0
                vals.append(v)
            out.append(tuple(vals))
    out.append(rows[-1])
    return out


def make_body_material():
    mat = bpy.data.materials.new("su47_orig_body")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tex_c = nt.nodes.new("ShaderNodeTexImage")
    tex_c.image = bpy.data.images.load(str(BODY_C))
    nt.links.new(tex_c.outputs["Color"], bsdf.inputs["Base Color"])

    tex_n = nt.nodes.new("ShaderNodeTexImage")
    tex_n.image = bpy.data.images.load(str(BODY_N))
    tex_n.image.colorspace_settings.name = "Non-Color"

    sep = nt.nodes.new("ShaderNodeSeparateColor")
    nt.links.new(tex_n.outputs["Color"], sep.inputs["Color"])
    nt.links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    inv_rough = nt.nodes.new("ShaderNodeMath")
    inv_rough.operation = "SUBTRACT"
    inv_rough.inputs[0].default_value = 1.0
    nt.links.new(tex_n.outputs["Alpha"], inv_rough.inputs[1])
    nt.links.new(inv_rough.outputs["Value"], bsdf.inputs["Roughness"])

    comb_n = nt.nodes.new("ShaderNodeCombineColor")
    comb_n.inputs["Blue"].default_value = 1.0
    nt.links.new(sep.outputs["Red"], comb_n.inputs["Red"])
    nt.links.new(sep.outputs["Green"], comb_n.inputs["Green"])

    nmap = nt.nodes.new("ShaderNodeNormalMap")
    nmap.inputs["Strength"].default_value = 0.65
    nt.links.new(comb_n.outputs["Color"], nmap.inputs["Color"])
    nt.links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    dm = mat.dagormat
    dm.shader_class = "dynamic_masked_chrome_bump"
    dm.sides = 0
    dm.textures.tex0 = str(BODY_C)
    dm.textures.tex2 = str(BODY_N)
    return mat


def make_glass_material(name="su47_orig_glass", tint=(0.68, 0.80, 0.90), opacity=0.19, alpha_prev=0.28):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*tint, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.04
    bsdf.inputs["Metallic"].default_value = 0.0
    if "Alpha" in bsdf.inputs:
        bsdf.inputs["Alpha"].default_value = alpha_prev
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.95
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.8
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    dm = mat.dagormat
    dm.shader_class = "dynamic_glass_chrome"
    dm.sides = 2
    dm.optional["opacity"] = opacity
    return mat


# =============================================================================
# GEOMETRY PRIMITIVES & UV ASSIGNMENT
# =============================================================================

def assign_uv_func(obj, uv_fn):
    mesh = obj.data
    uv_layer = mesh.uv_layers.new(name="UVMap")
    mat_w = obj.matrix_world
    rot_w = mat_w.to_3x3()
    for poly in mesh.polygons:
        wn = (rot_w @ poly.normal).normalized()
        for li in poly.loop_indices:
            wp = mat_w @ mesh.vertices[mesh.loops[li].vertex_index].co
            uv_layer.data[li].uv = uv_fn(wp, wn)


def assign_uv_box(obj, box_name: str, axis_mode="xy", v_range=(0.0, 1.0)):
    mesh = obj.data
    uv_layer = mesh.uv_layers.new(name="UVMap")
    verts = [v.co for v in mesh.vertices]
    if not verts:
        return
    if axis_mode == "xy":
        a_vals, b_vals = [v.x for v in verts], [v.y for v in verts]
    elif axis_mode == "xz":
        a_vals, b_vals = [v.x for v in verts], [v.z for v in verts]
    elif axis_mode == "cyl_x":
        a_vals = [v.x for v in verts]
        b_vals = [math.atan2(v.z, v.y) for v in verts]
    else:
        a_vals, b_vals = [v.y for v in verts], [v.z for v in verts]

    a_min, a_max = min(a_vals), max(a_vals)
    b_min, b_max = min(b_vals), max(b_vals)
    da = max(1e-5, a_max - a_min)
    db = max(1e-5, b_max - b_min)
    v_lo, v_hi = v_range

    for poly in mesh.polygons:
        for li in poly.loop_indices:
            v = mesh.vertices[mesh.loops[li].vertex_index].co
            if axis_mode == "xy":
                tx, ty = (v.x - a_min) / da, (v.y - b_min) / db
            elif axis_mode == "xz":
                tx, ty = (v.x - a_min) / da, (v.z - b_min) / db
            elif axis_mode == "cyl_x":
                tx = (v.x - a_min) / da
                ty = (math.atan2(v.z, v.y) + math.pi) / (2.0 * math.pi)
            else:
                tx, ty = (v.y - a_min) / da, (v.z - b_min) / db
            ty = v_lo + ty * (v_hi - v_lo)
            uv_layer.data[li].uv = uv.map_box(box_name, tx, ty)


def finish_mesh_obj(name, verts, faces, material, location=(0, 0, 0), rot_matrix=None, smooth=True):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in verts], [], faces)
    mesh.validate()
    mesh.update()

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()

    if smooth:
        mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))

    obj = bpy.data.objects.new(name, mesh)
    if rot_matrix is not None:
        m4 = rot_matrix.to_4x4()
        m4.translation = Vector(location)
        obj.matrix_world = m4
    else:
        obj.location = Vector(location)
    bpy.context.scene.collection.objects.link(obj)
    if material is not None:
        obj.data.materials.append(material)
    bpy.context.view_layer.update()
    return obj


def build_loft_geometry(sections, cap_start=True, cap_end=True, closed_ring=True):
    count = len(sections[0])
    verts = []
    for ring in sections:
        verts.extend(ring)
    faces = []
    edge_steps = count if closed_ring else (count - 1)
    for s in range(len(sections) - 1):
        base = s * count
        nxt = (s + 1) * count
        for i in range(edge_steps):
            j = (i + 1) % count
            faces.append((base + i, base + j, nxt + j, nxt + i))
    if cap_start and closed_ring:
        c0 = sum(sections[0], Vector((0, 0, 0))) / count
        ci = len(verts)
        verts.append(c0)
        for i in range(count):
            j = (i + 1) % count
            faces.append((ci, j, i))
    if cap_end and closed_ring:
        offset = (len(sections) - 1) * count
        c1 = sum(sections[-1], Vector((0, 0, 0))) / count
        ci = len(verts)
        verts.append(c1)
        for i in range(count):
            j = (i + 1) % count
            faces.append((ci, offset + i, offset + j))
    return verts, faces


def create_loft(name, sections, material, uv_fn=None, uv_box=None, uv_mode="xy", uv_vrange=(0.0, 1.0),
                cap_start=True, cap_end=True, closed_ring=True, location=(0, 0, 0), rot_matrix=None, smooth=True):
    verts, faces = build_loft_geometry(sections, cap_start=cap_start, cap_end=cap_end, closed_ring=closed_ring)
    obj = finish_mesh_obj(name, verts, faces, material, location=location, rot_matrix=rot_matrix, smooth=smooth)
    if uv_fn is not None:
        assign_uv_func(obj, uv_fn)
    elif uv_box is not None:
        assign_uv_box(obj, uv_box, axis_mode=uv_mode, v_range=uv_vrange)
    return obj


def airfoil_section_xz(y, x_le, x_te, thickness, z_mid=0.0, camber=0.0, count=36):
    chord = max(0.05, x_le - x_te)
    half = count // 2
    pts = []
    for i in range(half):
        theta = math.pi * i / (half - 1)
        t = 0.5 * (1.0 - math.cos(theta))
        x = x_le - chord * t
        yt = 0.5 * thickness * (2.6 * math.sqrt(max(t, 1e-6)) - 1.15 * t - 1.15 * t * t - 0.30 * t * t * t)
        yc = camber * 4.0 * t * (1.0 - t)
        pts.append(Vector((x, y, z_mid + yc + max(0.004, yt))))
    for i in range(half):
        theta = math.pi * (half - 1 - i) / (half - 1)
        t = 0.5 * (1.0 - math.cos(theta))
        x = x_le - chord * t
        yt = 0.5 * thickness * (2.6 * math.sqrt(max(t, 1e-6)) - 1.15 * t - 1.15 * t * t - 0.30 * t * t * t)
        yc = camber * 4.0 * t * (1.0 - t)
        pts.append(Vector((x, y, z_mid + yc - max(0.004, yt))))
    return pts


def chined_fuselage_ring(x, y_chine, z_chine, z_top, z_bot, top_fullness=0.68, bot_fullness=0.80,
                         cockpit_cut=0.0, engine_bulge=0.0, count=48):
    half = count // 2
    pts = []
    for i in range(half):
        u = i / float(half)
        ang = u * math.pi
        cy = -math.cos(ang)
        sy = math.sin(ang)
        y = y_chine * cy
        h_up = max(0.015, z_top - z_chine)
        z = z_chine + h_up * (sy ** (1.25 / max(0.35, top_fullness)))
        if cockpit_cut > 0.0 and abs(y) < 0.44:
            t_in = 1.0 - (abs(y) / 0.44) ** 4
            z -= cockpit_cut * t_in
        pts.append(Vector((x, y, z)))
    for i in range(half):
        u = i / float(half)
        ang = u * math.pi
        cy = math.cos(ang)
        sy = math.sin(ang)
        y = y_chine * cy
        h_dn = max(0.015, z_chine - z_bot)
        z = z_chine - h_dn * (sy ** (1.05 / max(0.45, bot_fullness)))
        if engine_bulge > 0.0:
            b_l = math.exp(-((y - 0.76) / 0.48) ** 2)
            b_r = math.exp(-((y + 0.76) / 0.48) ** 2)
            z -= engine_bulge * max(b_l, b_r)
            center_groove = math.exp(-(y / 0.34) ** 2)
            z += engine_bulge * 0.35 * center_groove
        pts.append(Vector((x, y, z)))
    return pts


def make_hinged_rot_matrix(hinge_dir: Vector, approx_up: Vector):
    y_axis = hinge_dir.normalized()
    x_axis = y_axis.cross(approx_up).normalized()
    z_axis = x_axis.cross(y_axis).normalized()
    return Matrix((
        (x_axis.x, y_axis.x, z_axis.x),
        (x_axis.y, y_axis.y, z_axis.y),
        (x_axis.z, y_axis.z, z_axis.z),
    ))


def world_ring_to_local(ring, origin: Vector, rot_inv: Matrix):
    return [rot_inv @ (p - origin) for p in ring]


def make_cylinder_between(name, p0: Vector, p1: Vector, r0: float, r1: float, material, uv_box: str,
                          uv_vrange=(0.0, 0.55), segments=18, parent=None):
    axis = p1 - p0
    if axis.length < 1e-4:
        return None
    z_ax = axis.normalized()
    ref = Vector((1, 0, 0)) if abs(z_ax.x) < 0.85 else Vector((0, 1, 0))
    x_ax = ref.cross(z_ax).normalized()
    y_ax = z_ax.cross(x_ax).normalized()

    ring0, ring1 = [], []
    for i in range(segments):
        a = 2.0 * math.pi * i / segments
        d = x_ax * math.cos(a) + y_ax * math.sin(a)
        ring0.append(p0 + d * r0)
        ring1.append(p1 + d * r1)
    obj = create_loft(name, [ring0, ring1], material, uv_box=uv_box, uv_mode="xz", uv_vrange=uv_vrange)
    if parent is not None:
        obj.parent = parent
    return obj


def make_dual_tone_door(name, rings, material, out_sign_y: float, parent=None):
    """Build a beveled gear bay door: outer face stealth charcoal, inner face Russian blue-grey."""
    obj = create_loft(name, rings, material, smooth=False)
    mesh = obj.data
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        # Outer face normal points outward along out_sign_y -> top dark charcoal band [0.65..0.95] of gear_strut!
        is_outer = (poly.normal.y * out_sign_y) > 0.25
        v_lo, v_hi = (0.65, 0.95) if is_outer else (0.05, 0.52)
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            uv_layer.data[li].uv = uv.map_box("gear_strut", (co.x * 0.3) % 1.0, v_lo + 0.5 * (v_hi - v_lo))
    if parent is not None:
        obj.parent = parent
    return obj


def make_sculpted_wheel_mesh(name, radius, width, tire_profile=0.28, segments=32,
                             hub_r_ratio=0.52, material=None, origin=(0, 0, 0),
                             twin_offset=0.0, parent=None):
    verts, faces, face_zones = [], [], []
    offsets = [-twin_offset, twin_offset] if twin_offset > 0.0 else [0.0]
    hw = width * 0.5
    r_hub = radius * hub_r_ratio
    r_rim = radius * (1.0 - tire_profile * 0.55)

    profile = [
        (-hw * 0.42, 0.001, "hub"),
        (-hw * 0.42, r_hub * 0.88, "hub"),
        (-hw * 0.62, r_hub, "hub"),
        (-hw * 0.92, r_rim, "tire"),
        (-hw * 1.00, radius * 0.94, "tire"),
        (-hw * 0.72, radius, "tire"),
        (0.0,        radius * 1.01, "tire"),
        (hw * 0.72,  radius, "tire"),
        (hw * 1.00,  radius * 0.94, "tire"),
        (hw * 0.92,  r_rim, "tire"),
        (hw * 0.62,  r_hub, "hub"),
        (hw * 0.42,  r_hub * 0.88, "hub"),
        (hw * 0.42,  0.001, "hub"),
    ]
    np_rings = len(profile)

    for y_off in offsets:
        base_v = len(verts)
        for py, pr, _ in profile:
            for i in range(segments):
                a = 2.0 * math.pi * i / segments
                verts.append(Vector((pr * math.cos(a), y_off + py, pr * math.sin(a))))
        for r_i in range(np_rings - 1):
            zone = "tire" if (profile[r_i][2] == "tire" and profile[r_i + 1][2] == "tire") else "hub"
            r0 = base_v + r_i * segments
            r1 = base_v + (r_i + 1) * segments
            for i in range(segments):
                j = (i + 1) % segments
                faces.append((r0 + i, r0 + j, r1 + j, r1 + i))
                face_zones.append(zone)

    obj = finish_mesh_obj(name, verts, faces, material, location=origin, smooth=True)
    mesh = obj.data
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for pi, poly in enumerate(mesh.polygons):
        zone = face_zones[pi] if pi < len(face_zones) else "tire"
        box_name = "tire" if zone == "tire" else "wheel_hub"
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            ang = (math.atan2(co.z, co.x) + math.pi) / (2.0 * math.pi)
            ty = (co.y / max(0.1, width + 2.0 * twin_offset)) + 0.5
            uv_layer.data[li].uv = uv.map_box(box_name, ang, ty)
    if parent is not None:
        obj.parent = parent
        obj.matrix_parent_inverse = parent.matrix_world.inverted()
    return obj


# =============================================================================
# MAIN SU-47 S-37 BERKUT v2.1 ASSEMBLY
# =============================================================================

def build():
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    clear_scene()
    ensure_dag4blend_project()

    mat_body = make_body_material()
    mat_glass = make_glass_material("su47_orig_glass", tint=(0.66, 0.78, 0.88), opacity=0.19, alpha_prev=0.28)
    mat_hud = make_glass_material("su47_orig_hud", tint=(0.18, 0.90, 0.45), opacity=0.35, alpha_prev=0.42)

    # -------------------------------------------------------------------------
    # 1. HIGH-RES SPLINE-UPSAMPLED CHINED FUSELAGE + LERX + CENTERBODY (`fuse`)
    # -------------------------------------------------------------------------
    fuse_ctrl = [
        (11.40, 0.015, 0.02, 0.035, 0.005, 0.70, 0.70, 0.00, 0.00),
        (11.00, 0.16,  0.02, 0.16, -0.11,  0.72, 0.73, 0.00, 0.00),
        (10.30, 0.32,  0.02, 0.30, -0.23,  0.72, 0.76, 0.00, 0.00),
        (9.50,  0.47,  0.02, 0.43, -0.35,  0.71, 0.79, 0.00, 0.00),
        (8.65,  0.60,  0.03, 0.54, -0.45,  0.70, 0.80, 0.00, 0.00),
        (7.70,  0.74,  0.04, 0.66, -0.52,  0.68, 0.82, 0.00, 0.00),
        (6.75,  0.88,  0.06, 0.78, -0.57,  0.66, 0.84, 0.00, 0.00),
        (6.15,  0.98,  0.07, 0.84, -0.60,  0.64, 0.85, 0.42, 0.00),
        (5.20,  1.16,  0.08, 0.88, -0.62,  0.62, 0.86, 0.50, 0.00),
        (4.20,  1.38,  0.09, 0.92, -0.63,  0.62, 0.88, 0.46, 0.00),
        (3.45,  1.54,  0.10, 0.96, -0.64,  0.64, 0.88, 0.16, 0.00),
        (2.85,  1.66,  0.10, 1.05, -0.65,  0.68, 0.88, 0.00, 0.00),
        (2.00,  1.84,  0.10, 1.03, -0.66,  0.66, 0.90, 0.00, 0.02),
        (1.00,  1.98,  0.09, 0.95, -0.66,  0.64, 0.90, 0.00, 0.06),
        (0.00,  2.05,  0.08, 0.88, -0.65,  0.64, 0.90, 0.00, 0.12),
        (-1.20, 2.04,  0.07, 0.82, -0.62,  0.65, 0.90, 0.00, 0.18),
        (-2.40, 2.00,  0.06, 0.76, -0.58,  0.66, 0.88, 0.00, 0.24),
        (-3.60, 1.94,  0.05, 0.70, -0.52,  0.68, 0.86, 0.00, 0.28),
        (-4.80, 1.86,  0.04, 0.64, -0.46,  0.70, 0.84, 0.00, 0.30),
        (-5.90, 1.56,  0.03, 0.56, -0.36,  0.70, 0.82, 0.00, 0.26),
        (-6.90, 1.24,  0.02, 0.44, -0.24,  0.72, 0.80, 0.00, 0.14),
        (-7.85, 0.68,  0.01, 0.24, -0.10,  0.72, 0.78, 0.00, 0.00),
        (-8.45, 0.18,  0.00, 0.08, -0.04,  0.72, 0.72, 0.00, 0.00),
    ]
    fuse_stations = catmull_rom_resample(fuse_ctrl, subdivs_per_span=2)
    fuse_rings = [chined_fuselage_ring(*st, count=48) for st in fuse_stations]
    create_loft(
        "fuse",
        fuse_rings,
        mat_body,
        uv_fn=lambda wp, wn: uv.uv_fuselage(wp.x, wp.y, wp.z, wn.z),
    )

    make_cylinder_between("pitot", Vector((11.35, 0.0, 0.02)), Vector((12.35, 0.0, 0.02)), 0.030, 0.008,
                          mat_body, "gear_chrome", uv_vrange=(0.0, 1.0), segments=12)

    # Sleek flush-contoured dorsal airbrake panel (subtle 1.8 cm relief instead of tall block!)
    ab_sections = [
        [Vector((1.35, -0.38, 0.94)), Vector((1.35, 0.38, 0.94)), Vector((1.35, 0.35, 0.975)), Vector((1.35, -0.35, 0.975))],
        [Vector((0.00, -0.44, 0.85)), Vector((0.00, 0.44, 0.85)), Vector((0.00, 0.41, 0.895)), Vector((0.00, -0.41, 0.895))],
        [Vector((-1.55, -0.40, 0.79)), Vector((-1.55, 0.40, 0.79)), Vector((-1.55, 0.37, 0.825)), Vector((-1.55, -0.37, 0.825))],
    ]
    create_loft("airbrake_l", ab_sections, mat_body, uv_fn=lambda wp, wn: uv.uv_fuselage(wp.x, wp.y, wp.z, 1.0), smooth=False)

    # -------------------------------------------------------------------------
    # 2. SIGNATURE SEMI-CIRCULAR SIDE INTAKES WITH SPLITTER PLATES
    # -------------------------------------------------------------------------
    def d_intake_ring(x, y_inner, r_out, z_mid, z_stretch=0.92, sign=1.0, lip_sweep=0.0, count=32):
        pts = []
        n_arc = 22
        for i in range(n_arc):
            ang = math.pi * 0.5 - (math.pi * i / (n_arc - 1))
            y = sign * (y_inner + r_out * math.cos(ang))
            z = z_mid + r_out * z_stretch * math.sin(ang)
            x_here = x + lip_sweep * math.sin(ang)
            pts.append(Vector((x_here, y, z)))
        n_flat = count - n_arc
        for i in range(n_flat):
            t = (i + 1) / (n_flat + 1)
            z = (z_mid - r_out * z_stretch) + t * (2.0 * r_out * z_stretch)
            x_here = x + lip_sweep * (2.0 * t - 1.0)
            pts.append(Vector((x_here, sign * y_inner, z)))
        return pts

    for side_name, sign in (("l", 1.0), ("r", -1.0)):
        is_left = sign > 0
        in_ctrl = [
            (1.85, 0.94, 0.42, -0.34, 0.88, 0.00),
            (2.75, 0.93, 0.50, -0.32, 0.90, 0.14),
            (3.15, 0.91, 0.56, -0.30, 0.92, 0.24),
            (3.22, 0.88, 0.62, -0.30, 0.94, 0.25),
            (2.20, 0.84, 0.70, -0.31, 0.94, 0.10),
            (0.50, 0.76, 0.74, -0.32, 0.92, 0.00),
            (-1.60, 0.62, 0.74, -0.30, 0.90, 0.00),
            (-3.80, 0.44, 0.68, -0.25, 0.88, 0.00),
            (-5.40, 0.30, 0.58, -0.20, 0.86, 0.00),
        ]
        in_rings = [d_intake_ring(a, b, c, d, e, sign, f, count=32) for (a, b, c, d, e, f) in in_ctrl]
        create_loft(
            f"intake_{side_name}",
            in_rings,
            mat_body,
            uv_fn=lambda wp, wn, il=is_left: uv.uv_intake(wp.x, wp.z, il),
        )
        sp_y0, sp_y1 = sign * 0.84, sign * 0.89
        sp_rings = [
            [Vector((3.52, sp_y0, 0.06)), Vector((3.52, sp_y1, 0.06)), Vector((3.52, sp_y1, -0.76)), Vector((3.52, sp_y0, -0.76))],
            [Vector((2.10, sp_y0, 0.08)), Vector((2.10, sp_y1, 0.08)), Vector((2.10, sp_y1, -0.78)), Vector((2.10, sp_y0, -0.78))],
        ]
        create_loft(f"intake_splitter_{side_name}", sp_rings, mat_body, uv_box="canopy_frame", smooth=False)

    # -------------------------------------------------------------------------
    # 3. ASYMMETRIC TWIN TAIL BOOMS (HIGH-RES SPLINE LOFT)
    # -------------------------------------------------------------------------
    def oval_ring(x, y_c, z_c, ry, rz, exp=2.4, count=32):
        pts = []
        for i in range(count):
            a = 2.0 * math.pi * i / count
            c, s = math.cos(a), math.sin(a)
            y = y_c + ry * math.copysign(abs(c) ** (2.0 / exp), c)
            z = z_c + rz * math.copysign(abs(s) ** (2.0 / exp), s)
            pts.append(Vector((x, y, z)))
        return pts

    boom_l_ctrl = [
        (-4.70, 1.48, 0.02, 0.54, 0.45, 2.4),
        (-6.20, 1.46, 0.01, 0.44, 0.36, 2.4),
        (-7.60, 1.45, 0.00, 0.38, 0.30, 2.5),
        (-8.90, 1.44, -0.01, 0.33, 0.24, 2.6),
        (-10.15, 1.44, -0.02, 0.27, 0.16, 2.8),
        (-10.85, 1.44, -0.02, 0.18, 0.10, 2.8),
        (-11.20, 1.44, -0.02, 0.05, 0.035, 2.4),
    ]
    create_loft(
        "boom_l",
        [oval_ring(*s, count=32) for s in catmull_rom_resample(boom_l_ctrl, 2)],
        mat_body,
        uv_fn=lambda wp, wn: uv.uv_boom(wp.x, wp.z, True),
    )

    boom_r_ctrl = [
        (-4.70, -1.48, 0.02, 0.54, 0.45, 2.4),
        (-6.20, -1.46, 0.01, 0.44, 0.36, 2.2),
        (-7.60, -1.45, 0.00, 0.38, 0.32, 2.1),
        (-8.65, -1.44, -0.01, 0.32, 0.27, 2.0),
        (-9.20, -1.44, -0.01, 0.22, 0.20, 2.0),
        (-9.45, -1.44, -0.01, 0.07, 0.07, 2.0),
    ]
    create_loft(
        "boom_r",
        [oval_ring(*s, count=32) for s in catmull_rom_resample(boom_r_ctrl, 2)],
        mat_body,
        uv_fn=lambda wp, wn: uv.uv_boom(wp.x, wp.z, False),
    )

    # -------------------------------------------------------------------------
    # 4. TWIN TITANIUM ENGINE NACELLES & 16-PETAL FEATHERED NOZZLES (48-SEG)
    # -------------------------------------------------------------------------
    for idx, y_eng in ((1, 0.76), (2, -0.76)):
        eng_rings = [
            oval_ring(-5.20, y_eng, -0.14, 0.62, 0.58, 2.1, count=48),
            oval_ring(-6.10, y_eng, -0.14, 0.61, 0.57, 2.0, count=48),
            oval_ring(-7.00, y_eng, -0.14, 0.59, 0.56, 2.0, count=48),
            oval_ring(-7.42, y_eng, -0.14, 0.57, 0.56, 2.0, count=48),
            oval_ring(-7.52, y_eng, -0.14, 0.535, 0.535, 2.0, count=48),
            oval_ring(-7.90, y_eng, -0.14, 0.51, 0.51, 2.0, count=48),
            oval_ring(-8.35, y_eng, -0.14, 0.47, 0.47, 2.0, count=48),
            oval_ring(-8.78, y_eng, -0.14, 0.43, 0.43, 2.0, count=48),
            oval_ring(-8.76, y_eng, -0.14, 0.385, 0.385, 2.0, count=48),
            oval_ring(-7.45, y_eng, -0.14, 0.42, 0.42, 2.0, count=48),
            oval_ring(-7.35, y_eng, -0.14, 0.14, 0.14, 2.0, count=48),  # turbine center cone!
            oval_ring(-7.70, y_eng, -0.14, 0.03, 0.03, 2.0, count=48),
        ]
        # 16 raised overlapping turkey-feather ridges (every 3rd vertex of 48)
        for ri in (5, 6, 7):
            for vi, v in enumerate(eng_rings[ri]):
                if vi % 3 == 0:
                    d = Vector((0.0, v.y - y_eng, v.z + 0.14))
                    eng_rings[ri][vi] = v + d.normalized() * 0.022
        create_loft(f"engine{idx}", eng_rings, mat_body, uv_box="nozzle", uv_mode="cyl_x")

    # -------------------------------------------------------------------------
    # 5. TRUE FORWARD-SWEPT MAIN WINGS (15x36 SMOOTH AIRFOIL) + ARTICULATED SURFACES
    # -------------------------------------------------------------------------
    wing_ctrl = [
        (1.58,  0.78, -4.92, 0.36,  0.04, 0.020),
        (2.25,  1.04, -3.95, 0.30,  0.02, 0.018),
        (3.20,  1.42, -2.75, 0.25,  0.00, 0.016),
        (4.35,  1.87, -1.52, 0.21, -0.02, 0.015),
        (5.50,  2.33, -0.45, 0.18, -0.05, 0.013),
        (6.75,  2.82,  0.58, 0.15, -0.08, 0.011),
        (7.85,  3.25,  1.42, 0.12, -0.10, 0.009),
        (8.35,  3.44,  1.80, 0.09, -0.11, 0.006),
    ]
    wing_stations = catmull_rom_resample(wing_ctrl, subdivs_per_span=2)

    for side_name, sign in (("l", 1.0), ("r", -1.0)):
        is_left = sign > 0
        w_rings = [
            airfoil_section_xz(sign * ay, x_le, x_te, th, z_m, camb, count=36)
            for (ay, x_le, x_te, th, z_m, camb) in wing_stations
        ]
        if not is_left:
            w_rings = list(reversed(w_rings))
        create_loft(f"wing_{side_name}", w_rings, mat_body,
                    uv_fn=lambda wp, wn, il=is_left: uv.uv_wing(wp.x, wp.y, wn.z, il))

        tip_y = sign * 8.36
        tip_rings = [
            oval_ring(3.62, tip_y, -0.11, 0.015, 0.015, 2.0, count=20),
            oval_ring(3.32, tip_y, -0.11, 0.075, 0.060, 2.2, count=20),
            oval_ring(2.55, tip_y, -0.11, 0.082, 0.062, 2.2, count=20),
            oval_ring(1.82, tip_y, -0.11, 0.065, 0.050, 2.2, count=20),
            oval_ring(1.50, tip_y, -0.11, 0.015, 0.015, 2.0, count=20),
        ]
        create_loft(f"wingtip_pod_{side_name}", tip_rings, mat_body,
                    uv_fn=lambda wp, wn, il=is_left: uv.uv_wing(wp.x, wp.y, 1.0, il))

        # Articulated Outboard Aileron (`aileron_l/r`)
        p_in = Vector((-0.05, sign * 5.45, -0.05))
        p_out = Vector((1.75, sign * 7.95, -0.10))
        hinge_mid = (p_in + p_out) * 0.5
        rot_ail = make_hinged_rot_matrix(p_out - p_in, Vector((0, 0, 1)))
        rot_ail_inv = rot_ail.inverted()
        ail_rings_w = [
            airfoil_section_xz(sign * 5.45, 0.10, -0.58, 0.12, -0.05, 0.0, count=24),
            airfoil_section_xz(sign * 6.70, 1.00,  0.42, 0.10, -0.075, 0.0, count=24),
            airfoil_section_xz(sign * 7.95, 1.88,  1.38, 0.08, -0.10, 0.0, count=24),
        ]
        if not is_left:
            ail_rings_w = list(reversed(ail_rings_w))
        create_loft(
            f"aileron_{side_name}",
            [world_ring_to_local(r, hinge_mid, rot_ail_inv) for r in ail_rings_w],
            mat_body,
            uv_fn=lambda wp, wn, il=is_left: uv.uv_wing(wp.x, wp.y, wn.z, il),
            location=hinge_mid,
            rot_matrix=rot_ail,
        )

        # Articulated Inboard Flaperon (`flap_l/r`)
        fp_in = Vector((-3.45, sign * 2.15, 0.02))
        fp_out = Vector((-0.18, sign * 5.35, -0.05))
        f_mid = (fp_in + fp_out) * 0.5
        f_dir = (fp_out - fp_in) if is_left else (fp_in - fp_out)
        rot_flp = make_hinged_rot_matrix(f_dir, Vector((0, 0, 1)))
        rot_flp_inv = rot_flp.inverted()
        flp_rings_w = [
            airfoil_section_xz(sign * 2.15, -3.28, -4.18, 0.18,  0.02, 0.0, count=24),
            airfoil_section_xz(sign * 3.75, -1.65, -2.35, 0.15, -0.015, 0.0, count=24),
            airfoil_section_xz(sign * 5.35, -0.02, -0.66, 0.12, -0.05, 0.0, count=24),
        ]
        if not is_left:
            flp_rings_w = list(reversed(flp_rings_w))
        create_loft(
            f"flap_{side_name}",
            [world_ring_to_local(r, f_mid, rot_flp_inv) for r in flp_rings_w],
            mat_body,
            uv_fn=lambda wp, wn, il=is_left: uv.uv_wing(wp.x, wp.y, wn.z, il),
            location=f_mid,
            rot_matrix=rot_flp,
        )

    # -------------------------------------------------------------------------
    # 6. CANARDS & ARTICULATED AFT TAILERONS (`elevator0`, `elevator1`)
    # -------------------------------------------------------------------------
    for side_name, sign in (("l", 1.0), ("r", -1.0)):
        is_left = sign > 0
        c_piv = Vector((3.05, sign * 1.48, 0.16))
        c_rot = make_hinged_rot_matrix(Vector((0.0, 1.0, 0.0)), Vector((0.0, 0.0, 1.0)))
        c_rot_inv = c_rot.inverted()
        c_ctrl = [
            (1.38, 4.48, 2.08, 0.14, 0.16),
            (2.40, 3.50, 1.88, 0.11, 0.17),
            (3.65, 2.38, 1.62, 0.06, 0.18),
        ]
        c_rings_w = [airfoil_section_xz(sign * a, b, c, d, e, 0.0, count=28) for (a, b, c, d, e) in catmull_rom_resample(c_ctrl, 2)]
        if not is_left:
            c_rings_w = list(reversed(c_rings_w))
        create_loft(
            f"canard_{side_name}",
            [world_ring_to_local(r, c_piv, c_rot_inv) for r in c_rings_w],
            mat_body,
            uv_fn=lambda wp, wn, il=is_left: uv.uv_canard(wp.x, wp.y, il),
            location=c_piv,
            rot_matrix=c_rot,
        )

        el_name = "elevator0" if is_left else "elevator1"
        el_piv = Vector((-7.85, sign * 1.72, -0.02))
        el_rot = make_hinged_rot_matrix(Vector((0.0, 1.0, 0.0)), Vector((0.0, 0.0, 1.0)))
        el_rot_inv = el_rot.inverted()
        el_ctrl = [
            (1.68, -6.95, -8.82, 0.14, -0.02),
            (2.65, -7.72, -9.05, 0.10, -0.03),
            (3.55, -8.45, -9.28, 0.06, -0.04),
        ]
        el_rings_w = [airfoil_section_xz(sign * a, b, c, d, e, 0.0, count=28) for (a, b, c, d, e) in catmull_rom_resample(el_ctrl, 2)]
        if not is_left:
            el_rings_w = list(reversed(el_rings_w))
        create_loft(
            el_name,
            [world_ring_to_local(r, el_piv, el_rot_inv) for r in el_rings_w],
            mat_body,
            uv_fn=lambda wp, wn, il=is_left: uv.uv_taileron(wp.x, wp.y, il),
            location=el_piv,
            rot_matrix=el_rot,
        )

    # -------------------------------------------------------------------------
    # 7. 16 deg OUTWARD-CANTED TWIN VERTICAL FINS & ARTICULATED RUDDERS
    # -------------------------------------------------------------------------
    cant_tan = math.tan(math.radians(16.0))

    def fin_airfoil_ring(z, x_le, x_te, thick, y_base, sign, count=32):
        y_c = sign * (y_base + (z - 0.30) * cant_tan)
        chord = max(0.05, x_le - x_te)
        half = count // 2
        ny = math.cos(math.radians(16.0))
        nz = -sign * math.sin(math.radians(16.0))
        pts = []
        for i in range(half):
            theta = math.pi * i / (half - 1)
            t = 0.5 * (1.0 - math.cos(theta))
            x = x_le - chord * t
            yt = max(0.004, 0.5 * thick * (2.2 * math.sqrt(max(t, 1e-6)) - 0.9 * t - 1.0 * t * t - 0.3 * t * t * t))
            pts.append(Vector((x, y_c + ny * yt, z + nz * yt)))
        for i in range(half):
            theta = math.pi * (half - 1 - i) / (half - 1)
            t = 0.5 * (1.0 - math.cos(theta))
            x = x_le - chord * t
            yt = max(0.004, 0.5 * thick * (2.2 * math.sqrt(max(t, 1e-6)) - 0.9 * t - 1.0 * t * t - 0.3 * t * t * t))
            pts.append(Vector((x, y_c - ny * yt, z - nz * yt)))
        return pts

    fin_ctrl = [
        (0.28, -4.85, -8.95, 0.24),
        (0.75, -5.45, -8.98, 0.20),
        (1.60, -6.28, -9.05, 0.16),
        (2.55, -7.12, -9.14, 0.12),
        (3.30, -7.75, -9.20, 0.09),
        (3.55, -7.96, -9.22, 0.06),
    ]
    fin_specs = catmull_rom_resample(fin_ctrl, 2)

    for idx, (side_name, sign) in enumerate((("l", 1.0), ("r", -1.0))):
        is_left = sign > 0
        f_rings = [fin_airfoil_ring(z, x_le, x_te, th, 1.48, sign, count=32) for (z, x_le, x_te, th) in fin_specs]
        create_loft(f"fin_{side_name}", f_rings, mat_body,
                    uv_fn=lambda wp, wn, il=is_left: uv.uv_fin(wp.x, wp.z, il))

        r_bot = Vector((-8.28, sign * (1.48 + (0.62 - 0.30) * cant_tan), 0.62))
        r_top = Vector((-8.56, sign * (1.48 + (2.98 - 0.30) * cant_tan), 2.98))
        r_mid = (r_bot + r_top) * 0.5
        r_rot = make_hinged_rot_matrix((r_top - r_bot).normalized(), Vector((0.0, 1.0, 0.0)))
        r_rot_inv = r_rot.inverted()
        rud_rings_w = [
            fin_airfoil_ring(0.62, -8.22, -9.02, 0.11, 1.48, sign, count=20),
            fin_airfoil_ring(1.80, -8.36, -9.12, 0.09, 1.48, sign, count=20),
            fin_airfoil_ring(2.98, -8.52, -9.22, 0.07, 1.48, sign, count=20),
        ]
        create_loft(
            f"rudder{idx}",
            [world_ring_to_local(r, r_mid, r_rot_inv) for r in rud_rings_w],
            mat_body,
            uv_fn=lambda wp, wn, il=is_left: uv.uv_fin(wp.x, wp.z, il),
            location=r_mid,
            rot_matrix=r_rot,
        )

        v_rings = [
            fin_airfoil_ring(-0.28, -6.55, -9.00, 0.08, 1.38, sign, count=16),
            fin_airfoil_ring(-0.68, -7.05, -8.92, 0.06, 1.46, sign, count=16),
            fin_airfoil_ring(-0.98, -7.45, -8.82, 0.04, 1.54, sign, count=16),
        ]
        create_loft(f"ventral_{side_name}", v_rings, mat_body, uv_box="ventral", uv_mode="xz")

    # -------------------------------------------------------------------------
    # 8. CRYSTAL-CLEAR OPEN-SHELL BUBBLE CANOPY + SILL FRAME + COCKPIT + PILOT + OLS
    # -------------------------------------------------------------------------
    def canopy_open_dome_arc(x, hw, z_sill, z_top, count=25):
        """Open upper bubble arch from starboard sill (-hw) over dome to port sill (+hw) — NO dark bottom sheet!"""
        pts = []
        for i in range(count):
            ang = math.pi * i / (count - 1)  # 0 (starboard) -> pi (port)
            y = -hw * math.cos(ang)
            z = z_sill + max(0.01, z_top - z_sill) * (math.sin(ang) ** 0.82)
            pts.append(Vector((x, y, z)))
        return pts

    canopy_ctrl = [
        (6.62, 0.06, 0.78, 0.81),
        (6.32, 0.30, 0.78, 1.03),
        (5.72, 0.43, 0.79, 1.32),
        (5.00, 0.45, 0.80, 1.49),
        (4.25, 0.44, 0.81, 1.43),
        (3.55, 0.38, 0.84, 1.24),
        (2.92, 0.16, 0.94, 1.02),
    ]
    canopy_specs = catmull_rom_resample(canopy_ctrl, 3)  # 19 silky-smooth longitudinal stations!
    create_loft(
        "blister1",
        [canopy_open_dome_arc(*s, count=25) for s in canopy_specs],
        mat_glass,
        uv_box="canopy_frame",
        cap_start=False,
        cap_end=False,
        closed_ring=False,
    )

    # Structural windscreen bow frame + rear canopy arch + continuous flush lower sill rail (`canopy_sill`)
    bow_rings = [
        canopy_open_dome_arc(5.76, 0.442, 0.78, 1.33, count=25),
        canopy_open_dome_arc(5.65, 0.448, 0.78, 1.37, count=25),
    ]
    create_loft("canopy_bow_frame", bow_rings, mat_body, uv_box="canopy_frame",
                cap_start=False, cap_end=False, closed_ring=False)

    rear_arch = [
        canopy_open_dome_arc(3.62, 0.392, 0.83, 1.27, count=25),
        canopy_open_dome_arc(3.50, 0.378, 0.84, 1.23, count=25),
    ]
    create_loft("canopy_rear_frame", rear_arch, mat_body, uv_box="canopy_frame",
                cap_start=False, cap_end=False, closed_ring=False)

    # Continuous left/right metallic lower canopy sill rails sealing glass smoothly onto fuselage!
    for s_n, sg in (("l", 1.0), ("r", -1.0)):
        sill_rings = []
        for (x, hw, zs, _zt) in canopy_specs:
            sy = sg * hw
            sill_rings.append([
                Vector((x, sy - sg * 0.035, zs - 0.03)),
                Vector((x, sy + sg * 0.025, zs - 0.03)),
                Vector((x, sy + sg * 0.025, zs + 0.045)),
                Vector((x, sy - sg * 0.025, zs + 0.045)),
            ])
        create_loft(f"canopy_sill_{s_n}", sill_rings, mat_body, uv_box="canopy_frame")

    # OLS-27 IRST optical sensor turret & sapphire dome
    ols_rings = [
        oval_ring(6.88, -0.22, 0.78, 0.02, 0.02, 2.0, count=18),
        oval_ring(6.78, -0.22, 0.82, 0.085, 0.085, 2.0, count=18),
        oval_ring(6.62, -0.22, 0.82, 0.092, 0.092, 2.0, count=18),
        oval_ring(6.40, -0.22, 0.80, 0.080, 0.075, 2.0, count=18),
    ]
    create_loft("ols_irst", ols_rings, mat_body, uv_box="canopy_frame")

    # Cockpit interior: instrument coaming, twin MFD block, HUD glass, K-36DM seat, seated pilot
    dash_rings = [
        [Vector((6.15, -0.34, 0.48)), Vector((6.15, 0.34, 0.48)), Vector((6.15, 0.28, 0.90)), Vector((6.15, -0.28, 0.90))],
        [Vector((5.58, -0.36, 0.46)), Vector((5.58, 0.36, 0.46)), Vector((5.58, 0.32, 0.94)), Vector((5.58, -0.32, 0.94))],
    ]
    create_loft("cockpit_dash", dash_rings, mat_body, uv_box="cockpit", smooth=False)

    hud_verts = [
        Vector((5.76, -0.11, 0.95)), Vector((5.76, 0.11, 0.95)),
        Vector((5.60,  0.11, 1.15)), Vector((5.60, -0.11, 1.15)),
    ]
    finish_mesh_obj("hud_glass", hud_verts, [(0, 1, 2, 3)], mat_hud, smooth=False)

    seat_rings = [
        [Vector((4.65, -0.24, 0.44)), Vector((4.65, 0.24, 0.44)), Vector((4.48, 0.24, 0.44)), Vector((4.48, -0.24, 0.44))],
        [Vector((4.52, -0.24, 0.96)), Vector((4.52, 0.24, 0.96)), Vector((4.36, 0.24, 0.96)), Vector((4.36, -0.24, 0.96))],
        [Vector((4.44, -0.15, 1.32)), Vector((4.44, 0.15, 1.32)), Vector((4.30, 0.15, 1.32)), Vector((4.30, -0.15, 1.32))],
    ]
    create_loft("seat_k36", seat_rings, mat_body, uv_box="cockpit", smooth=False)

    pilot_torso = [
        oval_ring(4.80, 0.0, 0.56, 0.22, 0.18, 2.2, count=20),
        oval_ring(4.74, 0.0, 0.78, 0.24, 0.17, 2.2, count=20),
        oval_ring(4.68, 0.0, 0.96, 0.21, 0.14, 2.2, count=20),
        oval_ring(4.66, 0.0, 1.04, 0.09, 0.08, 2.0, count=20),
    ]
    p_obj = create_loft("pilot1", pilot_torso, mat_body, uv_box="pilot", uv_mode="xz", uv_vrange=(0.0, 0.48))
    helm_rings = []
    hx, hz, hr = 4.70, 1.18, 0.145
    for k in range(11):
        phi = -math.pi * 0.46 + (math.pi * 0.92 * k / 10.0)
        rr = hr * math.cos(phi)
        zz = hz + hr * math.sin(phi)
        helm_rings.append([Vector((hx + rr * math.cos(a), rr * math.sin(a), zz))
                           for a in [2.0 * math.pi * i / 20 for i in range(20)]])
    h_obj = create_loft("pilot_helmet", helm_rings, mat_body, uv_box="pilot", uv_mode="xy", uv_vrange=(0.55, 0.98))
    h_obj.parent = p_obj

    # -------------------------------------------------------------------------
    # 9. FLANKER-DERIVED TRICYCLE LANDING GEAR + DUAL-TONE DOORS (Z_bottom = -2.25)
    # -------------------------------------------------------------------------
    gear_c = make_cylinder_between("gear_c", Vector((5.65, 0.0, -0.55)), Vector((5.65, 0.0, -1.48)), 0.095, 0.080, mat_body, "gear_strut")
    make_cylinder_between("gear_c_oleo", Vector((5.65, 0.0, -1.46)), Vector((5.65, 0.0, -1.91)), 0.062, 0.062, mat_body, "gear_chrome", uv_vrange=(0.0, 1.0), parent=gear_c)
    make_cylinder_between("gear_c_brace", Vector((6.55, 0.0, -0.54)), Vector((5.65, 0.0, -1.35)), 0.045, 0.040, mat_body, "gear_strut", parent=gear_c)
    make_cylinder_between("gear_c_axle", Vector((5.65, -0.24, -1.91)), Vector((5.65, 0.24, -1.91)), 0.045, 0.045, mat_body, "gear_strut", parent=gear_c)
    fender_r = [
        [Vector((5.42, -0.24, -1.62)), Vector((5.42, 0.24, -1.62)), Vector((5.36, 0.24, -1.64)), Vector((5.36, -0.24, -1.64))],
        [Vector((5.24, -0.24, -1.86)), Vector((5.24, 0.24, -1.86)), Vector((5.18, 0.24, -1.86)), Vector((5.18, -0.24, -1.86))],
    ]
    fg_obj = create_loft("gear_c_fender", fender_r, mat_body, uv_box="gear_strut", uv_vrange=(0.05, 0.50), smooth=False)
    fg_obj.parent = gear_c

    # Sleek dual-tone open nose gear bay doors (dark charcoal outside, light blue-grey inside!)
    for s_d, sg_d in (("l", 1.0), ("r", -1.0)):
        dr = [
            [Vector((6.70, sg_d * 0.31, -0.58)), Vector((6.70, sg_d * 0.34, -0.58)), Vector((6.70, sg_d * 0.39, -1.00)), Vector((6.70, sg_d * 0.36, -1.00))],
            [Vector((5.35, sg_d * 0.31, -0.60)), Vector((5.35, sg_d * 0.34, -0.60)), Vector((5.35, sg_d * 0.39, -1.02)), Vector((5.35, sg_d * 0.36, -1.02))],
        ]
        make_dual_tone_door(f"gear_c_door_{s_d}", dr, mat_body, sg_d, parent=gear_c)

    make_sculpted_wheel_mesh(
        "wheel_c", radius=0.34, width=0.18, segments=28, material=mat_body,
        origin=(5.65, 0.0, -1.91), twin_offset=0.145, parent=gear_c,
    )

    for side_name, sign in (("l", 1.0), ("r", -1.0)):
        y_m = sign * 2.15
        g_main = make_cylinder_between(
            f"gear_{side_name}", Vector((-0.85, sign * 1.92, -0.45)), Vector((-0.85, y_m, -1.36)),
            0.115, 0.095, mat_body, "gear_strut",
        )
        make_cylinder_between(
            f"gear_{side_name}_oleo", Vector((-0.85, y_m, -1.34)), Vector((-0.85, y_m, -1.77)),
            0.072, 0.072, mat_body, "gear_chrome", uv_vrange=(0.0, 1.0), parent=g_main,
        )
        make_cylinder_between(
            f"gear_{side_name}_brace1", Vector((-0.85, sign * 1.12, -0.52)), Vector((-0.85, sign * 2.08, -1.28)),
            0.055, 0.048, mat_body, "gear_strut", parent=g_main,
        )
        make_cylinder_between(
            f"gear_{side_name}_brace2", Vector((0.05, sign * 1.85, -0.46)), Vector((-0.85, sign * 2.08, -1.25)),
            0.048, 0.042, mat_body, "gear_strut", parent=g_main,
        )
        # Dual-tone contoured main gear bay door
        mdr = [
            [Vector((-0.25, sign * 2.30, -0.40)), Vector((-0.25, sign * 2.34, -0.40)), Vector((-0.35, sign * 2.46, -1.28)), Vector((-0.35, sign * 2.42, -1.28))],
            [Vector((-1.42, sign * 2.30, -0.40)), Vector((-1.42, sign * 2.34, -0.40)), Vector((-1.32, sign * 2.46, -1.28)), Vector((-1.32, sign * 2.42, -1.28))],
        ]
        make_dual_tone_door(f"gear_{side_name}_door", mdr, mat_body, sign, parent=g_main)

        make_sculpted_wheel_mesh(
            f"wheel_{side_name}", radius=0.48, width=0.34, segments=32, material=mat_body,
            origin=(-0.85, y_m, -1.77), twin_offset=0.0, parent=g_main,
        )

    # -------------------------------------------------------------------------
    # 10. SLEEK SWEPT WEAPON PYLONS (`pylon1..4`, CLEAR OF LOWER WING RED STARS!)
    # -------------------------------------------------------------------------
    pylon_locs = [
        ("pylon1", -0.80,  3.15, -0.14),
        ("pylon2", -0.80, -3.15, -0.14),
        ("pylon3",  0.30,  4.55, -0.16),
        ("pylon4",  0.30, -4.55, -0.16),
    ]
    for pname, px, py, pz in pylon_locs:
        p_rings = [
            [Vector((px + 0.90, py - 0.035, pz + 0.14)), Vector((px + 0.90, py + 0.035, pz + 0.14)),
             Vector((px - 0.85, py + 0.045, pz + 0.14)), Vector((px - 0.85, py - 0.045, pz + 0.14))],
            [Vector((px + 0.62, py - 0.055, pz - 0.20)), Vector((px + 0.62, py + 0.055, pz - 0.20)),
             Vector((px - 0.80, py + 0.055, pz - 0.20)), Vector((px - 0.80, py - 0.055, pz - 0.20))],
        ]
        create_loft(pname, p_rings, mat_body, uv_box="pylon", uv_mode="xz", smooth=False)

    bpy.context.view_layer.update()

    # -------------------------------------------------------------------------
    # SUMMARY, SAVE .BLEND, AND EXPORT 4 LODs
    # -------------------------------------------------------------------------
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    tris = 0
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    for obj in meshes:
        tris += sum(max(0, len(p.vertices) - 2) for p in obj.data.polygons)
        for corner in obj.bound_box:
            wp = obj.matrix_world @ Vector(corner)
            lo = Vector((min(lo[i], wp[i]) for i in range(3)))
            hi = Vector((max(hi[i], wp[i]) for i in range(3)))
    print(
        "V2.1_BBOX min=%s max=%s size=%.2f x %.2f x %.2f"
        % (tuple(round(v, 2) for v in lo), tuple(round(v, 2) for v in hi),
           hi.x - lo.x, hi.y - lo.y, hi.z - lo.z)
    )
    print("V2.1_PARTS_COUNT", len(meshes), "TRIANGLES_LOD0", tris)

    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH))
    print("SAVED_BLEND", BLEND_PATH, BLEND_PATH.stat().st_size)

    lod0 = EXPORT_DIR / f"{RES_NAME}.lod00.dag"
    bpy.ops.export_scene.dag(filepath=str(lod0))
    print("EXPORTED", lod0.name, lod0.stat().st_size, "tris", tris)

    for index, ratio in ((1, 0.45), (2, 0.18), (3, 0.07)):
        for obj in [o for o in bpy.data.objects if o.type == "MESH"]:
            if len(obj.data.polygons) <= 24:
                continue
            bpy.context.view_layer.objects.active = obj
            mod = obj.modifiers.new(name="lod", type="DECIMATE")
            mod.ratio = ratio
            bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.context.view_layer.update()
        path = EXPORT_DIR / f"{RES_NAME}.lod{index:02d}.dag"
        bpy.ops.export_scene.dag(filepath=str(path))
        t = sum(sum(max(0, len(p.vertices) - 2) for p in o.data.polygons)
                for o in bpy.data.objects if o.type == "MESH")
        print("EXPORTED", path.name, path.stat().st_size, "tris", t)

    # -------------------------------------------------------------------------
    # BUILD 65-NODE CENTERED-ORIGIN DM DAG (52 *_dm + 13 _Clip*, ZERO NaN!)
    # -------------------------------------------------------------------------
    def _set_dm_props(obj):
        dp = obj.dagorprops
        dp["renderable:b"] = True
        dp["cast_shadows:b"] = False
        dp["collidable:b"] = True
        dp["collision:t"] = "mesh"
        dp["animated_node:b"] = True

    def dm_box(name, centre, size):
        sx, sy, sz = (s / 2.0 for s in size)
        verts = [
            (-sx, -sy, -sz), (sx, -sy, -sz), (sx, sy, -sz), (-sx, sy, -sz),
            (-sx, -sy, sz),  (sx, -sy, sz),  (sx, sy, sz),  (-sx, sy, sz),
        ]
        faces = [
            (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
            (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
        ]
        obj = finish_mesh_obj(name, verts, faces, mat_body, location=centre, smooth=False)
        assign_uv_box(obj, "fuse_upper")
        _set_dm_props(obj)
        return obj

    def clip_octa(name, pos, r=0.15):
        verts = [(r, 0, 0), (-r, 0, 0), (0, r, 0), (0, -r, 0), (0, 0, r), (0, 0, -r)]
        faces = [
            (0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4),
            (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5),
        ]
        obj = finish_mesh_obj(name, verts, faces, mat_body, location=pos, smooth=False)
        assign_uv_box(obj, "fuse_upper")
        _set_dm_props(obj)
        return obj

    blk_text = STOCK_UNIT.read_text(encoding="utf-8")
    dm_block = blk_text[blk_text.index("DamageParts"):]
    dm_block = dm_block[: dm_block.index("DamageEffects")]
    dm_names = sorted(set(re.findall(r"([a-z0-9_]+_dm)", dm_block)))

    def dm_box_spec(name: str):
        if name.startswith("cannon"):
            return ((4.4, -0.95, 0.15), (1.8, 0.30, 0.30))
        if name.startswith(("pilot", "cockpit_control", "cover")):
            return ((4.8, 0.0, 0.95), (1.8, 0.85, 0.85))
        if name.startswith("radar"):
            return ((9.6, 0.0, 0.05), (2.2, 0.85, 0.70))
        if name.startswith("electronic"):
            return ((7.2, 0.0, 0.15), (1.4, 1.0, 0.65))
        if name.startswith(("engine", "oil")):
            side = 1.0 if name.endswith("1_dm") else -1.0
            return ((-6.6, side * 0.76, -0.14), (4.2, 1.05, 1.05))
        if name.startswith(("elevator", "tail", "fin", "rudder")):
            side = -1.0 if name.endswith(("1_dm", "2_dm", "r_dm")) else 1.0
            if name in ("tail_dm", "tailcontrol_dm"):
                return ((-8.2, 0.0, 0.10), (3.6, 2.8, 1.0))
            return ((-7.8, side * 1.90, 1.65), (3.0, 0.9, 2.8))
        if name.startswith(("wing", "spar", "flaperon")):
            side = -1.0 if ("_r" in name) else 1.0
            if "wing2" in name or "spar2" in name:
                return ((2.3, side * 6.8, -0.08), (2.2, 3.0, 0.30))
            if "wing1" in name or "spar1" in name:
                return ((0.6, side * 4.5, -0.02), (3.0, 2.5, 0.35))
            return ((-1.4, side * 2.4, 0.02), (4.0, 1.8, 0.40))
        if name.startswith("gear_c"):
            return ((5.65, 0.0, -1.40), (0.65, 0.55, 1.70))
        if name.startswith("gear_l"):
            return ((-0.85, 2.15, -1.35), (0.85, 0.55, 1.80))
        if name.startswith("gear_r"):
            return ((-0.85, -2.15, -1.35), (0.85, 0.55, 1.80))
        if name.startswith("tank"):
            return ((-1.2, 0.0, 0.05), (4.8, 2.2, 0.9))
        return ((0.5, 0.0, 0.05), (6.5, 2.4, 1.2))

    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for name in dm_names:
        pos, dims = dm_box_spec(name)
        dm_box(name, pos, dims)

    clips = [
        ("_ClipCGear",      (5.65,  0.00, -2.25)),
        ("_ClipLGear",      (-0.85,  2.15, -2.25)),
        ("_ClipRGear",      (-0.85, -2.15, -2.25)),
        ("_Clip",           (0.00,  0.00, -0.68)),
        ("_Clip00",         (11.35, 0.00,  0.02)),
        ("_Clip01",         (4.50,  0.00, -0.64)),
        ("_Clip02",         (-5.20, 0.00, -0.58)),
        ("_Clip03",         (4.95,  0.00,  1.49)),
        ("_Clip_wing_l_00", (2.60,  8.35, -0.11)),
        ("_Clip_wing_r_00", (2.60, -8.35, -0.11)),
        ("_Clip_tail_00",   (-8.60,  2.38,  3.52)),
        ("_Clip_tail_01",   (-8.60, -2.38,  3.52)),
        ("_Clip_tail_02",   (-11.15, 1.44, -0.02)),
    ]
    for cname, cpos in clips:
        clip_octa(cname, cpos, r=0.15)

    bpy.context.view_layer.update()
    dm_path = EXPORT_DIR / f"{RES_NAME}_dm.dag"
    bpy.ops.export_scene.dag(filepath=str(dm_path))
    print("EXPORTED_DM", dm_path.name, dm_path.stat().st_size, "dm_parts", len(dm_names), "clips", len(clips))


if __name__ == "__main__":
    build()
