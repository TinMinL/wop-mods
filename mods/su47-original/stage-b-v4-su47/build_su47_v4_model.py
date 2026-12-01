"""Stage B v4.0: True-Proportion S-37 / Su-47 Berkut Builder + Detailed 1st-Person Cockpit + Full Animated Skeleton + DM.

Fixes ALL v0.3.0 live-test defects:
  1. Skeleton Export Fix (`animated_node:b = True` on EVERY visual mesh):
     - v0.3.0 exported ZERO dagorprops -> daBuild stripped all 68 bones down to 1 Root bone.
     - v4.0 writes `obj.dagorprops["animated_node:b"] = True` in `finish_mesh_obj()` so every
       exterior & cockpit mesh is preserved in `su47_orig_skeleton` and `su47_orig_cockpit_skeleton`.
  2. True S-37 Proportions (calibrated to su_47 56 _Clip* contour points & 110 bones):
     - Total length ~22.0 m (+15.15 m drooped swan-neck nose to -6.85 m port long boom, +16.05 m pitot).
     - Lower chin (-1.25 m) + swan-neck drooped radome (-0.99 m tip).
     - Flush low-slung canopy (`X=11.18..7.68 m`, apex `Z=+1.11 m`), lower skirt & sill rails
       embedded cleanly into fuselage coaming so zero air gap exists.
     - Swept canards (`elevon2_l/r`) -> wide blended-wing-body strake (`Y=±3.50 m`) ->
       cranked thin outer forward-swept wings (`Y=±3.58..±8.32 m`).
     - Prominent twin titanium engine nacelles (`Y=±0.72 m, Z=-0.07 m`) with deep center valley
       and exposed 16-petal fluted convergent-divergent nozzles + `jet_flame`/`jet_flame1`.
     - Wide-set asymmetric booms (`Y=±2.25 m`), outer tailerons (`elevon1_l/r`), and sharply swept
       17-deg outward-canted twin fins (`Z=+3.34 m`) with narrow tips & `rudder0/1`.
  3. Detailed Cockpit (`su47_orig` + dedicated `su47_orig_cockpit`):
     - `pilot1` `(9.87, 0.0, -0.11)`, `Bip01 Pelvis01` `(9.87, 0.0, +0.11)`, plus IK targets
       (`throttle_lhand_1`, `stick_rhand_1`, `pedal_lfoot_1`, `pedal_rfoot_1`).
     - Inclined K-36DM seat, charcoal glare shield, blue-grey dash, 3 tactical green MFDs,
       analog backup gauge bezel, green HUD combiner `hud_glass`, sidestick (`stick_elevator` ->
       `stick_ailerons`), twin throttle (`throttle`), pedals (`pedals1/2`), side switch consoles,
       and overhead mirrors.
  4. Suspension-Compensated Gear Hierarchy (`gear_c/l/r` -> `gear_*_oleo` -> `wheel_c/l/r`):
     - Matches `su_27sm` `SpringHeight` (`0.38 m` rear, `0.22 m` front) via `moveNode` (`~sink_wheel_*`)
       on `gear_*_oleo` and `rotateNode` on `wheel_*` (local `+Y` axle).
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
BLEND_PATH = STAGE_DIR / "su47_orig_v4.blend"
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
        proj.name = "su47_v4"
        proj.path = str(STAGE_DIR)
    prefs.project_active = "0"


def catmull_rom_resample(rows, subdivs_per_span=2):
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
        for s in range(subdivs_per_span):
            t = s / float(subdivs_per_span)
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
                if p1[d] == 0.0 and p2[d] == 0.0:
                    v = 0.0
                vals.append(v)
            out.append(tuple(vals))
    out.append(rows[-1])
    return out


def make_body_material():
    mat = bpy.data.materials.new("su47_orig_body")
    dm = mat.dagormat
    dm.shader_class = "dynamic_masked_chrome_bump"
    dm.sides = 0
    dm.textures.tex0 = str(BODY_C)
    dm.textures.tex2 = str(BODY_N)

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
    return mat


def make_glass_material(name="su47_orig_glass", tint=(0.68, 0.84, 0.94),
                        opacity=0.22, fresnel=5.0, max_ref=1.3, min_ref=0.25, alpha_prev=0.14):
    mat = bpy.data.materials.new(name)
    dm = mat.dagormat
    dm.shader_class = "dynamic_glass_chrome"
    dm.sides = 2
    dm.optional["opacity"] = opacity
    dm.optional["fresnel_power"] = fresnel
    dm.optional["max_reflect"] = max_ref
    dm.optional["min_reflect"] = min_ref

    # Construct EEVEE Next preview shader AFTER setting dm.shader_class (which resets Dagor node tree)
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
        bsdf.inputs["Specular IOR Level"].default_value = 0.85
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.85
    if "Emission Color" in bsdf.inputs and "hud" in name:
        bsdf.inputs["Emission Color"].default_value = (*tint, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 0.30
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    if hasattr(mat, "surface_render_method"):
        mat.surface_render_method = "BLENDED"
    return mat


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


def assign_uv_box(obj, box_name: str, axis_mode="xy", v_range=(0.0, 1.0), u_range=(0.0, 1.0)):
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
    u_lo, u_hi = u_range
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
            tx = u_lo + tx * (u_hi - u_lo)
            ty = v_lo + ty * (v_hi - v_lo)
            uv_layer.data[li].uv = uv.map_box(box_name, tx, ty)


def parent_to(obj, parent):
    if parent is not None and obj is not None:
        obj.parent = parent
        obj.matrix_parent_inverse = parent.matrix_world.inverted()


def finish_mesh_obj(name, verts, faces, material, location=(0, 0, 0), rot_matrix=None, smooth=True, parent=None):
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
    # CRITICAL FOR WT 2.61: Mark every mesh node as animated so daBuild keeps it in *_skeleton!
    obj.dagorprops["animated_node:b"] = True
    bpy.context.view_layer.update()
    parent_to(obj, parent)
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
                cap_start=True, cap_end=True, closed_ring=True, location=(0, 0, 0), rot_matrix=None, smooth=True, parent=None):
    verts, faces = build_loft_geometry(sections, cap_start=cap_start, cap_end=cap_end, closed_ring=closed_ring)
    obj = finish_mesh_obj(name, verts, faces, material, location=location, rot_matrix=rot_matrix, smooth=smooth, parent=parent)
    if uv_fn is not None:
        assign_uv_func(obj, uv_fn)
    elif uv_box is not None:
        assign_uv_box(obj, uv_box, axis_mode=uv_mode, v_range=uv_vrange)
    return obj


def make_closed_shell_canopy(name, canopy_specs, wall_thick, material, parent=None):
    """Build watertight 2-wall closed canopy glass with deep skirt sinking cleanly inside the sill."""
    half_pts = 21
    rings = []
    for (x, hw, z_sill, z_top) in canopy_specs:
        outer = []
        inner = []
        # Extend lower rim 4.5 cm down into the sill rail so zero gap can ever appear!
        z_base = z_sill - 0.045
        hw_ext = hw + 0.010
        h_dome = max(0.02, z_top - z_base)
        for i in range(half_pts):
            ang = math.pi * i / (half_pts - 1)
            ca, sa = math.cos(ang), math.sin(ang)
            y_out = hw_ext * ca
            z_out = z_base + h_dome * (sa ** 0.78)
            outer.append(Vector((x, y_out, z_out)))

            hw_in = max(0.008, hw_ext - wall_thick)
            h_in = max(0.01, h_dome - wall_thick)
            y_in = hw_in * ca
            z_in = (z_base + wall_thick * 0.4) + h_in * (sa ** 0.80)
            inner.append(Vector((x, y_in, z_in)))
        rings.append(outer + list(reversed(inner)))
    return create_loft(
        name, rings, material, uv_box="canopy_frame",
        cap_start=True, cap_end=True, closed_ring=True, smooth=True, parent=parent,
    )


def canopy_open_dome_arc(x, hw, z_sill, z_top, count=25):
    pts = []
    for i in range(count):
        ang = math.pi * i / (count - 1)
        pts.append(Vector((x, hw * math.cos(ang), z_sill + (z_top - z_sill) * (math.sin(ang) ** 0.78))))
    return pts


def oval_ring(x, cy, cz, ry, rz, power=2.0, count=32):
    pts = []
    for i in range(count):
        a = 2.0 * math.pi * i / count
        ca, sa = math.cos(a), math.sin(a)
        y = cy + math.copysign(abs(ca) ** (2.0 / power), ca) * ry
        z = cz + math.copysign(abs(sa) ** (2.0 / power), sa) * rz
        pts.append(Vector((x, y, z)))
    return pts


def airfoil_section_xz(y, x_le, x_te, thickness, z_mid, camber=0.0, count=32):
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
                         cockpit_cut=0.0, engine_bulge=0.0, count=56):
    half = count // 2
    pts = []
    # Engine nacelle centerlines at Y = ±0.72 m (exposed twin round humps top & bottom!)
    for i in range(half):
        u = i / float(half)
        ang = u * math.pi
        cy = -math.cos(ang)
        sy = math.sin(ang)
        y = y_chine * cy
        h_up = max(0.015, z_top - z_chine)
        z = z_chine + h_up * (sy ** (1.25 / max(0.35, top_fullness)))
        if cockpit_cut > 0.0 and abs(y) < 0.45:
            t_in = 1.0 - (abs(y) / 0.45) ** 4
            z -= cockpit_cut * t_in
        if engine_bulge > 0.0:
            eb = max(math.exp(-((y - 0.72) / 0.44) ** 2), math.exp(-((y + 0.72) / 0.44) ** 2))
            valley = math.exp(-(y / 0.28) ** 2)
            z += engine_bulge * 0.52 * eb - engine_bulge * 0.38 * valley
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
            b_l = math.exp(-((y - 0.72) / 0.44) ** 2)
            b_r = math.exp(-((y + 0.72) / 0.44) ** 2)
            z -= engine_bulge * max(b_l, b_r)
            center_groove = math.exp(-(y / 0.30) ** 2)
            z += engine_bulge * 0.48 * center_groove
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
                          uv_vrange=(0.0, 0.55), segments=18, origin=None, parent=None):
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

    if origin is not None:
        o_v = Vector(origin)
        ring0 = [v - o_v for v in ring0]
        ring1 = [v - o_v for v in ring1]
        return create_loft(name, [ring0, ring1], material, uv_box=uv_box, uv_mode="xz",
                           uv_vrange=uv_vrange, location=o_v, parent=parent)
    return create_loft(name, [ring0, ring1], material, uv_box=uv_box, uv_mode="xz",
                       uv_vrange=uv_vrange, parent=parent)


def make_dual_tone_door(name, rings, material, out_sign_y: float, parent=None):
    obj = create_loft(name, rings, material, smooth=False, parent=parent)
    mesh = obj.data
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        is_outer = (poly.normal.y * out_sign_y) > 0.25
        v_lo, v_hi = (0.65, 0.95) if is_outer else (0.05, 0.52)
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            uv_layer.data[li].uv = uv.map_box("gear_strut", (co.x * 0.3) % 1.0, v_lo + 0.5 * (v_hi - v_lo))
    return obj


def make_small_box(name, centre, size, material, uv_box="canopy_frame",
                   uv_mode="xy", uv_urange=(0.0, 1.0), uv_vrange=(0.0, 1.0), parent=None):
    sx, sy, sz = (s / 2.0 for s in size)
    verts = [
        (-sx, -sy, -sz), (sx, -sy, -sz), (sx, sy, -sz), (-sx, sy, -sz),
        (-sx, -sy, sz),  (sx, -sy, sz),  (sx, sy, sz),  (-sx, sy, sz),
    ]
    faces = [
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    obj = finish_mesh_obj(name, verts, faces, material, location=centre, smooth=False, parent=parent)
    assign_uv_box(obj, uv_box, axis_mode=uv_mode, v_range=uv_vrange, u_range=uv_urange)
    return obj


def make_node_anchor(name, pos, material, uv_box="pilot", size=0.04, parent=None):
    """Tiny visible anchor box whose node origin WT uses for attach/ikPilot/jet_flame/IK targets."""
    return make_small_box(name, pos, (size, size, size), material, uv_box=uv_box, parent=parent)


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

    for y_off in offsets:
        base_v = len(verts)
        for (py, pr, _z) in profile:
            for s in range(segments):
                a = 2.0 * math.pi * s / segments
                verts.append((pr * math.cos(a), y_off + py, pr * math.sin(a)))
        for p_idx in range(len(profile) - 1):
            zone = "hub" if (profile[p_idx][2] == "hub" and profile[p_idx + 1][2] == "hub") else "tire"
            r0 = base_v + p_idx * segments
            r1 = base_v + (p_idx + 1) * segments
            for s in range(segments):
                sn = (s + 1) % segments
                faces.append((r0 + s, r0 + sn, r1 + sn, r1 + s))
                face_zones.append(zone)

    obj = finish_mesh_obj(name, verts, faces, material, location=origin, smooth=True, parent=parent)
    mesh = obj.data
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly, zone in zip(mesh.polygons, face_zones):
        box = "wheel_hub" if zone == "hub" else "tire"
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            if zone == "hub":
                tx = 0.5 + (co.x / (2.0 * radius))
                ty = 0.5 + (co.z / (2.0 * radius))
            else:
                tx = (math.atan2(co.z, co.x) + math.pi) / (2.0 * math.pi)
                ty = 0.5 + (co.y / (2.0 * max(width, twin_offset * 2.0 + width)))
            uv_layer.data[li].uv = uv.map_box(box, tx, ty)
    return obj


def build_shared_cockpit_parts(fuse_obj, mat_body, mat_glass, mat_hud, detailed_1st_person=False):
    """Build flush low-slung canopy, glare shield, 3 MFDs, backup dials, green HUD, K-36 seat & controls."""
    # Flush S-37 canopy contour: X = 11.18 -> 7.68 m, apex Z = +1.11 m at X = 9.70
    canopy_ctrl = [
        (11.18, 0.08, 0.50, 0.58),  # windscreen toe flush on anti-glare ridge
        (10.68, 0.34, 0.45, 0.88),
        (10.22, 0.43, 0.43, 1.05),  # windscreen bow
        (9.70,  0.44, 0.44, 1.11),  # apex directly above K-36 / pilot helmet
        (8.95,  0.41, 0.49, 1.02),
        (8.25,  0.32, 0.58, 0.89),
        (7.68,  0.16, 0.70, 0.78),  # faired flush into dorsal spine
    ]
    canopy_specs = catmull_rom_resample(canopy_ctrl, 3)

    if not detailed_1st_person:
        make_closed_shell_canopy("blister1", canopy_specs, wall_thick=0.018, material=mat_glass, parent=fuse_obj)
        make_small_box("blister2", (8.10, 0.0, 0.55), (0.02, 0.02, 0.02), mat_body, "canopy_frame", parent=fuse_obj)
        make_small_box("blister3", (8.06, 0.0, 0.55), (0.02, 0.02, 0.02), mat_body, "canopy_frame", parent=fuse_obj)
    else:
        # In 1st-person cockpit scene keep lightweight glass dome for authentic cockpit reflections + framing
        make_closed_shell_canopy("blister", canopy_specs, wall_thick=0.014, material=mat_glass, parent=fuse_obj)

    # Windscreen bow frame + rear canopy arch
    bow_rings = [
        canopy_open_dome_arc(10.25, 0.442, 0.41, 1.06, count=25),
        canopy_open_dome_arc(10.14, 0.446, 0.41, 1.09, count=25),
    ]
    create_loft("canopy_bow_frame", bow_rings, mat_body, uv_box="canopy_frame",
                cap_start=False, cap_end=False, closed_ring=False, parent=fuse_obj)

    rear_arch = [
        canopy_open_dome_arc(8.32, 0.340, 0.56, 0.92, count=25),
        canopy_open_dome_arc(8.20, 0.328, 0.58, 0.90, count=25),
    ]
    create_loft("canopy_rear_frame", rear_arch, mat_body, uv_box="canopy_frame",
                cap_start=False, cap_end=False, closed_ring=False, parent=fuse_obj)

    # Substantial lower canopy sill rails bridging canopy glass cleanly into fuselage coaming (zero gap!)
    for s_n, sg in (("l", 1.0), ("r", -1.0)):
        sill_rings = []
        for (x, hw, zs, _zt) in canopy_specs:
            sy = sg * hw
            sill_rings.append([
                Vector((x, sy - sg * 0.050, zs - 0.125)),
                Vector((x, sy + sg * 0.036, zs - 0.125)),
                Vector((x, sy + sg * 0.024, zs + 0.044)),
                Vector((x, sy - sg * 0.028, zs + 0.044)),
            ])
        create_loft(f"canopy_sill_{s_n}", sill_rings, mat_body, uv_box="canopy_frame", parent=fuse_obj)

    # OLS-27 IRST optical sensor ball ahead of windscreen (starboard-offset, clear of windscreen bow)
    ols_rings = [
        oval_ring(11.56, -0.19, 0.45, 0.02, 0.02, 2.0, count=18),
        oval_ring(11.44, -0.19, 0.51, 0.078, 0.078, 2.0, count=18),
        oval_ring(11.26, -0.19, 0.53, 0.084, 0.084, 2.0, count=18),
        oval_ring(11.08, -0.19, 0.52, 0.068, 0.066, 2.0, count=18),
    ]
    create_loft("ols_irst", ols_rings, mat_body, uv_box="canopy_frame", parent=fuse_obj)

    # Sloped Sukhoi blue-grey dashboard + matte charcoal anti-glare coaming (X=10.95..10.33, top Z=0.61)
    dash_rings = [
        [Vector((10.96, -0.35, 0.08)), Vector((10.96, 0.35, 0.08)), Vector((10.96, 0.30, 0.56)), Vector((10.96, -0.30, 0.56))],
        [Vector((10.44, -0.38, 0.06)), Vector((10.44, 0.38, 0.06)), Vector((10.44, 0.34, 0.58)), Vector((10.44, -0.34, 0.58))],
        [Vector((10.33, -0.36, 0.34)), Vector((10.33, 0.36, 0.34)), Vector((10.33, 0.33, 0.62)), Vector((10.33, -0.33, 0.62))],
    ]
    create_loft("cockpit_dash", dash_rings, mat_body, uv_box="cockpit", uv_mode="xz",
                uv_vrange=(0.52, 0.96), smooth=False, parent=fuse_obj)

    # HUD projector housing + tilted posts + glowing translucent green combiner (X=10.52..10.38, Z=0.64..0.88)
    hud_base_r = [
        [Vector((10.64, -0.15, 0.59)), Vector((10.64, 0.15, 0.59)), Vector((10.64, 0.15, 0.64)), Vector((10.64, -0.15, 0.64))],
        [Vector((10.37, -0.15, 0.59)), Vector((10.37, 0.15, 0.59)), Vector((10.37, 0.15, 0.64)), Vector((10.37, -0.15, 0.64))],
    ]
    create_loft("hud_frame", hud_base_r, mat_body, uv_box="canopy_frame", smooth=False, parent=fuse_obj)
    for sg_h, nm_h in ((1.0, "l"), (-1.0, "r")):
        make_cylinder_between(
            f"hud_post_{nm_h}", Vector((10.55, sg_h * 0.135, 0.62)), Vector((10.38, sg_h * 0.135, 0.87)),
            0.011, 0.009, mat_body, "canopy_frame", segments=10, parent=fuse_obj,
        )

    hud_rings = [
        [Vector((10.535, -0.125, 0.625)), Vector((10.535, 0.125, 0.625)),
         Vector((10.385,  0.125, 0.870)), Vector((10.385, -0.125, 0.870))],
        [Vector((10.527, -0.125, 0.625)), Vector((10.527, 0.125, 0.625)),
         Vector((10.377,  0.125, 0.870)), Vector((10.377, -0.125, 0.870))],
    ]
    create_loft("hud_glass", hud_rings, mat_hud, uv_box="canopy_frame", smooth=False, parent=fuse_obj)

    # Twin recessed MFD screens on outer visible cockpit + center MFD & analog dials on 1st-person
    mfd_slots = [
        ("mfd_l",  0.22, (0.025, 0.275), (0.045, 0.455)),
        ("mfd_c",  0.00, (0.305, 0.555), (0.045, 0.455)),
        ("mfd_r", -0.22, (0.585, 0.835), (0.045, 0.455)),
    ]
    for mfd_n, ym, ur, vr in mfd_slots:
        make_small_box(
            mfd_n, (10.31, ym, 0.48), (0.03, 0.18, 0.18), mat_body,
            uv_box="cockpit", uv_mode="yz", uv_urange=ur, uv_vrange=vr,
            parent=fuse_obj,
        )

    # Reclined Zvezda K-36DM ejection seat (seat pan, contoured backrest, headrest bolsters)
    seat_rings = [
        [Vector((10.04, -0.22, -0.14)), Vector((10.04, 0.22, -0.14)), Vector((9.76, 0.22, -0.14)), Vector((9.76, -0.22, -0.14))],
        [Vector((9.84,  -0.23,  0.12)), Vector((9.84,  0.23,  0.12)), Vector((9.64, 0.23,  0.12)), Vector((9.64, -0.23,  0.12))],
        [Vector((9.74,  -0.22,  0.54)), Vector((9.74,  0.22,  0.54)), Vector((9.56, 0.22,  0.54)), Vector((9.56, -0.22,  0.54))],
        [Vector((9.65,  -0.15,  0.88)), Vector((9.65,  0.15,  0.88)), Vector((9.50, 0.15,  0.88)), Vector((9.50, -0.15,  0.88))],
    ]
    create_loft("seat_k36", seat_rings, mat_body, uv_box="cockpit", uv_mode="xz",
                uv_vrange=(0.55, 0.96), smooth=False, parent=fuse_obj)

    # Backup analog dial cluster & annunciator plate (right-lower panel)
    if detailed_1st_person:
        make_small_box(
            "backup_dials", (10.31, -0.34, 0.34), (0.03, 0.09, 0.17), mat_body,
            uv_box="cockpit", uv_mode="yz", uv_urange=(0.855, 0.985), uv_vrange=(0.045, 0.455),
            parent=fuse_obj,
        )

        # Side switch consoles along left and right cockpit walls
        for cs_n, sg_c in (("l", 1.0), ("r", -1.0)):
            con_r = [
                [Vector((10.80, sg_c * 0.26, -0.10)), Vector((10.80, sg_c * 0.43, -0.10)),
                 Vector((10.80, sg_c * 0.42,  0.26)), Vector((10.80, sg_c * 0.26,  0.26))],
                [Vector((9.35,  sg_c * 0.26, -0.10)), Vector((9.35,  sg_c * 0.44, -0.10)),
                 Vector((9.35,  sg_c * 0.43,  0.30)), Vector((9.35,  sg_c * 0.26,  0.30))],
            ]
            create_loft(f"cockpit_console_{cs_n}", con_r, mat_body, uv_box="cockpit", uv_mode="xz",
                        uv_vrange=(0.52, 0.72), smooth=False, parent=fuse_obj)

        # Articulated right-hand sidestick (`stick_elevator` -> `stick_ailerons`) pivoted at (10.02, -0.34, 0.17)
        stick_base = make_node_anchor("stick_elevator", (10.02, -0.34, 0.17), mat_body, "canopy_frame", size=0.05, parent=fuse_obj)
        make_cylinder_between(
            "stick_ailerons", Vector((10.02, -0.34, 0.17)), Vector((9.96, -0.35, 0.37)),
            0.022, 0.028, mat_body, "canopy_frame", segments=12,
            origin=(10.02, -0.34, 0.17), parent=stick_base,
        )

        # Left-hand twin throttle quadrant pivoted at (10.06, +0.44, 0.29)
        make_cylinder_between(
            "throttle", Vector((10.06, 0.44, 0.25)), Vector((9.92, 0.36, 0.33)),
            0.030, 0.026, mat_body, "canopy_frame", segments=10,
            origin=(10.06, 0.44, 0.29), parent=fuse_obj,
        )

        # Rudder pedals
        make_small_box("pedals1", (10.37, -0.19, 0.04), (0.04, 0.11, 0.12), mat_body, "canopy_frame", parent=fuse_obj)
        make_small_box("pedals2", (10.45,  0.19, 0.07), (0.04, 0.11, 0.12), mat_body, "canopy_frame", parent=fuse_obj)

        # Overhead canopy mirrors attached squarely to windscreen bow (`mirror_c`, `mirror_l`, `mirror_r`)
        for m_nm, mx, my, mz in (
            ("mirror_c", 10.20,  0.00, 1.03),
            ("mirror_l", 10.21,  0.32, 0.85),
            ("mirror_r", 10.21, -0.32, 0.85),
        ):
            make_small_box(m_nm, (mx, my, mz), (0.025, 0.09, 0.036), mat_body, "canopy_frame", parent=fuse_obj)

        # 1st-person pilot & IK anchor bones
        make_node_anchor("pilot1", (9.87, 0.0, -0.11), mat_body, "pilot", size=0.05, parent=fuse_obj)
        make_node_anchor("Bip01 Pelvis01", (9.87, 0.0, 0.11), mat_body, "pilot", size=0.05, parent=fuse_obj)
        make_node_anchor("throttle_lhand_1", (9.91, 0.36, 0.31), mat_body, "pilot", size=0.02, parent=fuse_obj)
        make_node_anchor("stick_rhand_1", (9.96, -0.37, 0.34), mat_body, "pilot", size=0.02, parent=fuse_obj)
        make_node_anchor("pedal_lfoot_1", (10.35, 0.17, 0.21), mat_body, "pilot", size=0.02, parent=fuse_obj)
        make_node_anchor("pedal_rfoot_1", (10.26, -0.17, 0.18), mat_body, "pilot", size=0.02, parent=fuse_obj)


# =============================================================================
# MAIN V4.0 ASSEMBLY (EXTERIOR 4 LODS + 1ST-PERSON COCKPIT + DM)
# =============================================================================

def build():
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    clear_scene()
    ensure_dag4blend_project()

    mat_body = make_body_material()
    mat_glass = make_glass_material("su47_orig_glass", tint=(0.68, 0.82, 0.92),
                                    opacity=0.22, fresnel=5.0, max_ref=1.3, min_ref=0.25, alpha_prev=0.14)
    mat_hud = make_glass_material("su47_orig_hud", tint=(0.14, 0.94, 0.45),
                                  opacity=0.35, fresnel=4.0, max_ref=1.4, min_ref=0.35, alpha_prev=0.28)

    # -------------------------------------------------------------------------
    # 1. TRUE S-37 SWAN-NECK DROOPED FUSELAGE + BWB CENTER STRAKE (`fuse` ROOT)
    # -------------------------------------------------------------------------
    # (x, y_chine, z_chine, z_top, z_bot, top_full, bot_full, cockpit_cut, engine_bulge)
    fuse_ctrl = [
        (15.15, 0.018, -0.99, -0.96, -1.02, 0.72, 0.72, 0.00, 0.00),  # swan-neck radome needle tip!
        (14.40, 0.18,  -0.90, -0.68, -1.10, 0.72, 0.74, 0.00, 0.00),
        (13.50, 0.40,  -0.78, -0.25, -1.25, 0.72, 0.78, 0.00, 0.00),  # lower chin (_Clip04)
        (12.20, 0.62,  -0.58,  0.18, -1.18, 0.70, 0.80, 0.00, 0.00),  # radome split
        (11.20, 0.78,  -0.40,  0.54, -1.10, 0.68, 0.82, 0.12, 0.00),  # windscreen toe (_Clip03)
        (10.45, 0.92,  -0.32,  0.60, -1.04, 0.64, 0.84, 0.56, 0.00),  # cockpit dash
        (9.70,  1.06,  -0.28,  0.62, -0.98, 0.62, 0.85, 0.74, 0.00),  # pilot K-36 tub
        (8.70,  1.22,  -0.26,  0.68, -0.92, 0.62, 0.86, 0.58, 0.00),  # cockpit aft
        (7.70,  1.38,  -0.26,  0.76, -0.90, 0.66, 0.86, 0.14, 0.00),  # canopy tail spine (_Clip06)
        (6.40,  1.66,  -0.26,  0.75, -0.90, 0.66, 0.88, 0.00, 0.00),  # forward LERX
        (5.30,  1.86,  -0.26,  0.74, -0.90, 0.66, 0.88, 0.00, 0.00),  # canard root LERX
        (4.00,  2.12,  -0.24,  0.72, -0.92, 0.64, 0.88, 0.00, 0.04),  # clean waist between canard & strake
        (2.65,  2.65,  -0.16,  0.70, -0.94, 0.62, 0.88, 0.00, 0.12),  # BWB shoulder
        (1.55,  3.48,  -0.04,  0.68, -0.95, 0.56, 0.86, 0.00, 0.22),  # wide BWB strake!
        (0.00,  3.52,   0.00,  0.66, -0.95, 0.54, 0.84, 0.00, 0.30),  # BWB mid
        (-1.40, 3.46,   0.02,  0.62, -0.92, 0.56, 0.82, 0.00, 0.36),  # BWB aft join to outer wing & booms
        (-2.55, 2.15,   0.02,  0.48, -0.80, 0.62, 0.80, 0.00, 0.36),  # narrows cleanly around twin nacelles
        (-3.80, 1.40,   0.00,  0.34, -0.58, 0.68, 0.78, 0.00, 0.24),  # deep valley between nacelles
        (-4.85, 0.64,   0.02,  0.22, -0.34, 0.70, 0.74, 0.00, 0.00),  # center beavertail
        (-5.65, 0.14,   0.12,  0.22, -0.18, 0.72, 0.72, 0.00, 0.00),  # beavertail tip (_Clip34)
    ]
    fuse_stations = catmull_rom_resample(fuse_ctrl, subdivs_per_span=2)
    fuse_rings = [chined_fuselage_ring(*st, count=56) for st in fuse_stations]
    fuse_obj = create_loft(
        "fuse",
        fuse_rings,
        mat_body,
        uv_fn=lambda wp, wn: uv.uv_fuselage(wp.x, wp.y, wp.z, wn.z),
    )

    make_cylinder_between("pitot", Vector((15.10, 0.0, -0.99)), Vector((16.05, 0.0, -0.99)), 0.026, 0.006,
                          mat_body, "gear_chrome", uv_vrange=(0.0, 1.0), segments=12, parent=fuse_obj)

    ab_sections = [
        [Vector((6.10, -0.35, 0.72)), Vector((6.10, 0.35, 0.72)), Vector((6.10, 0.32, 0.755)), Vector((6.10, -0.32, 0.755))],
        [Vector((4.65, -0.38, 0.69)), Vector((4.65, 0.38, 0.69)), Vector((4.65, 0.35, 0.735)), Vector((4.65, -0.35, 0.735))],
        [Vector((3.20, -0.35, 0.67)), Vector((3.20, 0.35, 0.67)), Vector((3.20, 0.32, 0.705)), Vector((3.20, -0.32, 0.705))],
    ]
    create_loft("airbrake_l", ab_sections, mat_body, uv_fn=lambda wp, wn: uv.uv_fuselage(wp.x, wp.y, wp.z, 1.0),
                smooth=False, parent=fuse_obj)

    # -------------------------------------------------------------------------
    # 2. SEMI-CIRCULAR SIDE INTAKES TUCKED UNDER LERX (`X = 7.45 -> -0.80`)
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
            (6.00, 0.90, 0.38, -0.60, 0.88, 0.00),
            (6.95, 0.88, 0.48, -0.58, 0.90, 0.14),
            (7.35, 0.85, 0.54, -0.56, 0.92, 0.24),
            (7.42, 0.82, 0.59, -0.56, 0.94, 0.25),
            (6.30, 0.78, 0.64, -0.56, 0.94, 0.10),
            (4.30, 0.72, 0.66, -0.54, 0.92, 0.00),
            (2.00, 0.64, 0.67, -0.48, 0.90, 0.00),
            (-0.20, 0.52, 0.64, -0.36, 0.88, 0.00),
            (-1.60, 0.36, 0.58, -0.22, 0.86, 0.00),
        ]
        in_rings = [d_intake_ring(a, b, c, d, e, sign, f, count=32) for (a, b, c, d, e, f) in in_ctrl]
        create_loft(
            f"intake_{side_name}",
            in_rings,
            mat_body,
            uv_fn=lambda wp, wn, il=is_left: uv.uv_intake(wp.x, wp.z, il),
            parent=fuse_obj,
        )
        sp_y0, sp_y1 = sign * 0.78, sign * 0.83
        sp_rings = [
            [Vector((7.72, sp_y0, -0.22)), Vector((7.72, sp_y1, -0.22)), Vector((7.72, sp_y1, -1.02)), Vector((7.72, sp_y0, -1.02))],
            [Vector((6.10, sp_y0, -0.20)), Vector((6.10, sp_y1, -0.20)), Vector((6.10, sp_y1, -1.04)), Vector((6.10, sp_y0, -1.04))],
        ]
        create_loft(f"intake_splitter_{side_name}", sp_rings, mat_body, uv_box="canopy_frame", smooth=False, parent=fuse_obj)

    # -------------------------------------------------------------------------
    # 3. WIDE-SET ASYMMETRIC TWIN TAIL BOOMS (`Y=±2.25 m`, `boom_l` -6.85 vs `boom_r` -6.15)
    # -------------------------------------------------------------------------
    boom_l_ctrl = [
        (-1.10, 2.24, 0.06, 0.52, 0.44, 2.4),
        (-2.50, 2.26, 0.06, 0.44, 0.38, 2.4),
        (-4.00, 2.28, 0.05, 0.36, 0.30, 2.5),
        (-5.25, 2.28, 0.04, 0.28, 0.22, 2.6),
        (-6.20, 2.28, 0.03, 0.20, 0.14, 2.8),
        (-6.85, 2.28, 0.02, 0.05, 0.04, 2.4),
    ]
    create_loft(
        "boom_l",
        [oval_ring(*s, count=32) for s in catmull_rom_resample(boom_l_ctrl, 2)],
        mat_body,
        uv_fn=lambda wp, wn: uv.uv_boom(wp.x, wp.z, True),
        parent=fuse_obj,
    )

    boom_r_ctrl = [
        (-1.10, -2.24, 0.06, 0.52, 0.44, 2.4),
        (-2.50, -2.26, 0.06, 0.44, 0.38, 2.2),
        (-3.95, -2.28, 0.05, 0.36, 0.30, 2.1),
        (-5.10, -2.28, 0.04, 0.27, 0.22, 2.0),
        (-5.80, -2.28, 0.03, 0.18, 0.16, 2.0),
        (-6.15, -2.28, 0.02, 0.06, 0.06, 2.0),
    ]
    create_loft(
        "boom_r",
        [oval_ring(*s, count=32) for s in catmull_rom_resample(boom_r_ctrl, 2)],
        mat_body,
        uv_fn=lambda wp, wn: uv.uv_boom(wp.x, wp.z, False),
        parent=fuse_obj,
    )

    # -------------------------------------------------------------------------
    # 4. PROMINENT TWIN ENGINE NACELLES & EXPOSED 16-PETAL NOZZLES (`Y=±0.72, Z=-0.07`)
    # -------------------------------------------------------------------------
    for idx, y_eng in ((1, 0.72), (2, -0.72)):
        # Cylindrical titanium nacelles + fluted 16-petal exhaust nozzles ending cleanly at X = -4.72 m!
        # UVs use cyl_x where X=-4.72 is tx=0 -> inner soot/turbine uses tx=0..0.10 and outer petals use tx=0.14..1.00!
        eng_rings = [
            oval_ring(-0.60, y_eng, -0.07, 0.58, 0.54, 2.1, count=48),
            oval_ring(-1.60, y_eng, -0.07, 0.57, 0.54, 2.0, count=48),
            oval_ring(-2.65, y_eng, -0.07, 0.55, 0.53, 2.0, count=48),
            oval_ring(-3.45, y_eng, -0.07, 0.54, 0.53, 2.0, count=48),
            oval_ring(-3.75, y_eng, -0.07, 0.52, 0.52, 2.0, count=48),  # nozzle hinge ring
            oval_ring(-4.10, y_eng, -0.07, 0.50, 0.50, 2.0, count=48),  # divergent petal mid
            oval_ring(-4.42, y_eng, -0.07, 0.47, 0.47, 2.0, count=48),  # petal taper
            oval_ring(-4.72, y_eng, -0.07, 0.43, 0.43, 2.0, count=48),  # exposed exhaust lip!
            oval_ring(-4.70, y_eng, -0.07, 0.39, 0.39, 2.0, count=48),  # inner lip
            oval_ring(-3.70, y_eng, -0.07, 0.41, 0.41, 2.0, count=48),  # deep afterburner liner
            oval_ring(-3.60, y_eng, -0.07, 0.16, 0.16, 2.0, count=48),  # turbine cone base
            oval_ring(-4.05, y_eng, -0.07, 0.03, 0.03, 2.0, count=48),  # turbine center bullet!
        ]
        # Fluted external 16-petal ribs on rings 5..7
        for ri in (5, 6, 7):
            for vi, v in enumerate(eng_rings[ri]):
                if vi % 3 == 0:
                    d = Vector((0.0, v.y - y_eng, v.z + 0.07))
                    eng_rings[ri][vi] = v + d.normalized() * 0.025
        create_loft(f"engine{idx}_dm", eng_rings, mat_body, uv_box="nozzle", uv_mode="cyl_x", parent=fuse_obj)

    make_node_anchor("jet_flame",  (-4.72, -0.72, -0.07), mat_body, "nozzle", size=0.04, parent=fuse_obj)
    make_node_anchor("jet_flame1", (-4.72,  0.72, -0.07), mat_body, "nozzle", size=0.04, parent=fuse_obj)

    # -------------------------------------------------------------------------
    # 5. CRANKED OUTER FORWARD-SWEPT MAIN WINGS (`Y=±3.10 -> ±8.32 m`)
    # -------------------------------------------------------------------------
    # Matches su_47 _Clip_wing contour: inner root Y=3.10 joins BWB strake (+1.60..-1.80),
    # cranked at Y=3.58 (+1.83..-1.98), out to tip Y=8.32 (+3.32..+1.32)!
    wing_ctrl = [
        (3.05,  1.58, -1.78, 0.24,  0.02, 0.018),
        (3.60,  1.83, -1.98, 0.21,  0.02, 0.016),
        (4.60,  2.16, -1.18, 0.18,  0.01, 0.014),
        (5.55,  2.54, -0.46, 0.15,  0.01, 0.012),
        (6.75,  2.88,  0.34, 0.12,  0.01, 0.010),
        (7.80,  3.18,  1.00, 0.10,  0.01, 0.008),
        (8.32,  3.32,  1.32, 0.08,  0.01, 0.006),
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
                    uv_fn=lambda wp, wn, il=is_left: uv.uv_wing(wp.x, wp.y, wn.z, il), parent=fuse_obj)

        tip_y = sign * 8.33
        tip_rings = [
            oval_ring(3.48, tip_y, 0.01, 0.015, 0.015, 2.0, count=20),
            oval_ring(3.15, tip_y, 0.01, 0.068, 0.052, 2.2, count=20),
            oval_ring(2.35, tip_y, 0.01, 0.072, 0.054, 2.2, count=20),
            oval_ring(1.55, tip_y, 0.01, 0.058, 0.044, 2.2, count=20),
            oval_ring(1.18, tip_y, 0.01, 0.015, 0.015, 2.0, count=20),
        ]
        create_loft(f"wingtip_pod_{side_name}", tip_rings, mat_body,
                    uv_fn=lambda wp, wn, il=is_left: uv.uv_wing(wp.x, wp.y, 1.0, il), parent=fuse_obj)

        # Outboard Aileron (`aileron_l/r`) — ALL wing/tail hinges have local `+Y` pointing LEFT (port-ward)!
        p_in = Vector((0.35, sign * 5.65, 0.02))
        p_out = Vector((1.88, sign * 8.05, 0.01))
        hinge_mid = (p_in + p_out) * 0.5
        hinge_dir = (p_out - p_in) if is_left else (p_in - p_out)  # port-ward (+Y) on BOTH sides!
        rot_ail = make_hinged_rot_matrix(hinge_dir, Vector((0, 0, 1)))
        rot_ail_inv = rot_ail.inverted()
        ail_rings_w = [
            airfoil_section_xz(sign * 5.65, 0.45, -0.35, 0.095, 0.02, 0.0, count=24),
            airfoil_section_xz(sign * 6.85, 1.22,  0.48, 0.080, 0.015, 0.0, count=24),
            airfoil_section_xz(sign * 8.05, 1.98,  1.30, 0.065, 0.01, 0.0, count=24),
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
            parent=fuse_obj,
        )

        # Inboard Flap (`flap_l/r`) — local `+Y` port-ward (`su_47` matches `kMul = -1.0`!)
        fp_in = Vector((-1.65, sign * 3.15, 0.02))
        fp_out = Vector((0.25, sign * 5.55, 0.02))
        f_mid = (fp_in + fp_out) * 0.5
        f_dir = (fp_out - fp_in) if is_left else (fp_in - fp_out)
        rot_flp = make_hinged_rot_matrix(f_dir, Vector((0, 0, 1)))
        rot_flp_inv = rot_flp.inverted()
        flp_rings_w = [
            airfoil_section_xz(sign * 3.15, -1.45, -2.18, 0.14, 0.02, 0.0, count=24),
            airfoil_section_xz(sign * 4.35, -0.52, -1.25, 0.12, 0.02, 0.0, count=24),
            airfoil_section_xz(sign * 5.55,  0.40, -0.35, 0.10, 0.02, 0.0, count=24),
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
            parent=fuse_obj,
        )

    # -------------------------------------------------------------------------
    # 6. CANARDS (`elevon2_l/r` @ X=5.11) + OUTER TAILERONS (`elevon1_l/r` @ X=-5.16)
    # -------------------------------------------------------------------------
    for side_name, sign in (("l", 1.0), ("r", -1.0)):
        is_left = sign > 0
        # Swept-back canard (`elevon2_l/r`) mounted on sweeping LERX shoulder
        c_piv = Vector((5.11, sign * 1.87, 0.05))
        c_rot = make_hinged_rot_matrix(Vector((0.0, 1.0, 0.0)), Vector((0.0, 0.0, 1.0)))
        c_rot_inv = c_rot.inverted()
        c_ctrl = [
            (1.82, 5.85, 4.10, 0.12, 0.04),
            (2.75, 5.15, 3.98, 0.09, 0.04),
            (3.65, 4.74, 3.90, 0.05, 0.03),
        ]
        c_rings_w = [airfoil_section_xz(sign * a, b, c, d, e, 0.0, count=28)
                     for (a, b, c, d, e) in catmull_rom_resample(c_ctrl, 2)]
        if not is_left:
            c_rings_w = list(reversed(c_rings_w))
        create_loft(
            f"elevon2_{side_name}",
            [world_ring_to_local(r, c_piv, c_rot_inv) for r in c_rings_w],
            mat_body,
            uv_fn=lambda wp, wn, il=is_left: uv.uv_canard(wp.x, wp.y, il),
            location=c_piv,
            rot_matrix=c_rot,
            parent=fuse_obj,
        )

        # Aft outer tailerons (`elevon1_l/r` outboard of wide-set booms at Y=±2.59 -> ±3.90)
        el_piv = Vector((-5.16, sign * 2.59, 0.14))
        el_rot = make_hinged_rot_matrix(Vector((0.0, 1.0, 0.0)), Vector((0.0, 0.0, 1.0)))
        el_rot_inv = el_rot.inverted()
        el_ctrl = [
            (2.48, -4.85, -6.58, 0.11, 0.14),
            (3.18, -5.42, -6.68, 0.08, 0.10),
            (3.90, -5.93, -6.76, 0.05, 0.03),
        ]
        el_rings_w = [airfoil_section_xz(sign * a, b, c, d, e, 0.0, count=28)
                      for (a, b, c, d, e) in catmull_rom_resample(el_ctrl, 2)]
        if not is_left:
            el_rings_w = list(reversed(el_rings_w))
        create_loft(
            f"elevon1_{side_name}",
            [world_ring_to_local(r, el_piv, el_rot_inv) for r in el_rings_w],
            mat_body,
            uv_fn=lambda wp, wn, il=is_left: uv.uv_taileron(wp.x, wp.y, il),
            location=el_piv,
            rot_matrix=el_rot,
            parent=fuse_obj,
        )

    # -------------------------------------------------------------------------
    # 7. SHARPLY SWEPT 17 deg CANTED TWIN VERTICAL FINS & RUDDERS (atop booms Y=±2.28 -> ±3.10, Z=3.34)
    # -------------------------------------------------------------------------
    cant_tan = math.tan(math.radians(17.0))

    def fin_airfoil_ring(z, x_le, x_te, thick, y_base, sign, count=32):
        y_c = sign * (y_base + (z - 0.35) * cant_tan)
        chord = max(0.05, x_le - x_te)
        half = count // 2
        ny = math.cos(math.radians(17.0))
        nz = -sign * math.sin(math.radians(17.0))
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

    # Matches real S-37 _Clip20/22/24/26 fin silhouette (wide chord root, narrow 0.69 m tip at Z=3.34!)
    fin_ctrl = [
        (0.35, -1.40, -5.25, 0.22),
        (1.05, -2.25, -5.25, 0.18),
        (1.90, -3.15, -5.26, 0.14),
        (2.70, -3.95, -5.26, 0.10),
        (3.15, -4.40, -5.27, 0.075),
        (3.34, -4.58, -5.27, 0.055),
    ]
    fin_specs = catmull_rom_resample(fin_ctrl, 2)

    for idx, (side_name, sign) in enumerate((("l", 1.0), ("r", -1.0))):
        is_left = sign > 0
        f_rings = [fin_airfoil_ring(z, x_le, x_te, th, 2.24, sign, count=32) for (z, x_le, x_te, th) in fin_specs]
        create_loft(f"fin_{side_name}", f_rings, mat_body,
                    uv_fn=lambda wp, wn, il=is_left: uv.uv_fin(wp.x, wp.z, il), parent=fuse_obj)

        r_bot = Vector((-4.12, sign * (2.24 + (0.62 - 0.35) * cant_tan), 0.62))
        r_top = Vector((-4.42, sign * (2.24 + (2.92 - 0.35) * cant_tan), 2.92))
        r_mid = (r_bot + r_top) * 0.5
        r_rot = make_hinged_rot_matrix((r_top - r_bot).normalized(), Vector((0.0, 1.0, 0.0)))
        r_rot_inv = r_rot.inverted()
        rud_rings_w = [
            fin_airfoil_ring(0.62, -4.08, -5.24, 0.10, 2.24, sign, count=20),
            fin_airfoil_ring(1.77, -4.22, -5.26, 0.08, 2.24, sign, count=20),
            fin_airfoil_ring(2.92, -4.38, -5.27, 0.06, 2.24, sign, count=20),
        ]
        create_loft(
            f"rudder{idx}",
            [world_ring_to_local(r, r_mid, r_rot_inv) for r in rud_rings_w],
            mat_body,
            uv_fn=lambda wp, wn, il=is_left: uv.uv_fin(wp.x, wp.z, il),
            location=r_mid,
            rot_matrix=r_rot,
            parent=fuse_obj,
        )

        # Ventral fins under wide booms
        v_rings = [
            fin_airfoil_ring(-0.22, -2.55, -5.15, 0.075, 2.18, sign, count=16),
            fin_airfoil_ring(-0.56, -3.15, -5.05, 0.055, 2.26, sign, count=16),
            fin_airfoil_ring(-0.82, -3.65, -4.92, 0.040, 2.34, sign, count=16),
        ]
        create_loft(f"ventral_{side_name}", v_rings, mat_body, uv_box="ventral", uv_mode="xz", parent=fuse_obj)

    # -------------------------------------------------------------------------
    # 8. EXTERIOR COCKPIT + `pilot1` & `Bip01 Pelvis01` + VISIBLE HUD
    # -------------------------------------------------------------------------
    build_shared_cockpit_parts(fuse_obj, mat_body, mat_glass, mat_hud, detailed_1st_person=False)

    # `pilot1` anchor (for attach) & `Bip01 Pelvis01` (for ikPilot)
    make_node_anchor("pilot1", (9.87, 0.0, -0.11), mat_body, "pilot", size=0.06, parent=fuse_obj)
    make_node_anchor("Bip01 Pelvis01", (9.87, 0.0, 0.11), mat_body, "pilot", size=0.04, parent=fuse_obj)

    # -------------------------------------------------------------------------
    # 9. TELESCOPING TRICYCLE LANDING GEAR (`gear_c/l/r` -> `gear_*_oleo` -> `wheel_c/l/r`)
    # -------------------------------------------------------------------------
    # Nose gear ground contact `_ClipCGear = (9.02, 0.0, -2.98)` -> wheel_c radius 0.31 at Z = -2.67
    gear_c = make_cylinder_between(
        "gear_c", Vector((9.02, 0.0, -1.06)), Vector((9.02, 0.0, -2.12)),
        0.095, 0.082, mat_body, "gear_strut", parent=fuse_obj,
    )
    make_cylinder_between("gear_c_brace", Vector((9.88, 0.0, -1.04)), Vector((9.02, 0.0, -1.94)),
                          0.042, 0.038, mat_body, "gear_strut", parent=gear_c)
    for s_d, sg_d in (("l", 1.0), ("r", -1.0)):
        dr = [
            [Vector((10.05, sg_d * 0.30, -1.08)), Vector((10.05, sg_d * 0.33, -1.08)), Vector((10.05, sg_d * 0.38, -1.52)), Vector((10.05, sg_d * 0.35, -1.52))],
            [Vector((8.72,  sg_d * 0.30, -1.10)), Vector((8.72,  sg_d * 0.33, -1.10)), Vector((8.72,  sg_d * 0.38, -1.54)), Vector((8.72,  sg_d * 0.35, -1.54))],
        ]
        make_dual_tone_door(f"gear_c_door_{s_d}", dr, mat_body, sg_d, parent=gear_c)

    # Telescoping nose oleo (`gear_c_oleo` moves via `moveNode ~sink_wheel_c`, carrying fender + axle + wheel_c!)
    gear_c_oleo = make_cylinder_between(
        "gear_c_oleo", Vector((9.02, 0.0, -2.08)), Vector((9.02, 0.0, -2.67)),
        0.060, 0.060, mat_body, "gear_chrome", uv_vrange=(0.0, 1.0), origin=(9.02, 0.0, -2.10), parent=gear_c,
    )
    make_cylinder_between("gear_c_axle", Vector((9.02, -0.22, -2.67)), Vector((9.02, 0.22, -2.67)),
                          0.042, 0.042, mat_body, "gear_strut", parent=gear_c_oleo)
    fender_r = [
        [Vector((9.36, -0.22, -2.38)), Vector((9.36, 0.22, -2.38)), Vector((9.36, 0.22, -2.34)), Vector((9.36, -0.22, -2.34))],
        [Vector((8.76, -0.22, -2.36)), Vector((8.76, 0.22, -2.36)), Vector((8.76, 0.22, -2.32)), Vector((8.76, -0.22, -2.32))],
    ]
    create_loft("gear_c_fender", fender_r, mat_body, uv_box="gear_strut", uv_vrange=(0.05, 0.50), smooth=False, parent=gear_c_oleo)
    make_sculpted_wheel_mesh(
        "wheel_c", radius=0.31, width=0.16, segments=28, material=mat_body,
        origin=(9.02, 0.0, -2.67), twin_offset=0.135, parent=gear_c_oleo,
    )

    # Main gear ground contact `_ClipLGear/RGear = (1.23, ±2.00, -2.87)` -> wheel_l/r radius 0.40 at Z = -2.47
    for side_name, sign in (("l", 1.0), ("r", -1.0)):
        y_m = sign * 2.00
        g_main = make_cylinder_between(
            f"gear_{side_name}", Vector((1.23, sign * 1.72, -0.78)), Vector((1.23, y_m, -1.96)),
            0.110, 0.090, mat_body, "gear_strut", parent=fuse_obj,
        )
        make_cylinder_between(
            f"gear_{side_name}_brace1", Vector((1.23, sign * 1.02, -0.82)), Vector((1.23, sign * 1.94, -1.84)),
            0.052, 0.045, mat_body, "gear_strut", parent=g_main,
        )
        make_cylinder_between(
            f"gear_{side_name}_brace2", Vector((2.15, sign * 1.68, -0.78)), Vector((1.23, sign * 1.94, -1.80)),
            0.046, 0.040, mat_body, "gear_strut", parent=g_main,
        )
        mdr = [
            [Vector((1.80, sign * 2.16, -0.72)), Vector((1.80, sign * 2.20, -0.72)), Vector((1.72, sign * 2.34, -1.82)), Vector((1.72, sign * 2.30, -1.82))],
            [Vector((0.66, sign * 2.16, -0.72)), Vector((0.66, sign * 2.20, -0.72)), Vector((0.74, sign * 2.34, -1.82)), Vector((0.74, sign * 2.30, -1.82))],
        ]
        make_dual_tone_door(f"gear_{side_name}_door", mdr, mat_body, sign, parent=g_main)

        g_oleo = make_cylinder_between(
            f"gear_{side_name}_oleo", Vector((1.23, y_m, -1.92)), Vector((1.23, y_m, -2.47)),
            0.068, 0.068, mat_body, "gear_chrome", uv_vrange=(0.0, 1.0), origin=(1.23, y_m, -1.95), parent=g_main,
        )
        make_sculpted_wheel_mesh(
            f"wheel_{side_name}", radius=0.40, width=0.31, segments=32, material=mat_body,
            origin=(1.23, y_m, -2.47), twin_offset=0.0, parent=g_oleo,
        )

    # -------------------------------------------------------------------------
    # 10. SWEPT WING PYLONS UNDER `fuse`
    # -------------------------------------------------------------------------
    for pname, px, py, pz in (
        ("pylon1",  0.80,  4.05, -0.08),
        ("pylon2",  0.80, -4.05, -0.08),
        ("pylon3",  1.65,  5.35, -0.08),
        ("pylon4",  1.65, -5.35, -0.08),
    ):
        p_rings = [
            [Vector((px + 0.85, py - 0.035, pz + 0.14)), Vector((px + 0.85, py + 0.035, pz + 0.14)),
             Vector((px - 0.85, py + 0.045, pz + 0.14)), Vector((px - 0.85, py - 0.045, pz + 0.14))],
            [Vector((px + 0.60, py - 0.055, pz - 0.20)), Vector((px + 0.60, py + 0.055, pz - 0.20)),
             Vector((px - 0.80, py + 0.055, pz - 0.20)), Vector((px - 0.80, py - 0.055, pz - 0.20))],
        ]
        create_loft(pname, p_rings, mat_body, uv_box="pylon", uv_mode="xz", smooth=False, parent=fuse_obj)

    bpy.context.view_layer.update()

    # -------------------------------------------------------------------------
    # SAVE EXTERIOR .BLEND & EXPORT 4 PROGRESSIVE LODs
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
        "V4_BBOX min=%s max=%s size=%.2f x %.2f x %.2f"
        % (tuple(round(v, 2) for v in lo), tuple(round(v, 2) for v in hi),
           hi.x - lo.x, hi.y - lo.y, hi.z - lo.z)
    )
    print("V4_PARTS_COUNT", len(meshes), "TRIANGLES_LOD0", tris)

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
    # BUILD DEDICATED 1ST-PERSON COCKPIT DAG (`su47_orig_cockpit.lod00.dag`)
    # -------------------------------------------------------------------------
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)

    cp_fuse_ctrl = [st for st in fuse_ctrl if st[0] >= 5.00]
    cp_fuse_stations = catmull_rom_resample(cp_fuse_ctrl, subdivs_per_span=2)
    cp_fuse = create_loft(
        "fuse",
        [chined_fuselage_ring(*st, count=56) for st in cp_fuse_stations],
        mat_body,
        uv_fn=lambda wp, wn: uv.uv_fuselage(wp.x, wp.y, wp.z, wn.z),
    )
    make_cylinder_between("pitot", Vector((15.10, 0.0, -0.99)), Vector((16.05, 0.0, -0.99)), 0.026, 0.006,
                          mat_body, "gear_chrome", uv_vrange=(0.0, 1.0), segments=12, parent=cp_fuse)
    for side_name, sign in (("l", 1.0), ("r", -1.0)):
        is_left = sign > 0
        c_ctrl = [(1.82, 5.85, 4.10, 0.12, 0.04), (2.75, 5.15, 3.98, 0.09, 0.04), (3.65, 4.74, 3.90, 0.05, 0.03)]
        c_rings_w = [airfoil_section_xz(sign * a, b, c, d, e, 0.0, count=20)
                     for (a, b, c, d, e) in catmull_rom_resample(c_ctrl, 2)]
        if not is_left:
            c_rings_w = list(reversed(c_rings_w))
        create_loft(f"canard_vis_{side_name}", c_rings_w, mat_body,
                    uv_fn=lambda wp, wn, il=is_left: uv.uv_canard(wp.x, wp.y, il), parent=cp_fuse)

        w_rings_vis = [
            airfoil_section_xz(sign * ay, x_le, x_te, th, z_m, camb, count=24)
            for (ay, x_le, x_te, th, z_m, camb) in wing_stations
        ]
        if not is_left:
            w_rings_vis = list(reversed(w_rings_vis))
        create_loft(f"wing_vis_{side_name}", w_rings_vis, mat_body,
                    uv_fn=lambda wp, wn, il=is_left: uv.uv_wing(wp.x, wp.y, wn.z, il), parent=cp_fuse)

    build_shared_cockpit_parts(cp_fuse, mat_body, mat_glass, mat_hud, detailed_1st_person=True)
    bpy.context.view_layer.update()

    cp_blend = STAGE_DIR / "su47_orig_v4_cockpit.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(cp_blend))
    cp_path = EXPORT_DIR / f"{RES_NAME}_cockpit.lod00.dag"
    bpy.ops.export_scene.dag(filepath=str(cp_path))
    print("EXPORTED_COCKPIT", cp_path.name, cp_path.stat().st_size)

    # -------------------------------------------------------------------------
    # BUILD 65-NODE CENTERED-ORIGIN DM DAG (52 *_dm + 13 _Clip*)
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
            return ((9.2, -0.85, -0.10), (1.8, 0.28, 0.28))
        if name.startswith(("pilot", "cockpit_control", "cover")):
            return ((9.85, 0.0, 0.40), (1.9, 0.80, 0.85))
        if name.startswith("radar"):
            return ((13.5, 0.0, -0.75), (2.2, 0.75, 0.65))
        if name.startswith("electronic"):
            return ((11.6, 0.0, -0.45), (1.4, 0.85, 0.60))
        if name.startswith(("engine", "oil")):
            side = 1.0 if name.endswith("1_dm") else -1.0
            return ((-2.4, side * 0.72, -0.07), (4.0, 1.00, 1.00))
        if name.startswith(("elevator", "tail", "fin", "rudder")):
            side = -1.0 if name.endswith(("1_dm", "2_dm", "r_dm")) else 1.0
            if name in ("tail_dm", "tailcontrol_dm"):
                return ((-4.8, 0.0, 0.12), (3.4, 4.5, 0.95))
            return ((-4.1, side * 2.75, 1.65), (3.2, 0.85, 2.5))
        if name.startswith(("wing", "spar", "flaperon")):
            side = -1.0 if ("_r" in name) else 1.0
            if "wing2" in name or "spar2" in name:
                return ((2.5, side * 6.8, 0.01), (2.2, 3.0, 0.28))
            if "wing1" in name or "spar1" in name:
                return ((1.1, side * 4.6, 0.01), (3.0, 2.5, 0.32))
            return ((-0.2, side * 2.4, 0.01), (3.6, 2.2, 0.40))
        if name.startswith("gear_c"):
            return ((9.02, 0.0, -2.00), (0.65, 0.55, 1.85))
        if name.startswith("gear_l"):
            return ((1.23, 2.00, -1.80), (0.85, 0.55, 2.05))
        if name.startswith("gear_r"):
            return ((1.23, -2.00, -1.80), (0.85, 0.55, 2.05))
        if name.startswith("tank"):
            return ((1.2, 0.0, -0.15), (5.2, 2.2, 0.85))
        return ((2.5, 0.0, -0.15), (7.5, 2.4, 1.25))

    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for name in dm_names:
        pos, dims = dm_box_spec(name)
        dm_box(name, pos, dims)

    clips = [
        ("_ClipCGear",      (9.02,  0.00, -2.98)),
        ("_ClipLGear",      (1.23,  2.00, -2.87)),
        ("_ClipRGear",      (1.23, -2.00, -2.87)),
        ("_Clip",           (0.00,  0.00, -0.95)),
        ("_Clip00",         (15.15, 0.00, -0.99)),
        ("_Clip01",         (5.30,  0.00, -0.90)),
        ("_Clip02",         (-2.50, 0.00, -0.95)),
        ("_Clip03",         (9.67,  0.00,  1.11)),
        ("_Clip_wing_l_00", (2.35,  8.32,  0.01)),
        ("_Clip_wing_r_00", (2.35, -8.32,  0.01)),
        ("_Clip_tail_00",   (-4.60,  3.10,  3.34)),
        ("_Clip_tail_01",   (-4.60, -3.10,  3.34)),
        ("_Clip_tail_02",   (-6.85,  2.28,  0.02)),
    ]
    for cname, cpos in clips:
        clip_octa(cname, cpos, r=0.15)

    bpy.context.view_layer.update()
    dm_path = EXPORT_DIR / f"{RES_NAME}_dm.dag"
    bpy.ops.export_scene.dag(filepath=str(dm_path))
    print("EXPORTED_DM", dm_path.name, dm_path.stat().st_size, "dm_parts", len(dm_names), "clips", len(clips))


if __name__ == "__main__":
    build()
