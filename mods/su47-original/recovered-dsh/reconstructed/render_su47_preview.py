"""Render orthographic previews of the Su-47 blockout for visual checks (headless)."""
import math
import os

import bpy
from mathutils import Vector

ROOT = r'D:\WarThunderOffline'
MODEL = os.path.join(ROOT, 'work', 'su47', 'model')
OUT = os.path.join(MODEL, 'preview')
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.open_mainfile(filepath=os.path.join(MODEL, 'su_47_blockout.blend'))

scene = bpy.context.scene
scene.render.engine = 'BLENDER_WORKBENCH'
scene.render.resolution_x = 900
scene.render.resolution_y = 600
scene.render.film_transparent = False

shading = scene.display.shading
shading.light = 'STUDIO'
shading.color_type = 'TEXTURE'
shading.single_color = (0.62, 0.64, 0.68)
shading.show_shadows = True
shading.show_cavity = True

# A camera and a sun so the workbench render has a view.
cam_data = bpy.data.cameras.new('preview_cam')
cam = bpy.data.objects.new('preview_cam', cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
cam_data.type = 'ORTHO'
cam_data.ortho_scale = 26.0

views = {
    'side': (Vector((0, -40, 1.5)), (math.radians(90), 0, 0)),
    'top': (Vector((0, 0, 40)), (0, 0, 0)),
    'front': (Vector((40, 0, 1.5)), (math.radians(90), 0, math.radians(90))),
    'quarter': (Vector((26, -26, 16)), (math.radians(62), 0, math.radians(45))),
}

shading.color_type = 'SINGLE'
shading.single_color = (0.70, 0.72, 0.76)
for name, (loc, rot) in views.items():
    cam.location = loc
    cam.rotation_euler = rot
    scene.render.filepath = os.path.join(OUT, f'su47_{name}.png')
    bpy.ops.render.render(write_still=True)
    print('RENDERED', name, scene.render.filepath)

# One textured pass for the paint check.
shading.color_type = 'TEXTURE'
cam.location, cam.rotation_euler = views['quarter']
scene.render.filepath = os.path.join(OUT, 'su47_quarter_tex.png')
bpy.ops.render.render(write_still=True)
print('RENDERED quarter_tex', scene.render.filepath)
