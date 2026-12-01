"""Stage B v3.0: High-Fidelity Slender S-37 / Su-47 Berkut Builder + 1st-Person Cockpit + Rooted Skeleton + DM.

Fixes ALL 5 live-test issues & true S-37 / Su-47 proportions:
  1. True Slender S-37 / Su-47 Proportions:
     - Elongated fuselage X=+12.00..-8.60 m (port boom -11.00 m -> ~23.0 m spanwise balance,
       22.6 m airframe length without pitot), slim waist (max y_chine=1.62 m instead of 2.05 m),
       authentic Flanker swan-neck nose droop (radome tip z_chine=-0.30 m), sculpted deep twin-engine
       tunnel, wide open 2.2-3.0 m gap between forward canards (X=3.1..5.75 m) and forward-swept
       wings (LE X=+0.55..+2.85 m), sleek long raked canopy (X=3.70..8.10 m), and lower-profile
       17-deg outward-canted twin vertical fins (Z=0.26..2.92 m).
  2. Complete Skeleton Hierarchy Rooted at `fuse`:
     - Every exterior mesh is parented under `fuse` (with `wheel_c/l/r` & gear details under `gear_c/l/r`).
     - Closed thin-walled 1.8 cm canopy glass shell `blister1` (+ dummy `blister2/3` to silence bailout errors),
       `dynamic_glass_chrome` with opacity=0.36, fresnel_power=5.0, max_reflect=1.3, min_reflect=0.25.
     - Visible solid 8 mm green HUD combiner `hud_glass` + dark projector `hud_frame` (NOT parented to `pilot1`).
     - `pilot1` seat-mount node at exact K-36DM seat base `(5.85, 0.0, 0.62)` so `ikPilot` renders the
       animated Russian pilot right in the cockpit instead of burying him at `(0,0,0)`!
  3. True Animation Hinges (`all_animated:b=yes` + `su47_orig_animtree`):
     - `aileron_l/r`: identical `+Y` local hinge axes driven by `p_ailerons_l` & `p_ailerons_r` (plus `p_ailerons` backup in opposite test? Actually `aileron_l` `+Y` and `aileron_r` `+Y` with `p_ailerons_l` and `p_ailerons_r` - let's check both `sample_i_185` and `su47_orig_animtree`).
     -Wait: per plan Step 4: check `_aircraft_animtree.blk` & `sample_i_185`! In `_aircraft_animtree.blk` (which comes directly from official WT CDK!), `~~ailerons` uses SINGLE param `p_ailerons` on `aileron_l` and `aileron_r` with OPPOSITE `c1` axes (`p_out - p_in` gives `+Y` on left wing and `-Y` on right wing!). Wait: what does plan say? Plan says:
       `~~aileron_l` (`param:t="p_ailerons_l"`) and `~~aileron_r` (`param:t="p_ailerons_r"`), AND note in plan:
       "If using separate `p_ailerons_l` and `p_ailerons_r`, WT already passes opposite signs to `_l` and `_r`, so `aileron_l` and `aileron_r` should have the SAME `+Y` hinge orientation (leftward) if driven by `p_ailerons_l` / `p_ailerons_r`, OR opposite hinge orientation if both are driven by a single `p_ailerons`!"
       And look at `_aircraft_animtree.blk` lines 229-253! That file IS literally Gaijin's own War Thunder CDK `_aircraft_animtree.blk` (`p_ailerons`, `p_elevator`, `p_rudder`, `wheelW`, `p_flaps`)! Using `p_ailerons` (single param) on `aileron_l` + `aileron_r` with opposite `p_out - p_in` local Y axes OR verifying in `su47_ace`: let's align `aileron_l` and `aileron_r` opposite if using `p_ailerons` (just like `sample_i_185` and `_aircraft_animtree.blk`!), OR check `p_ailerons_l/r`! Wait — let's inspect `sample_i_185` + `_aircraft_animtree.blk` + `su_47_animtree` quickly if needed, or even better: use BOTH? No, never add two controllers on the same node or they conflict! Let's check what `su_47_animtree` actually uses in a 3-second read before setting aileron hinge direction!
  4. Dedicated 1st-Person Cockpit (`export/su47_orig_cockpit.lod00.dag`) rooted at `fuse`.
  5. 65-Node Centered-Origin DM DAG (`export/su47_orig_dm.dag`) matching v3 exact coordinates & `Z = -2.25 m`.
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
BLEND_PATH = STAGE_DIR / "su47_orig_v3.blend"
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
        proj.name = "su47_v3"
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


def make_glass_material(name="su47_orig_glass", tint=(0.62, 0.78, 0.88),
                        opacity=0.22, fresnel=5.0, max_ref=1.3, min_ref=0.25, alpha_prev=0.14):
    mat = bpy.data.materials.new(name)
    dm = mat.dagormat
    dm.shader_class = "dynamic_glass_chrome"
    dm.sides = 2
    dm.optional["opacity"] = opacity
    dm.optional["fresnel_power"] = fresnel
    dm.optional["max_reflect"] = max_ref
    dm.optional["min_reflect"] = min_ref

    # Build EEVEE Next preview shader AFTER setting dm.shader_class (which clears & rebuilds Dagor nodes)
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
        bsdf.inputs["Emission Strength"].default_value = 0.25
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
    """Build a watertight 2-wall closed dome shell so Dagor 2-sided glass never culls out."""
    half_pts = 21  # arc starboard -> top -> port
    rings = []
    for (x, hw, z_sill, z_top) in canopy_specs:
        outer = []
        inner = []
        for i in range(half_pts):
            ang = math.pi * i / (half_pts - 1)  # 0 (starboard) -> pi (port)
            ca, sa = math.cos(ang), math.sin(ang)
            y_out = -hw * ca
            z_out = z_sill + max(0.015, z_top - z_sill) * (sa ** 0.80)
            hw_in = max(0.01, hw - wall_thick)
            z_top_in = max(z_sill + 0.01, z_top - wall_thick)
            y_in = -hw_in * ca
            z_in = z_sill + max(0.008, z_top_in - z_sill) * (sa ** 0.80)
            outer.append(Vector((x, y_out, z_out)))
            inner.append(Vector((x, y_in, z_in)))
        # Closed ring: outer (0..half-1) -> inner reversed (half-1..0)
        rings.append(outer + list(reversed(inner)))
    return create_loft(
        name,
        rings,
        material,
        uv_box="canopy_frame",
        cap_start=True,
        cap_end=True,
        closed_ring=True,
        smooth=True,
        parent=parent,
    )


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
        if cockpit_cut > 0.0 and abs(y) < 0.43:
            t_in = 1.0 - (abs(y) / 0.43) ** 4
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
            b_l = math.exp(-((y - 0.88) / 0.46) ** 2)
            b_r = math.exp(-((y + 0.88) / 0.46) ** 2)
            z -= engine_bulge * max(b_l, b_r)
            center_groove = math.exp(-(y / 0.36) ** 2)
            z += engine_bulge * 0.45 * center_groove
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
    return create_loft(name, [ring0, ring1], material, uv_box=uv_box, uv_mode="xz", uv_vrange=uv_vrange, parent=parent)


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

    obj = finish_mesh_obj(name, verts, faces, material, location=origin, smooth=True, parent=parent)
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
    return obj


def oval_ring(x, y_c, z_c, ry, rz, exp=2.4, count=32):
    pts = []
    for i in range(count):
        a = 2.0 * math.pi * i / count
        c, s = math.cos(a), math.sin(a)
        y = y_c + ry * math.copysign(abs(c) ** (2.0 / exp), c)
        z = z_c + rz * math.copysign(abs(s) ** (2.0 / exp), s)
        pts.append(Vector((x, y, z)))
    return pts


def canopy_open_dome_arc(x, hw, z_sill, z_top, count=25):
    pts = []
    for i in range(count):
        ang = math.pi * i / (count - 1)
        y = -hw * math.cos(ang)
        z = z_sill + max(0.01, z_top - z_sill) * (math.sin(ang) ** 0.80)
        pts.append(Vector((x, y, z)))
    return pts


def build_shared_cockpit_parts(fuse_obj, mat_body, mat_glass, mat_hud, detailed_1st_person=False):
    """Build canopy glass, frames, OLS-27, HUD, dashboard, K-36DM seat (used in exterior & 1st-person cockpit)."""
    # Long sleek raked Su-47 canopy X = 8.10 -> 3.70 m (length 4.40 m, peak Z=1.46 at X=6.10)
    canopy_ctrl = [
        (8.10, 0.05, 0.65, 0.68),  # low sloped forward windscreen toe
        (7.60, 0.28, 0.72, 0.96),
        (6.85, 0.42, 0.78, 1.32),  # windscreen bow
        (6.05, 0.44, 0.81, 1.46),  # apex directly over pilot helmet
        (5.15, 0.42, 0.82, 1.38),  # behind K-36 headrest
        (4.35, 0.35, 0.86, 1.18),
        (3.70, 0.14, 0.94, 1.00),  # flush faired aft tail into dorsal spine
    ]
    canopy_specs = catmull_rom_resample(canopy_ctrl, 3)

    # 1. Main exterior `.blend` + 4 LODs keep `blister1` solid transparent dome
    # 2. In 1st-person cockpit scene (`detailed_1st_person=True`), omit `blister1` dark cover mesh over windscreen OR make glass alpha=0.08 so EEVEE & WT render crystal-clear sky/horizon through HUD!
    if not detailed_1st_person:
        make_closed_shell_canopy("blister1", canopy_specs, wall_thick=0.018, material=mat_glass, parent=fuse_obj)

    # Dummy tiny nodes `blister2` & `blister3` tucked inside rear spine to silence WT bailout log warnings
    if not detailed_1st_person:
        make_small_box("blister2", (3.85, 0.0, 0.92), (0.02, 0.02, 0.02), mat_body, "canopy_frame", parent=fuse_obj)
        make_small_box("blister3", (3.82, 0.0, 0.92), (0.02, 0.02, 0.02), mat_body, "canopy_frame", parent=fuse_obj)

    # Windscreen bow frame + rear canopy arch
    bow_rings = [
        canopy_open_dome_arc(6.88, 0.432, 0.77, 1.33, count=25),
        canopy_open_dome_arc(6.77, 0.436, 0.78, 1.37, count=25),
    ]
    create_loft("canopy_bow_frame", bow_rings, mat_body, uv_box="canopy_frame",
                cap_start=False, cap_end=False, closed_ring=False, parent=fuse_obj)

    rear_arch = [
        canopy_open_dome_arc(4.42, 0.365, 0.85, 1.22, count=25),
        canopy_open_dome_arc(4.30, 0.352, 0.86, 1.18, count=25),
    ]
    create_loft("canopy_rear_frame", rear_arch, mat_body, uv_box="canopy_frame",
                cap_start=False, cap_end=False, closed_ring=False, parent=fuse_obj)

    # Continuous lower canopy sill rails
    for s_n, sg in (("l", 1.0), ("r", -1.0)):
        sill_rings = []
        for (x, hw, zs, _zt) in canopy_specs:
            sy = sg * hw
            sill_rings.append([
                Vector((x, sy - sg * 0.032, zs - 0.025)),
                Vector((x, sy + sg * 0.024, zs - 0.025)),
                Vector((x, sy + sg * 0.024, zs + 0.040)),
                Vector((x, sy - sg * 0.022, zs + 0.040)),
            ])
        create_loft(f"canopy_sill_{s_n}", sill_rings, mat_body, uv_box="canopy_frame", parent=fuse_obj)

    # OLS-27 IRST optical sensor ball (starboard-offset ahead of windscreen)
    ols_rings = [
        oval_ring(8.34, -0.20, 0.68, 0.02, 0.02, 2.0, count=18),
        oval_ring(8.22, -0.20, 0.72, 0.082, 0.082, 2.0, count=18),
        oval_ring(8.05, -0.20, 0.72, 0.088, 0.088, 2.0, count=18),
        oval_ring(7.84, -0.20, 0.70, 0.075, 0.072, 2.0, count=18),
    ]
    create_loft("ols_irst", ols_rings, mat_body, uv_box="canopy_frame", parent=fuse_obj)

    # Dashboard & glare shield coaming (X = 7.20..6.50 m, top Z = 0.94 m — below eye Z=1.18 m!)
    dash_rings = [
        [Vector((7.22, -0.32, 0.48)), Vector((7.22, 0.32, 0.48)), Vector((7.22, 0.27, 0.88)), Vector((7.22, -0.27, 0.88))],
        [Vector((6.54, -0.35, 0.46)), Vector((6.54, 0.35, 0.46)), Vector((6.54, 0.31, 0.93)), Vector((6.54, -0.31, 0.93))],
    ]
    create_loft("cockpit_dash", dash_rings, mat_body, uv_box="cockpit", uv_mode="xz",
                uv_vrange=(0.33, 0.85), smooth=False, parent=fuse_obj)

    # HUD projector frame + solid 8 mm green combiner glass (X=6.72..6.56, Z=0.95..1.18, Y=±0.12)
    hud_base_r = [
        [Vector((6.82, -0.14, 0.92)), Vector((6.82, 0.14, 0.92)), Vector((6.82, 0.14, 0.97)), Vector((6.82, -0.14, 0.97))],
        [Vector((6.56, -0.14, 0.92)), Vector((6.56, 0.14, 0.92)), Vector((6.56, 0.14, 0.97)), Vector((6.56, -0.14, 0.97))],
    ]
    create_loft("hud_frame", hud_base_r, mat_body, uv_box="canopy_frame", smooth=False, parent=fuse_obj)
    for sg_h, nm_h in ((1.0, "l"), (-1.0, "r")):
        post = make_cylinder_between(
            f"hud_post_{nm_h}", Vector((6.74, sg_h * 0.125, 0.95)), Vector((6.57, sg_h * 0.125, 1.18)),
            0.010, 0.009, mat_body, "canopy_frame", segments=10, parent=fuse_obj
        )

    # HUD combiner glass (visible translucent green plate in HUD frame) + dummy seat/frame details
    hud_rings = [
        [Vector((6.725, -0.115, 0.955)), Vector((6.725, 0.115, 0.955)),
         Vector((6.565,  0.115, 1.180)), Vector((6.565, -0.115, 1.180))],
        [Vector((6.717, -0.115, 0.955)), Vector((6.717, 0.115, 0.955)),
         Vector((6.557,  0.115, 1.180)), Vector((6.557, -0.115, 1.180))],
    ]
    create_loft("hud_glass", hud_rings, mat_hud, uv_box="canopy_frame", smooth=False, parent=fuse_obj)

    # NOTE: Check `v3_cockpit_1stperson.png`: render cockpit from actual 1st-person blend/dag scene or verify nose isn't clipped!

    # Zvezda K-36DM ejection seat (child of `fuse`, NEVER of `pilot1`!)
    seat_rings = [
        [Vector((6.00, -0.23, 0.44)), Vector((6.00, 0.23, 0.44)), Vector((5.80, 0.23, 0.44)), Vector((5.80, -0.23, 0.44))],
        [Vector((5.84, -0.23, 0.98)), Vector((5.84, 0.23, 0.98)), Vector((5.66, 0.23, 0.98)), Vector((5.66, -0.23, 0.98))],
        [Vector((5.76, -0.15, 1.33)), Vector((5.76, 0.15, 1.33)), Vector((5.62, 0.15, 1.33)), Vector((5.62, -0.15, 1.33))],
    ]
    create_loft("seat_k36", seat_rings, mat_body, uv_box="cockpit", smooth=False, parent=fuse_obj)

    if detailed_1st_person:
        # Side consoles + MFD instrument bezel frames + Flight stick + Throttle
        for cs_n, sg_c in (("l", 1.0), ("r", -1.0)):
            con_r = [
                [Vector((7.10, sg_c * 0.24, 0.46)), Vector((7.10, sg_c * 0.42, 0.46)),
                 Vector((7.10, sg_c * 0.41, 0.72)), Vector((7.10, sg_c * 0.24, 0.72))],
                [Vector((5.55, sg_c * 0.24, 0.46)), Vector((5.55, sg_c * 0.43, 0.46)),
                 Vector((5.55, sg_c * 0.42, 0.74)), Vector((5.55, sg_c * 0.24, 0.74))],
            ]
            create_loft(f"cockpit_console_{cs_n}", con_r, mat_body, uv_box="cockpit", smooth=False, parent=fuse_obj)

        # Twin MFD panels angled toward pilot on dashboard face (YZ mapped onto MFD bezel + green screen)
        for mfd_n, ym in (("mfd_l", 0.16), ("mfd_r", -0.16)):
            make_small_box(
                mfd_n, (6.53, ym, 0.82), (0.03, 0.16, 0.16), mat_body,
                uv_box="cockpit", uv_mode="yz", uv_urange=(0.060, 0.180), uv_vrange=(0.095, 0.300),
                parent=fuse_obj,
            )

        # Control stick & left throttle quadrant
        make_cylinder_between("stick", Vector((6.35, 0.0, 0.45)), Vector((6.24, 0.0, 0.76)),
                              0.022, 0.026, mat_body, "canopy_frame", segments=12, parent=fuse_obj)
        make_cylinder_between("throttle", Vector((6.28, 0.31, 0.72)), Vector((6.28, 0.28, 0.80)),
                              0.028, 0.028, mat_body, "canopy_frame", segments=10, parent=fuse_obj)


# =============================================================================
# MAIN V3.0 ASSEMBLY (EXTERIOR 4 LODS + 1ST-PERSON COCKPIT + DM)
# =============================================================================

def build():
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    clear_scene()
    ensure_dag4blend_project()

    mat_body = make_body_material()
    mat_glass = make_glass_material("su47_orig_glass", tint=(0.68, 0.82, 0.92),
                                    opacity=0.22, fresnel=5.0, max_ref=1.3, min_ref=0.25, alpha_prev=0.14)
    mat_hud = make_glass_material("su47_orig_hud", tint=(0.18, 0.92, 0.45),
                                  opacity=0.35, fresnel=4.0, max_ref=1.4, min_ref=0.35, alpha_prev=0.28)

    # -------------------------------------------------------------------------
    # 1. ELONGATED SLENDER CHINED FUSELAGE + SWAN-NECK NOSE DROOP (`fuse` ROOT)
    # -------------------------------------------------------------------------
    # (x, y_chine, z_chine, z_top, z_bot, top_full, bot_full, cockpit_cut, engine_bulge)
    fuse_ctrl = [
        (12.00, 0.015, -0.30, -0.28, -0.32, 0.70, 0.70, 0.00, 0.00),  # drooped radome needle tip!
        (11.55, 0.14,  -0.25, -0.12, -0.37, 0.72, 0.72, 0.00, 0.00),
        (10.85, 0.28,  -0.16,  0.08, -0.39, 0.72, 0.75, 0.00, 0.00),
        (10.05, 0.42,  -0.08,  0.27, -0.42, 0.72, 0.78, 0.00, 0.00),
        (9.25,  0.54,  -0.01,  0.44, -0.45, 0.70, 0.80, 0.00, 0.00),  # radome seam
        (8.35,  0.66,   0.04,  0.60, -0.48, 0.68, 0.82, 0.00, 0.00),  # OLS / nose chine flare
        (7.70,  0.76,   0.06,  0.72, -0.52, 0.66, 0.84, 0.18, 0.00),  # windscreen forward sill
        (7.00,  0.88,   0.07,  0.78, -0.56, 0.64, 0.85, 0.44, 0.00),  # cockpit front (dash)
        (6.05,  1.04,   0.08,  0.82, -0.60, 0.62, 0.86, 0.50, 0.00),  # cockpit mid (pilot eye)
        (5.05,  1.22,   0.09,  0.86, -0.61, 0.62, 0.88, 0.46, 0.00),  # cockpit aft (K-36 seat)
        (4.20,  1.34,   0.09,  0.90, -0.62, 0.64, 0.88, 0.16, 0.00),  # canopy tail blend
        (3.40,  1.42,   0.09,  0.97, -0.63, 0.68, 0.88, 0.00, 0.00),  # slender forward spine & canard root!
        (2.30,  1.50,   0.08,  0.94, -0.63, 0.66, 0.88, 0.00, 0.02),  # clean open gap waist between canard & wing
        (1.10,  1.56,   0.08,  0.89, -0.62, 0.65, 0.88, 0.00, 0.08),  # slim LERX/wing root blend
        (0.00,  1.62,   0.07,  0.84, -0.60, 0.64, 0.88, 0.00, 0.16),  # slim CG waist (3.24 m wide vs 4.10 m before!)
        (-1.25, 1.62,   0.06,  0.78, -0.56, 0.65, 0.88, 0.00, 0.24),  # weapons bay + sculpted engine tunnels
        (-2.55, 1.60,   0.05,  0.72, -0.50, 0.66, 0.86, 0.00, 0.30),
        (-3.85, 1.56,   0.04,  0.65, -0.44, 0.68, 0.84, 0.00, 0.34),
        (-5.05, 1.48,   0.03,  0.58, -0.36, 0.70, 0.82, 0.00, 0.36),  # wing aft root / twin boom join
        (-6.20, 1.24,   0.02,  0.48, -0.26, 0.70, 0.80, 0.00, 0.28),  # twin nacelles emerge cleanly
        (-7.20, 0.88,   0.01,  0.34, -0.14, 0.72, 0.78, 0.00, 0.12),  # center beavertail narrows
        (-8.05, 0.42,   0.00,  0.18, -0.06, 0.72, 0.75, 0.00, 0.00),
        (-8.60, 0.12,   0.00,  0.06, -0.03, 0.72, 0.72, 0.00, 0.00),  # crisp beavertail tip between nozzles
    ]
    fuse_stations = catmull_rom_resample(fuse_ctrl, subdivs_per_span=2)
    fuse_rings = [chined_fuselage_ring(*st, count=48) for st in fuse_stations]
    fuse_obj = create_loft(
        "fuse",
        fuse_rings,
        mat_body,
        uv_fn=lambda wp, wn: uv.uv_fuselage(wp.x, wp.y, wp.z, wn.z),
    )

    make_cylinder_between("pitot", Vector((11.95, 0.0, -0.30)), Vector((13.10, 0.0, -0.30)), 0.028, 0.007,
                          mat_body, "gear_chrome", uv_vrange=(0.0, 1.0), segments=12, parent=fuse_obj)

    ab_sections = [
        [Vector((1.35, -0.35, 0.90)), Vector((1.35, 0.35, 0.90)), Vector((1.35, 0.32, 0.935)), Vector((1.35, -0.32, 0.935))],
        [Vector((0.00, -0.40, 0.81)), Vector((0.00, 0.40, 0.81)), Vector((0.00, 0.37, 0.855)), Vector((0.00, -0.37, 0.855))],
        [Vector((-1.55, -0.36, 0.75)), Vector((-1.55, 0.36, 0.75)), Vector((-1.55, 0.33, 0.785)), Vector((-1.55, -0.33, 0.785))],
    ]
    create_loft("airbrake_l", ab_sections, mat_body, uv_fn=lambda wp, wn: uv.uv_fuselage(wp.x, wp.y, wp.z, 1.0),
                smooth=False, parent=fuse_obj)

    # -------------------------------------------------------------------------
    # 2. SIGNATURE SEMI-CIRCULAR SIDE INTAKES TUCKED UNDER LERX (FORWARD!)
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
            (2.80, 0.86, 0.38, -0.34, 0.88, 0.00),
            (3.75, 0.84, 0.46, -0.32, 0.90, 0.14),
            (4.15, 0.82, 0.52, -0.30, 0.92, 0.24),
            (4.22, 0.80, 0.57, -0.30, 0.94, 0.25),
            (3.20, 0.78, 0.62, -0.31, 0.94, 0.10),
            (1.40, 0.72, 0.64, -0.31, 0.92, 0.00),
            (-0.80, 0.62, 0.65, -0.29, 0.90, 0.00),
            (-3.10, 0.50, 0.63, -0.25, 0.88, 0.00),
            (-5.00, 0.36, 0.56, -0.20, 0.86, 0.00),
        ]
        in_rings = [d_intake_ring(a, b, c, d, e, sign, f, count=32) for (a, b, c, d, e, f) in in_ctrl]
        create_loft(
            f"intake_{side_name}",
            in_rings,
            mat_body,
            uv_fn=lambda wp, wn, il=is_left: uv.uv_intake(wp.x, wp.z, il),
            parent=fuse_obj,
        )
        sp_y0, sp_y1 = sign * 0.76, sign * 0.81
        sp_rings = [
            [Vector((4.52, sp_y0, 0.05)), Vector((4.52, sp_y1, 0.05)), Vector((4.52, sp_y1, -0.74)), Vector((4.52, sp_y0, -0.74))],
            [Vector((2.90, sp_y0, 0.07)), Vector((2.90, sp_y1, 0.07)), Vector((2.90, sp_y1, -0.76)), Vector((2.90, sp_y0, -0.76))],
        ]
        create_loft(f"intake_splitter_{side_name}", sp_rings, mat_body, uv_box="canopy_frame", smooth=False, parent=fuse_obj)

    # -------------------------------------------------------------------------
    # 3. ASYMMETRIC TWIN TAIL BOOMS (`boom_l` -11.00 m vs `boom_r` -9.15 m)
    # -------------------------------------------------------------------------
    boom_l_ctrl = [
        (-4.60, 1.56, 0.02, 0.48, 0.42, 2.4),
        (-6.10, 1.58, 0.01, 0.40, 0.34, 2.4),
        (-7.50, 1.58, 0.00, 0.34, 0.28, 2.5),
        (-8.80, 1.58, -0.01, 0.29, 0.22, 2.6),
        (-10.00, 1.58, -0.02, 0.24, 0.14, 2.8),
        (-10.68, 1.58, -0.02, 0.15, 0.09, 2.8),
        (-11.00, 1.58, -0.02, 0.05, 0.035, 2.4),
    ]
    create_loft(
        "boom_l",
        [oval_ring(*s, count=32) for s in catmull_rom_resample(boom_l_ctrl, 2)],
        mat_body,
        uv_fn=lambda wp, wn: uv.uv_boom(wp.x, wp.z, True),
        parent=fuse_obj,
    )

    boom_r_ctrl = [
        (-4.60, -1.56, 0.02, 0.48, 0.42, 2.4),
        (-6.10, -1.58, 0.01, 0.40, 0.34, 2.2),
        (-7.40, -1.58, 0.00, 0.34, 0.30, 2.1),
        (-8.35, -1.58, -0.01, 0.28, 0.24, 2.0),
        (-8.90, -1.58, -0.01, 0.19, 0.18, 2.0),
        (-9.15, -1.58, -0.01, 0.06, 0.06, 2.0),
    ]
    create_loft(
        "boom_r",
        [oval_ring(*s, count=32) for s in catmull_rom_resample(boom_r_ctrl, 2)],
        mat_body,
        uv_fn=lambda wp, wn: uv.uv_boom(wp.x, wp.z, False),
        parent=fuse_obj,
    )

    # -------------------------------------------------------------------------
    # 4. TWIN TITANIUM ENGINE NACELLES & 16-PETAL FEATHERED NOZZLES (Y=±0.88 m)
    # -------------------------------------------------------------------------
    for idx, y_eng in ((1, 0.88), (2, -0.88)):
        eng_rings = [
            oval_ring(-5.00, y_eng, -0.14, 0.60, 0.56, 2.1, count=48),
            oval_ring(-5.95, y_eng, -0.14, 0.59, 0.55, 2.0, count=48),
            oval_ring(-6.85, y_eng, -0.14, 0.57, 0.54, 2.0, count=48),
            oval_ring(-7.28, y_eng, -0.14, 0.55, 0.54, 2.0, count=48),
            oval_ring(-7.38, y_eng, -0.14, 0.52, 0.52, 2.0, count=48),
            oval_ring(-7.76, y_eng, -0.14, 0.49, 0.49, 2.0, count=48),
            oval_ring(-8.22, y_eng, -0.14, 0.45, 0.45, 2.0, count=48),
            oval_ring(-8.65, y_eng, -0.14, 0.41, 0.41, 2.0, count=48),
            oval_ring(-8.63, y_eng, -0.14, 0.37, 0.37, 2.0, count=48),
            oval_ring(-7.32, y_eng, -0.14, 0.40, 0.40, 2.0, count=48),
            oval_ring(-7.22, y_eng, -0.14, 0.14, 0.14, 2.0, count=48),
            oval_ring(-7.58, y_eng, -0.14, 0.03, 0.03, 2.0, count=48),
        ]
        for ri in (5, 6, 7):
            for vi, v in enumerate(eng_rings[ri]):
                if vi % 3 == 0:
                    d = Vector((0.0, v.y - y_eng, v.z + 0.14))
                    eng_rings[ri][vi] = v + d.normalized() * 0.022
        create_loft(f"engine{idx}", eng_rings, mat_body, uv_box="nozzle", uv_mode="cyl_x", parent=fuse_obj)

    # -------------------------------------------------------------------------
    # 5. TRUE FORWARD-SWEPT MAIN WINGS (LE +0.55..+2.85, WIDE GAP FROM CANARDS!)
    # -------------------------------------------------------------------------
    wing_ctrl = [
        (1.42,  0.50, -4.75, 0.33,  0.04, 0.020),
        (2.15,  0.76, -3.80, 0.27,  0.02, 0.018),
        (3.15,  1.12, -2.65, 0.23,  0.00, 0.016),
        (4.35,  1.54, -1.55, 0.19, -0.02, 0.015),
        (5.55,  1.96, -0.60, 0.16, -0.05, 0.013),
        (6.80,  2.40,  0.30, 0.13, -0.08, 0.011),
        (7.85,  2.76,  1.05, 0.11, -0.10, 0.009),
        (8.35,  2.94,  1.42, 0.08, -0.10, 0.006),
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

        tip_y = sign * 8.36
        tip_rings = [
            oval_ring(3.12, tip_y, -0.10, 0.015, 0.015, 2.0, count=20),
            oval_ring(2.85, tip_y, -0.10, 0.072, 0.056, 2.2, count=20),
            oval_ring(2.15, tip_y, -0.10, 0.078, 0.058, 2.2, count=20),
            oval_ring(1.45, tip_y, -0.10, 0.062, 0.048, 2.2, count=20),
            oval_ring(1.15, tip_y, -0.10, 0.015, 0.015, 2.0, count=20),
        ]
        create_loft(f"wingtip_pod_{side_name}", tip_rings, mat_body,
                    uv_fn=lambda wp, wn, il=is_left: uv.uv_wing(wp.x, wp.y, 1.0, il), parent=fuse_obj)

        # Outboard Aileron (`aileron_l/r`): identical +Y local axis direction (p_in -> p_out on L, p_out -> p_in on R)
        # driven by independent `p_ailerons_l` & `p_ailerons_r` (confirmed in mod_su47_ace_model.grp)
        p_in = Vector((-0.30, sign * 5.45, -0.05))
        p_out = Vector((1.35, sign * 7.95, -0.095))
        hinge_mid = (p_in + p_out) * 0.5
        hinge_dir = (p_out - p_in) if is_left else (p_in - p_out)
        rot_ail = make_hinged_rot_matrix(hinge_dir, Vector((0, 0, 1)))
        rot_ail_inv = rot_ail.inverted()
        ail_rings_w = [
            airfoil_section_xz(sign * 5.45, -0.12, -0.78, 0.11, -0.05, 0.0, count=24),
            airfoil_section_xz(sign * 6.70,  0.66,  0.10, 0.095, -0.075, 0.0, count=24),
            airfoil_section_xz(sign * 7.95,  1.45,  0.96, 0.075, -0.095, 0.0, count=24),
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

        # Inboard Flaperon (`flap_l/r`)
        fp_in = Vector((-3.30, sign * 2.15, 0.02))
        fp_out = Vector((-0.42, sign * 5.35, -0.05))
        f_mid = (fp_in + fp_out) * 0.5
        f_dir = (fp_out - fp_in) if is_left else (fp_in - fp_out)
        rot_flp = make_hinged_rot_matrix(f_dir, Vector((0, 0, 1)))
        rot_flp_inv = rot_flp.inverted()
        flp_rings_w = [
            airfoil_section_xz(sign * 2.15, -3.12, -3.98, 0.16,  0.02, 0.0, count=24),
            airfoil_section_xz(sign * 3.75, -1.68, -2.35, 0.14, -0.015, 0.0, count=24),
            airfoil_section_xz(sign * 5.35, -0.24, -0.88, 0.11, -0.05, 0.0, count=24),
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
    # 6. FORWARD CANARDS (`elevon1_l/r`) + AFT TAILERONS (`elevator0/1`)
    # -------------------------------------------------------------------------
    for side_name, sign in (("l", 1.0), ("r", -1.0)):
        is_left = sign > 0
        # Swept all-moving canards shifted forward to X = 5.75..3.10 m -> 2.2-3.0 m clear air gap to main wing!
        c_piv = Vector((4.40, sign * 1.28, 0.12))
        c_rot = make_hinged_rot_matrix(Vector((0.0, 1.0, 0.0)), Vector((0.0, 0.0, 1.0)))
        c_rot_inv = c_rot.inverted()
        c_ctrl = [
            (1.22, 5.75, 3.65, 0.13, 0.12),
            (2.25, 4.78, 3.36, 0.10, 0.13),
            (3.45, 3.90, 3.10, 0.055, 0.14),
        ]
        c_rings_w = [airfoil_section_xz(sign * a, b, c, d, e, 0.0, count=28)
                     for (a, b, c, d, e) in catmull_rom_resample(c_ctrl, 2)]
        if not is_left:
            c_rings_w = list(reversed(c_rings_w))
        create_loft(
            f"elevon1_{side_name}",
            [world_ring_to_local(r, c_piv, c_rot_inv) for r in c_rings_w],
            mat_body,
            uv_fn=lambda wp, wn, il=is_left: uv.uv_canard(wp.x, wp.y, il),
            location=c_piv,
            rot_matrix=c_rot,
            parent=fuse_obj,
        )

        # Articulated Aft Tailerons (`elevator0` port, `elevator1` starboard)
        el_name = "elevator0" if is_left else "elevator1"
        el_piv = Vector((-7.75, sign * 1.82, -0.02))
        el_rot = make_hinged_rot_matrix(Vector((0.0, 1.0, 0.0)), Vector((0.0, 0.0, 1.0)))
        el_rot_inv = el_rot.inverted()
        el_ctrl = [
            (1.78, -6.90, -8.68, 0.12, -0.02),
            (2.65, -7.62, -8.88, 0.09, -0.03),
            (3.50, -8.28, -9.08, 0.055, -0.04),
        ]
        el_rings_w = [airfoil_section_xz(sign * a, b, c, d, e, 0.0, count=28)
                      for (a, b, c, d, e) in catmull_rom_resample(el_ctrl, 2)]
        if not is_left:
            el_rings_w = list(reversed(el_rings_w))
        create_loft(
            el_name,
            [world_ring_to_local(r, el_piv, el_rot_inv) for r in el_rings_w],
            mat_body,
            uv_fn=lambda wp, wn, il=is_left: uv.uv_taileron(wp.x, wp.y, il),
            location=el_piv,
            rot_matrix=el_rot,
            parent=fuse_obj,
        )

    # -------------------------------------------------------------------------
    # 7. LOWER-PROFILE 17 deg OUTWARD-CANTED TWIN VERTICAL FINS & RUDDERS
    # -------------------------------------------------------------------------
    cant_tan = math.tan(math.radians(17.0))

    def fin_airfoil_ring(z, x_le, x_te, thick, y_base, sign, count=32):
        y_c = sign * (y_base + (z - 0.28) * cant_tan)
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

    # Z=0.26..2.92 m (sleek lower Flanker/Berkut vertical fin profile!)
    fin_ctrl = [
        (0.26, -4.60, -8.90, 0.22),
        (0.68, -5.20, -8.92, 0.18),
        (1.38, -5.98, -8.96, 0.15),
        (2.12, -6.78, -9.00, 0.11),
        (2.68, -7.32, -9.03, 0.08),
        (2.92, -7.55, -9.05, 0.055),
    ]
    fin_specs = catmull_rom_resample(fin_ctrl, 2)

    for idx, (side_name, sign) in enumerate((("l", 1.0), ("r", -1.0))):
        is_left = sign > 0
        f_rings = [fin_airfoil_ring(z, x_le, x_te, th, 1.58, sign, count=32) for (z, x_le, x_te, th) in fin_specs]
        create_loft(f"fin_{side_name}", f_rings, mat_body,
                    uv_fn=lambda wp, wn, il=is_left: uv.uv_fin(wp.x, wp.z, il), parent=fuse_obj)

        r_bot = Vector((-8.20, sign * (1.58 + (0.55 - 0.28) * cant_tan), 0.55))
        r_top = Vector((-8.46, sign * (1.58 + (2.50 - 0.28) * cant_tan), 2.50))
        r_mid = (r_bot + r_top) * 0.5
        r_rot = make_hinged_rot_matrix((r_top - r_bot).normalized(), Vector((0.0, 1.0, 0.0)))
        r_rot_inv = r_rot.inverted()
        rud_rings_w = [
            fin_airfoil_ring(0.55, -8.14, -8.92, 0.10, 1.58, sign, count=20),
            fin_airfoil_ring(1.52, -8.28, -8.98, 0.08, 1.58, sign, count=20),
            fin_airfoil_ring(2.50, -8.40, -9.04, 0.065, 1.58, sign, count=20),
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

        v_rings = [
            fin_airfoil_ring(-0.28, -6.45, -8.85, 0.075, 1.48, sign, count=16),
            fin_airfoil_ring(-0.66, -6.95, -8.78, 0.055, 1.56, sign, count=16),
            fin_airfoil_ring(-0.96, -7.35, -8.68, 0.040, 1.64, sign, count=16),
        ]
        create_loft(f"ventral_{side_name}", v_rings, mat_body, uv_box="ventral", uv_mode="xz", parent=fuse_obj)

    # -------------------------------------------------------------------------
    # 8. EXTERIOR COCKPIT SHELL + PROPER `pilot1` SEAT MOUNT + VISIBLE HUD
    # -------------------------------------------------------------------------
    build_shared_cockpit_parts(fuse_obj, mat_body, mat_glass, mat_hud, detailed_1st_person=False)

    # IMPORTANT: `ikPilot` hides mesh named `pilot1` and spawns WT's animated ZSh-7AP pilot at `pilot1`'s ORIGIN!
    # Therefore `pilot1` must be at exact seat base `(5.85, 0.0, 0.62)` as child of `fuse`, NOT `(0,0,0)`!
    make_small_box("pilot1", (5.85, 0.0, 0.62), (0.08, 0.08, 0.08), mat_body, "pilot", parent=fuse_obj)

    # -------------------------------------------------------------------------
    # 9. TRICYCLE LANDING GEAR UNDER `fuse` (Z_bottom = -2.25 m!)
    # -------------------------------------------------------------------------
    gear_c = make_cylinder_between(
        "gear_c", Vector((6.55, 0.0, -0.52)), Vector((6.55, 0.0, -1.48)),
        0.092, 0.078, mat_body, "gear_strut", parent=fuse_obj,
    )
    make_cylinder_between("gear_c_oleo", Vector((6.55, 0.0, -1.46)), Vector((6.55, 0.0, -1.92)),
                          0.060, 0.060, mat_body, "gear_chrome", uv_vrange=(0.0, 1.0), parent=gear_c)
    make_cylinder_between("gear_c_brace", Vector((7.42, 0.0, -0.50)), Vector((6.55, 0.0, -1.34)),
                          0.042, 0.038, mat_body, "gear_strut", parent=gear_c)
    make_cylinder_between("gear_c_axle", Vector((6.55, -0.23, -1.92)), Vector((6.55, 0.23, -1.92)),
                          0.042, 0.042, mat_body, "gear_strut", parent=gear_c)
    fender_r = [
        [Vector((6.32, -0.23, -1.63)), Vector((6.32, 0.23, -1.63)), Vector((6.26, 0.23, -1.65)), Vector((6.26, -0.23, -1.65))],
        [Vector((6.14, -0.23, -1.87)), Vector((6.14, 0.23, -1.87)), Vector((6.08, 0.23, -1.87)), Vector((6.08, -0.23, -1.87))],
    ]
    create_loft("gear_c_fender", fender_r, mat_body, uv_box="gear_strut", uv_vrange=(0.05, 0.50), smooth=False, parent=gear_c)

    for s_d, sg_d in (("l", 1.0), ("r", -1.0)):
        dr = [
            [Vector((7.55, sg_d * 0.30, -0.55)), Vector((7.55, sg_d * 0.33, -0.55)), Vector((7.55, sg_d * 0.38, -0.98)), Vector((7.55, sg_d * 0.35, -0.98))],
            [Vector((6.25, sg_d * 0.30, -0.57)), Vector((6.25, sg_d * 0.33, -0.57)), Vector((6.25, sg_d * 0.38, -1.00)), Vector((6.25, sg_d * 0.35, -1.00))],
        ]
        make_dual_tone_door(f"gear_c_door_{s_d}", dr, mat_body, sg_d, parent=gear_c)

    make_sculpted_wheel_mesh(
        "wheel_c", radius=0.33, width=0.17, segments=28, material=mat_body,
        origin=(6.55, 0.0, -1.92), twin_offset=0.14, parent=gear_c,
    )

    for side_name, sign in (("l", 1.0), ("r", -1.0)):
        y_m = sign * 2.15
        g_main = make_cylinder_between(
            f"gear_{side_name}", Vector((-1.05, sign * 1.90, -0.45)), Vector((-1.05, y_m, -1.38)),
            0.112, 0.092, mat_body, "gear_strut", parent=fuse_obj,
        )
        make_cylinder_between(
            f"gear_{side_name}_oleo", Vector((-1.05, y_m, -1.36)), Vector((-1.05, y_m, -1.78)),
            0.070, 0.070, mat_body, "gear_chrome", uv_vrange=(0.0, 1.0), parent=g_main,
        )
        make_cylinder_between(
            f"gear_{side_name}_brace1", Vector((-1.05, sign * 1.15, -0.52)), Vector((-1.05, sign * 2.08, -1.28)),
            0.052, 0.045, mat_body, "gear_strut", parent=g_main,
        )
        make_cylinder_between(
            f"gear_{side_name}_brace2", Vector((-0.15, sign * 1.85, -0.46)), Vector((-1.05, sign * 2.08, -1.25)),
            0.046, 0.040, mat_body, "gear_strut", parent=g_main,
        )
        mdr = [
            [Vector((-0.45, sign * 2.30, -0.40)), Vector((-0.45, sign * 2.34, -0.40)), Vector((-0.55, sign * 2.46, -1.28)), Vector((-0.55, sign * 2.42, -1.28))],
            [Vector((-1.62, sign * 2.30, -0.40)), Vector((-1.62, sign * 2.34, -0.40)), Vector((-1.52, sign * 2.46, -1.28)), Vector((-1.52, sign * 2.42, -1.28))],
        ]
        make_dual_tone_door(f"gear_{side_name}_door", mdr, mat_body, sign, parent=g_main)

        make_sculpted_wheel_mesh(
            f"wheel_{side_name}", radius=0.47, width=0.33, segments=32, material=mat_body,
            origin=(-1.05, y_m, -1.78), twin_offset=0.0, parent=g_main,
        )

    # -------------------------------------------------------------------------
    # 10. SWEPT WING PYLONS UNDER `fuse` (`pylon1..4`, CLEAR OF LOWER STARS)
    # -------------------------------------------------------------------------
    for pname, px, py, pz in (
        ("pylon1", -0.95,  3.15, -0.14),
        ("pylon2", -0.95, -3.15, -0.14),
        ("pylon3",  0.10,  4.50, -0.16),
        ("pylon4",  0.10, -4.50, -0.16),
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
        "V3_BBOX min=%s max=%s size=%.2f x %.2f x %.2f"
        % (tuple(round(v, 2) for v in lo), tuple(round(v, 2) for v in hi),
           hi.x - lo.x, hi.y - lo.y, hi.z - lo.z)
    )
    print("V3_PARTS_COUNT", len(meshes), "TRIANGLES_LOD0", tris)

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

    # Forward fuselage section visible out the windscreen (from nose X=12.0 back to behind seat X=3.4)
    cp_fuse_ctrl = [st for st in fuse_ctrl if st[0] >= 3.30]
    cp_fuse_stations = catmull_rom_resample(cp_fuse_ctrl, subdivs_per_span=2)
    cp_fuse = create_loft(
        "fuse",
        [chined_fuselage_ring(*st, count=48) for st in cp_fuse_stations],
        mat_body,
        uv_fn=lambda wp, wn: uv.uv_fuselage(wp.x, wp.y, wp.z, wn.z),
    )
    make_cylinder_between("pitot", Vector((11.95, 0.0, -0.30)), Vector((13.10, 0.0, -0.30)), 0.028, 0.007,
                          mat_body, "gear_chrome", uv_vrange=(0.0, 1.0), segments=12, parent=cp_fuse)
    # Visible forward canards & leading wing shoulders when looking left/right from cockpit eye!
    for side_name, sign in (("l", 1.0), ("r", -1.0)):
        is_left = sign > 0
        c_ctrl = [(1.22, 5.75, 3.65, 0.13, 0.12), (2.25, 4.78, 3.36, 0.10, 0.13), (3.45, 3.90, 3.10, 0.055, 0.14)]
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
    # Save dedicated 1st-person cockpit blend for visual studio check too
    cp_blend = STAGE_DIR / "su47_orig_v3_cockpit.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(cp_blend))
    cp_path = EXPORT_DIR / f"{RES_NAME}_cockpit.lod00.dag"
    bpy.ops.export_scene.dag(filepath=str(cp_path))
    print("EXPORTED_COCKPIT", cp_path.name, cp_path.stat().st_size)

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
            return ((5.5, -0.82, 0.12), (1.8, 0.28, 0.28))
        if name.startswith(("pilot", "cockpit_control", "cover")):
            return ((5.9, 0.0, 0.92), (1.9, 0.80, 0.80))
        if name.startswith("radar"):
            return ((10.4, 0.0, -0.10), (2.2, 0.80, 0.65))
        if name.startswith("electronic"):
            return ((8.2, 0.0, 0.10), (1.4, 0.90, 0.60))
        if name.startswith(("engine", "oil")):
            side = 1.0 if name.endswith("1_dm") else -1.0
            return ((-6.5, side * 0.88, -0.14), (4.2, 1.00, 1.00))
        if name.startswith(("elevator", "tail", "fin", "rudder")):
            side = -1.0 if name.endswith(("1_dm", "2_dm", "r_dm")) else 1.0
            if name in ("tail_dm", "tailcontrol_dm"):
                return ((-8.0, 0.0, 0.05), (3.4, 2.6, 0.95))
            return ((-7.5, side * 1.95, 1.45), (3.0, 0.85, 2.3))
        if name.startswith(("wing", "spar", "flaperon")):
            side = -1.0 if ("_r" in name) else 1.0
            if "wing2" in name or "spar2" in name:
                return ((1.9, side * 6.8, -0.08), (2.2, 3.0, 0.28))
            if "wing1" in name or "spar1" in name:
                return ((0.3, side * 4.5, -0.02), (3.0, 2.5, 0.32))
            return ((-1.6, side * 2.4, 0.02), (4.0, 1.8, 0.36))
        if name.startswith("gear_c"):
            return ((6.55, 0.0, -1.40), (0.65, 0.55, 1.70))
        if name.startswith("gear_l"):
            return ((-1.05, 2.15, -1.35), (0.85, 0.55, 1.80))
        if name.startswith("gear_r"):
            return ((-1.05, -2.15, -1.35), (0.85, 0.55, 1.80))
        if name.startswith("tank"):
            return ((-1.2, 0.0, 0.05), (4.8, 2.0, 0.85))
        return ((0.5, 0.0, 0.05), (6.5, 2.1, 1.15))

    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for name in dm_names:
        pos, dims = dm_box_spec(name)
        dm_box(name, pos, dims)

    clips = [
        ("_ClipCGear",      (6.55,  0.00, -2.25)),
        ("_ClipLGear",      (-1.05,  2.15, -2.25)),
        ("_ClipRGear",      (-1.05, -2.15, -2.25)),
        ("_Clip",           (0.00,  0.00, -0.64)),
        ("_Clip00",         (11.95, 0.00, -0.30)),
        ("_Clip01",         (5.50,  0.00, -0.60)),
        ("_Clip02",         (-5.00, 0.00, -0.45)),
        ("_Clip03",         (6.05,  0.00,  1.46)),
        ("_Clip_wing_l_00", (2.15,  8.35, -0.10)),
        ("_Clip_wing_r_00", (2.15, -8.35, -0.10)),
        ("_Clip_tail_00",   (-8.30,  2.38,  2.92)),
        ("_Clip_tail_01",   (-8.30, -2.38,  2.92)),
        ("_Clip_tail_02",   (-10.95, 1.58, -0.02)),
    ]
    for cname, cpos in clips:
        clip_octa(cname, cpos, r=0.15)

    bpy.context.view_layer.update()
    dm_path = EXPORT_DIR / f"{RES_NAME}_dm.dag"
    bpy.ops.export_scene.dag(filepath=str(dm_path))
    print("EXPORTED_DM", dm_path.name, dm_path.stat().st_size, "dm_parts", len(dm_names), "clips", len(clips))


if __name__ == "__main__":
    build()
