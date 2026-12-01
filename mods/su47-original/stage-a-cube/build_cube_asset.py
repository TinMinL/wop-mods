"""Stage A: Build an unmistakable asymmetric checkerboard test asset in Blender 4.5 + dag4blend.

Outputs under work/su47-original/stage-a-cube/:
  tex/su47orig_cube_c.tga          512x512 purple-and-yellow checkerboard TGA
  su47orig_cube.blend              Editable Blender source file
  export/su47orig_cube.lod00.dag   Main visual DAG (+X forward, +Y left, +Z up)
  export/su47orig_cube_dm.dag      Closed collision DAG
  preview/cube_quarter.png         Local Blender textured render for pre-flight verification
"""
import math
import os
import struct
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

STAGE_DIR = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-original\stage-a-cube")
TEX_DIR = STAGE_DIR / "tex"
EXPORT_DIR = STAGE_DIR / "export"
PREVIEW_DIR = STAGE_DIR / "preview"
TEX_PATH = TEX_DIR / "su47orig_cube_c.tga"
BLEND_PATH = STAGE_DIR / "su47orig_cube.blend"


def write_checker_tga(path: Path, size: int = 512, tiles: int = 8):
    """Write an uncompressed 24-bit top-left TGA: high-contrast purple & yellow checkerboard."""
    path.parent.mkdir(parents=True, exist_ok=True)
    cell = size // tiles
    purple = (210, 40, 210)  # BGR
    yellow = (30, 235, 250)  # BGR
    border = (20, 20, 20)    # BGR
    rows = []
    for y in range(size):
        row = bytearray()
        ty = y // cell
        by = y % cell
        for x in range(size):
            tx = x // cell
            bx = x % cell
            if bx < 2 or by < 2 or bx >= cell - 2 or by >= cell - 2:
                row.extend(border)
            elif (tx + ty) % 2 == 0:
                row.extend(yellow)
            else:
                row.extend(purple)
        rows.append(bytes(row))
    # TGA header: image type 2 (uncompressed true-color), 24 bpp, descriptor 0x20 (top-left)
    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, size, size, 24, 0x20)
    path.write_bytes(header + b"".join(rows))
    print("WROTE_TEX", path, path.stat().st_size)


def add_triplanar_uv(mesh, scale: float = 2.0):
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for poly in mesh.polygons:
        nx, ny, nz = (abs(v) for v in poly.normal)
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            if nz >= nx and nz >= ny:
                u, v = co.x / scale + 0.5, co.y / scale + 0.5
            elif nx >= ny:
                u, v = co.y / scale + 0.5, co.z / scale + 0.5
            else:
                u, v = co.x / scale + 0.5, co.z / scale + 0.5
            uv_layer.data[li].uv = (u, v)


def make_box(name: str, center, dims, mat):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    cx, cy, cz = center
    dx, dy, dz = dims
    for v in bm.verts:
        v.co = Vector((cx + v.co.x * dx, cy + v.co.y * dy, cz + v.co.z * dz))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    add_triplanar_uv(mesh, scale=2.0)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def make_nose_wedge(name: str, mat):
    """Distinctive nose pointer extending to +X so forward orientation is unmistakable."""
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new()
    # Base rectangle at x=1.5, tapering to a point at x=3.6
    v0 = bm.verts.new((1.5, -0.9, -0.6))
    v1 = bm.verts.new((1.5,  0.9, -0.6))
    v2 = bm.verts.new((1.5,  0.9,  0.6))
    v3 = bm.verts.new((1.5, -0.9,  0.6))
    tip = bm.verts.new((3.6, 0.0, 0.0))
    bm.faces.new((v0, v3, v2, v1))
    bm.faces.new((v0, v1, tip))
    bm.faces.new((v1, v2, tip))
    bm.faces.new((v2, v3, tip))
    bm.faces.new((v3, v0, tip))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    add_triplanar_uv(mesh, scale=2.0)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.data.materials.append(mat)
    return obj


def render_preview(out_png: Path):
    out_png.parent.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "TEXTURE"
    scene.render.resolution_x = 960
    scene.render.resolution_y = 640
    scene.render.image_settings.file_format = "PNG"

    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_obj = bpy.data.objects.new("PreviewCam", cam_data)
    scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    loc = Vector((7.5, -6.5, 4.2))
    target = Vector((0.5, 0.0, 0.2))
    cam_obj.location = loc
    cam_obj.rotation_euler = (target - loc).to_track_quat("-Z", "Y").to_euler()

    scene.render.filepath = str(out_png)
    bpy.ops.render.render(write_still=True)
    print("RENDERED_PREVIEW", out_png, out_png.stat().st_size)

    # Remove preview camera so it is not exported into DAG
    bpy.data.objects.remove(cam_obj, do_unlink=True)
    bpy.data.cameras.remove(cam_data, do_unlink=True)


def main():
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    write_checker_tga(TEX_PATH)

    bpy.ops.wm.read_homefile(use_empty=True)

    # Configure dag4blend project entry required for headless dagormat
    prefs = bpy.context.preferences.addons["dag4blend"].preferences
    prefs.projects.clear()
    proj = prefs.projects.add()
    proj.name = "su47orig_cube"
    proj.path = str(STAGE_DIR)
    prefs.project_active = "0"

    mat = bpy.data.materials.new("su47orig_cube_mat")
    mat.use_nodes = True
    # Wire Principled BSDF image texture for Blender Workbench preview as well
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    if bsdf:
        img = bpy.data.images.load(str(TEX_PATH), check_existing=True)
        tex_node = nt.nodes.new("ShaderNodeTexImage")
        tex_node.image = img
        nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])

    dm = mat.dagormat
    dm.textures.tex0 = str(TEX_PATH)
    dm.use_shader_enum = True
    dm.shader_class_enum = "dynamic_simple"
    print("MATERIAL_OK", dm.shader_class, dm.textures.tex0)

    # Build unmistakable asymmetric probe: cube fuselage + +X nose wedge + +Z dorsal fin + short stubs
    make_box("fuse", (0.0, 0.0, 0.0), (3.0, 2.0, 1.4), mat)
    make_nose_wedge("nose_cone", mat)
    make_box("fin_top", (-1.1, 0.0, 1.35), (0.9, 0.16, 1.3), mat)
    make_box("wing_l", (0.0, 2.2, 0.0), (1.4, 2.4, 0.18), mat)
    make_box("wing_r", (0.0, -2.2, 0.0), (1.4, 2.4, 0.18), mat)

    # Save editable .blend first
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND_PATH))
    print("SAVED_BLEND", BLEND_PATH, BLEND_PATH.stat().st_size)

    # Render local preview before exporting
    render_preview(PREVIEW_DIR / "cube_quarter.png")

    # Export visual LOD00 DAG
    lod0_path = EXPORT_DIR / "su47orig_cube.lod00.dag"
    bpy.ops.export_scene.dag(filepath=str(lod0_path))
    tris = sum(
        sum(max(0, len(p.vertices) - 2) for p in o.data.polygons)
        for o in bpy.data.objects
        if o.type == "MESH"
    )
    print("EXPORTED_LOD0", lod0_path, lod0_path.stat().st_size, "tris=", tris)

    # Build closed collision mesh for _dm.dag
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    make_box("dm_fuse", (0.2, 0.0, 0.1), (5.2, 4.6, 2.4), mat)
    dm_path = EXPORT_DIR / "su47orig_cube_dm.dag"
    bpy.ops.export_scene.dag(filepath=str(dm_path))
    print("EXPORTED_DM", dm_path, dm_path.stat().st_size)


if __name__ == "__main__":
    main()
