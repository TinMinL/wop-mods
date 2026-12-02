"""Import Blender 5.3 OBJs into portable Blender 4.5 + dag4blend and export PBR DAGs + complete a_4b-matched DM DAGs."""

from pathlib import Path
import addon_utils
import bmesh
import bpy
from mathutils import Vector

STAGE_DIR = Path(r"D:\WarThunderOffline\work\adm141-tald-mod\models")
TEX_C_PATH = STAGE_DIR / "tex/adm141_tald_c.tga"
TEX_N_PATH = STAGE_DIR / "tex/adm141_tald_n.tga"
OBJ_DIR = STAGE_DIR / "obj"
EXPORT_DIR = STAGE_DIR / "export"

VARIANTS = {
    "adm141a_folded":   ((2.25, 2.42), (0.70, 0.80), (0.55, 0.68), False, False),
    "adm141a_deployed": ((2.25, 2.42), (1.50, 1.60), (0.55, 0.68), False, True),
    "adm141c_folded":   ((2.38, 2.52), (0.70, 0.80), (0.50, 0.65), True,  False),
    "adm141c_deployed": ((2.38, 2.52), (1.50, 1.60), (0.50, 0.65), True,  True),
}

# All 52 *_dm nodes declared in 2.61.0.11 baseline a_4b.blk DamageParts
A4B_DM_PARTS = (
    "aileron_l_dm", "aileron_r_dm", "airbrake_l_dm", "airbrake_r_dm",
    "armor1_dm", "armor2_dm", "armor3_dm", "armor4_dm", "armor5_dm", "armor6_dm",
    "blister1_dm",
    "cannon1_dm", "cannon2_dm", "cannon3_dm", "cannon4_dm",
    "cannon5_dm", "cannon6_dm", "cannon7_dm", "cannon8_dm",
    "cockpit_control1_dm", "cover6_dm", "cover7_dm", "cover8_dm",
    "electronic_block1_dm", "elevator0_dm", "elevator1_dm", "engine1_dm",
    "fin_dm", "flap_l_dm", "flap_r_dm", "fuse1_dm", "fuse_dm",
    "gear_c_dm", "gear_l_dm", "gear_r_dm", "oil1_dm", "pilot_dm", "rudder_dm",
    "spar1_l_dm", "spar1_r_dm", "spar2_l_dm", "spar2_r_dm", "spar_l_dm", "spar_r_dm",
    "stab1_dm", "stab2_dm", "tail_dm", "tailcontrol_dm",
    "tank1_dm", "tank2_dm", "tank3_dm",
    "wing1_l_dm", "wing1_r_dm", "wing2_l_dm", "wing2_r_dm", "wing_l_dm", "wing_r_dm",
    "wingcontrol_l_dm", "wingcontrol_r_dm",
)


def setup_dag4blend():
    addon_utils.modules_refresh()
    if "dag4blend" not in bpy.context.preferences.addons:
        addon_utils.enable("dag4blend", default_set=True, persistent=False)
    prefs = bpy.context.preferences.addons["dag4blend"].preferences
    prefs.projects.clear()
    proj = prefs.projects.add()
    proj.name = "adm141_tald"
    proj.path = str(STAGE_DIR)
    prefs.project_active = "0"


def make_dag_material():
    if not TEX_C_PATH.is_file() or not TEX_N_PATH.is_file():
        raise FileNotFoundError(f"Missing PBR textures: {TEX_C_PATH} / {TEX_N_PATH}")
    mat = bpy.data.materials.new("adm141_tald_mat")
    mat.use_nodes = True
    dm = mat.dagormat
    dm.shader_class = "dynamic_masked_chrome_bump"
    dm.textures.tex0 = str(TEX_C_PATH)
    dm.textures.tex2 = str(TEX_N_PATH)
    return mat


def clear_scene():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for m in list(bpy.data.meshes):
        if m.users == 0:
            bpy.data.meshes.remove(m)


def scene_bbox_spans():
    min_c = [float("inf")] * 3
    max_c = [float("-inf")] * 3
    for o in bpy.data.objects:
        if o.type != "MESH":
            continue
        for corner in o.bound_box:
            wc = o.matrix_world @ Vector(corner)
            for i in range(3):
                min_c[i] = min(min_c[i], wc[i])
                max_c[i] = max(max_c[i], wc[i])
    return tuple(max_c[i] - min_c[i] for i in range(3))


def _set_dm_props(obj):
    dp = obj.dagorprops
    dp["renderable:b"] = True
    dp["cast_shadows:b"] = False
    dp["collidable:b"] = True
    dp["collision:t"] = "mesh"
    dp["animated_node:b"] = True


def _add_centered_box(name: str, centre: tuple, size: tuple, mat):
    sx, sy, sz = (s * 0.5 for s in size)
    bm = bmesh.new()
    verts = [
        bm.verts.new((-sx, -sy, -sz)), bm.verts.new((sx, -sy, -sz)),
        bm.verts.new(( sx,  sy, -sz)), bm.verts.new((-sx,  sy, -sz)),
        bm.verts.new((-sx, -sy,  sz)), bm.verts.new(( sx, -sy,  sz)),
        bm.verts.new(( sx,  sy,  sz)), bm.verts.new((-sx,  sy,  sz)),
    ]
    for f in (
        (0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4),
        (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ):
        bm.faces.new([verts[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for li in range(len(uv_layer.data)):
        uv_layer.data[li].uv = (0.15, 0.75)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = Vector(centre)
    obj.data.materials.append(mat)
    _set_dm_props(obj)
    return obj


def _add_clip_octa(name: str, pos: tuple, mat, r: float = 0.025):
    bm = bmesh.new()
    verts = [
        bm.verts.new(( r, 0, 0)), bm.verts.new((-r, 0, 0)),
        bm.verts.new((0,  r, 0)), bm.verts.new((0, -r, 0)),
        bm.verts.new((0, 0,  r)), bm.verts.new((0, 0, -r)),
    ]
    for f in (
        (0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4),
        (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5),
    ):
        bm.faces.new([verts[i] for i in f])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for li in range(len(uv_layer.data)):
        uv_layer.data[li].uv = (0.15, 0.75)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = Vector(pos)
    obj.data.materials.append(mat)
    _set_dm_props(obj)
    return obj


def _dm_box_spec(name: str, powered: bool, deployed: bool):
    wing_scale = 1.0 if deployed else 0.14
    if name in ("fuse_dm", "fuse1_dm"):
        x_back = -1.25 if powered else -1.17
        cx = 0.5 * (x_back + 1.17)
        return ((cx, 0.0, 0.0), (1.17 - x_back, 0.19, 0.25))
    if name in ("tail_dm", "tailcontrol_dm"):
        return ((-1.00, 0.0, 0.04), (0.34, 0.75, 0.28))
    if name in ("fin_dm", "rudder_dm"):
        return ((-1.02, 0.0, 0.24), (0.30, 0.04, 0.30))
    if name in ("stab1_dm", "elevator0_dm"):
        return ((-1.02, 0.22, 0.03), (0.28, 0.28, 0.04))
    if name in ("stab2_dm", "elevator1_dm"):
        return ((-1.02, -0.22, 0.03), (0.28, 0.28, 0.04))
    if name.startswith(("wing", "spar", "aileron", "flap", "airbrake")):
        side = -1.0 if ("_r" in name) else 1.0
        if not deployed:
            return ((-0.15, side * 0.04, 0.15), (0.76, 0.08, 0.03))
        if "wing2" in name or "spar2" in name or "aileron" in name:
            return ((0.06, side * 0.62 * wing_scale, 0.13), (0.14, 0.26, 0.03))
        if "wing1" in name or "spar1" in name or "flap" in name or "airbrake" in name:
            return ((0.07, side * 0.38 * wing_scale, 0.125), (0.18, 0.26, 0.03))
        return ((0.08, side * 0.16 * wing_scale, 0.12), (0.20, 0.22, 0.03))
    if name in ("engine1_dm", "oil1_dm"):
        return ((-0.65, 0.0, -0.02), (0.65, 0.14, 0.16))
    if name.startswith("tank"):
        return ((0.05, 0.0, 0.0), (0.55, 0.14, 0.16))
    if name.startswith("gear_"):
        gx = 0.45 if name == "gear_c_dm" else -0.15
        gy = 0.0 if name == "gear_c_dm" else (0.08 if name == "gear_l_dm" else -0.08)
        return ((gx, gy, -0.08), (0.08, 0.06, 0.06))
    # pilot_dm, armor*_dm, cover*_dm, electronic_block1_dm, cockpit_control1_dm, blister1_dm, cannon*_dm
    return ((0.35, 0.0, 0.02), (0.36, 0.12, 0.14))


def export_visual(vname: str, expected_spans, mat):
    obj_path = OBJ_DIR / f"{vname}.obj"
    dag_path = EXPORT_DIR / f"{vname}.lod00.dag"
    clear_scene()
    bpy.ops.wm.obj_import(filepath=str(obj_path), forward_axis="Y", up_axis="Z")
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    assert meshes, f"No meshes imported from {obj_path}"
    for o in meshes:
        o.data.materials.clear()
        o.data.materials.append(mat)
    bpy.context.view_layer.update()

    spans = scene_bbox_spans()
    print(f"BBOX {obj_path.name}: X={spans[0]:.3f} Y={spans[1]:.3f} Z={spans[2]:.3f}")
    for axis_name, actual, (lo, hi) in zip(("X", "Y", "Z"), spans, expected_spans):
        assert lo <= actual <= hi, f"{obj_path.name} {axis_name}={actual:.3f} outside [{lo}, {hi}]"

    bpy.ops.export_scene.dag(filepath=str(dag_path))
    print(f"EXPORTED {dag_path.name} size={dag_path.stat().st_size}")


def export_complete_dm(vname: str, powered: bool, deployed: bool, mat):
    dag_path = EXPORT_DIR / f"{vname}_dm.dag"
    clear_scene()
    for part_name in A4B_DM_PARTS:
        pos, dims = _dm_box_spec(part_name, powered, deployed)
        _add_centered_box(part_name, pos, dims, mat)
    for clip_name, pos in (
        ("_ClipCGear", (0.45, 0.00, -0.11)),
        ("_ClipLGear", (-0.15, 0.08, -0.11)),
        ("_ClipRGear", (-0.15, -0.08, -0.11)),
    ):
        _add_clip_octa(clip_name, pos, mat, r=0.025)
    bpy.context.view_layer.update()
    bpy.ops.export_scene.dag(filepath=str(dag_path))
    print(f"EXPORTED_DM {dag_path.name} nodes={len(bpy.data.objects)} size={dag_path.stat().st_size}")


def main():
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.read_homefile(use_empty=True)
    setup_dag4blend()
    mat = make_dag_material()
    print("MAT_PBR_OK", mat.dagormat.shader_class, mat.dagormat.textures.tex0, mat.dagormat.textures.tex2)

    for vname, (x_rng, y_rng, z_rng, powered, deployed) in VARIANTS.items():
        export_visual(vname, (x_rng, y_rng, z_rng), mat)
        export_complete_dm(vname, powered, deployed, mat)


if __name__ == "__main__":
    main()
