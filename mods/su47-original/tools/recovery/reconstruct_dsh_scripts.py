import ast
import hashlib
from pathlib import Path

BASE = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-original\recovered-dsh")
FIRST = BASE / "first-writes"
OUT = BASE / "reconstructed"
OUT.mkdir(parents=True, exist_ok=True)


def must_replace(text: str, old: str, new: str, label: str, count: int = -1) -> str:
    if old not in text:
        raise RuntimeError(f"PATCH MISS [{label}]: {old[:120]!r}")
    if count == -1:
        return text.replace(old, new)
    return text.replace(old, new, count)


def norm_lf(s: str) -> str:
    return s.replace("\r\n", "\n")


def reconstruct_blender_export_test():
    # seq=1967 overwrote seq=1945 completely
    s = norm_lf((FIRST / "seq1967_blender_export_test.py").read_text(encoding="utf-8"))
    return s, ["seq=1967 (full write, supersedes seq=1945)"]


def reconstruct_make_su47_texture():
    # seq=2582 overwrote seq=2309 completely
    s = norm_lf((FIRST / "seq2582_make_su47_texture.py").read_text(encoding="utf-8"))
    log = ["seq=2582 (full write, supersedes seq=2309)"]

    # seq=2620: stars repositioned
    s = must_replace(
        s,
        "stars = [\n    star_points(560, 1180, 150, 62),\n    star_points(1490, 1180, 150, 62),\n]",
        "stars = [\n    star_points(1126, 82, 190, 78),\n    star_points(1126, 1966, 190, 78),\n]",
        "seq=2620 stars",
    )
    log.append("seq=2620: reposition wing red stars to (1126,82)/(1126,1966)")

    # seq=2709: texture brightened
    s = must_replace(s, "BASE = (72, 74, 80)", "BASE = (108, 111, 118)", "seq=2709 BASE")
    s = must_replace(s, "LINE = (52, 54, 58)", "LINE = (84, 86, 92)", "seq=2709 LINE")
    s = must_replace(s, "LIGHT = (88, 90, 96)", "LIGHT = (124, 127, 134)", "seq=2709 LIGHT")
    log.append("seq=2709: brighten base/line/light grey palette")

    # seq=4141: append 512x512 glass texture generator
    s += """

# Glass/canopy texture: dark blue-grey with a soft gradient.
GLASS = Path(r'D:\\WarThunderOffline\\work\\su47\\model\\tex\\su_47_glass.tga')
rows = []
for y in range(512):
    row = bytearray()
    for x in range(512):
        r = 34 + (y * 26) // 511
        g = 44 + (y * 30) // 511
        b = 58 + (y * 34) // 511
        if (x - 256) ** 2 + (y - 256) ** 2 > 250 ** 2:
            r, g, b = 90, 94, 100
        row += bytes((b, g, r))
    rows.append(bytes(row))
GLASS.write_bytes(struct.pack('<BBBHHBHHHHBB', 0, 0, 2, 0, 0, 0, 0, 0, 512, 512, 24, 0) + b''.join(rows))
print('WROTE', GLASS, GLASS.stat().st_size)
"""
    log.append("seq=4141: append 512x512 su_47_glass.tga generator")
    return s, log


def reconstruct_render_su47_preview():
    s = norm_lf((FIRST / "seq2145_render_su47_preview.py").read_text(encoding="utf-8"))
    log = ["seq=2145 (full write)"]

    # seq=2604
    s = must_replace(
        s,
        "shading.color_type = 'SINGLE'",
        "shading.color_type = 'TEXTURE'",
        "seq=2604 color_type",
    )
    log.append("seq=2604: shading.color_type -> TEXTURE")

    # seq=2709
    s = must_replace(
        s,
        """for name, (loc, rot) in views.items():
    cam.location = loc
    cam.rotation_euler = rot
    scene.render.filepath = os.path.join(OUT, f'su47_{name}.png')
    bpy.ops.render.render(write_still=True)
    print('RENDERED', name, scene.render.filepath)""",
        """shading.color_type = 'SINGLE'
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
print('RENDERED quarter_tex', scene.render.filepath)""",
        "seq=2709 dual render",
    )
    log.append("seq=2709: clay 4-view + textured quarter pass")
    return s, log


def reconstruct_build_su47_model_package():
    s = norm_lf((FIRST / "seq2081_build_su47_model_package.py").read_text(encoding="utf-8"))
    log = ["seq=2081 (full write)"]

    # seq=2087
    s = must_replace(
        s,
        "    for dag in SRC.glob('*.dag'):\n        shutil.copy2(dag, ASSETS / dag.name)",
        "    for dag in SRC.glob('*.dag'):\n        shutil.copy2(dag, ASSETS / dag.name)\n    if not (ASSETS / f'{NAME}_dm.dag').exists():\n        shutil.copy2(ASSETS / f'{NAME}.lod00.dag', ASSETS / f'{NAME}_dm.dag')",
        "seq=2087 dm fallback",
    )
    log.append("seq=2087: add dm.dag fallback copy")

    # seq=2103
    s = must_replace(
        s,
        "    shutil.copy2(TEXTURE, ASSETS / f'{NAME}_c.tga')",
        "    # Keep the texture basename the DAG references (the material was built from it).\n    shutil.copy2(TEXTURE, ASSETS / TEXTURE.name)",
        "seq=2103 keep tex basename",
    )
    log.append("seq=2103: preserve texture basename")

    # seq=2315
    s = must_replace(
        s,
        "TEXTURE = ROOT / 'work/su47/probe/assets/mod_su47_probe_wedge_c.tga'",
        "TEXTURE = ROOT / 'work/su47/model/tex/su_47_c.tga'",
        "seq=2315 texture path",
    )
    log.append("seq=2315: point TEXTURE to su_47_c.tga")

    # seq=2554
    s = must_replace(
        s,
        '  contents { lod { range:r=10000; } ref_skeleton:t="$1_skeleton"; all_animated:b=no; }',
        '''  contents {
    lod { range:r=70; }
    lod { range:r=200; }
    lod { range:r=550; }
    lod { range:r=3000; }
    ref_skeleton:t="$1_skeleton"; all_animated:b=no;
  }''',
        "seq=2554 4 LODs",
    )
    log.append("seq=2554: update .folder.blk to 4 LOD ranges (70/200/550/3000)")

    # seq=4157
    s = must_replace(
        s,
        "    # Keep the texture basename the DAG references (the material was built from it).\n    shutil.copy2(TEXTURE, ASSETS / TEXTURE.name)",
        "    # Copy every texture the materials reference (body + canopy glass).\n    for tga in (ROOT / 'work/su47/model/tex').glob('*.tga'):\n        shutil.copy2(tga, ASSETS / tga.name)",
        "seq=4157 copy all tga",
    )
    log.append("seq=4157: copy all *.tga textures (body + glass)")
    return s, log


def reconstruct_inspect_dag():
    s = norm_lf((FIRST / "seq3023_inspect_dag.py").read_text(encoding="utf-8"))
    log = ["seq=3023 (full write)"]

    # seq=3053 -> seq=3069 -> seq=3077
    s = must_replace(
        s,
        """            node_id, parent_id, name_len = struct.unpack_from('<HHI', data, body_start)
            name = data[body_start + 8:body_start + 8 + name_len].decode('utf8', 'replace')
            out.append((depth, node_id, parent_id, name))
            counters['nodes'] += 1
            # children of this node live in a nested chunk list right after the name
            walk(data, body_start + 8 + name_len, body_end, depth + 1, out, counters)""",
        """            counters['nodes'] += 1
            if body_end - body_start > 12:
                raw = data[body_start + 8:body_start + 40]
                name = raw.split(b'\\x00')[0].decode('latin-1', 'replace')
                out.append((depth, 0, 0, name))
            walk(data, body_start + 9, body_end, depth + 1, out, counters)""",
        "seq=3053+3069+3077 node name parsing",
    )
    log.append("seq=3053/3069/3077: node name offset body_start+8")

    # seq=3061
    s = must_replace(
        s,
        """        size, kind = struct.unpack_from('<II', data, offset)
        if size < 4 or offset + size > end:
            return
        yield kind, offset + 8, offset + size
        offset += size""",
        """        size, kind = struct.unpack_from('<II', data, offset)
        total = size + 4          # declared size excludes its own 4-byte length field
        if size < 4 or offset + total > end:
            return
        yield kind, offset + 8, offset + total
        offset += total""",
        "seq=3061 chunk framing",
    )
    log.append("seq=3061: fix DAG chunk framing total = size + 4")
    return s, log


def reconstruct_build_su47_blockout():
    s = norm_lf((FIRST / "seq2067_build_su47_blockout.py").read_text(encoding="utf-8"))
    log = ["seq=2067 (full write)"]

    # seq=2315: texture path
    s = must_replace(
        s,
        "TEXTURE = os.path.join(ROOT, 'work', 'su47', 'probe', 'assets', 'mod_su47_probe_wedge_c.tga')",
        "TEXTURE = os.path.join(ROOT, 'work', 'su47', 'model', 'tex', 'su_47_c.tga')",
        "seq=2315 TEXTURE",
    )
    log.append("seq=2315: TEXTURE -> su_47_c.tga")

    # seq=2386 (+ seq=2394 fix): replaces entire geometry block from '# Fuselage: length 22.6 m' to '# Report the bounding box'
    start = s.index("    # Fuselage: length 22.6 m")
    end = s.index("    # Report the bounding box")
    body_2386 = """    # Fuselage: length 22.6 m, nose +X. Wide flat aft deck for the twin nozzles.
    # (x, half width, centre z, half height)
    fuselage_sections = [
        (-11.30, 0.35, 0.10, 0.30),
        (-10.90, 0.90, 0.06, 0.36),
        (-9.80, 1.20, 0.04, 0.42),
        (-8.20, 1.38, 0.02, 0.48),
        (-6.20, 1.44, 0.02, 0.58),
        (-4.00, 1.40, 0.05, 0.72),
        (-1.00, 1.34, 0.10, 0.85),
        (1.50, 1.34, 0.16, 0.90),
        (3.50, 1.24, 0.22, 0.86),
        (5.50, 1.00, 0.26, 0.75),
        (7.50, 0.66, 0.24, 0.58),
        (9.50, 0.42, 0.18, 0.40),
        (10.90, 0.22, 0.12, 0.26),
        (11.30, 0.08, 0.10, 0.10),
    ]
    parts.append(loft('fuse', [ellipse_ring(*s) for s in fuselage_sections], material=mat))

    # Canopy on the spine.
    canopy_sections = []
    for x, w, z, h in ((4.0, 0.44, 1.00, 0.10), (3.2, 0.52, 1.12, 0.15),
                       (2.2, 0.52, 1.22, 0.17), (1.0, 0.46, 1.20, 0.15),
                       (0.0, 0.34, 1.08, 0.11)):
        canopy_sections.append(ellipse_ring(x, w, z, h, 12))
    parts.append(loft('blister1', canopy_sections, material=mat))

    # Forward-swept wing, chord tapering to a pointed tip.
    wing_plan = [
        (1.30, 2.10, -1.50, 0.16, 0.05),
        (2.80, 2.75, -0.75, 0.14, 0.02),
        (4.80, 3.61, 0.51, 0.11, -0.02),
        (6.80, 4.48, 2.08, 0.08, -0.06),
        (8.20, 5.10, 4.20, 0.05, -0.10),
        (8.35, 5.15, 4.55, 0.03, -0.10),
    ]
    for side, sign in (('wing_l', 1.0), ('wing_r', -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z)
                    for y, x_le, x_te, t, z in wing_plan]
        parts.append(loft(side, sections, material=mat))

    # LERX blending the wing root into the fuselage.
    lerx_plan = [(0.55, 5.40, 0.60, 0.06, 0.10),
                 (1.00, 3.60, -0.90, 0.12, 0.08),
                 (1.35, 2.40, -2.00, 0.16, 0.06)]
    for name, sign in (('lerx_l', 1.0), ('lerx_r', -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z)
                    for y, x_le, x_te, t, z in lerx_plan]
        parts.append(loft(name, sections, material=mat))

    # Larger canards, moved forward next to the cockpit.
    canard_plan = [(0.95, 6.60, 4.20, 0.18, 0.32),
                   (2.30, 6.50, 4.60, 0.15, 0.26),
                   (3.60, 6.30, 5.10, 0.10, 0.20)]
    for name, sign in (('canard_l', 1.0), ('canard_r', -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z)
                    for y, x_le, x_te, t, z in canard_plan]
        parts.append(loft(name, sections, material=mat))

    # Engine intakes under the LERX.
    for name, sign in (('intake_l', 1.0), ('intake_r', -1.0)):
        sections = []
        for x, w, z, h in ((3.40, 0.42, 0.02, 0.30), (1.20, 0.48, 0.02, 0.34),
                           (-1.20, 0.52, 0.02, 0.38)):
            sections.append(ellipse_ring(x, w, sign * 1.05, h, 10))
        parts.append(loft(name, sections, material=mat))

    # Tail booms outboard of the nozzles.
    for name, sign in (('boom_l', 1.0), ('boom_r', -1.0)):
        sections = []
        for x, w, z, h in ((-6.20, 0.22, 0.10, 0.18), (-8.00, 0.20, 0.14, 0.16),
                           (-9.60, 0.17, 0.18, 0.14), (-10.90, 0.11, 0.20, 0.09)):
            sections.append(ellipse_ring(x, w, sign * 2.05, h, 10))
        parts.append(loft(name, sections, material=mat))

    # Twin vertical fins, canted outboard.
    for name, sign in (('fin_l', 1.0), ('fin_r', -1.0)):
        fin_sections = []
        for z, chord_front, chord_back, thick in ((0.15, -6.60, -9.90, 0.13),
                                                  (1.20, -6.85, -9.75, 0.11),
                                                  (2.20, -7.30, -9.55, 0.09),
                                                  (3.00, -7.95, -9.20, 0.06)):
            y0 = sign * (1.75 + 0.10 * z)
            fin_sections.append([
                Vector((chord_front, y0, z)),
                Vector((chord_front - 0.02, y0, z + thick)),
                Vector((chord_back, y0, z + thick)),
                Vector((chord_back, y0, z)),
            ])
        parts.append(loft(name, fin_sections, material=mat))

    # Horizontal stabilisers on the booms.
    stab_plan = [(1.90, -8.20, -10.20, 0.16, 0.16),
                 (2.80, -8.45, -10.10, 0.12, 0.12),
                 (3.40, -8.70, -9.95, 0.08, 0.08)]
    for name, sign in (('elevator0', 1.0), ('elevator1', -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z)
                    for y, x_le, x_te, t, z in stab_plan]
        parts.append(loft(name, sections, material=mat))

    # Twin nozzles.
    for name, sign in (('engine1', 1.0), ('engine2', -1.0)):
        sections = []
        for x, r, z in ((-8.60, 0.50, 0.02), (-10.20, 0.48, 0.02),
                        (-11.20, 0.44, 0.02), (-11.60, 0.40, 0.02)):
            sections.append(ellipse_ring(x, r, sign * 0.85, r * 0.95, 14))
        parts.append(loft(name, sections, material=mat))

    # Landing gear (fixed down for the blockout).
    parts.append(box('gear_c', (7.40, 0.0, -0.95), (0.14, 0.14, 1.50), mat))
    parts.append(box('wheel_c', (7.40, 0.0, -1.80), (0.40, 0.12, 0.40), mat))
    for name, sign in (('gear_l', 1.0), ('gear_r', -1.0)):
        parts.append(box(name, (-1.00, sign * 1.35, -1.00), (0.16, 0.16, 1.65), mat))
        parts.append(box(('wheel_l' if sign > 0 else 'wheel_r'),
                         (-1.00, sign * 1.35, -1.90), (0.52, 0.16, 0.52), mat))

"""
    s = s[:start] + body_2386 + s[end:]
    log.append("seq=2386+2394: rewrite fuselage/canopy/wing/lerx/canards/intakes/booms/fins/stabs/nozzles/gear (supersedes seq=2175/2226/2242/2287/2345)")

    # seq=2480: slimmer nose, smaller canards & stabs
    s = must_replace(
        s,
        "        (5.50, 1.00, 0.26, 0.75),\n        (7.50, 0.66, 0.24, 0.58),\n        (9.50, 0.42, 0.18, 0.40),\n        (10.90, 0.22, 0.12, 0.26),",
        "        (5.50, 0.90, 0.26, 0.70),\n        (7.50, 0.58, 0.24, 0.52),\n        (9.50, 0.36, 0.18, 0.36),\n        (10.90, 0.18, 0.12, 0.22),",
        "seq=2480 nose",
    )
    s = must_replace(
        s,
        "    canard_plan = [(0.95, 6.60, 4.20, 0.18, 0.32),\n                   (2.30, 6.50, 4.60, 0.15, 0.26),\n                   (3.60, 6.30, 5.10, 0.10, 0.20)]",
        "    canard_plan = [(0.90, 6.40, 4.60, 0.14, 0.34),\n                   (1.60, 6.30, 4.90, 0.11, 0.30),\n                   (2.30, 6.20, 5.20, 0.08, 0.26)]",
        "seq=2480 canards",
    )
    s = must_replace(
        s,
        "    stab_plan = [(1.90, -8.20, -10.20, 0.16, 0.16),\n                 (2.80, -8.45, -10.10, 0.12, 0.12),\n                 (3.40, -8.70, -9.95, 0.08, 0.08)]",
        "    stab_plan = [(1.70, -8.30, -10.10, 0.12, 0.14),\n                 (2.40, -8.50, -10.00, 0.09, 0.11),\n                 (2.90, -8.70, -9.90, 0.06, 0.08)]",
        "seq=2480 stabs",
    )
    log.append("seq=2480: slim nose, adjust canards and stabilisers")

    # seq=2518 + seq=2532: wing/lerx/canard positions calibrated to silhouette
    s = must_replace(
        s,
        """    wing_plan = [
        (1.30, 2.10, -1.50, 0.16, 0.05),
        (2.80, 2.75, -0.75, 0.14, 0.02),
        (4.80, 3.61, 0.51, 0.11, -0.02),
        (6.80, 4.48, 2.08, 0.08, -0.06),
        (8.20, 5.10, 4.20, 0.05, -0.10),
        (8.35, 5.15, 4.55, 0.03, -0.10),
    ]""",
        """    # Planform measured off the public top-view silhouette: root leading edge at
    # roughly 52% of the fuselage length, chord 5.6 m at the root, 2.7 m at the tip.
    wing_plan = [
        (1.30, -0.60, -4.20, 0.16, 0.05),
        (2.80, 0.05, -3.45, 0.14, 0.02),
        (4.80, 0.91, -2.19, 0.11, -0.02),
        (6.80, 1.78, -0.62, 0.08, -0.06),
        (8.20, 2.40, 1.50, 0.05, -0.10),
        (8.35, 2.45, 1.85, 0.03, -0.10),
    ]""",
        "seq=2518+2532 wing_plan",
    )
    s = must_replace(
        s,
        """    canard_plan = [(0.90, 6.40, 4.60, 0.14, 0.34),
                   (1.60, 6.30, 4.90, 0.11, 0.30),
                   (2.30, 6.20, 5.20, 0.08, 0.26)]""",
        """    canard_plan = [(1.00, 3.60, 1.60, 0.14, 0.34),
                   (2.10, 3.45, 1.85, 0.11, 0.30),
                   (3.20, 3.20, 2.10, 0.08, 0.26)]""",
        "seq=2518 canards",
    )
    log.append("seq=2518+2532: move wing planform and canards to silhouette positions")

    # seq=2546: 4 LOD exports
    s = must_replace(
        s,
        """    dag_path = os.path.join(EXPORT_DIR, 'su_47.lod00.dag')
    bpy.ops.export_scene.dag(filepath=dag_path)
    print('EXPORTED', dag_path, os.path.getsize(dag_path))""",
        """    dag_path = os.path.join(EXPORT_DIR, 'su_47.lod00.dag')
    bpy.ops.export_scene.dag(filepath=dag_path)
    print('EXPORTED', dag_path, os.path.getsize(dag_path))

    # Coarse LODs: decimate the visible meshes progressively and export each level.
    for index, ratio in ((1, 0.45), (2, 0.16), (3, 0.06)):
        for obj in [o for o in bpy.data.objects if o.type == 'MESH']:
            bpy.context.view_layer.objects.active = obj
            modifier = obj.modifiers.new(name='lod', type='DECIMATE')
            modifier.ratio = ratio
            bpy.ops.object.modifier_apply(modifier=modifier.name)
        path = os.path.join(EXPORT_DIR, 'su_47.lod%02d.dag' % index)
        bpy.ops.export_scene.dag(filepath=path)
        tris = sum(sum(max(0, len(p.vertices) - 2) for p in o.data.polygons)
                   for o in bpy.data.objects if o.type == 'MESH')
        print('EXPORTED', path, os.path.getsize(path), 'tris', tris)""",
        "seq=2546 coarse LODs",
    )
    log.append("seq=2546: add progressive decimate LOD1-3 export")

    # seq=2562 + seq=2578: triplanar UVs
    s = must_replace(
        s,
        """    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    return obj""",
        """    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    add_planar_uv(mesh)
    return obj""",
        "seq=2562 loft uv",
    )
    s = must_replace(
        s,
        "def loft(name, sections, cap_start=True, cap_end=True, material=None):",
        """def add_planar_uv(mesh):
    \"\"\"Triplanar UVs: pick the projection plane from each face normal.\"\"\"
    uv_layer = mesh.uv_layers.new(name='UVMap')
    for poly in mesh.polygons:
        nx, ny, nz = (abs(v) for v in poly.normal)
        for li in poly.loop_indices:
            co = mesh.vertices[mesh.loops[li].vertex_index].co
            if nz >= nx and nz >= ny:
                u, v = co.x / 24.0 + 0.5, co.y / 18.0 + 0.5
            elif nx >= ny:
                u, v = co.y / 18.0 + 0.5, co.z / 7.0 + 0.5
            else:
                u, v = co.x / 24.0 + 0.5, co.z / 7.0 + 0.5
            uv_layer.data[li].uv = (u, v)


def loft(name, sections, cap_start=True, cap_end=True, material=None):""",
        "seq=2562+2578 triplanar uv",
        count=1,
    )
    s = must_replace(
        s,
        """    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if material is not None:
        obj.data.materials.append(material)
    return obj


def make_material():""",
        """    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if material is not None:
        obj.data.materials.append(material)
    add_planar_uv(mesh)
    return obj


def make_material():""",
        "seq=2562 box uv",
    )
    log.append("seq=2562+2578: add triplanar UV generation to loft() and box()")

    # seq=2570: moveable control surfaces
    s = must_replace(
        s,
        "    # Engine intakes under the LERX.",
        """    # Moveable surfaces (separate objects so animations can be added later).
    def wing_te(y):
        for (y0, _le0, te0, _t0, _z0), (y1, _le1, te1, _t1, _z1) in zip(wing_plan, wing_plan[1:]):
            if y0 <= y <= y1:
                return te0 + (te1 - te0) * (y - y0) / (y1 - y0)
        return wing_plan[-1][2]

    for name, sign, ys, chord in (('aileron_l', 1.0, (5.0, 6.4, 7.8), 0.50),
                                  ('aileron_r', -1.0, (5.0, 6.4, 7.8), 0.50),
                                  ('flap_l', 1.0, (2.2, 3.4, 4.6), 0.60),
                                  ('flap_r', -1.0, (2.2, 3.4, 4.6), 0.60)):
        sections = [airfoil_ring(sign * y, wing_te(y), wing_te(y) - chord, 0.05, -0.04)
                    for y in ys]
        parts.append(loft(name, sections, material=mat))

    # Rudders: the aft quarter of each vertical fin.
    for name, sign in (('rudder0', 1.0), ('rudder1', -1.0)):
        rudder_sections = []
        for z, x_front, x_back in ((0.20, -9.55, -9.95), (1.20, -9.45, -9.85),
                                   (2.20, -9.30, -9.68), (2.98, -8.88, -9.26)):
            y0 = sign * (1.75 + 0.10 * z)
            rudder_sections.append([
                Vector((x_front, y0 - 0.05, z)),
                Vector((x_front, y0 + 0.05, z)),
                Vector((x_back, y0 + 0.05, z)),
                Vector((x_back, y0 - 0.05, z)),
            ])
        parts.append(loft(name, rudder_sections, material=mat))

    # Engine intakes under the LERX.""",
        "seq=2570 control surfaces",
        count=1,
    )
    log.append("seq=2570: add separate aileron/flap/rudder objects")

    # seq=2620: fuselage deepened
    s = must_replace(
        s,
        """        (-11.30, 0.35, 0.10, 0.30),
        (-10.90, 0.90, 0.06, 0.36),
        (-9.80, 1.20, 0.04, 0.42),
        (-8.20, 1.38, 0.02, 0.48),
        (-6.20, 1.44, 0.02, 0.58),
        (-4.00, 1.40, 0.05, 0.72),
        (-1.00, 1.34, 0.10, 0.85),
        (1.50, 1.34, 0.16, 0.90),
        (3.50, 1.24, 0.22, 0.86),
        (5.50, 0.90, 0.26, 0.70),
        (7.50, 0.58, 0.24, 0.52),
        (9.50, 0.36, 0.18, 0.36),
        (10.90, 0.18, 0.12, 0.22),
        (11.30, 0.08, 0.10, 0.10),""",
        """        (-11.30, 0.35, 0.10, 0.30),
        (-10.90, 0.90, 0.06, 0.40),
        (-9.80, 1.20, 0.02, 0.55),
        (-8.20, 1.38, 0.00, 0.68),
        (-6.20, 1.44, -0.02, 0.80),
        (-4.00, 1.40, 0.00, 0.92),
        (-1.00, 1.34, 0.05, 1.00),
        (1.50, 1.34, 0.10, 1.02),
        (3.50, 1.24, 0.18, 0.95),
        (5.50, 0.90, 0.24, 0.80),
        (7.50, 0.58, 0.22, 0.60),
        (9.50, 0.36, 0.16, 0.40),
        (10.90, 0.18, 0.10, 0.24),
        (11.30, 0.08, 0.08, 0.10),""",
        "seq=2620 deepen fuselage",
    )
    log.append("seq=2620: deepen fuselage sections")

    # seq=2644: superellipse cross-section
    s = must_replace(
        s,
        """def ellipse_ring(x, half_width, z_centre, half_height, count=16):
    \"\"\"Points of a rounded cross-section in the YZ plane at a given X.\"\"\"
    pts = []
    for i in range(count):
        a = 2.0 * math.pi * i / count
        pts.append(Vector((x, half_width * math.cos(a), z_centre + half_height * math.sin(a))))
    return pts""",
        """def ellipse_ring(x, half_width, z_centre, half_height, count=16, exponent=3.0):
    \"\"\"Superellipse cross-section: boxier than an ellipse, like a fighter body.\"\"\"
    pts = []
    for i in range(count):
        a = 2.0 * math.pi * i / count
        c, s = math.cos(a), math.sin(a)
        y = half_width * math.copysign(abs(c) ** (2.0 / exponent), c)
        z = z_centre + half_height * math.copysign(abs(s) ** (2.0 / exponent), s)
        pts.append(Vector((x, y, z)))
    return pts""",
        "seq=2644 superellipse",
    )
    log.append("seq=2644: upgrade ellipse_ring to superellipse (exponent=3.0)")

    # seq=2695: spine+canopy merged
    s = must_replace(
        s,
        """    # Canopy on the spine.
    canopy_sections = []
    for x, w, z, h in ((4.0, 0.44, 1.00, 0.10), (3.2, 0.52, 1.12, 0.15),
                       (2.2, 0.52, 1.22, 0.17), (1.0, 0.46, 1.20, 0.15),
                       (0.0, 0.34, 1.08, 0.11)):
        canopy_sections.append(ellipse_ring(x, w, z, h, 12))
    parts.append(loft('blister1', canopy_sections, material=mat))""",
        """    # Canopy + dorsal spine as one continuous fairing that sinks into the fuselage.
    canopy_sections = []
    for x, w, z, h in ((4.80, 0.26, 0.98, 0.08), (3.80, 0.44, 1.02, 0.22),
                       (2.60, 0.50, 1.04, 0.30), (1.20, 0.52, 1.02, 0.32),
                       (-0.60, 0.48, 0.97, 0.28), (-2.40, 0.40, 0.90, 0.22),
                       (-4.00, 0.30, 0.82, 0.14)):
        canopy_sections.append(ellipse_ring(x, w, z, h, 14))
    parts.append(loft('blister1', canopy_sections, material=mat))""",
        "seq=2695 canopy+spine",
    )
    log.append("seq=2695: extend blister1 into canopy+dorsal spine")

    # seq=2725: remove LERX, move wing root inside body, fins & stabs closer in
    s = must_replace(
        s,
        """    # LERX blending the wing root into the fuselage.
    lerx_plan = [(0.55, 5.40, 0.60, 0.06, 0.10),
                 (1.00, 3.60, -0.90, 0.12, 0.08),
                 (1.35, 2.40, -2.00, 0.16, 0.06)]
    for name, sign in (('lerx_l', 1.0), ('lerx_r', -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z)
                    for y, x_le, x_te, t, z in lerx_plan]
        parts.append(loft(name, sections, material=mat))

""",
        "",
        "seq=2725 remove LERX",
    )
    s = must_replace(s, "        (1.30, -0.60, -4.20, 0.16, 0.05),", "        (0.95, -0.60, -4.20, 0.30, 0.15),", "seq=2725 wing root")
    s = must_replace(s, "        (2.80, 0.05, -3.45, 0.14, 0.02),", "        (2.80, 0.05, -3.45, 0.20, 0.10),", "seq=2725 wing mid1")
    s = must_replace(s, "        (4.80, 0.91, -2.19, 0.11, -0.02),", "        (4.80, 0.91, -2.19, 0.13, 0.04),", "seq=2725 wing mid2")
    s = must_replace(s, "            y0 = sign * (1.75 + 0.10 * z)", "            y0 = sign * (1.50 + 0.12 * z)", "seq=2725 fins+rudders")
    s = must_replace(
        s,
        "    stab_plan = [(1.70, -8.30, -10.10, 0.12, 0.14),\n                 (2.40, -8.50, -10.00, 0.09, 0.11),\n                 (2.90, -8.70, -9.90, 0.06, 0.08)]",
        "    stab_plan = [(1.50, -8.30, -10.10, 0.12, 0.14),\n                 (2.20, -8.50, -10.00, 0.09, 0.11),\n                 (2.75, -8.70, -9.90, 0.06, 0.08)]",
        "seq=2725 stabs",
    )
    log.append("seq=2725: remove LERX shelves, tuck wing root/fins/stabs inward")

    # seq=2741+2749 + seq=3856+3878+3892: DM collision block after LOD3 export
    s = must_replace(s, "import os\n", "import os\nfrom pathlib import Path\n", "seq=3892 Path import", count=1)
    s = must_replace(s, "ROOT = r'D:\\WarThunderOffline'", "ROOT = r'D:\\WarThunderOffline'\nROOT_WORK = Path(ROOT)", "seq=3878 ROOT_WORK", count=1)
    s = must_replace(
        s,
        "        print('EXPORTED', path, os.path.getsize(path), 'tris', tris)",
        """        print('EXPORTED', path, os.path.getsize(path), 'tris', tris)

    # Damage-model collision: one box per damage part the unit config expects,
    # so every dmPart resolves instead of being treated as a destroyed surface.
    import re as _re
    blk = (ROOT_WORK / 'Mod' / 'su47_probe' / 'native' / 'wedge.blk').read_text(encoding='utf8')
    block = blk[blk.index('"DamageParts"'):]
    block = block[:block.index('"DamageEffects"')] if '"DamageEffects"' in block else block[:8000]
    dm_names = sorted(set(_re.findall(r'"([a-z0-9_]+_dm)"', block)))

    def dm_position(name):
        if name.startswith(('mgun',)):
            return (8.6, 0.0, 0.9)
        if name.startswith(('pilot', 'armor1', 'cover')):
            return (2.4, 0.0, 1.1)
        if name.startswith(('engine', 'oil')):
            return (-1.0, 0.0, 0.2)
        if name.startswith(('elevator', 'stab', 'tail', 'fin', 'rudder')):
            side = -1.0 if name.endswith(('1_dm', 'r_dm')) else 1.0
            return (-9.0, side * 2.0, 0.3)
        if name.startswith(('wing', 'spar', 'flaperon')):
            side = -1.0 if ('_r' in name) else 1.0
            return (-2.0, side * 4.5, 0.1)
        if name.startswith('gear'):
            return (-1.0, 1.35 if name.endswith('l_dm') else -1.35, -1.2)
        if name.startswith('tank'):
            return (0.0, 0.8, 0.2)
        return (0.0, 0.0, 0.1)

    for obj in [o for o in bpy.data.objects if o.type == 'MESH']:
        bpy.data.objects.remove(obj, do_unlink=True)
    for name in dm_names:
        pos = dm_position(name)
        box(name, pos, (0.9, 0.9, 0.5), mat)
    dm_path = os.path.join(EXPORT_DIR, 'su_47_dm.dag')
    bpy.ops.export_scene.dag(filepath=dm_path)
    print('EXPORTED', dm_path, os.path.getsize(dm_path), 'parts', len(dm_names))""",
        "seq=2741+2749+3856 DM generator",
        count=1,
    )
    log.append("seq=2741/2749/3856/3878/3892: add 43-part named DM collision export after LODs")

    # seq=2846: rect_ring + side intake ducts
    s = must_replace(
        s,
        "def loft(name, sections",
        """def rect_ring(x, y0, y1, z0, z1, count=8):
    \"\"\"Rounded rectangle ring in the YZ plane (used for the intake ducts).\"\"\"
    cy, cz = (y0 + y1) / 2.0, (z0 + z1) / 2.0
    hy, hz = (y1 - y0) / 2.0, (z1 - z0) / 2.0
    pts = []
    for i in range(count):
        a = 2.0 * math.pi * i / count
        c, s_ = math.cos(a), math.sin(a)
        y = cy + hy * math.copysign(abs(c) ** 0.45, c)
        z = cz + hz * math.copysign(abs(s_) ** 0.45, s_)
        pts.append(Vector((x, y, z)))
    return pts


def loft(name, sections""",
        "seq=2846 rect_ring",
        count=1,
    )
    s = must_replace(
        s,
        """    # Engine intakes under the LERX.
    for name, sign in (('intake_l', 1.0), ('intake_r', -1.0)):
        sections = []
        for x, w, z, h in ((3.40, 0.42, 0.02, 0.30), (1.20, 0.48, 0.02, 0.34),
                           (-1.20, 0.52, 0.02, 0.38)):
            sections.append(ellipse_ring(x, w, sign * 1.05, h, 10))
        parts.append(loft(name, sections, material=mat))""",
        """    # Side intake ducts under the LERX: visible lips blending into the body.
    for name, sign in (('intake_l', 1.0), ('intake_r', -1.0)):
        sections = []
        for x, y0, y1, z0, z1 in ((3.55, 0.80, 1.42, -0.40, 0.22),
                                  (2.60, 0.86, 1.44, -0.44, 0.20),
                                  (1.20, 0.94, 1.46, -0.48, 0.16),
                                  (0.10, 1.00, 1.48, -0.50, 0.12)):
            sections.append(rect_ring(x, sign * y0, sign * y1, z0, z1))
        parts.append(loft(name, sections, material=mat))""",
        "seq=2846 intakes",
        count=1,
    )
    log.append("seq=2846: add rect_ring and rebuild side intake ducts")

    # seq=2958: detail pass (thinner wing root & fins, pitot, antennas)
    s = must_replace(s, "        (0.95, -0.60, -4.20, 0.30, 0.15),", "        (0.95, -0.60, -4.20, 0.24, 0.15),", "seq=2958 wing root")
    s = must_replace(s, "for z, chord_front, chord_back, thick in ((0.15, -6.60, -9.90, 0.13),", "for z, chord_front, chord_back, thick in ((0.15, -6.60, -9.90, 0.11),", "seq=2958 fin1")
    s = must_replace(s, "(1.20, -6.85, -9.75, 0.11),", "(1.20, -6.85, -9.75, 0.09),", "seq=2958 fin2")
    s = must_replace(
        s,
        "    # Moveable surfaces (separate objects so animations can be added later).",
        """    # Nose pitot probe and spine antennas.
    pitot_sections = []
    for x, r in ((11.30, 0.045), (11.90, 0.035), (12.45, 0.02)):
        pitot_sections.append(ellipse_ring(x, r, 0.10, r, 8))
    parts.append(loft('pitot', pitot_sections, material=mat))
    for name, sign in (('antenna_l', 1.0), ('antenna_r', -1.0)):
        parts.append(box(name, (-3.20, sign * 0.30, 1.02), (0.5, 0.03, 0.22), mat))

    # Moveable surfaces (separate objects so animations can be added later).""",
        "seq=2958 pitot+antennas",
        count=1,
    )
    log.append("seq=2958: add pitot & spine antennas, thin wing root & fins")

    # seq=3652 + seq=3666: Catmull-Clark level 1 subdivision + control surface overlap
    s = must_replace(
        s,
        "    # Report the bounding box",
        """    # Smooth the lofted surfaces with one Catmull-Clark level (boxes stay crisp).
    smooth_skip = ('gear_', 'wheel_', 'antenna_', 'pitot', 'aileron_', 'flap_', 'rudder', 'elevator')
    for obj in [o for o in bpy.data.objects if o.type == 'MESH']:
        if any(obj.name.startswith(pre) for pre in smooth_skip):
            continue
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new(name='smooth', type='SUBSURF')
        mod.levels = 1
        mod.render_levels = 1
        bpy.ops.object.modifier_apply(modifier=mod.name)

    # Report the bounding box""",
        "seq=3652+3666 subsurf",
        count=1,
    )
    s = must_replace(
        s,
        "sections = [airfoil_ring(sign * y, wing_te(y), wing_te(y) - chord, 0.05, -0.04)",
        "sections = [airfoil_ring(sign * y, wing_te(y) + 0.06, wing_te(y) + 0.06 - chord, 0.05, -0.04)",
        "seq=3666 control overlap",
    )
    log.append("seq=3652+3666: add level-1 Catmull-Clark smoothing & 0.06m control surface overlap")

    # seq=4010 + seq=4018 + seq=4034 + seq=4080 + seq=4102: pilot1 mesh, ventral fins, wing pylons
    s = must_replace(
        s,
        "    # Smooth the lofted surfaces with one Catmull-Clark level (boxes stay crisp).",
        """    # Pilot attach node: a tiny mesh so the exporter writes it as a real node.
    parts.append(box('pilot1', (2.60, 0.0, 1.10), (0.06, 0.06, 0.06), mat))

    # Ventral fins and wing pylons for silhouette detail.
    for name, sign in (('ventral_l', 1.0), ('ventral_r', -1.0)):
        sections = []
        for z, x_le, x_te in ((-0.95, -7.20, -9.30), (-0.62, -7.60, -9.10), (-0.30, -8.10, -8.90)):
            y0 = sign * 1.05
            sections.append([
                Vector((x_le, y0, z)),
                Vector((x_le, y0, z + 0.06)),
                Vector((x_te, y0, z + 0.06)),
                Vector((x_te, y0, z)),
            ])
        parts.append(loft(name, sections, material=mat))
    for name, x, y in (('pylon1', -1.4, 3.4), ('pylon2', -1.4, -3.4),
                       ('pylon3', -0.9, 5.4), ('pylon4', -0.9, -5.4)):
        parts.append(box(name, (x, y, -0.12), (1.20, 0.16, 0.30), mat))

    # Smooth the lofted surfaces with one Catmull-Clark level (boxes stay crisp).""",
        "seq=4010-4102 pilot+ventral+pylons",
        count=1,
    )
    log.append("seq=4010/4018/4034/4080/4102: add pilot1 mesh, ventral fins, wing pylons")

    # seq=4149 + seq=4197: glass material, canopy_glass, fillets, blunter radome, CD nozzle
    s = must_replace(
        s,
        "def build():",
        """def make_glass_material():
    mat = bpy.data.materials.new('su47_glass')
    mat.use_nodes = True
    dm = mat.dagormat
    dm.textures.tex0 = os.path.join(ROOT, 'work', 'su47', 'model', 'tex', 'su_47_glass.tga')
    dm.use_shader_enum = True
    dm.shader_class_enum = 'dynamic_simple'
    return mat


def build():""",
        "seq=4149 make_glass_material",
        count=1,
    )
    s = must_replace(
        s,
        "    mat = make_material()\n    parts = []",
        "    mat = make_material()\n    glass = make_glass_material()\n    parts = []",
        "seq=4149 glass var",
        count=1,
    )
    s = must_replace(
        s,
        """        (9.50, 0.36, 0.16, 0.40),
        (10.90, 0.18, 0.10, 0.24),
        (11.30, 0.08, 0.08, 0.10),
    ]""",
        """        (9.50, 0.44, 0.16, 0.46),
        (10.60, 0.34, 0.12, 0.34),
        (11.20, 0.22, 0.10, 0.22),
        (11.60, 0.10, 0.09, 0.11),
    ]""",
        "seq=4197 blunter radome",
        count=1,
    )
    s = must_replace(
        s,
        """    for x, w, z, h in ((4.80, 0.26, 0.98, 0.08), (3.80, 0.44, 1.02, 0.22),
                       (2.60, 0.50, 1.04, 0.30), (1.20, 0.52, 1.02, 0.32),
                       (-0.60, 0.48, 0.97, 0.28), (-2.40, 0.40, 0.90, 0.22),
                       (-4.00, 0.30, 0.82, 0.14)):
        canopy_sections.append(ellipse_ring(x, w, z, h, 14))
    parts.append(loft('blister1', canopy_sections, material=mat))""",
        """    for x, w, z, h in ((4.80, 0.24, 0.95, 0.06), (3.80, 0.40, 0.99, 0.14),
                       (2.60, 0.46, 1.01, 0.20), (1.20, 0.48, 0.99, 0.22),
                       (-0.60, 0.44, 0.94, 0.19), (-2.40, 0.36, 0.88, 0.15),
                       (-4.00, 0.28, 0.80, 0.10)):
        canopy_sections.append(ellipse_ring(x, w, z, h, 14))
    parts.append(loft('blister1', canopy_sections, material=mat))
    glass_sections = []
    for x, w, z, h in ((4.10, 0.30, 1.05, 0.16), (3.30, 0.38, 1.12, 0.22),
                       (2.30, 0.40, 1.16, 0.24), (1.30, 0.36, 1.12, 0.20),
                       (0.50, 0.28, 1.04, 0.14)):
        glass_sections.append(ellipse_ring(x, w, z, h, 14))
    parts.append(loft('canopy_glass', glass_sections, material=glass))""",
        "seq=4149 canopy_glass",
        count=1,
    )
    s = must_replace(
        s,
        "    # Larger canards, moved forward next to the cockpit.",
        """    # Wing-root fillets so the wing does not meet the body at a hard edge.
    fillet_plan = [(0.85, -0.60, -4.20, 0.24, 0.10),
                   (1.20, -0.50, -3.90, 0.30, 0.08),
                   (1.60, -0.35, -3.40, 0.26, 0.06)]
    for name, sign in (('fillet_l', 1.0), ('fillet_r', -1.0)):
        sections = [airfoil_ring(sign * y, x_le, x_te, t, z)
                    for y, x_le, x_te, t, z in fillet_plan]
        parts.append(loft(name, sections, material=mat))

    # Larger canards, moved forward next to the cockpit.""",
        "seq=4149 fillets",
        count=1,
    )
    s = must_replace(
        s,
        """        for x, r, z in ((-8.60, 0.50, 0.02), (-10.20, 0.48, 0.02),
                        (-11.20, 0.44, 0.02), (-11.60, 0.40, 0.02)):""",
        """        for x, r, z in ((-8.60, 0.52, 0.02), (-10.10, 0.46, 0.02),
                        (-10.90, 0.40, 0.02), (-11.45, 0.47, 0.02)):""",
        "seq=4149 CD nozzle",
        count=1,
    )
    log.append("seq=4149+4197: add glass material & canopy_glass, wing-root fillets, blunter radome, CD nozzles")

    return s, log


def main():
    targets = {
        "blender_export_test.py": reconstruct_blender_export_test,
        "build_su47_blockout.py": reconstruct_build_su47_blockout,
        "build_su47_model_package.py": reconstruct_build_su47_model_package,
        "make_su47_texture.py": reconstruct_make_su47_texture,
        "render_su47_preview.py": reconstruct_render_su47_preview,
        "inspect_dag.py": reconstruct_inspect_dag,
    }
    manifest_lines = [
        "# DSH 原会话脚本恢复清单",
        "",
        "来源：`%USERPROFILE%/.dsh/sessions/--D-WarThunderOffline--/session-f1ba49f7-afd2-424f-b679-ebdf4f107ef5/session.v4.jsonl.zstd`",
        "说明：仅纯文本重放 `write`/`edit`/补丁链，未执行历史部署或复制命令。路径仍保留原 0.9.0 外层 `D:\\WarThunderOffline` 约定，后续适配 2.61.0.11 时将在新工程脚本中单独参数化。",
        "",
    ]

    for fname, fn in targets.items():
        code, log = fn()
        # Syntax check
        ast.parse(code, filename=fname)
        out_path = OUT / fname
        out_path.write_text(code, encoding="utf-8", newline="\n")
        sha = hashlib.sha256(code.encode("utf-8")).hexdigest()[:12]
        print(f"OK {fname}: {len(code.splitlines())} lines, {len(code)} bytes, sha256={sha}")
        manifest_lines.append(f"## `{fname}`")
        manifest_lines.append(f"- 行数：{len(code.splitlines())}，字节：{len(code)}，SHA-256 前 12 位：`{sha}`，语法校验：`ast.parse` 通过")
        for item in log:
            manifest_lines.append(f"  - {item}")
        manifest_lines.append("")

    manifest_path = BASE / "RECOVERY_MANIFEST.md"
    manifest_path.write_text("\n".join(manifest_lines), encoding="utf-8")
    print(f"\nWrote manifest: {manifest_path}")


if __name__ == "__main__":
    main()
