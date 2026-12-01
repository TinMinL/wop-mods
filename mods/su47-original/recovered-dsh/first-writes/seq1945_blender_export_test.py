"""Headless dag4blend export test: a textured cube exported as a WT-style LOD DAG."""
import os
import sys

import bpy

OUT = r'D:\WarThunderOffline\work\su47\blender-out'
TEX = r'D:\WarThunderOffline\work\su47\probe\assets\mod_su47_probe_wedge_c.tga'
os.makedirs(OUT, exist_ok=True)

bpy.ops.wm.read_homefile(use_empty=True)
bpy.ops.mesh.primitive_cube_add(size=2.0)
obj = bpy.context.active_object
obj.name = 'fuse'

mat = bpy.data.materials.new('probe_mat')
mat.use_nodes = True
obj.data.materials.append(mat)

# Dagor material: dynamic shader + one diffuse texture slot (tex0).
dm = mat.dagormat
dm.use_shader_enum = True
dm.shader_class_enum = 'dynamic_simple'
tex = dm.textures.add()
tex.name = 'tex0'
tex.filepath = TEX
print('MATERIAL_OK shader=', dm.shader_class, 'textures=', [t.name for t in dm.textures])

path = os.path.join(OUT, 'probe.lod00.dag')
bpy.ops.export_scene.dag(filepath=path)
print('EXPORT_SIZE', os.path.getsize(path))
print('MAGIC', open(path, 'rb').read(8).hex())
