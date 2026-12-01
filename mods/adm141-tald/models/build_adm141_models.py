"""Build custom ADM-141A TALD & ADM-141C ITALD 3D assets in Blender 4.5 + dag4blend.

Outputs under D:\WarThunderOffline\work\adm141-tald-mod\models\:
  tex/adm141_tald_c.tga          1024x1024 tactical gull-gray + orange decoy atlas
  adm141_tald.blend              Editable Blender source scene with 4 variant collections
  preview/adm141a_deployed.png   Workbench textured 3/4 view (ADM-141A deployed)
  preview/adm141c_deployed.png   Workbench textured 3/4 low view (ADM-141C w/ J700 intake & nozzle)
  preview/adm141_folded_pair.png Workbench side-by-side comparison of folded A & C
  export/adm141{a,c}_{folded,deployed}.lod00.dag
  export/adm141{a,c}_{folded,deployed}_dm.dag (mesh named fuse_dm)
"""

import math
import struct
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

STAGE_DIR = Path(r"D:\WarThunderOffline\work\adm141-tald-mod\models")
TEX_DIR = STAGE_DIR / "tex"
EXPORT_DIR = STAGE_DIR / "export"
PREVIEW_DIR = STAGE_DIR / "preview"
TEX_PATH = TEX_DIR / "adm141_tald_c.tga"
BLEND_PATH = STAGE_DIR / "adm141_tald.blend"

# Atlas UV boxes (u0, v0, u1, v1) with safe inner margin against mip bleed
UV_GULL_GRAY = (0.04, 0.54, 0.46, 0.96)
UV_ORANGE_BAND = (0.54, 0.54, 0.96, 0.96)
UV_RADOME = (0.04, 0.04, 0.46, 0.46)
UV_GUNMETAL = (0.54, 0.04, 0.84, 0.46)
UV_DARK_BORE = (0.89, 0.04, 0.97, 0.46)


def write_atlas_tga(path: Path, size: int = 1024):
    """Write a crisp 24-bit top-left TGA atlas divided into 4 clean tactical quadrants."""
    path.parent.mkdir(parents=True, exist_ok=True)
    half = size // 2
    bore_x = int(size * 0.87)

    # Colors in BGR order for 24-bit TGA
    gull = (204, 198, 190)
    gull_seam = (156, 152, 146)
    gull_rivet = (176, 172, 166)
    orange = (28, 92, 232)
    yellow = (36, 206, 240)
    black_trim = (24, 26, 30)
    radome = (54, 48, 44)
    radome_seam = (72, 66, 60)
    gunmetal = (86, 78, 72)
    gunmetal_hi = (108, 100, 94)
    dark_bore = (24, 20, 18)

    rows = []
    for y in range(size):
        row = bytearray()
        in_top = y < half
        for x in range(size):
            in_left = x < half
            if in_top and in_left:
                # Quadrant 1 (Top-Left, Blender UV v > 0.5, u < 0.5): US Navy light gull-gray panels
                if (x % 128 in (0, 1)) or (y % 128 in (0, 1)):
                    c = gull_seam
                elif (x % 32 in (6, 7)) and (y % 128 in (8, 9, 118, 119)):
                    c = gull_rivet
                else:
                    c = gull
            elif in_top and not in_left:
                # Quadrant 2 (Top-Right, Blender UV v > 0.5, u > 0.5): International orange + caution borders
                dy = y
                if dy < 32 or dy >= half - 32:
                    c = black_trim
                elif dy < 48 or dy >= half - 48:
                    stripe = ((x - half) // 24 + (dy // 8)) % 2 == 0
                    c = yellow if stripe else black_trim
                else:
                    c = orange
            elif not in_top and in_left:
                # Quadrant 3 (Bottom-Left, Blender UV v < 0.5, u < 0.5): Charcoal dielectric radome
                if y % 128 in (0, 1):
                    c = radome_seam
                else:
                    c = radome
            else:
                # Quadrant 4 (Bottom-Right, Blender UV v < 0.5, u > 0.5): Gunmetal + dark bore
                if x >= bore_x:
                    c = dark_bore
                elif (x % 64 in (0, 1)) or (y % 64 in (0, 1)):
                    c = gunmetal_hi
                else:
                    c = gunmetal
            row.extend(c)
        rows.append(bytes(row))

    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, size, size, 24, 0x20)
    path.write_bytes(header + b"".join(rows))
    print("WROTE_TEX", path, path.stat().st_size)


def map_uv_box(mesh, uv_box):
    """Planar-project all mesh faces cleanly inside uv_box=(u0, v0, u1, v1)."""
    u0, v0, u1, v1 = uv_box
    uv_layer = mesh.uv_layers.get("UVMap") or mesh.uv_layers.new(name="UVMap")
    if not mesh.vertices:
        return
    xs = [v.co.x for v in mesh.vertices]
    ys = [v.co.y for v in mesh.vertices]
    zs = [v.co.z for v in mesh.vertices]
    min_x, span_x = min(xs), max(1e-4, max(xs) - min(xs))
    min_y, span_y = min(ys), max(1e-4, max(ys) - min(ys))
    min_z, span_z = min(zs), max(1e-4, max(zs) - min(zs))

    for poly in mesh.polygons:
        nx, ny, nz = (abs(v) for v in poly.normal)
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            if nz >= nx and nz >= ny:
                su = (co.x - min_x) / span_x
                sv = (co.y - min_y) / span_y
            elif nx >= ny:
                su = (co.y - min_y) / span_y
                sv = (co.z - min_z) / span_z
            else:
                su = (co.x - min_x) / span_x
                sv = (co.z - min_z) / span_z
            u = u0 + max(0.0, min(1.0, su)) * (u1 - u0)
            v = v0 + max(0.0, min(1.0, sv)) * (v1 - v0)
            uv_layer.data[li].uv = (u, v)


def finalize_bmesh_object(bm, name: str, collection, mat, uv_box):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    map_uv_box(mesh, uv_box)
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def _chamfered_section(bm, x: float, half_y: float, half_z: float, chamfer_y: float, chamfer_z: float, z_center: float = 0.0):
    cy = max(0.0, min(half_y * 0.6, chamfer_y))
    cz = max(0.0, min(half_z * 0.6, chamfer_z))
    pts = [
        (x, -half_y + cy, z_center - half_z),
        (x, half_y - cy, z_center - half_z),
        (x, half_y, z_center - half_z + cz),
        (x, half_y, z_center + half_z - cz),
        (x, half_y - cy, z_center + half_z),
        (x, -half_y + cy, z_center + half_z),
        (x, -half_y, z_center + half_z - cz),
        (x, -half_y, z_center - half_z + cz),
    ]
    return [bm.verts.new(p) for p in pts]


def make_chamfered_loft(name: str, sections: list, collection, mat, uv_box, cap_front=True, cap_back=True):
    """Loft closed 8-vertex chamfered cross-sections from back to front."""
    bm = bmesh.new()
    rings = [_chamfered_section(bm, *sec) for sec in sections]
    for r0, r1 in zip(rings, rings[1:]):
        n = len(r0)
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((r0[i], r0[j], r1[j], r1[i]))
    if cap_back:
        bm.faces.new(list(reversed(rings[0])))
    if cap_front:
        bm.faces.new(rings[-1])
    return finalize_bmesh_object(bm, name, collection, mat, uv_box)


def make_box(name: str, center, dims, collection, mat, uv_box):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    cx, cy, cz = center
    dx, dy, dz = dims
    for v in bm.verts:
        v.co = Vector((cx + v.co.x * dx, cy + v.co.y * dy, cz + v.co.z * dz))
    return finalize_bmesh_object(bm, name, collection, mat, uv_box)


def make_swept_prism(name: str, x_front_root, x_back_root, x_front_tip, x_back_tip,
                     y0, y1, z0, z1, t_root, t_tip, collection, mat, uv_box, axis="Y"):
    """Build a crisp airfoil-like tapered fin/wing slab along +Y/-Y or +Z."""
    bm = bmesh.new()
    if axis == "Y":
        r = [
            bm.verts.new((x_front_root, y0, z0)),
            bm.verts.new((x_back_root, y0, z0)),
            bm.verts.new((x_back_root, y0, z0 + t_root)),
            bm.verts.new((x_front_root, y0, z0 + t_root)),
        ]
        t = [
            bm.verts.new((x_front_tip, y1, z1)),
            bm.verts.new((x_back_tip, y1, z1)),
            bm.verts.new((x_back_tip, y1, z1 + t_tip)),
            bm.verts.new((x_front_tip, y1, z1 + t_tip)),
        ]
    else:  # vertical fin extruded along Z
        r = [
            bm.verts.new((x_front_root, -t_root * 0.5, z0)),
            bm.verts.new((x_back_root, -t_root * 0.5, z0)),
            bm.verts.new((x_back_root, t_root * 0.5, z0)),
            bm.verts.new((x_front_root, t_root * 0.5, z0)),
        ]
        t = [
            bm.verts.new((x_front_tip, -t_tip * 0.5, z1)),
            bm.verts.new((x_back_tip, -t_tip * 0.5, z1)),
            bm.verts.new((x_back_tip, t_tip * 0.5, z1)),
            bm.verts.new((x_front_tip, t_tip * 0.5, z1)),
        ]
    bm.faces.new(list(reversed(r)))
    bm.faces.new(t)
    for i in range(4):
        j = (i + 1) % 4
        bm.faces.new((r[i], r[j], t[j], t[i]))
    return finalize_bmesh_object(bm, name, collection, mat, uv_box)


def make_nozzle(name_prefix: str, x_front: float, x_back: float, r_front: float, r_back: float,
                z_center: float, collection, mat):
    """Build J700 turbojet circular exhaust shroud + recessed dark inner core."""
    segs = 16
    bm = bmesh.new()
    front_ring = []
    back_ring = []
    for i in range(segs):
        ang = 2.0 * math.pi * i / segs
        cy, cz = math.cos(ang), math.sin(ang)
        front_ring.append(bm.verts.new((x_front, cy * r_front, z_center + cz * r_front)))
        back_ring.append(bm.verts.new((x_back, cy * r_back, z_center + cz * r_back)))
    bm.faces.new(front_ring)
    bm.faces.new(list(reversed(back_ring)))
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new((back_ring[i], back_ring[j], front_ring[j], front_ring[i]))
    shroud = finalize_bmesh_object(bm, f"{name_prefix}_shroud", collection, mat, UV_GUNMETAL)

    # Dark inner exhaust plug slightly protruding aft inside nozzle
    bm_in = bmesh.new()
    r_in = r_back * 0.74
    in_front = []
    in_back = []
    for i in range(segs):
        ang = 2.0 * math.pi * i / segs
        cy, cz = math.cos(ang), math.sin(ang)
        in_front.append(bm_in.verts.new((x_front - 0.01, cy * r_in, z_center + cz * r_in)))
        in_back.append(bm_in.verts.new((x_back + 0.004, cy * r_in, z_center + cz * r_in)))
    bm_in.faces.new(in_front)
    bm_in.faces.new(list(reversed(in_back)))
    for i in range(segs):
        j = (i + 1) % segs
        bm_in.faces.new((in_back[i], in_back[j], in_front[j], in_front[i]))
    core = finalize_bmesh_object(bm_in, f"{name_prefix}_core", collection, mat, UV_DARK_BORE)
    return [shroud, core]


def make_intake_scoop(name_prefix: str, collection, mat):
    """Build ADM-141C ventral J700 turbojet air intake scoop under aft-mid fuselage."""
    # Main gunmetal fairing lofted from x=-0.64 (faired into belly) to x=-0.08 (forward lip)
    scoop = make_chamfered_loft(
        f"{name_prefix}_cowl",
        [
            (-0.64, 0.068, 0.025, 0.02, 0.01, -0.175),
            (-0.46, 0.082, 0.068, 0.025, 0.02, -0.228),
            (-0.10, 0.082, 0.068, 0.025, 0.02, -0.228),
            (-0.07, 0.078, 0.060, 0.024, 0.018, -0.224),
        ],
        collection,
        mat,
        UV_GUNMETAL,
    )
    # Dark intake face recessed just behind forward cowl lip
    intake_mouth = make_box(
        f"{name_prefix}_mouth",
        (-0.085, 0.0, -0.224),
        (0.036, 0.125, 0.088),
        collection,
        mat,
        UV_DARK_BORE,
    )
    return [scoop, intake_mouth]


def build_variant(variant_name: str, powered: bool, deployed: bool, collection, mat, offset=(0.0, 0.0, 0.0)):
    """Construct one complete ADM-141 variant inside collection (+X forward, +Y left, +Z up)."""
    objs = []

    # 1. Fuselage Aft + Mid Gull-Gray (x = -1.17 .. +0.42), cross-section 0.25m wide x 0.34m tall
    objs.append(make_chamfered_loft(
        f"{variant_name}_fuse_aft",
        [
            (-1.17, 0.125, 0.170, 0.034, 0.034, 0.0),
            (0.42, 0.125, 0.170, 0.034, 0.034, 0.0),
        ],
        collection, mat, UV_GULL_GRAY,
    ))

    # 2. High-Vis Orange Decoy Band (x = +0.42 .. +0.68)
    objs.append(make_chamfered_loft(
        f"{variant_name}_band_orange",
        [
            (0.42, 0.126, 0.171, 0.034, 0.034, 0.0),
            (0.68, 0.126, 0.171, 0.034, 0.034, 0.0),
        ],
        collection, mat, UV_ORANGE_BAND,
    ))

    # 3. Forward Fuselage Collar Gull-Gray (x = +0.68 .. +0.84)
    objs.append(make_chamfered_loft(
        f"{variant_name}_fuse_fwd",
        [
            (0.68, 0.125, 0.170, 0.034, 0.034, 0.0),
            (0.84, 0.123, 0.165, 0.036, 0.036, 0.0),
        ],
        collection, mat, UV_GULL_GRAY,
    ))

    # 4. Faceted Dielectric Nose Radome (x = +0.84 .. +1.17)
    objs.append(make_chamfered_loft(
        f"{variant_name}_radome",
        [
            (0.84, 0.123, 0.165, 0.038, 0.040, 0.0),
            (1.01, 0.090, 0.118, 0.036, 0.044, -0.005),
            (1.13, 0.042, 0.052, 0.020, 0.022, -0.010),
            (1.17, 0.014, 0.016, 0.006, 0.006, -0.012),
        ],
        collection, mat, UV_RADOME,
    ))

    # 5. Twin Dorsal BRU-55 Suspension Lugs
    for idx, lx in enumerate((-0.18, 0.18)):
        objs.append(make_box(
            f"{variant_name}_lug_{idx}",
            (lx, 0.0, 0.192),
            (0.055, 0.026, 0.048),
            collection, mat, UV_GUNMETAL,
        ))

    # 6. 3-Fin Empennage (dorsal vertical fin + twin horizontal stabilizers)
    objs.append(make_swept_prism(
        f"{variant_name}_fin_top",
        x_front_root=-0.76, x_back_root=-1.14,
        x_front_tip=-0.96, x_back_tip=-1.16,
        y0=0.0, y1=0.0, z0=0.165, z1=0.50,
        t_root=0.024, t_tip=0.014,
        collection=collection, mat=mat, uv_box=UV_GULL_GRAY, axis="Z",
    ))
    for side, sgn in (("l", 1.0), ("r", -1.0)):
        objs.append(make_swept_prism(
            f"{variant_name}_stab_{side}",
            x_front_root=-0.78, x_back_root=-1.14,
            x_front_tip=-0.95, x_back_tip=-1.15,
            y0=sgn * 0.115, y1=sgn * 0.44,
            z0=0.085, z1=0.095,
            t_root=0.020, t_tip=0.012,
            collection=collection, mat=mat, uv_box=UV_GULL_GRAY, axis="Y",
        ))

    # 7. Main Wings (Deployed 1.55 m span vs Folded <= 0.40 m width)
    if deployed:
        for side, sgn in (("l", 1.0), ("r", -1.0)):
            objs.append(make_swept_prism(
                f"{variant_name}_wing_in_{side}",
                x_front_root=0.20, x_back_root=-0.06,
                x_front_tip=0.15, x_back_tip=-0.05,
                y0=sgn * 0.118, y1=sgn * 0.695,
                z0=0.032, z1=0.038,
                t_root=0.036, t_tip=0.022,
                collection=collection, mat=mat, uv_box=UV_GULL_GRAY, axis="Y",
            ))
            # High-vis orange wingtip identification cap (span reaches +-0.775 -> 1.55 m total)
            objs.append(make_swept_prism(
                f"{variant_name}_wing_tip_{side}",
                x_front_root=0.15, x_back_root=-0.05,
                x_front_tip=0.12, x_back_tip=-0.05,
                y0=sgn * 0.695, y1=sgn * 0.775,
                z0=0.038, z1=0.042,
                t_root=0.022, t_tip=0.015,
                collection=collection, mat=mat, uv_box=UV_ORANGE_BAND, axis="Y",
            ))
    else:
        # Folded forward/aft flush against fuselage flanks (max width ~0.37m <= 0.42m)
        for side, sgn in (("l", 1.0), ("r", -1.0)):
            objs.append(make_box(
                f"{variant_name}_wing_fold_{side}",
                (-0.24, sgn * 0.156, 0.045),
                (0.84, 0.056, 0.165),
                collection, mat, UV_GULL_GRAY,
            ))
            objs.append(make_box(
                f"{variant_name}_wing_fold_tip_{side}",
                (-0.72, sgn * 0.156, 0.045),
                (0.12, 0.058, 0.165),
                collection, mat, UV_ORANGE_BAND,
            ))

    # 8. Propulsion signature: A (flat glider bulkhead) vs C (J700 scoop + circular exhaust nozzle)
    if powered:
        objs.extend(make_intake_scoop(f"{variant_name}_intake", collection, mat))
        objs.extend(make_nozzle(f"{variant_name}_nozzle", -1.16, -1.30, 0.102, 0.076, -0.02, collection, mat))
    else:
        objs.append(make_box(
            f"{variant_name}_aft_cap",
            (-1.175, 0.0, 0.0),
            (0.03, 0.14, 0.18),
            collection, mat, UV_GUNMETAL,
        ))

    if offset != (0.0, 0.0, 0.0):
        ox, oy, oz = offset
        for obj in objs:
            obj.location = Vector((ox, oy, oz))

    return objs


def create_material():
    mat = bpy.data.materials.new("adm141_tald_mat")
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf:
        img = bpy.data.images.load(str(TEX_PATH), check_existing=True)
        tex_node = nt.nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.55

    dm = mat.dagormat
    dm.textures.tex0 = str(TEX_PATH)
    dm.use_shader_enum = True
    dm.shader_class_enum = "dynamic_simple"
    print("MATERIAL_OK", dm.shader_class, dm.textures.tex0)
    return mat


def configure_dag4blend():
    import addon_utils
    addon_utils.modules_refresh()
    if "dag4blend" not in bpy.context.preferences.addons:
        addon_utils.enable("dag4blend", default_set=True, persistent=False)
    prefs = bpy.context.preferences.addons["dag4blend"].preferences
    prefs.projects.clear()
    proj = prefs.projects.add()
    proj.name = "adm141_tald"
    proj.path = str(STAGE_DIR)
    prefs.project_active = "0"


def render_preview(out_png: Path, cam_loc, cam_target, lens=42.0):
    out_png.parent.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "TEXTURE"
    scene.display.shading.show_specular_highlight = True
    scene.render.resolution_x = 960
    scene.render.resolution_y = 640
    scene.render.image_settings.file_format = "PNG"

    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_data.lens = lens
    cam_obj = bpy.data.objects.new("PreviewCam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    loc = Vector(cam_loc)
    target = Vector(cam_target)
    cam_obj.location = loc
    cam_obj.rotation_euler = (target - loc).to_track_quat("-Z", "Y").to_euler()

    scene.render.filepath = str(out_png)
    bpy.ops.render.render(write_still=True)
    print("RENDERED_PREVIEW", out_png, out_png.stat().st_size)

    bpy.data.objects.remove(cam_obj, do_unlink=True)
    bpy.data.cameras.remove(cam_data, do_unlink=True)


def clear_all_objects():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)


def build_dm_box(variant_name: str, powered: bool, deployed: bool, collection, mat):
    """Build closed single collision mesh strictly named `fuse_dm` for WT DM binding."""
    x_min = -1.30 if powered else -1.18
    x_max = 1.17
    span_y = 1.56 if deployed else 0.42
    z_min = -0.30 if powered else -0.18
    z_max = 0.50
    cx = 0.5 * (x_min + x_max)
    cz = 0.5 * (z_min + z_max)
    return make_box(
        "fuse_dm",
        (cx, 0.0, cz),
        (x_max - x_min, span_y, z_max - z_min),
        collection,
        mat,
        UV_GULL_GRAY,
    )


def main():
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    write_atlas_tga(TEX_PATH)

    variants = [
        ("adm141a_folded", False, False, (0.0, 2.4, 0.0)),
        ("adm141a_deployed", False, True, (0.0, 0.8, 0.0)),
        ("adm141c_folded", True, False, (0.0, -0.8, 0.0)),
        ("adm141c_deployed", True, True, (0.0, -2.4, 0.0)),
    ]

    # 1. Build combined editable .blend scene with all 4 collections neatly spaced along Y
    bpy.ops.wm.read_homefile(use_empty=True)
    configure_dag4blend()
    mat = create_material()

    scene = bpy.context.scene
    for vname, powered, deployed, offset in variants:
        col = bpy.data.collections.new(vname)
        scene.collection.children.link(col)
        build_variant(vname, powered, deployed, col, mat, offset=offset)

    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH))
    print("SAVED_BLEND", BLEND_PATH, BLEND_PATH.stat().st_size)

    # 2. Render isolated previews & export each variant cleanly to .lod00.dag + _dm.dag
    for vname, powered, deployed, _offset in variants:
        clear_all_objects()
        col = bpy.data.collections.new(vname)
        scene.collection.children.link(col)
        build_variant(vname, powered, deployed, col, mat, offset=(0.0, 0.0, 0.0))

        if vname == "adm141a_deployed":
            render_preview(PREVIEW_DIR / "adm141a_deployed.png", (2.4, -2.0, 1.05), (0.0, 0.0, 0.05), lens=40.0)
        elif vname == "adm141c_deployed":
            render_preview(PREVIEW_DIR / "adm141c_deployed.png", (-2.2, -2.1, -0.55), (-0.05, 0.0, -0.04), lens=38.0)

        lod0_path = EXPORT_DIR / f"{vname}.lod00.dag"
        bpy.ops.export_scene.dag(filepath=str(lod0_path))
        tris = sum(
            sum(max(0, len(p.vertices) - 2) for p in o.data.polygons)
            for o in bpy.data.objects if o.type == "MESH"
        )
        print("EXPORTED_LOD0", lod0_path.name, lod0_path.stat().st_size, "tris=", tris)

        # Export closed collision DM
        clear_all_objects()
        dm_col = bpy.data.collections.new(f"{vname}_dm")
        scene.collection.children.link(dm_col)
        build_dm_box(vname, powered, deployed, dm_col, mat)
        dm_path = EXPORT_DIR / f"{vname}_dm.dag"
        bpy.ops.export_scene.dag(filepath=str(dm_path))
        print("EXPORTED_DM", dm_path.name, dm_path.stat().st_size)

    # 3. Render side-by-side comparison of folded A (+Y=+0.45) and folded C (-Y=-0.45)
    clear_all_objects()
    col_pair = bpy.data.collections.new("folded_pair")
    scene.collection.children.link(col_pair)
    build_variant("adm141a_folded", False, False, col_pair, mat, offset=(0.0, 0.45, 0.0))
    build_variant("adm141c_folded", True, False, col_pair, mat, offset=(0.0, -0.45, 0.0))
    render_preview(PREVIEW_DIR / "adm141_folded_pair.png", (2.6, -2.8, -0.45), (-0.05, 0.0, 0.02), lens=36.0)


if __name__ == "__main__":
    main()
