r"""Headless Blender 4.5 + dag4blend 2.13.1 exporter for C2 Ariete.

Outputs in D:\WarThunderOffline\work\ariete-c2\models\export\:
  mod_ariete_c2_model.lod00.dag .. lod03.dag
  mod_ariete_c2_model_dmg.lod00.dag .. lod03.dag
  mod_ariete_c2_model_dm.dag
  mod_ariete_c2_model_xray.dag

Run with portable Blender 4.5:
  set BLENDER_USER_SCRIPTS=D:\WarThunderOffline\WarThunderOffline\work\su47-original\tooling\blender-scripts
  D:\WarThunderOffline\WarThunderOffline\work\su47-original\tooling\blender\blender.exe --background --python export_c2_dags.py
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import sys

import addon_utils
import bmesh
import bpy
from mathutils import Matrix, Vector

WORKSPACE = Path(r"D:\WarThunderOffline")
WORK_DIR = WORKSPACE / "work/ariete-c2"
EXT_DIR = WORK_DIR / "extracted"
MODEL_DIR = WORK_DIR / "models"
TEX_DIR = MODEL_DIR / "tex"
EXPORT_DIR = MODEL_DIR / "export"

RES_NAME = "mod_ariete_c2_model"
CHANGE = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))


def _dagor_to_bl_pos(v) -> Vector:
    return Vector((float(v[0]), float(v[2]), float(v[1])))


def _dagor_to_bl_mat(m4x4) -> Matrix:
    """Map Dagor node matrix to Blender world space matching dag4blend root row-swap contract."""
    return CHANGE @ Matrix(m4x4)


def _make_dagor_mat_with_pos(base_m4x4, pos_bl: Vector) -> Matrix:
    """Keep stock Dagor node orientation (det=-1) while placing translation at Blender world pos."""
    m = Matrix(base_m4x4)
    m[0][3] = float(pos_bl.x)
    m[1][3] = float(pos_bl.z)
    m[2][3] = float(pos_bl.y)
    return CHANGE @ m


def _clear_scene() -> None:
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)
    for block in (bpy.data.meshes, bpy.data.materials, bpy.data.images):
        for item in list(block):
            block.remove(item)


def _setup_dag4blend() -> None:
    addon_utils.modules_refresh()
    if "dag4blend" not in bpy.context.preferences.addons:
        addon_utils.enable("dag4blend", default_set=True, persistent=False)
    prefs = bpy.context.preferences.addons["dag4blend"].preferences
    prefs.projects.clear()
    proj = prefs.projects.add()
    proj.name = "ariete_c2"
    proj.path = str(MODEL_DIR)
    prefs.project_active = "0"


def _make_dag_material(name: str, tex_c: Path, tex_n: Path, shader: str = "dynamic_masked_chrome_bump"):
    assert tex_c.is_file() and tex_n.is_file(), f"Missing textures: {tex_c} / {tex_n}"
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    dm = mat.dagormat
    dm.shader_class = shader
    dm.textures.tex0 = str(tex_c)
    dm.textures.tex2 = str(tex_n)
    return mat


def _build_mesh_data(
    name: str,
    world_verts_bl: list[Vector],
    faces_bl: list[list[int]],
    uv_list: list[list[float]] | None,
    world_mat: Matrix,
    mat,
):
    inv_m = world_mat.inverted()
    local_verts = [inv_m @ v for v in world_verts_bl]
    mesh = bpy.data.meshes.new(name + "_mesh")
    mesh.from_pydata([(v.x, v.y, v.z) for v in local_verts], [], faces_bl)
    mesh.update()

    uv_layer = mesh.uv_layers.new(name="UVMap")
    if uv_list:
        for lp in mesh.loops:
            u, v = uv_list[lp.vertex_index]
            uv_layer.data[lp.index].uv = (float(u), float(v))
    else:
        for lp in mesh.loops:
            co = mesh.vertices[lp.vertex_index].co
            uv_layer.data[lp.index].uv = (co.x * 0.2 + 0.5, co.z * 0.2 + 0.5)

    for poly in mesh.polygons:
        poly.use_smooth = True
    mesh.materials.append(mat)
    return mesh


def _make_anchor_mesh(name: str, mat, size: float = 0.004):
    mesh = bpy.data.meshes.new(name + "_anchor")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=size)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    uv = mesh.uv_layers.new(name="UVMap")
    for lp in mesh.loops:
        uv.data[lp.index].uv = (0.5, 0.5)
    for poly in mesh.polygons:
        poly.use_smooth = False
    mesh.materials.append(mat)
    return mesh


def _create_dag_node_obj(
    name: str,
    mesh_data,
    world_mat: Matrix,
    *,
    parent_obj=None,
    animated: bool = True,
    renderable: bool = True,
    collidable: bool | None = None,
):
    obj = bpy.data.objects.new(name, mesh_data)
    bpy.context.scene.collection.objects.link(obj)
    obj.matrix_world = world_mat
    if parent_obj is not None:
        obj.parent = parent_obj
        bpy.context.view_layer.update()
        obj.matrix_parent_inverse = parent_obj.matrix_world.inverted()
    obj.dagorprops["animated_node:b"] = bool(animated)
    obj.dagorprops["renderable:b"] = bool(renderable)
    if collidable is not None:
        obj.dagorprops["collidable:b"] = bool(collidable)
        if collidable:
            obj.dagorprops["collision:t"] = "mesh"
    return obj


def _make_lothar_sd_meshes(turret_obj, mat_armor, mat_optic, mat_dark, cam_gunner_pos_bl: Vector):
    cx = cam_gunner_pos_bl.x + 0.05
    cy = cam_gunner_pos_bl.y
    cz = cam_gunner_pos_bl.z + 0.045

    def _finish_bm(bm, name: str, mat, parent_obj):
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new(name + "_mesh")
        bm.to_mesh(mesh)
        bm.free()
        # Convert world verts to parent local
        inv_p = parent_obj.matrix_world.inverted()
        for v in mesh.vertices:
            v.co = inv_p @ v.co
        mesh.update()
        uv = mesh.uv_layers.new(name="UVMap")
        for lp in mesh.loops:
            co = mesh.vertices[lp.vertex_index].co
            uv.data[lp.index].uv = (co.x * 0.5 + 0.5, co.z * 0.5 + 0.5)
        for poly in mesh.polygons:
            poly.use_smooth = False
        mesh.materials.append(mat)
        return _create_dag_node_obj(name, mesh, parent_obj.matrix_world, parent_obj=parent_obj, animated=True, renderable=True)

    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        vx = cx + v.co.x * 0.44
        vy = cy + v.co.y * 0.36
        vz = cz + v.co.z * 0.25
        if v.co.z > 0:
            vy = cy + v.co.y * 0.32
            if v.co.x < 0:
                vz -= 0.035
        v.co = Vector((vx, vy, vz))
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.015, segments=2, affect="EDGES")
    hood_obj = _finish_bm(bm, "ex_armor_turret_lothar_sd", mat_armor, turret_obj)

    bm_bez = bmesh.new()
    bmesh.ops.create_cube(bm_bez, size=1.0)
    for v in bm_bez.verts:
        v.co = Vector((cx + 0.215 + v.co.x * 0.025, cy + v.co.y * 0.30, cz + v.co.z * 0.175))
    _finish_bm(bm_bez, "ex_decor_lothar_sd_bezel", mat_dark, hood_obj)

    bm2 = bmesh.new()
    for dy, wy in ((-0.072, 0.115), (0.072, 0.115)):
        ret = bmesh.ops.create_cube(bm2, size=1.0)
        for v in ret["verts"]:
            v.co = Vector((cx + 0.226 + v.co.x * 0.012, cy + dy + v.co.y * wy, cz + v.co.z * 0.135))
    _finish_bm(bm2, "ex_decor_lothar_sd_glass", mat_optic, hood_obj)


def _make_hitrole_collar(turret_obj, mat_armor, center_bl: Vector):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=24, radius1=0.22, radius2=0.19, depth=0.12)
    for v in bm.verts:
        v.co += Vector((center_bl.x, center_bl.y, center_bl.z - 0.04))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("ex_decor_hitrole_collar_mesh")
    bm.to_mesh(mesh)
    bm.free()
    inv_p = turret_obj.matrix_world.inverted()
    for v in mesh.vertices:
        v.co = inv_p @ v.co
    mesh.update()
    uv = mesh.uv_layers.new(name="UVMap")
    for lp in mesh.loops:
        co = mesh.vertices[lp.vertex_index].co
        uv.data[lp.index].uv = (co.x * 0.5 + 0.5, co.y * 0.5 + 0.5)
    for poly in mesh.polygons:
        poly.use_smooth = True
    mesh.materials.append(mat_armor)
    return _create_dag_node_obj("ex_decor_hitrole_collar", mesh, turret_obj.matrix_world, parent_obj=turret_obj, animated=True, renderable=True)


def _build_skeleton_nodes(
    node_records: list[dict],
    mesh_by_node_name: dict[str, dict],
    default_mat,
    *,
    mat_picker=None,
    override_world: dict[str, Matrix] | None = None,
    collidable_fn=None,
    flip_faces: bool = False,
):
    """Build exact skeleton hierarchy where every node is a single MESH object (no EMPTY, no .001)."""
    rec_map = {n["name"]: n for n in node_records if n["name"]}
    world_mats: dict[str, Matrix] = {}
    for nm, rec in rec_map.items():
        if override_world and nm in override_world:
            world_mats[nm] = override_world[nm]
        else:
            world_mats[nm] = _dagor_to_bl_mat(rec["world"])

    objs: dict[str, bpy.types.Object] = {}
    created = set()

    def create_rec(nm: str):
        if nm in created:
            return
        rec = rec_map[nm]
        pname = rec["parent"]
        p_obj = None
        if pname and pname in rec_map:
            create_rec(pname)
            p_obj = objs[pname]

        m_data_src = mesh_by_node_name.get(nm)
        col_flag = collidable_fn(nm, bool(m_data_src)) if collidable_fn else None
        if m_data_src is not None:
            verts_bl = [_dagor_to_bl_pos(v) for v in m_data_src["vertices"]]
            faces_bl = [list(reversed(f)) for f in m_data_src["faces"]] if flip_faces else [list(f) for f in m_data_src["faces"]]
            mat = mat_picker(nm) if mat_picker else default_mat
            mesh = _build_mesh_data(nm, verts_bl, faces_bl, m_data_src.get("uv"), world_mats[nm], mat)
            objs[nm] = _create_dag_node_obj(
                nm, mesh, world_mats[nm], parent_obj=p_obj,
                animated=True, renderable=True, collidable=col_flag,
            )
        else:
            mesh = _make_anchor_mesh(nm, default_mat)
            objs[nm] = _create_dag_node_obj(
                nm, mesh, world_mats[nm], parent_obj=p_obj,
                animated=True, renderable=False, collidable=col_flag,
            )
        created.add(nm)

    for nm in rec_map:
        create_rec(nm)
    return objs


def export_exterior(amv_ext, war_ext, pso_ext, cen_kit):
    _clear_scene()
    mat_armor = _make_dag_material("c2_armor", TEX_DIR / "mod_ariete_c2_c.tga", TEX_DIR / "mod_ariete_c2_n.tga")
    mat_dark = _make_dag_material("c2_dark", TEX_DIR / "mod_ariete_c2_dark_c.tga", TEX_DIR / "mod_ariete_c2_dark_n.tga")
    mat_optic = _make_dag_material("c2_optic", TEX_DIR / "mod_ariete_c2_optic_c.tga", TEX_DIR / "mod_ariete_c2_optic_n.tga")

    def pick_mat(nm: str):
        if any(k in nm for k in ("track_", "wheel_", "gun_barrel", "antenna_", "lantern", "suspension", "mg_aa_01", "ammo", "cable")):
            return mat_dark
        if "optic" in nm or "glass" in nm:
            return mat_optic
        return mat_armor

    skip_amv = {
        "optic_commander",
        "ex_armor_body_l_01", "ex_armor_body_l_02", "ex_armor_body_l_03", "ex_armor_body_l_04", "ex_armor_body_l_05",
        "ex_armor_body_r_01", "ex_armor_body_r_02", "ex_armor_body_r_03", "ex_armor_body_r_04", "ex_armor_body_r_05",
        "ex_armor_body_l_07", "ex_armor_body_r_07",
    }

    mesh_by_node: dict[str, dict] = {}
    extra_root_meshes = []
    for m in amv_ext["meshes"]:
        if m["name"] in skip_amv:
            continue
        if m["name"] == "@root":
            mesh_by_node["root"] = m
        elif m["node"] and m["node"] == m["name"]:
            mesh_by_node[m["node"]] = m
        elif m["name"] in ("track_l", "track_r", "antenna_01", "antenna_02", "ex_decor_01"):
            mesh_by_node[m["name"]] = m
        else:
            extra_root_meshes.append(m)

    # Exact Hitrole & Attila-D offsets verified in Blender 5.3 visual inspection
    amv_nodes = {n["name"]: n for n in amv_ext["nodes"]}
    cen_nodes = {n["name"]: n for n in cen_kit["nodes"]}
    cen_cmd_pos = _dagor_to_bl_pos([cen_nodes["bone_commander_sight_h"]["world"][i][3] for i in range(3)])
    amv_cmd_pos = _dagor_to_bl_pos([amv_nodes["bone_commander_sight_h"]["world"][i][3] for i in range(3)])
    delta_cmd = amv_cmd_pos - cen_cmd_pos

    cen_mg_h_pos = _dagor_to_bl_pos([cen_nodes["bone_mg_aa_h"]["world"][i][3] for i in range(3)])
    target_mg_h_pos = Vector((-0.20, -0.10, 2.55))
    delta_mg = target_mg_h_pos - cen_mg_h_pos
    cen_mg_v_pos = _dagor_to_bl_pos([cen_nodes["bone_mg_aa_v"]["world"][i][3] for i in range(3)])
    cen_flame_pos = _dagor_to_bl_pos([cen_nodes["emtr_mg_flame_01"]["world"][i][3] for i in range(3)])

    override_world = {
        "bone_mg_aa_h_01": _make_dagor_mat_with_pos(amv_nodes["bone_mg_aa_h_01"]["world"], target_mg_h_pos),
        "bone_mg_aa_v_01": _make_dagor_mat_with_pos(amv_nodes["bone_mg_aa_v_01"]["world"], cen_mg_v_pos + delta_mg),
    }

    objs = _build_skeleton_nodes(
        amv_ext["nodes"], mesh_by_node, mat_armor,
        mat_picker=pick_mat, override_world=override_world,
    )
    root_obj = objs["root"]
    turret_obj = objs["bone_turret"]
    cmd_sight_obj = objs["bone_commander_sight_h"]
    mg_h_obj = objs["bone_mg_aa_h_01"]
    mg_v_obj = objs["bone_mg_aa_v_01"]

    # Extra non-node meshes on root (e.g. ex_decor_01)
    for m in extra_root_meshes:
        verts_bl = [_dagor_to_bl_pos(v) for v in m["vertices"]]
        faces_bl = [list(f) for f in m["faces"]]
        mesh = _build_mesh_data(m["name"], verts_bl, faces_bl, m.get("uv"), root_obj.matrix_world, pick_mat(m["name"]))
        _create_dag_node_obj(m["name"], mesh, root_obj.matrix_world, parent_obj=root_obj, animated=True, renderable=True)

    # emtr_mg_flame_01 under bone_mg_aa_v_01
    flame_mat = _make_dagor_mat_with_pos(cen_nodes["emtr_mg_flame_01"]["world"], cen_flame_pos + delta_mg)
    _create_dag_node_obj(
        "emtr_mg_flame_01", _make_anchor_mesh("emtr_mg_flame_01", mat_dark),
        flame_mat, parent_obj=mg_v_obj, animated=True, renderable=False,
    )

    # WAR turret cheeks -> bone_turret
    for m in war_ext["meshes"]:
        if not m["name"].startswith("ex_armor_turret_"):
            continue
        verts_bl = [_dagor_to_bl_pos(v) for v in m["vertices"]]
        faces_bl = [list(f) for f in m["faces"]]
        mesh = _build_mesh_data(m["name"], verts_bl, faces_bl, m.get("uv"), turret_obj.matrix_world, mat_armor)
        _create_dag_node_obj(m["name"], mesh, turret_obj.matrix_world, parent_obj=turret_obj, animated=True, renderable=True)

    # PSO hull side skirts -> root, shifted turret side blocks -> bone_turret
    for m in pso_ext["meshes"]:
        nm = m["name"]
        if nm.startswith("ex_armor_turret_"):
            if "_06" in nm:
                continue
            y_push = 0.008 if "_l_" in nm else -0.008
            verts_bl = [_dagor_to_bl_pos(v) + Vector((-0.495, y_push, 0.0)) for v in m["vertices"]]
            faces_bl = [list(f) for f in m["faces"]]
            mesh = _build_mesh_data(nm, verts_bl, faces_bl, m.get("uv"), turret_obj.matrix_world, mat_armor)
            _create_dag_node_obj(nm, mesh, turret_obj.matrix_world, parent_obj=turret_obj, animated=True, renderable=True)
        elif nm.startswith("ex_armor_l_") or nm.startswith("ex_armor_r_"):
            y_push = 0.008 if "_l_" in nm else -0.008
            verts_bl = [_dagor_to_bl_pos(v) + Vector((0.0, y_push, 0.0)) for v in m["vertices"]]
            faces_bl = [list(f) for f in m["faces"]]
            mesh = _build_mesh_data(nm, verts_bl, faces_bl, m.get("uv"), root_obj.matrix_world, mat_armor)
            _create_dag_node_obj(nm, mesh, root_obj.matrix_world, parent_obj=root_obj, animated=True, renderable=True)
        elif nm.startswith("ex_armor_body_"):
            verts_bl = [_dagor_to_bl_pos(v) for v in m["vertices"]]
            faces_bl = [list(f) for f in m["faces"]]
            mesh = _build_mesh_data(nm, verts_bl, faces_bl, m.get("uv"), root_obj.matrix_world, mat_armor)
            _create_dag_node_obj(nm, mesh, root_obj.matrix_world, parent_obj=root_obj, animated=True, renderable=True)

    # Centauro 2 Attila-D & 12.7mm Hitrole RWS
    for m in cen_kit["meshes"]:
        nm = m["name"]
        verts_bl = None
        parent = None
        out_name = None
        mat = mat_armor
        if nm == "bone_commander_sight_h":
            verts_bl = [_dagor_to_bl_pos(v) + delta_cmd for v in m["vertices"]]
            parent = cmd_sight_obj
            out_name = "optic_commander_attila_d"
        elif nm == "bone_mg_aa_h":
            verts_bl = [_dagor_to_bl_pos(v) + delta_mg for v in m["vertices"]]
            parent = mg_h_obj
            out_name = "mg_aa_mount_h_01"
        elif nm == "bone_mg_aa_v":
            verts_bl = [_dagor_to_bl_pos(v) + delta_mg for v in m["vertices"]]
            parent = mg_v_obj
            out_name = "mg_aa_01"
            mat = mat_dark
        elif nm in ("ammo", "mg_aa_mount_v_cable"):
            verts_bl = [_dagor_to_bl_pos(v) + delta_mg for v in m["vertices"]]
            parent = mg_h_obj
            out_name = f"mg_aa_{nm}"
            mat = mat_dark
        if verts_bl is not None:
            faces_bl = [list(f) for f in m["faces"]]
            mesh = _build_mesh_data(out_name, verts_bl, faces_bl, m.get("uv"), parent.matrix_world, mat)
            _create_dag_node_obj(out_name, mesh, parent.matrix_world, parent_obj=parent, animated=True, renderable=True)

    # Lothar-SD sight housing & Hitrole pedestal collar
    cam_gunner_pos = _dagor_to_bl_pos([amv_nodes["bone_camera_gunner"]["world"][i][3] for i in range(3)])
    _make_lothar_sd_meshes(turret_obj, mat_armor, mat_optic, mat_dark, cam_gunner_pos)
    _make_hitrole_collar(turret_obj, mat_armor, target_mg_h_pos)

    bpy.context.view_layer.update()
    lod0 = EXPORT_DIR / f"{RES_NAME}.lod00.dag"
    bpy.ops.export_scene.dag(filepath=str(lod0))
    assert lod0.is_file() and lod0.stat().st_size > 100_000, f"Unexpected LOD00 size: {lod0}"
    for suffix in (".lod01.dag", ".lod02.dag", ".lod03.dag", "_dmg.lod00.dag", "_dmg.lod01.dag", "_dmg.lod02.dag", "_dmg.lod03.dag"):
        shutil.copy2(lod0, EXPORT_DIR / f"{RES_NAME}{suffix}")
    print(f"EXPORTED_EXTERIOR {lod0.name} size={lod0.stat().st_size} objs={len(bpy.data.objects)}")


def export_dm(amv_col, war_col, pso_col, cen_kit):
    _clear_scene()
    mat_dm = _make_dag_material("c2_dm", TEX_DIR / "mod_ariete_c2_c.tga", TEX_DIR / "mod_ariete_c2_n.tga")

    skip_dm = {
        "ex_armor_body_l_01_dm", "ex_armor_body_l_02_dm", "ex_armor_body_l_03_dm",
        "ex_armor_body_l_04_dm", "ex_armor_body_l_05_dm",
        "ex_armor_body_r_01_dm", "ex_armor_body_r_02_dm", "ex_armor_body_r_03_dm",
        "ex_armor_body_r_04_dm", "ex_armor_body_r_05_dm",
    }

    col_mesh_map = {m["name"]: m for m in amv_col["meshes"] if m["name"] not in skip_dm}

    amv_col_nodes = {n["name"]: n for n in amv_col["nodes"]}
    cen_nodes = {n["name"]: n for n in cen_kit["nodes"]}
    cen_mg_h_pos = _dagor_to_bl_pos([cen_nodes["bone_mg_aa_h"]["world"][i][3] for i in range(3)])
    target_mg_h_pos = Vector((-0.20, -0.10, 2.55))
    delta_mg = target_mg_h_pos - cen_mg_h_pos
    cen_mg_v_pos = _dagor_to_bl_pos([cen_nodes["bone_mg_aa_v"]["world"][i][3] for i in range(3)])
    cen_flame_pos = _dagor_to_bl_pos([cen_nodes["emtr_mg_flame_01"]["world"][i][3] for i in range(3)])

    override_world = {
        "bone_mg_aa_h_01": _make_dagor_mat_with_pos(amv_col_nodes["bone_mg_aa_h_01"]["world"], target_mg_h_pos),
        "bone_mg_aa_v_01": _make_dagor_mat_with_pos(amv_col_nodes["bone_mg_aa_v_01"]["world"], cen_mg_v_pos + delta_mg),
    }

    def dm_collidable(nm: str, has_mesh: bool) -> bool:
        return has_mesh and (nm.endswith("_dm") or nm.startswith("cls_"))

    objs = _build_skeleton_nodes(
        amv_col["nodes"], col_mesh_map, mat_dm,
        override_world=override_world, collidable_fn=dm_collidable, flip_faces=True,
    )
    root_obj = objs["root"]
    turret_obj = objs["bone_turret"]
    mg_v_obj = objs["bone_mg_aa_v_01"]

    # Add WAR turret collision meshes under bone_turret
    for m in war_col["meshes"]:
        if not m["name"].startswith("ex_armor_turret_"):
            continue
        verts_bl = [_dagor_to_bl_pos(v) for v in m["vertices"]]
        faces_bl = [list(reversed(f)) for f in m["faces"]]
        mesh = _build_mesh_data(m["name"], verts_bl, faces_bl, None, turret_obj.matrix_world, mat_dm)
        _create_dag_node_obj(m["name"], mesh, turret_obj.matrix_world, parent_obj=turret_obj, animated=True, renderable=True, collidable=True)

    # Add PSO hull/turret collision meshes
    for m in pso_col["meshes"]:
        nm = m["name"]
        if nm.startswith("ex_armor_turret_"):
            if "_06_dm" in nm:
                continue
            y_push = 0.008 if "_l_" in nm else -0.008
            verts_bl = [_dagor_to_bl_pos(v) + Vector((-0.495, y_push, 0.0)) for v in m["vertices"]]
            p_obj = turret_obj
        else:
            y_push = 0.008 if "_l_" in nm else (-0.008 if "_r_" in nm else 0.0)
            verts_bl = [_dagor_to_bl_pos(v) + Vector((0.0, y_push, 0.0)) for v in m["vertices"]]
            p_obj = root_obj
        faces_bl = [list(reversed(f)) for f in m["faces"]]
        mesh = _build_mesh_data(nm, verts_bl, faces_bl, None, p_obj.matrix_world, mat_dm)
        _create_dag_node_obj(nm, mesh, p_obj.matrix_world, parent_obj=p_obj, animated=True, renderable=True, collidable=True)

    # Add gun_barrel_01_dm for 12.7mm Hitrole barrel under bone_mg_aa_v_01
    p0 = mg_v_obj.matrix_world.translation
    p1 = cen_flame_pos + delta_mg
    mid = 0.5 * (p0 + p1)
    span_x = max(0.35, abs(p1.x - p0.x))
    gb_world = _make_dagor_mat_with_pos(amv_col_nodes["bone_mg_aa_v_01"]["world"], mid)
    bm_gb = bmesh.new()
    bmesh.ops.create_cube(bm_gb, size=1.0)
    for v in bm_gb.verts:
        v.co = Vector((v.co.x * span_x, v.co.y * 0.08, v.co.z * 0.08))
    bmesh.ops.recalc_face_normals(bm_gb, faces=bm_gb.faces)
    bmesh.ops.reverse_faces(bm_gb, faces=bm_gb.faces)
    gb_mesh = bpy.data.meshes.new("gun_barrel_01_dm_mesh")
    bm_gb.to_mesh(gb_mesh)
    bm_gb.free()
    uv_gb = gb_mesh.uv_layers.new(name="UVMap")
    for lp in gb_mesh.loops:
        uv_gb.data[lp.index].uv = (0.5, 0.5)
    gb_mesh.materials.append(mat_dm)
    _create_dag_node_obj(
        "gun_barrel_01_dm", gb_mesh, gb_world,
        parent_obj=mg_v_obj, animated=True, renderable=True, collidable=True,
    )

    bpy.context.view_layer.update()
    dm_path = EXPORT_DIR / f"{RES_NAME}_dm.dag"
    bpy.ops.export_scene.dag(filepath=str(dm_path))
    assert dm_path.is_file() and dm_path.stat().st_size > 10_000, f"Unexpected DM size: {dm_path}"
    print(f"EXPORTED_DM {dm_path.name} size={dm_path.stat().st_size} objs={len(bpy.data.objects)}")


def export_xray(amv_xray):
    _clear_scene()
    mat_xray = _make_dag_material("c2_xray", TEX_DIR / "mod_ariete_c2_c.tga", TEX_DIR / "mod_ariete_c2_n.tga")
    xray_map = {m["node"]: m for m in amv_xray["meshes"] if m["node"]}
    _build_skeleton_nodes(amv_xray["nodes"], xray_map, mat_xray)

    bpy.context.view_layer.update()
    xray_path = EXPORT_DIR / f"{RES_NAME}_xray.dag"
    bpy.ops.export_scene.dag(filepath=str(xray_path))
    assert xray_path.is_file() and xray_path.stat().st_size > 10_000, f"Unexpected Xray size: {xray_path}"
    print(f"EXPORTED_XRAY {xray_path.name} size={xray_path.stat().st_size} objs={len(bpy.data.objects)}")


def main() -> None:
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    _setup_dag4blend()

    amv_ext = json.loads((EXT_DIR / "ariete_amv_pt1_ext.json").read_text(encoding="utf-8"))
    amv_col = json.loads((EXT_DIR / "ariete_amv_pt1_col.json").read_text(encoding="utf-8"))
    amv_xray = json.loads((EXT_DIR / "ariete_amv_pt1_xray.json").read_text(encoding="utf-8"))
    war_ext = json.loads((EXT_DIR / "c1_ariete_war.json").read_text(encoding="utf-8"))
    war_col = json.loads((EXT_DIR / "c1_ariete_war_col.json").read_text(encoding="utf-8"))
    pso_ext = json.loads((EXT_DIR / "c1_ariete_pso.json").read_text(encoding="utf-8"))
    pso_col = json.loads((EXT_DIR / "c1_ariete_pso_col.json").read_text(encoding="utf-8"))
    cen_kit = json.loads((EXT_DIR / "centauro_2_kit.json").read_text(encoding="utf-8"))

    export_exterior(amv_ext, war_ext, pso_ext, cen_kit)
    export_dm(amv_col, war_col, pso_col, cen_kit)
    export_xray(amv_xray)


if __name__ == "__main__":
    main()
