"""Assemble the complete C2 Ariete (公羊 C2) model in Blender 5.3 from extracted JSON donors.

Designed to be run inside live Blender 5.3 (via Blender MCP execute_blender_code) or
background Blender. Builds clean node hierarchy, visual meshes, collision (_dm) meshes,
X-ray meshes, Lothar-SD gunner sight upgrade, and saves:
  D:\WarThunderOffline\work\ariete-c2\models\ariete_c2.blend
  D:\WarThunderOffline\work\ariete-c2\models\c2_assembled.json (clean export payload for dag4blend)
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

WORKSPACE = Path(r"D:\WarThunderOffline")
EXT_DIR = WORKSPACE / "work/ariete-c2/extracted"
TEX_DIR = WORKSPACE / "work/ariete-c2/models/tex"
BLEND_OUT = WORKSPACE / "work/ariete-c2/models/ariete_c2.blend"
PAYLOAD_OUT = WORKSPACE / "work/ariete-c2/models/c2_assembled.json"

CHANGE = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))


def _dagor_to_blender_pos(v) -> Vector:
    return Vector((float(v[0]), float(v[2]), float(v[1])))


def _dagor_to_blender_mat(m4x4) -> Matrix:
    """Map Dagor node matrix to Blender world space (det=+1, positive scale)."""
    return CHANGE @ Matrix(m4x4)


def _make_dagor_mat_with_pos(base_m4x4, pos_bl: Vector) -> Matrix:
    """Preserve Dagor node orientation while placing translation at Blender world pos."""
    m = Matrix(base_m4x4)
    m[0][3] = float(pos_bl.x)
    m[1][3] = float(pos_bl.z)
    m[2][3] = float(pos_bl.y)
    return CHANGE @ m


def _ensure_collection(name: str, parent=None):
    col = bpy.data.collections.get(name)
    if col is None:
        col = bpy.data.collections.new(name)
        if parent is None:
            bpy.context.scene.collection.children.link(col)
        else:
            parent.children.link(col)
    return col


def _link_only(obj, col) -> None:
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def _make_preview_material(name: str, tex_c: Path, rgba_fallback=(0.30, 0.35, 0.24, 1.0)):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    if tex_c.is_file():
        img = bpy.data.images.load(str(tex_c), check_existing=True)
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = img
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = rgba_fallback
    bsdf.inputs["Roughness"].default_value = 0.62
    return mat


def _create_mesh_obj(
    name: str,
    vertices_dagor,
    faces,
    uv_list,
    col,
    mat,
    *,
    parent_obj=None,
    delta_bl=Vector((0.0, 0.0, 0.0)),
    shift_x_bl: float = 0.0,
    push_y_sign: float = 0.0,
    center_origin: bool = False,
):
    mesh = bpy.data.meshes.new(name + "_mesh")
    verts_bl = [
        (float(v[0]) + delta_bl.x + shift_x_bl, float(v[2]) + delta_bl.y + push_y_sign, float(v[1]) + delta_bl.z)
        for v in vertices_dagor
    ]
    # Dagor extracted winding (vol6 < 0) becomes outward (+vol) in Blender under CHANGE (det=-1)
    faces_bl = [list(f) for f in faces]

    origin = Vector((0.0, 0.0, 0.0))
    if center_origin and verts_bl:
        cx = sum(v[0] for v in verts_bl) / len(verts_bl)
        cy = sum(v[1] for v in verts_bl) / len(verts_bl)
        cz = sum(v[2] for v in verts_bl) / len(verts_bl)
        origin = Vector((cx, cy, cz))
        verts_bl = [(v[0] - cx, v[1] - cy, v[2] - cz) for v in verts_bl]

    mesh.from_pydata(verts_bl, [], faces_bl)
    mesh.update()
    if uv_list:
        uv_layer = mesh.uv_layers.new(name="UVMap")
        for loop in mesh.loops:
            u, v = uv_list[loop.vertex_index]
            uv_layer.data[loop.index].uv = (float(u), float(v))
    else:
        uv_layer = mesh.uv_layers.new(name="UVMap")
        for loop in mesh.loops:
            co = mesh.vertices[loop.vertex_index].co
            uv_layer.data[loop.index].uv = (co.x * 0.2 + 0.5, co.z * 0.2 + 0.5)

    obj = bpy.data.objects.new(name, mesh)
    _link_only(obj, col)
    if mat is not None:
        obj.data.materials.append(mat)
    if center_origin:
        obj.location = origin
    if parent_obj is not None:
        obj.parent = parent_obj
        bpy.context.view_layer.update()
        obj.matrix_parent_inverse = parent_obj.matrix_world.inverted()
    return obj


def _build_lothar_sd_hood(parent_obj, col, mat_armor, mat_optic, mat_dark, gunner_cam_world_bl: Vector):
    """Build modern Leonardo Lothar-SD gunner sight armored housing & dual thermal/day aperture."""
    cx = gunner_cam_world_bl.x + 0.05
    cy = gunner_cam_world_bl.y
    cz = gunner_cam_world_bl.z + 0.045

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        vx = cx + v.co.x * 0.44
        vy = cy + v.co.y * 0.36
        vz = cz + v.co.z * 0.25
        # Sloped armored roof & subtle inward taper on top
        if v.co.z > 0:
            vy = cy + v.co.y * 0.32
            if v.co.x < 0:
                vz -= 0.035
        bm_v = v
        bm_v.co = Vector((vx, vy, vz))
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.015, segments=2, affect="EDGES")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    hood_mesh = bpy.data.meshes.new("lothar_sd_hood_mesh")
    bm.to_mesh(hood_mesh)
    bm.free()
    uv = hood_mesh.uv_layers.new(name="UVMap")
    for lp in hood_mesh.loops:
        co = hood_mesh.vertices[lp.vertex_index].co
        uv.data[lp.index].uv = (co.x * 0.5 + 0.5, co.z * 0.5 + 0.5)
    hood_obj = bpy.data.objects.new("ex_armor_turret_lothar_sd", hood_mesh)
    _link_only(hood_obj, col)
    hood_obj.data.materials.append(mat_armor)
    hood_obj.parent = parent_obj
    bpy.context.view_layer.update()
    hood_obj.matrix_parent_inverse = parent_obj.matrix_world.inverted()

    # Armored optical bezel frame
    bm_bez = bmesh.new()
    bmesh.ops.create_cube(bm_bez, size=1.0)
    for v in bm_bez.verts:
        v.co = Vector((cx + 0.215 + v.co.x * 0.025, cy + v.co.y * 0.30, cz + v.co.z * 0.175))
    bmesh.ops.recalc_face_normals(bm_bez, faces=bm_bez.faces)
    bez_mesh = bpy.data.meshes.new("lothar_sd_bezel_mesh")
    bm_bez.to_mesh(bez_mesh)
    bm_bez.free()
    uv_b = bez_mesh.uv_layers.new(name="UVMap")
    for lp in bez_mesh.loops:
        uv_b.data[lp.index].uv = (0.5, 0.5)
    bez_obj = bpy.data.objects.new("ex_decor_lothar_sd_bezel", bez_mesh)
    _link_only(bez_obj, col)
    bez_obj.data.materials.append(mat_dark)
    bez_obj.parent = hood_obj
    bpy.context.view_layer.update()
    bez_obj.matrix_parent_inverse = hood_obj.matrix_world.inverted()

    # Front dual-aperture optical window panes (left thermal + right day/LRF)
    bm2 = bmesh.new()
    for dy, wy in ((-0.072, 0.115), (0.072, 0.115)):
        ret = bmesh.ops.create_cube(bm2, size=1.0)
        for v in ret["verts"]:
            v.co = Vector((
                cx + 0.226 + v.co.x * 0.012,
                cy + dy + v.co.y * wy,
                cz + v.co.z * 0.135,
            ))
    bmesh.ops.recalc_face_normals(bm2, faces=bm2.faces)
    glass_mesh = bpy.data.meshes.new("lothar_sd_glass_mesh")
    bm2.to_mesh(glass_mesh)
    bm2.free()
    uv2 = glass_mesh.uv_layers.new(name="UVMap")
    for lp in glass_mesh.loops:
        uv2.data[lp.index].uv = (0.5, 0.5)
    glass_obj = bpy.data.objects.new("ex_decor_lothar_sd_glass", glass_mesh)
    _link_only(glass_obj, col)
    glass_obj.data.materials.append(mat_optic)
    glass_obj.parent = hood_obj
    bpy.context.view_layer.update()
    glass_obj.matrix_parent_inverse = hood_obj.matrix_world.inverted()

    return hood_obj, glass_obj


def _build_hitrole_collar(parent_obj, col, mat_armor, center_bl: Vector):
    """Build bolted circular turret-roof pedestal collar under the 12.7mm Hitrole RWS."""
    bm = bmesh.new()
    bmesh.ops.create_cone(
        bm,
        cap_ends=True,
        cap_tris=False,
        segments=24,
        radius1=0.22,
        radius2=0.19,
        depth=0.12,
    )
    for v in bm.verts:
        v.co += Vector((center_bl.x, center_bl.y, center_bl.z - 0.04))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("hitrole_collar_mesh")
    bm.to_mesh(mesh)
    bm.free()
    uv = mesh.uv_layers.new(name="UVMap")
    for lp in mesh.loops:
        co = mesh.vertices[lp.vertex_index].co
        uv.data[lp.index].uv = (co.x * 0.5 + 0.5, co.y * 0.5 + 0.5)
    obj = bpy.data.objects.new("ex_decor_hitrole_collar", mesh)
    _link_only(obj, col)
    obj.data.materials.append(mat_armor)
    obj.parent = parent_obj
    bpy.context.view_layer.update()
    obj.matrix_parent_inverse = parent_obj.matrix_world.inverted()
    return obj


def _clear_scene() -> None:
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.lights, bpy.data.cameras, bpy.data.images):
        for item in list(block):
            if item.users == 0:
                block.remove(item)


def main(render_previews: bool = False):
    _clear_scene()
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"

    col_skel = _ensure_collection("C2_Skeleton")
    col_base = _ensure_collection("C2_Base_AMV")
    col_war = _ensure_collection("C2_WAR_Armor")
    col_pso = _ensure_collection("C2_PSO_Armor")
    col_opt = _ensure_collection("C2_Optics_AttilaD_LotharSD")
    col_hmg = _ensure_collection("C2_HMG_127_Hitrole")
    col_dm = _ensure_collection("C2_DM_Collision")
    col_xray = _ensure_collection("C2_Xray")

    mat_armor = _make_preview_material("c2_armor_mat", TEX_DIR / "mod_ariete_c2_c.tga", (0.28, 0.33, 0.22, 1.0))
    mat_dark = _make_preview_material("c2_dark_mat", TEX_DIR / "mod_ariete_c2_dark_c.tga", (0.14, 0.15, 0.16, 1.0))
    mat_optic = _make_preview_material("c2_optic_mat", TEX_DIR / "mod_ariete_c2_optic_c.tga", (0.08, 0.24, 0.20, 1.0))
    mat_dm = _make_preview_material("c2_dm_mat", Path("__none__"), (0.75, 0.25, 0.20, 1.0))
    mat_xray = _make_preview_material("c2_xray_mat", Path("__none__"), (0.25, 0.55, 0.85, 1.0))

    amv_ext = json.loads((EXT_DIR / "ariete_amv_pt1_ext.json").read_text(encoding="utf-8"))
    amv_col = json.loads((EXT_DIR / "ariete_amv_pt1_col.json").read_text(encoding="utf-8"))
    amv_xray = json.loads((EXT_DIR / "ariete_amv_pt1_xray.json").read_text(encoding="utf-8"))
    war_ext = json.loads((EXT_DIR / "c1_ariete_war.json").read_text(encoding="utf-8"))
    war_col = json.loads((EXT_DIR / "c1_ariete_war_col.json").read_text(encoding="utf-8"))
    pso_ext = json.loads((EXT_DIR / "c1_ariete_pso.json").read_text(encoding="utf-8"))
    pso_col = json.loads((EXT_DIR / "c1_ariete_pso_col.json").read_text(encoding="utf-8"))
    cen_kit = json.loads((EXT_DIR / "centauro_2_kit.json").read_text(encoding="utf-8"))

    # 1. Pre-index AMV PT1 exterior meshes so node+mesh pairs share ONE object (no .001 duplicates)
    skip_amv_meshes = {
        "optic_commander",
        # Replaced by PSO thick hull side skirts + rear mid panels
        "ex_armor_body_l_01", "ex_armor_body_l_02", "ex_armor_body_l_03", "ex_armor_body_l_04", "ex_armor_body_l_05",
        "ex_armor_body_r_01", "ex_armor_body_r_02", "ex_armor_body_r_03", "ex_armor_body_r_04", "ex_armor_body_r_05",
        # Hide AMV small front corner skirt so PSO ex_armor_l/r_01..02 sits cleanly without overlap
        "ex_armor_body_l_07", "ex_armor_body_r_07",
    }

    node_mesh_src = {}
    extra_amv_meshes = []
    node_name_set = {n["name"] for n in amv_ext["nodes"] if n["name"]}
    for m in amv_ext["meshes"]:
        if m["name"] in skip_amv_meshes:
            continue
        if m["name"] in node_name_set and (m["node"] == m["name"] or m["name"] in ("track_l", "track_r", "antenna_01", "antenna_02", "ex_decor_01")):
            node_mesh_src[m["name"]] = m
        else:
            extra_amv_meshes.append(m)

    # 2. Build Ariete AMV PT1 skeleton hierarchy (single object per node, positive Blender scale)
    nodes = {}
    records = {n["name"]: n for n in amv_ext["nodes"] if n["name"]}
    for nm, n in records.items():
        m_src = node_mesh_src.get(nm)
        if m_src is not None:
            is_dark = any(k in nm for k in ("track_", "wheel_", "gun_barrel", "antenna_", "lantern", "suspension"))
            mat = mat_dark if is_dark else mat_armor
            wmat = _dagor_to_blender_mat(n["world"])
            inv_m = wmat.inverted()
            verts_local = [inv_m @ _dagor_to_blender_pos(v) for v in m_src["vertices"]]
            faces_bl = [list(f) for f in m_src["faces"]]
            mesh = bpy.data.meshes.new(nm + "_mesh")
            mesh.from_pydata([(v.x, v.y, v.z) for v in verts_local], [], faces_bl)
            mesh.update()
            uv_layer = mesh.uv_layers.new(name="UVMap")
            if m_src.get("uv"):
                for lp in mesh.loops:
                    u, v = m_src["uv"][lp.vertex_index]
                    uv_layer.data[lp.index].uv = (float(u), float(v))
            else:
                for lp in mesh.loops:
                    co = mesh.vertices[lp.vertex_index].co
                    uv_layer.data[lp.index].uv = (co.x * 0.2 + 0.5, co.z * 0.2 + 0.5)
            obj = bpy.data.objects.new(nm, mesh)
            _link_only(obj, col_base)
            obj.data.materials.append(mat)
            nodes[nm] = obj
        else:
            emp = bpy.data.objects.new(nm, None)
            _link_only(emp, col_skel)
            emp.empty_display_type = "PLAIN_AXES"
            emp.empty_display_size = 0.08
            nodes[nm] = emp

    for nm, n in records.items():
        if n["parent"] and n["parent"] in nodes:
            nodes[nm].parent = nodes[n["parent"]]

    placed = set()
    def place_node(nm: str):
        if nm in placed:
            return
        rec = records[nm]
        if rec["parent"] and rec["parent"] in records:
            place_node(rec["parent"])
        nodes[nm].matrix_world = _dagor_to_blender_mat(rec["world"])
        bpy.context.view_layer.update()
        placed.add(nm)

    for nm in nodes:
        place_node(nm)

    root_obj = nodes.get("root") or next(iter(nodes.values()))
    turret_bone = nodes["bone_turret"]
    cmd_sight_h = nodes["bone_commander_sight_h"]
    mg_aa_h = nodes["bone_mg_aa_h_01"]
    mg_aa_v = nodes["bone_mg_aa_v_01"]

    # Add emtr_mg_flame_01 emitter node aligned from Centauro 2 Hitrole
    amv_n_map = {n["name"]: n for n in amv_ext["nodes"]}
    cen_n_map = {n["name"]: n for n in cen_kit["nodes"]}
    cen_cmd_pos = _dagor_to_blender_pos([cen_n_map["bone_commander_sight_h"]["world"][i][3] for i in range(3)])
    amv_cmd_pos = _dagor_to_blender_pos([amv_n_map["bone_commander_sight_h"]["world"][i][3] for i in range(3)])
    delta_cmd = amv_cmd_pos - cen_cmd_pos

    cen_mg_h_pos = _dagor_to_blender_pos([cen_n_map["bone_mg_aa_h"]["world"][i][3] for i in range(3)])
    # Seat Hitrole cleanly on the flat central turret roof spine (x=-0.20, y=-0.10, z=2.55)
    # clearing both commander hatch (y<-0.34) and loader hatch (y>0.38) with zero floating!
    target_mg_h_pos = Vector((-0.20, -0.10, 2.55))
    delta_mg = target_mg_h_pos - cen_mg_h_pos

    # Move bone_mg_aa_h_01 and bone_mg_aa_v_01 keeping stock orientation (det=+1 in Blender)
    cen_mg_v_pos = _dagor_to_blender_pos([cen_n_map["bone_mg_aa_v"]["world"][i][3] for i in range(3)])
    cen_flame_pos = _dagor_to_blender_pos([cen_n_map["emtr_mg_flame_01"]["world"][i][3] for i in range(3)])

    mg_aa_h.matrix_world = _make_dagor_mat_with_pos(amv_n_map["bone_mg_aa_h_01"]["world"], target_mg_h_pos)
    bpy.context.view_layer.update()
    mg_aa_h.matrix_parent_inverse = turret_bone.matrix_world.inverted()

    mg_aa_v.matrix_world = _make_dagor_mat_with_pos(amv_n_map["bone_mg_aa_v_01"]["world"], cen_mg_v_pos + delta_mg)
    bpy.context.view_layer.update()
    mg_aa_v.matrix_parent_inverse = mg_aa_h.matrix_world.inverted()

    emtr_flame = bpy.data.objects.new("emtr_mg_flame_01", None)
    _link_only(emtr_flame, col_skel)
    emtr_flame.empty_display_type = "ARROWS"
    emtr_flame.empty_display_size = 0.08
    emtr_flame.matrix_world = _make_dagor_mat_with_pos(cen_n_map["emtr_mg_flame_01"]["world"], cen_flame_pos + delta_mg)
    emtr_flame.parent = mg_aa_v
    bpy.context.view_layer.update()
    emtr_flame.matrix_parent_inverse = mg_aa_v.matrix_world.inverted()

    # Remaining AMV meshes whose name differs from node (e.g. @root)
    for m in extra_amv_meshes:
        p_obj = nodes.get(m["node"]) if m["node"] else root_obj
        is_dark = any(k in m["name"] for k in ("track_", "wheel_", "gun_barrel", "antenna_", "lantern", "suspension"))
        mat = mat_dark if is_dark else mat_armor
        _create_mesh_obj(
            m["name"], m["vertices"], m["faces"], m["uv"],
            col_base, mat, parent_obj=p_obj,
        )

    # 3. Import WAR turret front/cheek armor (from c1_ariete, skip ex_armor_body_l/r_07 which PSO covers)
    for m in war_ext["meshes"]:
        if not m["name"].startswith("ex_armor_turret_"):
            continue
        _create_mesh_obj(
            m["name"], m["vertices"], m["faces"], m["uv"],
            col_war, mat_armor, parent_obj=turret_bone,
        )

    # 4. Import PSO hull side skirts & shifted turret side blocks (zero overlap with WAR!)
    for m in pso_ext["meshes"]:
        nm = m["name"]
        if nm.startswith("ex_armor_turret_"):
            if "_06" in nm:
                # Rear turret rack stays in place (already matches ex_armor_turret_l/r_01)
                continue
            # Shift PSO turret side blocks -0.495m in X so they sit cleanly behind WAR cheeks
            # and push +0.008m outward in +/-Y so >= 5mm clearance from turret wall
            y_push = 0.008 if "_l_" in nm else -0.008
            _create_mesh_obj(
                nm, m["vertices"], m["faces"], m["uv"],
                col_pso, mat_armor, parent_obj=turret_bone,
                shift_x_bl=-0.495, push_y_sign=y_push,
            )
        elif nm.startswith("ex_armor_l_") or nm.startswith("ex_armor_r_"):
            # Thick PSO hull side skirts (+0.008m outward clearance from hull/tracks)
            y_push = 0.008 if "_l_" in nm else -0.008
            _create_mesh_obj(
                nm, m["vertices"], m["faces"], m["uv"],
                col_pso, mat_armor, parent_obj=root_obj,
                push_y_sign=y_push,
            )
        elif nm.startswith("ex_armor_body_"):
            _create_mesh_obj(
                nm, m["vertices"], m["faces"], m["uv"],
                col_pso, mat_armor, parent_obj=root_obj,
            )

    # 5. Import Centauro 2 Attila-D commander panoramic sight & 12.7mm Hitrole RWS
    for m in cen_kit["meshes"]:
        nm = m["name"]
        if nm == "bone_commander_sight_h":
            _create_mesh_obj(
                "optic_commander_attila_d", m["vertices"], m["faces"], m["uv"],
                col_opt, mat_armor, parent_obj=cmd_sight_h, delta_bl=delta_cmd,
            )
        elif nm == "bone_mg_aa_h":
            _create_mesh_obj(
                "mg_aa_mount_h_01", m["vertices"], m["faces"], m["uv"],
                col_hmg, mat_armor, parent_obj=mg_aa_h, delta_bl=delta_mg,
            )
        elif nm == "bone_mg_aa_v":
            _create_mesh_obj(
                "mg_aa_01", m["vertices"], m["faces"], m["uv"],
                col_hmg, mat_dark, parent_obj=mg_aa_v, delta_bl=delta_mg,
            )
        elif nm in ("ammo", "mg_aa_mount_v_cable"):
            _create_mesh_obj(
                f"mg_aa_{nm}", m["vertices"], m["faces"], m["uv"],
                col_hmg, mat_dark, parent_obj=mg_aa_h, delta_bl=delta_mg,
            )

    # 6. Build Lothar-SD gunner sight hood & Hitrole turret-roof collar
    cam_gunner_pos = _dagor_to_blender_pos([amv_n_map["bone_camera_gunner"]["world"][i][3] for i in range(3)])
    _build_lothar_sd_hood(turret_bone, col_opt, mat_armor, mat_optic, mat_dark, cam_gunner_pos)
    _build_hitrole_collar(turret_bone, col_hmg, mat_armor, target_mg_h_pos)

    # 7. Import DM Collision meshes parented to real skeleton bones (aligned with exterior!)
    skip_dm = {
        "ex_armor_body_l_01_dm", "ex_armor_body_l_02_dm", "ex_armor_body_l_03_dm",
        "ex_armor_body_l_04_dm", "ex_armor_body_l_05_dm",
        "ex_armor_body_r_01_dm", "ex_armor_body_r_02_dm", "ex_armor_body_r_03_dm",
        "ex_armor_body_r_04_dm", "ex_armor_body_r_05_dm",
    }
    col_node_map = {n["name"]: n for n in amv_col["nodes"] if n["name"]}
    def _dm_parent(nm: str):
        rec = col_node_map.get(nm)
        p = rec["parent"] if rec else None
        while p:
            if p in nodes:
                return nodes[p]
            p = col_node_map.get(p, {}).get("parent")
        return root_obj

    for m in amv_col["meshes"]:
        if m["name"] in skip_dm:
            continue
        _create_mesh_obj(m["name"], m["vertices"], m["faces"], [], col_dm, mat_dm, parent_obj=_dm_parent(m["name"]))
    for m in war_col["meshes"]:
        if not m["name"].startswith("ex_armor_turret_"):
            continue
        _create_mesh_obj(m["name"], m["vertices"], m["faces"], [], col_dm, mat_dm, parent_obj=turret_bone)
    for m in pso_col["meshes"]:
        nm = m["name"]
        if nm.startswith("ex_armor_turret_"):
            if "_06_dm" in nm:
                continue
            y_push = 0.008 if "_l_" in nm else -0.008
            _create_mesh_obj(nm, m["vertices"], m["faces"], [], col_dm, mat_dm, parent_obj=turret_bone, shift_x_bl=-0.495, push_y_sign=y_push)
        else:
            y_push = 0.008 if "_l_" in nm else (-0.008 if "_r_" in nm else 0.0)
            _create_mesh_obj(nm, m["vertices"], m["faces"], [], col_dm, mat_dm, parent_obj=root_obj, push_y_sign=y_push)

    # Add Hitrole 12.7mm gun_barrel_01_dm under bone_mg_aa_v_01
    p0 = mg_aa_v.matrix_world.translation
    p1 = emtr_flame.matrix_world.translation
    mid = 0.5 * (p0 + p1)
    span_x = max(0.35, abs(p1.x - p0.x))
    bm_gb = bmesh.new()
    bmesh.ops.create_cube(bm_gb, size=1.0)
    for v in bm_gb.verts:
        v.co = Vector((mid.x + v.co.x * span_x, mid.y + v.co.y * 0.08, mid.z + v.co.z * 0.08))
    bmesh.ops.recalc_face_normals(bm_gb, faces=bm_gb.faces)
    gb_mesh = bpy.data.meshes.new("gun_barrel_01_dm_mesh")
    bm_gb.to_mesh(gb_mesh)
    bm_gb.free()
    gb_obj = bpy.data.objects.new("gun_barrel_01_dm", gb_mesh)
    _link_only(gb_obj, col_dm)
    gb_obj.data.materials.append(mat_dm)
    gb_obj.parent = mg_aa_v
    bpy.context.view_layer.update()
    gb_obj.matrix_parent_inverse = mg_aa_v.matrix_world.inverted()

    # 8. Import X-ray meshes (hidden in viewport so exterior inspection is crisp)
    for m in amv_xray["meshes"]:
        _create_mesh_obj(m["name"], m["vertices"], m["faces"], [], col_xray, mat_xray)

    col_dm.hide_viewport = True
    col_dm.hide_render = True
    col_xray.hide_viewport = True
    col_xray.hide_render = True
    col_skel.hide_viewport = True
    col_skel.hide_render = True

    # Setup nice studio lighting + camera for look
    sun_data = bpy.data.lights.new("Sun", type="SUN")
    sun_data.energy = 3.0
    sun_obj = bpy.data.objects.new("Sun", sun_data)
    scene.collection.objects.link(sun_obj)
    sun_obj.rotation_euler = (math.radians(48), math.radians(15), math.radians(-35))

    cam_data = bpy.data.cameras.new("Camera")
    cam_obj = bpy.data.objects.new("Camera", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = Vector((7.5, -6.5, 4.2))
    direction = Vector((0.3, 0.0, 1.4)) - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam_obj

    bpy.context.view_layer.update()
    BLEND_OUT.parent.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_OUT))
    print(
        f"ASSEMBLED OK: total_objs={len(bpy.data.objects)} "
        f"base={len(col_base.objects)} war={len(col_war.objects)} pso={len(col_pso.objects)} "
        f"opt={len(col_opt.objects)} hmg={len(col_hmg.objects)} dm={len(col_dm.objects)} xray={len(col_xray.objects)}"
    )

    if render_previews:
        prev_dir = WORKSPACE / "work/ariete-c2/models/preview"
        prev_dir.mkdir(parents=True, exist_ok=True)
        scene.render.engine = "BLENDER_WORKBENCH"
        scene.display.shading.light = "STUDIO"
        scene.display.shading.color_type = "TEXTURE"
        scene.render.resolution_x = 1280
        scene.render.resolution_y = 720
        views = {
            "three_quarter": (Vector((7.8, -6.2, 4.0)), Vector((0.3, 0.0, 1.5))),
            "front": (Vector((8.8, 0.0, 1.9)), Vector((0.3, 0.0, 1.5))),
            "right": (Vector((0.2, -9.2, 2.0)), Vector((0.2, 0.0, 1.8))),
            "turret_closeup": (Vector((3.2, -3.2, 3.6)), Vector((0.2, -0.2, 2.5))),
        }
        for vname, (loc, tgt) in views.items():
            cam_obj.location = loc
            cam_obj.rotation_euler = (tgt - loc).to_track_quat("-Z", "Y").to_euler()
            out_png = prev_dir / f"c2_{vname}.png"
            scene.render.filepath = str(out_png)
            bpy.ops.render.render(write_still=True)
            print("RENDERED", out_png)


if __name__ == "__main__":
    import sys
    main(render_previews="--render-previews" in sys.argv)
