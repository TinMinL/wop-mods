r"""Headless Blender 4.5 + dag4blend 2.13.1 exporter for C2 Ariete (v0.4.0).

Key v0.4.0 upgrades:
  1. Preserves stock War Thunder PBR shaders + camo masks + 36-deg sharp-edge smoothing groups.
  2. Stretches 120mm gun barrel, DM hitbox, and flame emitter by +1.32 m (L/44 -> L/55A1).
  3. Replaces Centauro II .50 Hitrole with Leopard 2K RWS mount + Freccia 25mm Oerlikon KBA barrel
     and Leopard 2K RWS X-ray internals.
  4. Replaces block APS pods with high-poly Challenger 2 BN Iron Fist launchers + X-ray and refines
     beveled conformal AESA radar pods with brackets/ribs.
  5. Adds detailed 4-cell rear-turret Hero-120 loitering munition pod (bones, rocket emitters, DM, X-ray).
  6. Empties ALL 27 hull ammo racks from DM collision & X-ray, and adds Type 10 bustle autoloader X-ray.

Run with portable Blender 4.5:
  set BLENDER_USER_SCRIPTS=D:\WarThunderOffline\WarThunderOffline\work\su47-original\tooling\blender-scripts
  D:\WarThunderOffline\WarThunderOffline\work\su47-original\tooling\blender\blender.exe --background --python export_c2_dags.py
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import shutil

import addon_utils
import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

WORKSPACE = Path(r"D:\WarThunderOffline")
WORK_DIR = WORKSPACE / "work/ariete-c2"
EXT_DIR = WORK_DIR / "extracted"
MODEL_DIR = WORK_DIR / "models"
TEX_DIR = MODEL_DIR / "tex"
STUB_DIR = MODEL_DIR / "stock_stubs"
EXPORT_DIR = MODEL_DIR / "export"

RES_NAME = "mod_ariete_c2_model"
CHANGE = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))
SHARP_ANGLE_RAD = math.radians(36.0)
L55_EXTRA_M = 1.32

# Exact donor material tables verified from WarThunderOffline_096/client/content/base/res/dynModelDesc.bin
DONOR_MAT_SPECS: dict[str, dict[str, tuple[str, tuple[str, str, str, str], bool, dict]]] = {
    "amv": {
        "unknown_0": ("dynamic_masked_tank", ("ariete_amv_pt1_body_c", "it_camo_olive_green", "ariete_amv_pt1_body_n", "ariete_amv_pt1_body_ao"), False, {}),
        "unknown_1": ("dynamic_pbr_glass", ("headlight_glass_c", "", "headlight_glass_n", ""), True, {}),
        "unknown_2": ("dynamic_masked_chrome_bump", ("headlight_glass_c", "", "headlight_glass_n", ""), False, {}),
        "unknown_3": ("dynamic_tank_atest", ("net_f_c", "", "net_f_n", "net_f_ao"), True, {"atest": 128}),
        "unknown_4": ("dynamic_tank_selfillum", ("ariete_amv_pt1_body_c", "", "ariete_amv_pt1_body_n", "ariete_amv_pt1_body_ao"), False, {}),
        "unknown_5": ("dynamic_masked_tank", ("ariete_amv_pt1_body_add_c", "it_camo_olive_green", "ariete_amv_pt1_body_add_n", "ariete_amv_pt1_body_add_ao"), False, {}),
        "unknown_6": ("dynamic_masked_track", ("it_ariete_amv_pt1_phys_track_c", "it_camo_olive_green", "it_ariete_amv_pt1_phys_track_n", "it_ariete_amv_pt1_phys_track_ao"), False, {}),
        "unknown_7": ("dynamic_masked_tank", ("ariete_amv_pt1_gun_c", "it_camo_olive_green", "ariete_amv_pt1_gun_n", "ariete_amv_pt1_gun_ao"), False, {}),
        "unknown_8": ("dynamic_masked_chrome_bump", ("smooth_barrel_a_c", "", "smooth_barrel_a_n", ""), False, {}),
        "unknown_9": ("dynamic_masked_tank", ("ariete_amv_pt1_turret_c", "it_camo_olive_green", "ariete_amv_pt1_turret_n", "ariete_amv_pt1_turret_ao"), False, {}),
        "unknown_10": ("dynamic_masked_glass_chrome", ("optic_glass_c", "", "", ""), False, {}),
        "unknown_11": ("dynamic_masked_tank", ("ariete_amv_pt1_turret_add_c", "it_camo_olive_green", "ariete_amv_pt1_turret_add_n", "ariete_amv_pt1_turret_add_ao"), False, {}),
        "unknown_12": ("dynamic_masked_tank", ("c1_ariete_war_kit_body_add_c", "it_camo_olive_green", "c1_ariete_war_kit_body_add_n", "c1_ariete_war_kit_body_add_ao"), False, {}),
        "error_0": ("dynamic_tank_atest", ("it_ariete_amv_pt1_track_c", "", "it_ariete_amv_pt1_track_n", "it_ariete_amv_pt1_track_ao"), True, {"atest": 128, "texcoord_anim": 1.0}),
        "error_1": ("dynamic_tank_atest", ("it_ariete_amv_pt1_track_c", "", "it_ariete_amv_pt1_track_n", "it_ariete_amv_pt1_track_ao"), True, {"atest": 128, "texcoord_anim": -1.0}),
        "error_2": ("dynamic_masked_tank", ("ariete_amv_pt1_gun_c", "it_camo_olive_green", "ariete_amv_pt1_gun_n", "ariete_amv_pt1_gun_ao"), False, {}),
        "error_3": ("dynamic_masked_tank", ("ariete_amv_pt1_turret_c", "it_camo_olive_green", "ariete_amv_pt1_turret_n", "ariete_amv_pt1_turret_ao"), False, {}),
    },
    "war": {
        "unknown_7": ("dynamic_masked_tank", ("c1_ariete_war_kit_body_add_c", "it_camo_olive_green", "c1_ariete_war_kit_body_add_n", "c1_ariete_war_kit_body_add_ao"), False, {}),
        "unknown_12": ("dynamic_masked_tank", ("c1_ariete_turret_add_c", "it_camo_olive_green", "c1_ariete_turret_add_n", "c1_ariete_turret_add_ao"), False, {}),
        "unknown_13": ("dynamic_masked_tank", ("c1_ariete_war_kit_turret_add_c", "it_camo_olive_green", "c1_ariete_war_kit_turret_add_n", "c1_ariete_war_kit_turret_add_ao"), False, {}),
    },
    "pso": {
        "unknown_2": ("dynamic_masked_tank", ("c1_ariete_body_c", "it_camo_olive_green", "c1_ariete_body_n", "c1_ariete_body_ao"), False, {}),
        "unknown_8": ("dynamic_masked_tank", ("c1_ariete_pso_body_add_c", "it_camo_olive_green", "c1_ariete_pso_body_add_n", "c1_ariete_pso_body_add_ao"), False, {}),
        "unknown_13": ("dynamic_masked_tank", ("c1_ariete_turret_add_c", "it_camo_olive_green", "c1_ariete_turret_add_n", "c1_ariete_turret_add_ao"), False, {}),
        "unknown_14": ("dynamic_masked_tank", ("c1_ariete_pso_turret_add_c", "it_camo_olive_green", "c1_ariete_pso_turret_add_n", "c1_ariete_pso_turret_add_ao"), False, {}),
    },
    "cen": {
        "unknown_5": ("dynamic_masked_tank", ("centauro_2_turret_c", "it_camo_olive_green", "centauro_2_turret_n", "centauro_2_turret_ao"), False, {}),
        "unknown_8": ("dynamic_glass_chrome", ("", "", "", ""), False, {"opacity": 0.3}),
    },
    "ch2bn": {
        "unknown_8": ("dynamic_masked_tank", ("challenger_2_bn_turret_c", "it_camo_olive_green", "challenger_2_bn_turret_n", "challenger_2_bn_turret_ao"), False, {}),
    },
    "leo2k": {
        "unknown_9": ("dynamic_masked_tank", ("leopard_2k_gun_01_c", "it_camo_olive_green", "leopard_2k_gun_01_n", "leopard_2k_gun_01_ao"), False, {}),
    },
    "freccia": {
        "unknown_6": ("dynamic_masked_tank", ("freccia_gun_c", "it_camo_olive_green", "freccia_gun_n", "freccia_gun_ao"), False, {}),
        "unknown_7": ("dynamic_masked_chrome_bump", ("rifled_barrel_a_c", "", "rifled_barrel_a_n", ""), False, {}),
    },
}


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


def _stretch_barrel_l55(verts_bl: list[Vector], extra_m: float = L55_EXTRA_M) -> list[Vector]:
    """Stretch smooth tube ahead of bore evacuator (4.65..5.70) and shift muzzle (x>=5.70) by +extra_m."""
    x0, x1 = 4.65, 5.70
    span = x1 - x0
    out: list[Vector] = []
    for v in verts_bl:
        if v.x >= x1:
            out.append(Vector((v.x + extra_m, v.y, v.z)))
        elif v.x > x0:
            t = (v.x - x0) / span
            out.append(Vector((v.x + t * extra_m, v.y, v.z)))
        else:
            out.append(v)
    return out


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


def _resolve_tex_path(base_name: str) -> str:
    if not base_name:
        return ""
    p = (TEX_DIR if base_name.startswith("mod_") else STUB_DIR) / f"{base_name}.tga"
    assert p.is_file(), f"Missing texture/stub file: {p}"
    return str(p)


def _make_dag_material(
    name: str,
    shader: str,
    tex_names: tuple[str, str, str, str] = ("", "", "", ""),
    *,
    two_sided: bool = False,
    optional: dict | None = None,
):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    dm = mat.dagormat
    dm.shader_class = shader
    dm.sides = 1 if two_sided else 0
    for idx, base in enumerate(tex_names):
        if base:
            setattr(dm.textures, f"tex{idx}", _resolve_tex_path(base))
    if optional:
        from dag4blend.helpers.props import dagormat_prop_add

        for k, v in optional.items():
            dagormat_prop_add(dm, k, str(v))
    return mat


def _build_donor_mat_bank() -> dict[tuple[str, str], bpy.types.Material]:
    bank: dict[tuple[str, str], bpy.types.Material] = {}
    for donor, table in DONOR_MAT_SPECS.items():
        for label, (shader, texs, two_sided, opts) in table.items():
            mat_name = f"{donor}_{label}_{shader}"
            bank[(donor, label)] = _make_dag_material(
                mat_name, shader, texs, two_sided=two_sided, optional=opts
            )
    return bank


def _apply_sharp_edges(mesh: bpy.types.Mesh, angle_rad: float = SHARP_ANGLE_RAD) -> None:
    """Mark edges sharper than angle_rad so dag4blend computes crisp planar smoothing groups."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    for e in bm.edges:
        e.smooth = len(e.link_faces) == 2 and e.calc_face_angle(0.0) < angle_rad
    for f in bm.faces:
        f.smooth = True
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def _build_mesh_data(
    name: str,
    world_verts_bl: list[Vector],
    faces_bl: list[list[int]],
    uv_list: list[list[float]] | None,
    world_mat: Matrix,
    mat_slots: list[bpy.types.Material],
    mat_ranges: list[list] | None = None,
    mat_map: dict[str, bpy.types.Material] | None = None,
    *,
    apply_sharp: bool = True,
):
    inv_m = world_mat.inverted()
    local_verts = [inv_m @ v for v in world_verts_bl]
    mesh = bpy.data.meshes.new(name + "_mesh")
    mesh.from_pydata([(v.x, v.y, v.z) for v in local_verts], [], faces_bl)
    mesh.update()

    if apply_sharp:
        _apply_sharp_edges(mesh)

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

    if mat_ranges and mat_map and len(mesh.polygons) == len(faces_bl):
        ordered_labels: list[str] = []
        for _, lbl in sorted(mat_ranges, key=lambda x: x[0]):
            if lbl not in ordered_labels:
                ordered_labels.append(lbl)
        lbl_to_slot = {lbl: idx for idx, lbl in enumerate(ordered_labels)}
        for lbl in ordered_labels:
            mesh.materials.append(mat_map[lbl])
        ranges = sorted(mat_ranges, key=lambda x: x[0])
        r_idx = 0
        cur_slot = lbl_to_slot[ranges[0][1]]
        for f_idx, poly in enumerate(mesh.polygons):
            while r_idx + 1 < len(ranges) and f_idx >= ranges[r_idx + 1][0]:
                r_idx += 1
                cur_slot = lbl_to_slot[ranges[r_idx][1]]
            poly.material_index = cur_slot
    else:
        for m in mat_slots:
            mesh.materials.append(m)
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


def _finish_procedural_bmesh(
    bm: bmesh.types.BMesh,
    name: str,
    mat_list: list[bpy.types.Material],
    parent_obj,
    *,
    node_world: Matrix | None = None,
    smooth_sharp: bool = True,
    uv_scale: float = 0.5,
    collidable: bool | None = None,
    reverse_faces: bool = False,
):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    if reverse_faces:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)
    if smooth_sharp:
        for e in bm.edges:
            e.smooth = len(e.link_faces) == 2 and e.calc_face_angle(0.0) < SHARP_ANGLE_RAD
        for f in bm.faces:
            f.smooth = True
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm.to_mesh(mesh)
    bm.free()
    wmat = node_world if node_world is not None else parent_obj.matrix_world
    inv_p = wmat.inverted()
    for v in mesh.vertices:
        v.co = inv_p @ v.co
    mesh.update()
    uv = mesh.uv_layers.new(name="UVMap")
    for lp in mesh.loops:
        co = mesh.vertices[lp.vertex_index].co
        uv.data[lp.index].uv = (co.x * uv_scale + 0.5, (co.y + co.z) * uv_scale + 0.5)
    for m in mat_list:
        mesh.materials.append(m)
    return _create_dag_node_obj(
        name, mesh, wmat, parent_obj=parent_obj, animated=True, renderable=True, collidable=collidable
    )


def _add_world_box(bm: bmesh.types.BMesh, center: Vector, size_xyz: tuple[float, float, float], yaw_rad: float = 0.0, pitch_rad: float = 0.0, mat_idx: int = 0):
    ret = bmesh.ops.create_cube(bm, size=1.0)
    rot = Euler((0.0, pitch_rad, yaw_rad), "XYZ").to_matrix()
    sx, sy, sz = size_xyz
    vset = set(ret["verts"])
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx
    for v in ret["verts"]:
        local = Vector((v.co.x * sx, v.co.y * sy, v.co.z * sz))
        v.co = center + (rot @ local)
    return ret["verts"]


def _add_world_cyl_x(bm: bmesh.types.BMesh, p0: Vector, p1: Vector, r1: float, r2: float, segments: int = 16, mat_idx: int = 0, yaw_rad: float = 0.0, pitch_rad: float = 0.0):
    length = (p1 - p0).length
    mid = 0.5 * (p0 + p1)
    ret = bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segments, radius1=r1, radius2=r2, depth=length)
    rot = Euler((0.0, pitch_rad, yaw_rad), "XYZ").to_matrix() @ Matrix.Rotation(math.radians(90.0), 3, "Y")
    vset = set(ret["verts"])
    for f in bm.faces:
        if all(v in vset for v in f.verts):
            f.material_index = mat_idx
    for v in ret["verts"]:
        v.co = mid + (rot @ v.co)
    return ret["verts"]


def _make_lothar_sd_meshes(turret_obj, mat_addon, mat_optic, mat_gunmetal, cam_gunner_pos_bl: Vector):
    cx = cam_gunner_pos_bl.x + 0.05
    cy = cam_gunner_pos_bl.y
    cz = cam_gunner_pos_bl.z + 0.045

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
    hood_obj = _finish_procedural_bmesh(bm, "ex_armor_turret_lothar_sd", [mat_addon], turret_obj)

    bm_bez = bmesh.new()
    _add_world_box(bm_bez, Vector((cx + 0.215, cy, cz)), (0.025, 0.30, 0.175))
    _finish_procedural_bmesh(bm_bez, "ex_decor_lothar_sd_bezel", [mat_gunmetal], hood_obj)

    bm2 = bmesh.new()
    for dy in (-0.072, 0.072):
        _add_world_box(bm2, Vector((cx + 0.226, cy + dy, cz)), (0.012, 0.115, 0.135))
    _finish_procedural_bmesh(bm2, "ex_decor_lothar_sd_glass", [mat_optic], hood_obj)


def _make_hitrole_collar(turret_obj, mat_addon, center_bl: Vector):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=28, radius1=0.29, radius2=0.26, depth=0.10)
    for v in bm.verts:
        v.co += Vector((center_bl.x, center_bl.y, center_bl.z - 0.03))
    return _finish_procedural_bmesh(bm, "ex_decor_hitrole_collar", [mat_addon], turret_obj)


def _make_aesa_radars(turret_obj, mat_addon, mat_gunmetal):
    """Build detailed conformal AESA APS radar arrays with mounting brackets and cooling ribs."""
    for nm, sy in (("aps_sensor_02", +1.0), ("aps_sensor_01", -1.0)):
        bm = bmesh.new()
        for c_pos, yaw, bracket_dx in (
            (Vector((-0.02, sy * 1.34, 2.52)), sy * math.radians(35.0), -0.02),
            (Vector((-1.62, sy * 1.18, 2.49)), -sy * math.radians(35.0), +0.02),
        ):
            # Main beveled armor housing + upper/lower retaining rails
            _add_world_box(bm, c_pos, (0.36, 0.095, 0.20), yaw_rad=yaw, mat_idx=0)
            _add_world_box(bm, c_pos + Vector((bracket_dx, -sy * 0.06, -0.06)), (0.28, 0.08, 0.08), yaw_rad=yaw, mat_idx=0)
            # Rear cooling fins (3 vertical ribs)
            for dx in (-0.09, 0.0, +0.09):
                rot = Euler((0.0, 0.0, yaw), "XYZ").to_matrix()
                off = rot @ Vector((dx, -sy * 0.052, 0.0))
                _add_world_box(bm, c_pos + off, (0.025, 0.025, 0.16), yaw_rad=yaw, mat_idx=1)
            # Outer dielectric radar frame & phased-array face
            rot = Euler((0.0, 0.0, yaw), "XYZ").to_matrix()
            face_off = rot @ Vector((0.0, sy * 0.049, 0.0))
            _add_world_box(bm, c_pos + face_off, (0.31, 0.016, 0.155), yaw_rad=yaw, mat_idx=1)
        _finish_procedural_bmesh(bm, nm, [mat_addon, mat_gunmetal], turret_obj)


def _make_loitering_pod(turret_obj, amv_turret_world, mat_addon, mat_gunmetal):
    """Build 4-cell Hero-120 loitering munition armored pod & launch emitters on rear turret bustle."""
    pod_pos = Vector((-1.86, 0.0, 2.49))
    pod_bone = _make_dagor_mat_with_pos(amv_turret_world, pod_pos)
    bone_obj = _create_dag_node_obj(
        "bone_loiter_pod", _make_anchor_mesh("bone_loiter_pod", mat_addon),
        pod_bone, parent_obj=turret_obj, animated=True, renderable=False,
    )

    pitch_deg = 28.0
    pitch = math.radians(-pitch_deg)
    fwd = Vector((math.cos(math.radians(pitch_deg)), 0.0, math.sin(math.radians(pitch_deg))))
    up = Vector((-math.sin(math.radians(pitch_deg)), 0.0, math.cos(math.radians(pitch_deg))))

    bm = bmesh.new()
    # Turret roof mounting base + hydraulic elevation trunnion brackets
    _add_world_box(bm, pod_pos + Vector((0.0, 0.0, 0.03)), (0.58, 0.64, 0.06), mat_idx=0)
    for dy in (-0.29, +0.29):
        _add_world_box(bm, pod_pos + Vector((0.0, dy, 0.11)), (0.28, 0.05, 0.14), mat_idx=0)
    # 4-cell inclined armored launch container + side reinforcement ribs + blast deflector
    pod_center = pod_pos + up * 0.22 + fwd * 0.05
    _add_world_box(bm, pod_center, (0.86, 0.56, 0.34), pitch_rad=pitch, mat_idx=0)
    # Rear blast deflector skirt (gunmetal)
    _add_world_box(bm, pod_center - fwd * 0.44, (0.04, 0.52, 0.30), pitch_rad=pitch, mat_idx=1)

    # 4 recessed canister muzzles (2x2) + bone_rocket_01..04 emitters
    cell_offsets = ((-0.13, +0.08), (+0.13, +0.08), (-0.13, -0.08), (+0.13, -0.08))
    for idx, (dy, dz) in enumerate(cell_offsets, 1):
        c_pos = pod_center + Vector((0.0, dy, 0.0)) + up * dz
        p_front = c_pos + fwd * 0.435
        _add_world_box(bm, p_front, (0.03, 0.20, 0.12), pitch_rad=pitch, mat_idx=1)
        _add_world_cyl_x(bm, p_front - fwd * 0.01, p_front + fwd * 0.02, 0.052, 0.048, segments=14, mat_idx=1, pitch_rad=pitch)

        rname = f"bone_rocket_{idx:02d}"
        rmat = _make_dagor_mat_with_pos(amv_turret_world, p_front + fwd * 0.05)
        _create_dag_node_obj(
            rname, _make_anchor_mesh(rname, mat_gunmetal),
            rmat, parent_obj=bone_obj, animated=True, renderable=False,
        )

    _create_dag_node_obj(
        "emtr_rocket_flame_01", _make_anchor_mesh("emtr_rocket_flame_01", mat_gunmetal),
        _make_dagor_mat_with_pos(amv_turret_world, pod_center - fwd * 0.48),
        parent_obj=bone_obj, animated=True, renderable=False,
    )
    _finish_procedural_bmesh(bm, "loiter_pod_01", [mat_addon, mat_gunmetal], bone_obj, node_world=pod_bone)


def _build_skeleton_nodes(
    node_records: list[dict],
    mesh_by_node_name: dict[str, dict],
    default_mat,
    *,
    mat_map: dict[str, bpy.types.Material] | None = None,
    override_world: dict[str, Matrix] | None = None,
    collidable_fn=None,
    flip_faces: bool = False,
    apply_sharp: bool = True,
    vertex_xform=None,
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
            if vertex_xform is not None:
                verts_bl = vertex_xform(nm, verts_bl)
            faces_bl = [list(reversed(f)) for f in m_data_src["faces"]] if flip_faces else [list(f) for f in m_data_src["faces"]]
            mesh = _build_mesh_data(
                nm, verts_bl, faces_bl, m_data_src.get("uv"), world_mats[nm],
                [default_mat], mat_ranges=m_data_src.get("mat_ranges"), mat_map=mat_map,
                apply_sharp=apply_sharp,
            )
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


def export_exterior(amv_ext, war_ext, pso_ext, cen_kit, ch2_aps, leo2k_rws, frec_oer):
    _clear_scene()
    mat_bank = _build_donor_mat_bank()
    amv_mats = {lbl: mat for (donor, lbl), mat in mat_bank.items() if donor == "amv"}
    war_mats = {lbl: mat for (donor, lbl), mat in mat_bank.items() if donor == "war"}
    pso_mats = {lbl: mat for (donor, lbl), mat in mat_bank.items() if donor == "pso"}
    cen_mats = {lbl: mat for (donor, lbl), mat in mat_bank.items() if donor == "cen"}
    ch2_mats = {lbl: mat for (donor, lbl), mat in mat_bank.items() if donor == "ch2bn"}
    leo_mats = {lbl: mat for (donor, lbl), mat in mat_bank.items() if donor == "leo2k"}
    frec_mats = {lbl: mat for (donor, lbl), mat in mat_bank.items() if donor == "freccia"}

    mat_addon = _make_dag_material(
        "c2_addon_armor", "dynamic_masked_tank",
        ("mod_ariete_c2_addon_c", "it_camo_olive_green", "mod_ariete_c2_addon_n", "mod_ariete_c2_addon_ao"),
    )
    mat_gunmetal = _make_dag_material(
        "c2_gunmetal", "dynamic_masked_tank",
        ("mod_ariete_c2_gunmetal_c", "it_camo_olive_green", "mod_ariete_c2_gunmetal_n", "mod_ariete_c2_gunmetal_ao"),
    )
    mat_optic = _make_dag_material(
        "c2_optic_lens", "dynamic_masked_glass_chrome",
        ("mod_ariete_c2_optic_c", "", "", ""),
    )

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

    amv_nodes = {n["name"]: n for n in amv_ext["nodes"]}
    cen_nodes = {n["name"]: n for n in cen_kit["nodes"]}
    leo_nodes = {n["name"]: n for n in leo2k_rws["nodes"]}
    ch2_nodes = {n["name"]: n for n in ch2_aps["nodes"]}

    # Attila-D commander panoramic sight offset
    cen_cmd_pos = _dagor_to_bl_pos([cen_nodes["bone_commander_sight_h"]["world"][i][3] for i in range(3)])
    amv_cmd_pos = _dagor_to_bl_pos([amv_nodes["bone_commander_sight_h"]["world"][i][3] for i in range(3)])
    delta_cmd = amv_cmd_pos - cen_cmd_pos

    # Leopard 2K RWS pedestal + Freccia 25mm Oerlikon KBA barrel offset
    leo_rws_h_pos = _dagor_to_bl_pos([leo_nodes["bone_turret_02"]["world"][i][3] for i in range(3)])
    leo_rws_v_pos = _dagor_to_bl_pos([leo_nodes["bone_gun_02"]["world"][i][3] for i in range(3)])
    target_mg_h_pos = Vector((-0.20, -0.10, 2.52))
    delta_rws = target_mg_h_pos - leo_rws_h_pos
    mg_v_world_pos = leo_rws_v_pos + delta_rws

    # Freccia 25mm Oerlikon barrel (X[1.086,2.757], Y=0.0, Z=2.3935) aligns to Leo 2K RWS cradle port (X=+0.46, Y=mg_v.y, Z=2.9835)
    delta_oerlikon = Vector((0.46 - 1.086, mg_v_world_pos.y - 0.0005, (mg_v_world_pos.z - 0.0075) - 2.3935))
    flame_oerlikon_pos = Vector((2.757 + delta_oerlikon.x + 0.015, mg_v_world_pos.y - 0.0005, mg_v_world_pos.z - 0.0075))

    # L/55A1 main gun flame emitter shifted +1.32 m forward
    amv_flame_pos = _dagor_to_bl_pos([amv_nodes["emtr_gun_flame"]["world"][i][3] for i in range(3)])
    override_world = {
        "bone_mg_aa_h_01": _make_dagor_mat_with_pos(amv_nodes["bone_mg_aa_h_01"]["world"], target_mg_h_pos),
        "bone_mg_aa_v_01": _make_dagor_mat_with_pos(amv_nodes["bone_mg_aa_v_01"]["world"], mg_v_world_pos),
        "emtr_gun_flame": _make_dagor_mat_with_pos(amv_nodes["emtr_gun_flame"]["world"], amv_flame_pos + Vector((L55_EXTRA_M, 0.0, 0.0))),
    }

    def ext_xform(nm: str, verts: list[Vector]) -> list[Vector]:
        if nm == "gun_barrel":
            return _stretch_barrel_l55(verts)
        return verts

    objs = _build_skeleton_nodes(
        amv_ext["nodes"], mesh_by_node, amv_mats["unknown_0"],
        mat_map=amv_mats, override_world=override_world, vertex_xform=ext_xform,
    )
    root_obj = objs["root"]
    turret_obj = objs["bone_turret"]
    cmd_sight_obj = objs["bone_commander_sight_h"]
    mg_h_obj = objs["bone_mg_aa_h_01"]
    mg_v_obj = objs["bone_mg_aa_v_01"]

    for m in extra_root_meshes:
        verts_bl = [_dagor_to_bl_pos(v) for v in m["vertices"]]
        faces_bl = [list(f) for f in m["faces"]]
        mesh = _build_mesh_data(
            m["name"], verts_bl, faces_bl, m.get("uv"), root_obj.matrix_world,
            [amv_mats["unknown_0"]], mat_ranges=m.get("mat_ranges"), mat_map=amv_mats,
        )
        _create_dag_node_obj(m["name"], mesh, root_obj.matrix_world, parent_obj=root_obj, animated=True, renderable=True)

    # 25mm Oerlikon KBA muzzle emitter under bone_mg_aa_v_01
    flame_mat = _make_dagor_mat_with_pos(amv_nodes["emtr_gun_flame"]["world"], flame_oerlikon_pos)
    _create_dag_node_obj(
        "emtr_mg_flame_01", _make_anchor_mesh("emtr_mg_flame_01", mat_gunmetal),
        flame_mat, parent_obj=mg_v_obj, animated=True, renderable=False,
    )

    # WAR turret cheeks -> bone_turret
    for m in war_ext["meshes"]:
        if not m["name"].startswith("ex_armor_turret_"):
            continue
        verts_bl = [_dagor_to_bl_pos(v) for v in m["vertices"]]
        faces_bl = [list(f) for f in m["faces"]]
        mesh = _build_mesh_data(
            m["name"], verts_bl, faces_bl, m.get("uv"), turret_obj.matrix_world,
            [war_mats["unknown_13"]], mat_ranges=m.get("mat_ranges"), mat_map=war_mats,
        )
        _create_dag_node_obj(m["name"], mesh, turret_obj.matrix_world, parent_obj=turret_obj, animated=True, renderable=True)

    # PSO hull side skirts & shifted turret side blocks
    for m in pso_ext["meshes"]:
        nm = m["name"]
        if nm.startswith("ex_armor_turret_"):
            if "_06" in nm:
                continue
            y_push = 0.008 if "_l_" in nm else -0.008
            verts_bl = [_dagor_to_bl_pos(v) + Vector((-0.495, y_push, 0.0)) for v in m["vertices"]]
            p_obj = turret_obj
        elif nm.startswith("ex_armor_l_") or nm.startswith("ex_armor_r_"):
            y_push = 0.008 if "_l_" in nm else -0.008
            verts_bl = [_dagor_to_bl_pos(v) + Vector((0.0, y_push, 0.0)) for v in m["vertices"]]
            p_obj = root_obj
        elif nm.startswith("ex_armor_body_"):
            verts_bl = [_dagor_to_bl_pos(v) for v in m["vertices"]]
            p_obj = root_obj
        else:
            continue
        faces_bl = [list(f) for f in m["faces"]]
        mesh = _build_mesh_data(
            nm, verts_bl, faces_bl, m.get("uv"), p_obj.matrix_world,
            [pso_mats["unknown_8"]], mat_ranges=m.get("mat_ranges"), mat_map=pso_mats,
        )
        _create_dag_node_obj(nm, mesh, p_obj.matrix_world, parent_obj=p_obj, animated=True, renderable=True)

    # Centauro 2 Attila-D commander panoramic sight
    for m in cen_kit["meshes"]:
        if m["name"] != "bone_commander_sight_h":
            continue
        verts_bl = [_dagor_to_bl_pos(v) + delta_cmd for v in m["vertices"]]
        faces_bl = [list(f) for f in m["faces"]]
        mesh = _build_mesh_data(
            "optic_commander_attila_d", verts_bl, faces_bl, m.get("uv"), cmd_sight_obj.matrix_world,
            [cen_mats["unknown_5"]], mat_ranges=m.get("mat_ranges"), mat_map=cen_mats,
        )
        _create_dag_node_obj("optic_commander_attila_d", mesh, cmd_sight_obj.matrix_world, parent_obj=cmd_sight_obj, animated=True, renderable=True)

    # Leopard 2K RWS mount + Freccia 25mm Oerlikon KBA barrel
    for m in leo2k_rws["meshes"]:
        nm = m["name"]
        if nm == "bone_turret_02":
            parent, out_name = mg_h_obj, "mg_aa_mount_h_01"
        elif nm == "bone_gun_02":
            parent, out_name = mg_v_obj, "mg_aa_01"
        else:
            continue
        verts_bl = [_dagor_to_bl_pos(v) + delta_rws for v in m["vertices"]]
        faces_bl = [list(f) for f in m["faces"]]
        mesh = _build_mesh_data(
            out_name, verts_bl, faces_bl, m.get("uv"), parent.matrix_world,
            [leo_mats["unknown_9"]], mat_ranges=m.get("mat_ranges"), mat_map=leo_mats,
        )
        _create_dag_node_obj(out_name, mesh, parent.matrix_world, parent_obj=parent, animated=True, renderable=True)

    for m in frec_oer["meshes"]:
        if m["name"] != "gun_barrel":
            continue
        verts_bl = [_dagor_to_bl_pos(v) + delta_oerlikon for v in m["vertices"]]
        faces_bl = [list(f) for f in m["faces"]]
        mesh = _build_mesh_data(
            "mg_aa_oerlikon_25mm", verts_bl, faces_bl, m.get("uv"), mg_v_obj.matrix_world,
            [frec_mats["unknown_6"]], mat_ranges=m.get("mat_ranges"), mat_map=frec_mats,
        )
        _create_dag_node_obj("mg_aa_oerlikon_25mm", mesh, mg_v_obj.matrix_world, parent_obj=mg_v_obj, animated=True, renderable=True)

    # High-poly Challenger 2 BN Iron Fist APS launchers & emitters
    aps_l_src = _dagor_to_bl_pos([ch2_nodes["bone_countermeasure_01_h"]["world"][i][3] for i in range(3)])
    aps_r_src = _dagor_to_bl_pos([ch2_nodes["bone_countermeasure_02_h"]["world"][i][3] for i in range(3)])
    aps_l_dst = Vector((-0.95, +0.92, 2.51))
    aps_r_dst = Vector((-0.95, -0.92, 2.549))
    delta_aps_l = aps_l_dst - aps_l_src
    delta_aps_r = aps_r_dst - aps_r_src

    cm1_obj = _create_dag_node_obj(
        "bone_countermeasure_01_h", _make_anchor_mesh("bone_countermeasure_01_h", mat_addon),
        _make_dagor_mat_with_pos(amv_nodes["bone_turret"]["world"], aps_l_dst),
        parent_obj=turret_obj, animated=True, renderable=False,
    )
    cm2_obj = _create_dag_node_obj(
        "bone_countermeasure_02_h", _make_anchor_mesh("bone_countermeasure_02_h", mat_addon),
        _make_dagor_mat_with_pos(amv_nodes["bone_turret"]["world"], aps_r_dst),
        parent_obj=turret_obj, animated=True, renderable=False,
    )
    for eid, p_obj, d_aps in ((23, cm1_obj, delta_aps_l), (24, cm1_obj, delta_aps_l), (21, cm2_obj, delta_aps_r), (22, cm2_obj, delta_aps_r)):
        ename = f"emtr_mortar_flame_{eid:02d}"
        src_p = _dagor_to_bl_pos([ch2_nodes[ename]["world"][i][3] for i in range(3)]) + d_aps
        _create_dag_node_obj(
            ename, _make_anchor_mesh(ename, mat_gunmetal),
            _make_dagor_mat_with_pos(amv_nodes["bone_turret"]["world"], src_p),
            parent_obj=p_obj, animated=True, renderable=False,
        )
    for m in ch2_aps["meshes"]:
        nm = m["name"]
        is_left = ("_01" in nm)
        p_obj = cm1_obj if is_left else cm2_obj
        d_aps = delta_aps_l if is_left else delta_aps_r
        verts_bl = [_dagor_to_bl_pos(v) + d_aps for v in m["vertices"]]
        faces_bl = [list(f) for f in m["faces"]]
        mesh = _build_mesh_data(
            nm, verts_bl, faces_bl, m.get("uv"), p_obj.matrix_world,
            [ch2_mats["unknown_8"]], mat_ranges=m.get("mat_ranges"), mat_map=ch2_mats,
        )
        _create_dag_node_obj(nm, mesh, p_obj.matrix_world, parent_obj=p_obj, animated=True, renderable=True)

    # Lothar-SD sight, Hitrole/RWS collar, detailed AESA radars, and 4-cell Hero-120 loitering pod
    cam_gunner_pos = _dagor_to_bl_pos([amv_nodes["bone_camera_gunner"]["world"][i][3] for i in range(3)])
    _make_lothar_sd_meshes(turret_obj, mat_addon, mat_optic, mat_gunmetal, cam_gunner_pos)
    _make_hitrole_collar(turret_obj, mat_addon, target_mg_h_pos)
    _make_aesa_radars(turret_obj, mat_addon, mat_gunmetal)
    _make_loitering_pod(turret_obj, amv_nodes["bone_turret"]["world"], mat_addon, mat_gunmetal)

    bpy.context.view_layer.update()
    lod0 = EXPORT_DIR / f"{RES_NAME}.lod00.dag"
    bpy.ops.export_scene.dag(filepath=str(lod0))
    assert lod0.is_file() and lod0.stat().st_size > 100_000, f"Unexpected LOD00 size: {lod0}"
    for suffix in (".lod01.dag", ".lod02.dag", ".lod03.dag", "_dmg.lod00.dag", "_dmg.lod01.dag", "_dmg.lod02.dag", "_dmg.lod03.dag"):
        shutil.copy2(lod0, EXPORT_DIR / f"{RES_NAME}{suffix}")
    print(f"EXPORTED_EXTERIOR {lod0.name} size={lod0.stat().st_size} objs={len(bpy.data.objects)} mats={len(bpy.data.materials)}")


def export_dm(amv_col, war_col, pso_col, leo2k_rws):
    _clear_scene()
    mat_dm = _make_dag_material("c2_dm", "dynamic_masked_chrome_bump", ("mod_ariete_c2_addon_c", "", "mod_ariete_c2_addon_n", ""))

    # Skip obsolete AMV skirts PLUS ALL 27 hull ammo racks (ammo_body_01..27_dm)!
    skip_dm = {
        "ex_armor_body_l_01_dm", "ex_armor_body_l_02_dm", "ex_armor_body_l_03_dm",
        "ex_armor_body_l_04_dm", "ex_armor_body_l_05_dm",
        "ex_armor_body_r_01_dm", "ex_armor_body_r_02_dm", "ex_armor_body_r_03_dm",
        "ex_armor_body_r_04_dm", "ex_armor_body_r_05_dm",
    } | {f"ammo_body_{i:02d}_dm" for i in range(1, 28)}

    col_mesh_map = {m["name"]: m for m in amv_col["meshes"] if m["name"] not in skip_dm}

    amv_col_nodes = {n["name"]: n for n in amv_col["nodes"]}
    leo_nodes = {n["name"]: n for n in leo2k_rws["nodes"]}
    leo_rws_h_pos = _dagor_to_bl_pos([leo_nodes["bone_turret_02"]["world"][i][3] for i in range(3)])
    leo_rws_v_pos = _dagor_to_bl_pos([leo_nodes["bone_gun_02"]["world"][i][3] for i in range(3)])
    target_mg_h_pos = Vector((-0.20, -0.10, 2.52))
    delta_rws = target_mg_h_pos - leo_rws_h_pos
    mg_v_world_pos = leo_rws_v_pos + delta_rws
    delta_oerlikon = Vector((0.46 - 1.086, mg_v_world_pos.y - 0.0005, (mg_v_world_pos.z - 0.0075) - 2.3935))
    flame_oerlikon_x = 2.757 + delta_oerlikon.x

    override_world = {
        "bone_mg_aa_h_01": _make_dagor_mat_with_pos(amv_col_nodes["bone_mg_aa_h_01"]["world"], target_mg_h_pos),
        "bone_mg_aa_v_01": _make_dagor_mat_with_pos(amv_col_nodes["bone_mg_aa_v_01"]["world"], mg_v_world_pos),
    }

    def dm_collidable(nm: str, has_mesh: bool) -> bool:
        return has_mesh and (nm.endswith("_dm") or nm.startswith("cls_"))

    def dm_xform(nm: str, verts: list[Vector]) -> list[Vector]:
        if nm == "gun_barrel_dm":
            return _stretch_barrel_l55(verts)
        return verts

    objs = _build_skeleton_nodes(
        amv_col["nodes"], col_mesh_map, mat_dm,
        override_world=override_world, collidable_fn=dm_collidable, flip_faces=True, apply_sharp=False,
        vertex_xform=dm_xform,
    )
    root_obj = objs["root"]
    turret_obj = objs["bone_turret"]
    mg_v_obj = objs["bone_mg_aa_v_01"]

    for m in war_col["meshes"]:
        if not m["name"].startswith("ex_armor_turret_"):
            continue
        verts_bl = [_dagor_to_bl_pos(v) for v in m["vertices"]]
        faces_bl = [list(reversed(f)) for f in m["faces"]]
        mesh = _build_mesh_data(m["name"], verts_bl, faces_bl, None, turret_obj.matrix_world, [mat_dm], apply_sharp=False)
        _create_dag_node_obj(m["name"], mesh, turret_obj.matrix_world, parent_obj=turret_obj, animated=True, renderable=True, collidable=True)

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
        mesh = _build_mesh_data(nm, verts_bl, faces_bl, None, p_obj.matrix_world, [mat_dm], apply_sharp=False)
        _create_dag_node_obj(nm, mesh, p_obj.matrix_world, parent_obj=p_obj, animated=True, renderable=True, collidable=True)

    # Full 25mm Oerlikon KBA barrel collision box under bone_mg_aa_v_01
    barrel_z = mg_v_world_pos.z - 0.0075
    p0 = Vector((mg_v_world_pos.x + 0.10, mg_v_world_pos.y, barrel_z))
    p1 = Vector((flame_oerlikon_x, mg_v_world_pos.y, barrel_z))
    mid = 0.5 * (p0 + p1)
    span_x = max(0.8, abs(p1.x - p0.x))
    gb_world = _make_dagor_mat_with_pos(amv_col_nodes["bone_mg_aa_v_01"]["world"], mid)
    bm_gb = bmesh.new()
    _add_world_box(bm_gb, Vector((0.0, 0.0, 0.0)), (span_x, 0.11, 0.11))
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

    # Iron Fist APS sensor/launcher, Hero-120 pod, and Type-10-style bustle autoloader DM hitboxes
    dm_extras = [
        ("aps_launcher_01_dm", Vector((-0.95, +0.92, 2.74)), (0.48, 0.44, 0.45)),
        ("aps_launcher_02_dm", Vector((-0.95, -0.92, 2.74)), (0.48, 0.44, 0.45)),
        ("aps_sensor_01_dm", Vector((-0.82, -1.26, 2.51)), (1.72, 0.24, 0.22)),
        ("aps_sensor_02_dm", Vector((-0.82, +1.26, 2.51)), (1.72, 0.24, 0.22)),
        ("loiter_pod_01_dm", Vector((-1.82, 0.0, 2.72)), (0.90, 0.62, 0.46)),
        ("autoloader_dm", Vector((-1.40, 0.0, 2.04)), (1.42, 1.18, 0.44)),
    ]
    for nm, center, size_xyz in dm_extras:
        bm_e = bmesh.new()
        _add_world_box(bm_e, center, size_xyz)
        _finish_procedural_bmesh(
            bm_e, nm, [mat_dm], turret_obj,
            smooth_sharp=False, collidable=True, reverse_faces=True,
        )

    bpy.context.view_layer.update()
    dm_path = EXPORT_DIR / f"{RES_NAME}_dm.dag"
    bpy.ops.export_scene.dag(filepath=str(dm_path))
    assert dm_path.is_file() and dm_path.stat().st_size > 10_000, f"Unexpected DM size: {dm_path}"
    print(f"EXPORTED_DM {dm_path.name} size={dm_path.stat().st_size} objs={len(bpy.data.objects)}")


def export_xray(amv_xray, ch2_aps_xray, leo2k_rws_xray, t10_auto_xray, ch2_aps, leo2k_rws):
    _clear_scene()
    mat_xray = _make_dag_material("c2_xray_hatching", "hatching")

    # Empty ALL hull ammo in X-ray too! Also retire unused roof 7.62mg xrays replaced by 25mm Oerlikon RWS
    skip_xray = {
        "ammo_rack_body_xray",
        "gun_barrel_03_xray",
        "gun_barrel_04_xray",
    } | {f"ammo_body_{i:02d}_xray" for i in range(1, 28)}

    xray_map = {m["node"]: m for m in amv_xray["meshes"] if m["node"] and m["node"] not in skip_xray}
    xray_nodes = {n["name"]: n for n in amv_xray["nodes"]}

    leo_nodes = {n["name"]: n for n in leo2k_rws["nodes"]}
    leo_rws_h_pos = _dagor_to_bl_pos([leo_nodes["bone_turret_02"]["world"][i][3] for i in range(3)])
    leo_rws_v_pos = _dagor_to_bl_pos([leo_nodes["bone_gun_02"]["world"][i][3] for i in range(3)])
    target_mg_h_pos = Vector((-0.20, -0.10, 2.52))
    delta_rws = target_mg_h_pos - leo_rws_h_pos
    mg_v_world_pos = leo_rws_v_pos + delta_rws

    amv_flame_pos = _dagor_to_bl_pos([xray_nodes["emtr_gun_flame"]["world"][i][3] for i in range(3)])
    override_world = {
        "bone_mg_aa_h_01": _make_dagor_mat_with_pos(xray_nodes["bone_mg_aa_h_01"]["world"], target_mg_h_pos),
        "bone_mg_aa_v_01": _make_dagor_mat_with_pos(xray_nodes["bone_mg_aa_v_01"]["world"], mg_v_world_pos),
        "emtr_gun_flame": _make_dagor_mat_with_pos(xray_nodes["emtr_gun_flame"]["world"], amv_flame_pos + Vector((L55_EXTRA_M, 0.0, 0.0))),
    }

    objs = _build_skeleton_nodes(
        amv_xray["nodes"], xray_map, mat_xray, override_world=override_world,
    )
    turret_obj = objs["bone_turret"]
    gun_obj = objs["bone_gun"]
    mg_v_obj = objs["bone_mg_aa_v_01"]

    # 1. Main 120mm L/55A1 full barrel silhouette in X-ray under bone_gun
    bm_main = bmesh.new()
    _add_world_cyl_x(bm_main, Vector((1.66, 0.0, 1.969)), Vector((3.45, 0.0, 1.969)), 0.088, 0.082, segments=16)
    _add_world_cyl_x(bm_main, Vector((3.45, 0.0, 1.969)), Vector((4.45, 0.0, 1.969)), 0.136, 0.136, segments=16)
    _add_world_cyl_x(bm_main, Vector((4.45, 0.0, 1.969)), Vector((7.24, 0.0, 1.969)), 0.080, 0.074, segments=16)
    _finish_procedural_bmesh(bm_main, "gun_barrel_xray", [mat_xray], gun_obj)

    # 2. High-poly Type 10 bustle autoloader X-ray (4,715 verts!) fitted into Ariete's turret bustle
    auto_src = next(m for m in t10_auto_xray["meshes"] if m["name"] == "autoloader_xray")
    # Type 10 autoloader X[-1.886,-0.405] Y[-0.752,0.799] Z[1.710,2.159] -> fit X[-2.05,-0.58] Y[-0.64,0.68] Z[1.88,2.33]
    verts_auto = []
    for v in auto_src["vertices"]:
        p = _dagor_to_bl_pos(v)
        verts_auto.append(Vector((p.x - 0.18, p.y * 0.85, p.z + 0.17)))
    mesh_auto = _build_mesh_data(
        "autoloader_xray", verts_auto, [list(f) for f in auto_src["faces"]],
        None, turret_obj.matrix_world, [mat_xray],
    )
    _create_dag_node_obj("autoloader_xray", mesh_auto, turret_obj.matrix_world, parent_obj=turret_obj, animated=True, renderable=True)

    # 3. High-poly Leopard 2K RWS 25mm Oerlikon X-ray (2,885 verts) as gun_barrel_01_xray
    leo_xr = next(m for m in leo2k_rws_xray["meshes"] if m["name"] == "gun_barrel_02_xray")
    verts_leo = []
    for v in leo_xr["vertices"]:
        p = _dagor_to_bl_pos(v) + delta_rws
        # Stretch smooth barrel tip forward by +0.14m to match Oerlikon KBA muzzle
        if p.x > 1.35:
            p = Vector((p.x + 0.14 * min(1.0, (p.x - 1.35) / 0.60), p.y, p.z))
        verts_leo.append(p)
    mesh_leo = _build_mesh_data(
        "gun_barrel_01_xray", verts_leo, [list(f) for f in leo_xr["faces"]],
        None, mg_v_obj.matrix_world, [mat_xray],
    )
    _create_dag_node_obj("gun_barrel_01_xray", mesh_leo, mg_v_obj.matrix_world, parent_obj=mg_v_obj, animated=True, renderable=True)

    # 4. High-poly Challenger 2 BN Iron Fist launcher X-rays + Ariete AESA radar X-rays
    ch2_nodes = {n["name"]: n for n in ch2_aps["nodes"]}
    aps_l_src = _dagor_to_bl_pos([ch2_nodes["bone_countermeasure_01_h"]["world"][i][3] for i in range(3)])
    aps_r_src = _dagor_to_bl_pos([ch2_nodes["bone_countermeasure_02_h"]["world"][i][3] for i in range(3)])
    delta_aps_l = Vector((-0.95, +0.92, 2.51)) - aps_l_src
    delta_aps_r = Vector((-0.95, -0.92, 2.549)) - aps_r_src

    for lnm in ("aps_launcher_01_xray", "aps_launcher_02_xray"):
        m = next(x for x in ch2_aps_xray["meshes"] if x["name"] == lnm)
        d_aps = delta_aps_l if "_01_" in lnm else delta_aps_r
        verts_l = [_dagor_to_bl_pos(v) + d_aps for v in m["vertices"]]
        mesh_l = _build_mesh_data(
            lnm, verts_l, [list(f) for f in m["faces"]],
            None, turret_obj.matrix_world, [mat_xray],
        )
        _create_dag_node_obj(lnm, mesh_l, turret_obj.matrix_world, parent_obj=turret_obj, animated=True, renderable=True)

    for nm, sy in (("aps_sensor_02_xray", +1.0), ("aps_sensor_01_xray", -1.0)):
        bm_s = bmesh.new()
        _add_world_box(bm_s, Vector((-0.02, sy * 1.34, 2.52)), (0.32, 0.08, 0.17), yaw_rad=sy * math.radians(35.0))
        _add_world_box(bm_s, Vector((-1.62, sy * 1.18, 2.49)), (0.32, 0.08, 0.17), yaw_rad=-sy * math.radians(35.0))
        _finish_procedural_bmesh(bm_s, nm, [mat_xray], turret_obj)

    # 5. Detailed 4-cell Hero-120 Loitering Munition X-ray (4 folded-wing missiles inside launcher)
    pod_pos = Vector((-1.86, 0.0, 2.49))
    pitch_deg = 28.0
    pitch = math.radians(-pitch_deg)
    fwd = Vector((math.cos(math.radians(pitch_deg)), 0.0, math.sin(math.radians(pitch_deg))))
    up = Vector((-math.sin(math.radians(pitch_deg)), 0.0, math.cos(math.radians(pitch_deg))))
    pod_center = pod_pos + up * 0.22 + fwd * 0.05
    bm_lp = bmesh.new()
    for dy, dz in ((-0.13, +0.08), (+0.13, +0.08), (-0.13, -0.08), (+0.13, -0.08)):
        mc = pod_center + Vector((0.0, dy, 0.0)) + up * dz
        # Fuselage + tapered warhead nose + folded cruciform stabilizer block
        _add_world_cyl_x(bm_lp, mc - fwd * 0.36, mc + fwd * 0.24, 0.044, 0.044, segments=12, pitch_rad=pitch)
        _add_world_cyl_x(bm_lp, mc + fwd * 0.24, mc + fwd * 0.38, 0.044, 0.012, segments=12, pitch_rad=pitch)
        _add_world_box(bm_lp, mc - fwd * 0.08, (0.36, 0.11, 0.018), pitch_rad=pitch)
    _finish_procedural_bmesh(bm_lp, "loiter_pod_01_xray", [mat_xray], turret_obj)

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
    ch2_aps = json.loads((EXT_DIR / "challenger_2_bn_aps.json").read_text(encoding="utf-8"))
    ch2_aps_xray = json.loads((EXT_DIR / "challenger_2_bn_aps_xray.json").read_text(encoding="utf-8"))
    leo2k_rws = json.loads((EXT_DIR / "leopard_2k_rws20.json").read_text(encoding="utf-8"))
    leo2k_rws_xray = json.loads((EXT_DIR / "leopard_2k_rws20_xray.json").read_text(encoding="utf-8"))
    frec_oer = json.loads((EXT_DIR / "freccia_oerlikon.json").read_text(encoding="utf-8"))
    t10_auto_xray = json.loads((EXT_DIR / "type_10_autoloader_xray.json").read_text(encoding="utf-8"))

    export_exterior(amv_ext, war_ext, pso_ext, cen_kit, ch2_aps, leo2k_rws, frec_oer)
    export_dm(amv_col, war_col, pso_col, leo2k_rws)
    export_xray(amv_xray, ch2_aps_xray, leo2k_rws_xray, t10_auto_xray, ch2_aps, leo2k_rws)


if __name__ == "__main__":
    main()
