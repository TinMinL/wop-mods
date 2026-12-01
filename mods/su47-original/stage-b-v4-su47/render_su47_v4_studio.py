"""Render 7 studio views of v4.0 exterior + canopy closeup + 1st-person cockpit via Blender EEVEE Next."""
import math
from pathlib import Path
import bpy
from mathutils import Vector

STAGE_DIR = Path(__file__).parent
BLEND_PATH = STAGE_DIR / "su47_orig_v4.blend"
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
    scene.view_settings.exposure = 0.38

    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.36, 0.42, 0.50, 1.0)
        bg.inputs[1].default_value = 1.15

    add_light("KeySun", "SUN", (18, -18, 22), (48, 0, 38), 3.4, (1.0, 0.97, 0.92))
    add_light("FillArea", "AREA", (-14, 18, 12), (62, 0, -140), 1900.0, (0.78, 0.88, 1.0), size=16.0)
    add_light("RimArea", "AREA", (-18, -10, 6), (80, 0, -55), 1600.0, (1.0, 0.92, 0.80), size=12.0)
    add_light("RearFill", "AREA", (-12, 0, 1.0), (-90, 0, 0), 900.0, (0.95, 0.96, 1.0), size=10.0)
    add_light("BounceUnder", "AREA", (4, 0, -10), (180, 0, 0), 950.0, (0.72, 0.76, 0.82), size=20.0)

    bpy.ops.mesh.primitive_plane_add(size=80.0, location=(4.0, 0.0, -2.985))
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
        ("v4_top.png",               "ORTHO", (4.5, 0.0, 26.0),     (4.5, 0.0, 0.0),    25.5),
        ("v4_side.png",              "ORTHO", (4.5, -26.0, 0.2),    (4.5, 0.0, 0.2),    25.5),
        ("v4_front.png",             "ORTHO", (26.0, 0.0, 0.2),     (0.0, 0.0, 0.2),    19.0),
        ("v4_hero_front.png",        "PERSP", (22.0, -13.0, 4.2),   (4.2, 0.0, -0.3),   48.0),
        ("v4_hero_rear.png",         "PERSP", (-11.0, 6.2, 1.9),    (-2.2, 0.0, 0.0),   42.0),
        ("v4_canopy_closeup.png",    "PERSP", (12.2, -3.5, 1.45),   (9.6, 0.0, 0.45),   50.0),
        ("v4_cockpit_1stperson.png", "PERSP", (9.92, 0.0, 0.85),    (14.5, 0.0, -0.65), 24.0),
    ]

    for fname, ctype, loc, tgt, param in views:
        if fname == "v4_cockpit_1stperson.png":
            bpy.ops.wm.open_mainfile(filepath=str(STAGE_DIR / "su47_orig_v4_cockpit.blend"))
            scene = bpy.context.scene
            scene.render.engine = "BLENDER_EEVEE_NEXT"
            scene.render.resolution_x = 1280
            scene.render.resolution_y = 720
            scene.render.image_settings.file_format = "PNG"
            scene.view_settings.view_transform = "AgX"
            scene.view_settings.exposure = 0.48
            w2 = bpy.data.worlds.new("SkyWorld")
            scene.world = w2
            w2.use_nodes = True
            bg2 = w2.node_tree.nodes.get("Background")
            if bg2:
                bg2.inputs[0].default_value = (0.42, 0.56, 0.72, 1.0)
                bg2.inputs[1].default_value = 1.4
            add_light("CpSun", "SUN", (12, -10, 20), (45, 0, 35), 3.2)
            add_light("CpFill", "AREA", (9.6, 0.0, 1.0), (0, 0, 0), 35.0, (0.95, 0.98, 1.0), size=1.0)
            c2d = bpy.data.cameras.new("CpCam")
            c2 = bpy.data.objects.new("CpCam", c2d)
            scene.collection.objects.link(c2)
            scene.camera = c2
            c2d.type = "PERSP"
            c2d.lens = param
            c2.location = Vector(loc)
            look_at(c2, Vector(tgt))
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
        if fname == "v4_top.png":
            cam.rotation_euler = (0.0, 0.0, 0.0)
        out_path = PREVIEW_DIR / fname
        scene.render.filepath = str(out_path)
        bpy.ops.render.render(write_still=True)
        print("RENDERED", out_path.name)


if __name__ == "__main__":
    render_views()
