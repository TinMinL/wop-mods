"""Headless dag4blend export test: a textured cube exported as a WT-style LOD DAG."""
import os

import bpy

OUT = r'D:\WarThunderOffline\work\su47\blender-out'
ASSETS = r'D:\WarThunderOffline\work\su47\probe\assets'
TEX = ASSETS + r'\mod_su47_probe_wedge_c.tga'
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_homefile(use_empty=True)

# dag4blend needs one project entry before any dagormat work.
prefs = bpy.context.preferences.addons['dag4blend'].preferences
prefs.projects.clear()
proj = prefs.projects.add()
proj.name = 'su47probe'
proj.path = ASSETS
prefs.project_active = '0'
print('PROJECT_OK', [p.name for p in prefs.projects], prefs.project_active)

bpy.ops.mesh.primitive_cube_add(size=2.0)
obj = bpy.context.active_object
obj.name = 'fuse'

mat = bpy.data.materials.new('probe_mat')
mat.use_nodes = True
obj.data.materials.append(mat)

dm = mat.dagormat
dm.textures.tex0 = TEX
dm.use_shader_enum = True
dm.shader_class_enum = 'dynamic_simple'
print('MATERIAL_OK shader=', dm.shader_class, 'tex0=', dm.textures.tex0)

path = os.path.join(OUT, 'probe.lod00.dag')
bpy.ops.export_scene.dag(filepath=path)
print('EXPORT_SIZE', os.path.getsize(path))
print('MAGIC', open(path, 'rb').read(8).hex())
