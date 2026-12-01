"""Render 6 studio views of v3.0 exterior + 1st-person cockpit camera check via Blender EEVEE Next."""
import math
from pathlib import Path
import bpy
from mathutils import Vector

STAGE_DIR = Path(__file__).parent
BLEND_PATH = STAGE_DIR / "su47_orig_v3.blend"
PREVIEW_DIR = STAGE_DIR / "preview"


def add_light(name, kind, location, rot_deg, energy, color=(1.0, 1.0, 1.0), size=10.0):
    ld = bpy.data.lights.new(name, type=kind)
    ld.energy = energy
    ld.color = color
    if kind == "AREA":
        ld.size = size
    lo = bpy.data.objects.new(name, ld)
    lo.location = Vector(location)
    lo.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    bpy.context.scene.collection.objects.link(lo)
    return lo


def look_at(cam_obj, target: Vector):
    direction = target - cam_obj.location
    cam_obj.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


def render_views():
    PREVIEW_DIR.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(BLEND_PATH))
    scene = bpy.context.scene

    scene.render.engine = "BLENDER_EEVEE_NEXT"
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 720
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.exposure = 0.35

    for mat in bpy.data.materials:
        if "glass" in mat.name or "hud" in mat.name:
            if hasattr(mat, "surface_render_method"):
                mat.surface_render_method = "BLENDED"

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.36, 0.42, 0.50, 1.0)
        bg.inputs[1].default_value = 1.15

    add_light("KeySun", "SUN", (15, -18, 22), (48, 0, 38), 3.2, (1.0, 0.97, 0.92))
    add_light("FillArea", "AREA", (-14, 18, 12), (62, 0, -140), 1800.0, (0.78, 0.88, 1.0), size=16.0)
    add_light("RimArea", "AREA", (-18, -10, 6), (80, 0, -55), 1400.0, (1.0, 0.92, 0.80), size=12.0)
    add_light("BounceUnder", "AREA", (2, 0, -10), (180, 0, 0), 900.0, (0.72, 0.76, 0.82), size=20.0)

    bpy.ops.mesh.primitive_plane_add(size=80.0, location=(0.0, 0.0, -2.255))
    floor = bpy.context.active_object
    fmat = bpy.data.materials.new("TarmacFloor")
    fmat.use_nodes = True
    fbsdf = fmat.node_tree.nodes.get("Principled BSDF")
    fbsdf.inputs["Base Color"].default_value = (0.28, 0.30, 0.33, 1.0)
    fbsdf.inputs["Roughness"].default_value = 0.88
    floor.data.materials.append(fmat)

    cam_data = bpy.data.cameras.new("StudioCam")
    cam = bpy.data.objects.new("StudioCam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    views = [
        ("v3_top.png",               "ORTHO", (0.8, 0.0, 26.0),     (0.8, 0.0, 0.0),    26.5),
        ("v3_side.png",              "ORTHO", (0.8, -26.0, 0.3),    (0.8, 0.0, 0.3),    26.5),
        ("v3_front.png",             "ORTHO", (26.0, 0.0, 0.3),     (0.0, 0.0, 0.3),    19.0),
        ("v3_hero_front.png",        "PERSP", (18.5, -13.0, 4.8),   (1.2, 0.0, -0.1),   48.0),
        ("v3_hero_rear.png",         "PERSP", (-17.5, 11.0, 4.2),   (-1.5, 0.0, 0.1),   48.0),
        ("v3_cockpit_1stperson.png", "PERSP", (6.10, 0.0, 1.18),    (16.0, 0.0, 0.25),  32.0),
    ]

    for fname, ctype, loc, tgt, param in views:
        if fname == "v3_cockpit_1stperson.png":
            # Render the dedicated 1st-person cockpit blend so we verify exact stick/throttle/MFD/HUD view!
            bpy.ops.wm.open_mainfile(filepath=str(STAGE_DIR / "su47_orig_v3_cockpit.blend"))
            scene = bpy.context.scene
            scene.render.engine = "BLENDER_EEVEE_NEXT"
            scene.render.resolution_x = 1280
            scene.render.resolution_y = 720
            scene.render.image_settings.file_format = "PNG"
            scene.view_settings.view_transform = "AgX"
            scene.view_settings.exposure = 0.45
            w2 = bpy.data.worlds.new("SkyWorld")
            scene.world = w2
            w2.use_nodes = True
            bg2 = w2.node_tree.nodes.get("Background")
            if bg2:
                bg2.inputs[0].default_value = (0.42, 0.56, 0.72, 1.0)
                bg2.inputs[1].default_value = 1.4
            add_light("CpSun", "SUN", (10, -10, 20), (45, 0, 35), 3.0)
            c2d = bpy.data.cameras.new("CpCam")
            c2 = bpy.data.objects.new("CpCam", c2d)
            scene.collection.objects.link(c2)
            scene.camera = c2
            c2d.type = "PERSP"
            c2d.lens = 24.0
            c2.location = Vector((6.05, 0.0, 1.18))
            look_at(c2, Vector((16.0, 0.0, 0.05)))
            out_path = PREVIEW_DIR / fname
            scene.render.filepath = str(out_path)
            bpy.ops.render.render(write_still=True)
            print("RENDERED", out_path.name)
            continue
        cam_data.type = ctype
        if ctype == "ORTHO":
            cam_data.ortho_scale = param
        else:
            cam_data.lens = param
        cam.location = Vector(loc)
        look_at(cam, Vector(tgt))
        if fname == "v3_top.png":
            cam.rotation_euler = (0.0, 0.0, 0.0)
        out_path = PREVIEW_DIR / fname
        scene.render.filepath = str(out_path)
        bpy.ops.render.render(write_still=True)
        print("RENDERED", out_path.name)


if __name__ == "__main__":
    render_views()
