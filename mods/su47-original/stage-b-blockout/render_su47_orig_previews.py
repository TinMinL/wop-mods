"""Stage B: Render orthographic 4-view + textured previews of su47_orig_blockout.blend."""
import math
from pathlib import Path

import bpy
from mathutils import Vector

STAGE_DIR = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-original\stage-b-blockout")
BLEND_PATH = STAGE_DIR / "su47_orig_blockout.blend"
OUT_DIR = STAGE_DIR / "preview"
OUT_DIR.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.open_mainfile(filepath=str(BLEND_PATH))

scene = bpy.context.scene
scene.render.engine = "BLENDER_WORKBENCH"
scene.render.resolution_x = 960
scene.render.resolution_y = 640
scene.render.film_transparent = False
scene.render.image_settings.file_format = "PNG"

shading = scene.display.shading
shading.light = "STUDIO"
shading.show_shadows = True
shading.show_cavity = True

cam_data = bpy.data.cameras.new("preview_cam")
cam = bpy.data.objects.new("preview_cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
cam_data.type = "ORTHO"
cam_data.ortho_scale = 26.0

views = {
    "top": (Vector((0, 0, 40)), Vector((0, 0, 0)), "Y"),
    "side": (Vector((0, -40, 0.5)), Vector((0, 0, 0.5)), "Z"),
    "front": (Vector((40, 0, 0.5)), Vector((0, 0, 0.5)), "Z"),
    "quarter": (Vector((26, -24, 14)), Vector((0, 0, 0)), "Z"),
}


def aim(loc, target, up="Z"):
    cam.location = loc
    direction = target - loc
    if up == "Y":
        cam.rotation_euler = (0.0, 0.0, 0.0)
    else:
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()


# 1) Clay four-view pass
shading.color_type = "SINGLE"
shading.single_color = (0.72, 0.75, 0.80)
for name, (loc, tgt, up) in views.items():
    aim(loc, tgt, up)
    cam_data.ortho_scale = 20.0 if name == "front" else 26.0
    out = OUT_DIR / f"su47_orig_{name}.png"
    scene.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    print("RENDERED", name, out, out.stat().st_size)

# 2) Textured pass (quarter + top)
shading.color_type = "TEXTURE"
for name in ("quarter", "top"):
    loc, tgt, up = views[name]
    aim(loc, tgt, up)
    cam_data.ortho_scale = 26.0
    out = OUT_DIR / f"su47_orig_{name}_tex.png"
    scene.render.filepath = str(out)
    bpy.ops.render.render(write_still=True)
    print("RENDERED", f"{name}_tex", out, out.stat().st_size)
