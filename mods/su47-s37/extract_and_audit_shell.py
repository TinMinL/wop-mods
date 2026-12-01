"""Step 2: Unpack & decode 6 active textures from su_47.dxp.bin and audit su_47.grp / su_47_logic.grp."""
import argparse
import json
import struct
import sys
from pathlib import Path

ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline")
ACE_ASSETS = ROOT / "work/mod-manager/library/su47_ace/1.2.0/assets"
WORK_DIR = ROOT / "work/su47-soviet"
RAW_DIR = WORK_DIR / "extracted_tex/raw"
OUT_TEX = WORK_DIR / "extracted_tex"

ACTIVE_TEXTURES = {
    "su_47_gault_a*",
    "su_47_n*",
    "su_47_cockpit_body_a*",
    "su_47_cockpit_body_n*",
    "su_47_cockpit_compass_a*",
    "su_47_cockpit_sight_a*",
}


def parse_dxp2_and_decompress():
    sys.path.insert(0, str(ROOT / "tools"))
    import extract_resources  # noqa: F401 - loads work/python-libs
    import zstandard

    dxp_path = ACE_ASSETS / "su_47.dxp.bin"
    data = dxp_path.read_bytes()
    magic, ver, tex_cnt, hdr_sz = struct.unpack_from("<4sIII", data, 0)
    if magic != b"DxP2":
        raise SystemExit(f"Expected DxP2, got {magic!r}")

    # First name string starts right after the 56B (0x38) header + 16B magic/ver/cnt/hdr_sz = 0x48!
    # Also table offsets in data[16:] give exact relative offsets:
    #   name_ptrs_ofs = 16 + struct.unpack_from("<I", data, 16)[0]
    #   ddsx_hdr_ofs  = 16 + struct.unpack_from("<I", data, 32)[0]
    #   rec_tbl_ofs   = 16 + struct.unpack_from("<I", data, 48)[0]
    ddsx_hdr_ofs = 16 + struct.unpack_from("<I", data, 32)[0]
    rec_tbl_ofs = 16 + struct.unpack_from("<I", data, 48)[0]
    names = []
    pos = 0x48
    while len(names) < tex_cnt:
        end = data.index(b"\x00", pos)
        names.append(data[pos:end].decode("ascii"))
        pos = end + 1

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    dctx = zstandard.ZstdDecompressor()
    meta = {}

    for idx, full_name in enumerate(names):
        base_name = full_name.split("?", 1)[0]
        if base_name not in ACTIVE_TEXTURES:
            continue
        dd_off = ddsx_hdr_ofs + idx * 32
        dd_magic, d3dfmt, flags, w, h, levels, hq_lv, depth, bpp_pad, lq_mip, mem_sz, packed_sz = struct.unpack_from(
            "<4s4sIHHBBHHHII", data, dd_off
        )
        assert dd_magic == b"DDSx", f"Bad DDSx magic at {dd_off:#x}: {dd_magic!r}"
        rec = struct.unpack_from("<IIIIII", data, rec_tbl_ofs + idx * 24)
        payload_ofs, payload_sz = rec[3], rec[4]
        assert payload_sz == packed_sz, f"{base_name}: packed mismatch {payload_sz} vs {packed_sz}"

        comp_blob = data[payload_ofs : payload_ofs + payload_sz]
        decompressed = dctx.decompress(comp_blob, max_output_size=mem_sz + 65536)
        clean = base_name.rstrip("*")
        fmt = d3dfmt.decode("ascii")
        raw_out = RAW_DIR / f"{clean}.dxt"
        raw_out.write_bytes(decompressed)

        meta[clean] = {
            "full_name": full_name,
            "raw_name": base_name,
            "format": fmt,
            "flags": f"0x{flags:08x}",
            "width": w,
            "height": h,
            "levels": levels,
            "mem_sz": mem_sz,
            "packed_sz": packed_sz,
            "decompressed_sz": len(decompressed),
            "raw_file": str(raw_out),
        }
        print(f"Decompressed {clean}: {fmt} {w}x{h} lv={levels} packed={packed_sz} -> raw={len(decompressed)} B ({full_name})")

    (RAW_DIR / "tex_meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def parse_grp_slices(grp_path: Path):
    data = grp_path.read_bytes()
    magic = data[:4]
    h1, h2, full_sz = struct.unpack_from("<III", data, 4)
    hdr = data[16 : 16 + h2]
    t0_ofs, t0_cnt, _, _, t1_ofs, t1_cnt, _, _, _t2_ofs, _t2_cnt = struct.unpack_from("<10I", hdr, 0)
    names = [s.decode("ascii", "ignore") for s in hdr[48:t0_ofs].split(b"\x00") if s]
    # In GRP3, t1 entries are (end_offset, index, hash) and resources follow ((16 + h2 + 15)//16)*16
    ends = []
    for i in range(t1_cnt):
        val = struct.unpack_from("<III", hdr, t1_ofs + i * 12)
        if magic == b"GRP3" and val[1] == i + 1:
            ends.append(val[0])
        elif magic == b"GRP2" and i < t1_cnt - 1:
            ends.append(val[0])
    if len(ends) < len(names):
        ends.append(len(data))

    cur = ((16 + h2 + 15) // 16) * 16
    slices = {}
    for i in range(min(len(names), len(ends))):
        slices[names[i]] = data[cur : ends[i]]
        cur = ends[i]
    return slices


def parse_skeleton_tree(skel_bytes: bytes):
    """Parse GeomNodeTree binary layout: 160B per node -> worldTM + localTM + parent + child info."""
    # Wait: let's inspect exact floats inside each 160B node record:
    # From compiled su47_orig_skeleton we saw 8 + node_cnt * 160 + null-terminated names.
    # Let's check actual header of skel_bytes carefully:
    total_sz, node_cnt = struct.unpack_from("<II", skel_bytes, 0)
    # Wait: could total_sz include header or be size of node array? Let's verify:
    # At 8 + node_cnt * 160 starts names in GRP2; check if su_47_skeleton uses same 160B stride or different.
    names_raw = skel_bytes[8 + node_cnt * 160 :]
    # Fallback search if stride differs
    if not names_raw or b"fuse" not in names_raw[:256]:
        idx = skel_bytes.find(b"fuse\x00")
        if idx != -1:
            stride = (idx - 8) // node_cnt if node_cnt else 160
            names_raw = skel_bytes[idx:]
        else:
            stride = 160
    else:
        stride = 160
    bones = [s.decode("ascii", "replace") for s in names_raw.split(b"\x00") if s][:node_cnt]
    # Note: In Dagor GeomNodeTree, each node has local tm (12 floats = 48B) + world tm (12 floats = 48B)
    # Let's extract both candidate translation vectors and record parent/child indices if clear.
    nodes = []
    for i, bname in enumerate(bones):
        base = 8 + i * stride
        if base + 96 <= len(skel_bytes):
            # Inspect 16 floats / 3x4 TMatrix layouts
            f = struct.unpack_from("<24f", skel_bytes, base)
            # Local TM at offset 0..48 (col0,col1,col2,pos = f[9:12]) or World TM at offset 48..96 (f[21:24])
            # Also check offset 64..112 in case 4x4 padded (16 floats each)
            nodes.append({
                "index": i,
                "name": bname,
                "tm0_pos": [round(x, 4) for x in f[9:12]],
                "tm1_pos": [round(x, 4) for x in f[21:24]],
            })
    return {"node_cnt": node_cnt, "stride": stride, "bones": bones, "nodes": nodes}


def parse_logic_clip_and_dm(logic_bytes: bytes):
    """Extract named nodes and nearest preceding transforms/bboxes in su_47_collision."""
    import re
    names = sorted(set(m.decode("ascii") for m in re.findall(rb"(?:_Clip[A-Za-z0-9_]*|[a-zA-Z0-9_]+_dm)", logic_bytes)))
    return names


def audit_shell():
    import re
    ext_grp = ACE_ASSETS / "su_47.grp"
    logic_grp = ACE_ASSETS / "su_47_logic.grp"

    ext_slices = parse_grp_slices(ext_grp)
    logic_slices = parse_grp_slices(logic_grp)

    print("su_47.grp slices:", {k: len(v) for k, v in ext_slices.items()})
    print("su_47_logic.grp slices:", {k: len(v) for k, v in logic_slices.items()})

    ext_skel = parse_skeleton_tree(ext_slices["su_47_skeleton"])
    cp_skel = parse_skeleton_tree(ext_slices["su_47_cockpit_skeleton"])
    print(f"ext_skel: cnt={ext_skel['node_cnt']}, stride={ext_skel['stride']}, first 10={ext_skel['bones'][:10]}")
    print(f"cp_skel:  cnt={cp_skel['node_cnt']}, stride={cp_skel['stride']}, first 10={cp_skel['bones'][:10]}")

    # Extract all parameter names referenced in animtree
    at_bytes = ext_slices["su_47_animtree"]
    at_params = sorted(set(m.decode("ascii") for m in re.findall(rb"[a-zA-Z_][a-zA-Z0-9_]{2,40}", at_bytes)))
    cp_at_bytes = ext_slices["su_47_cockpit_animtree"]
    cp_at_params = sorted(set(m.decode("ascii") for m in re.findall(rb"[a-zA-Z_][a-zA-Z0-9_]{2,40}", cp_at_bytes)))

    # Extract all strings in su_47 dynmodel & su_47_logic collision
    dm_names = parse_logic_clip_and_dm(logic_grp.read_bytes())
    ext_emitters = sorted(
        set(
            m.decode("ascii")
            for m in re.findall(
                rb"(?:emtr_|flare|pylon|pbs_|bomb|rocket|gun|cannon|jet_flame|gear_|wheel_|blister|pilot|seat_|radar)[a-zA-Z0-9_]*",
                ext_grp.read_bytes(),
            )
        )
    )

    audit = {
        "ext_skeleton_cnt": ext_skel["node_cnt"],
        "ext_skeleton_stride": ext_skel["stride"],
        "ext_bones": ext_skel["bones"],
        "ext_nodes_sample": [
            n for n in ext_skel["nodes"]
            if any(k in n["name"] for k in ["gear_", "wheel_", "pilot", "blister", "pylon", "jet_", "emtr_", "flare", "seat", "bomb", "rocket"])
        ],
        "cp_skeleton_cnt": cp_skel["node_cnt"],
        "cp_skeleton_stride": cp_skel["stride"],
        "cp_bones": cp_skel["bones"],
        "ext_anim_tokens_interesting": [p for p in at_params if p.startswith(("p_", "~", "gear", "wheel", "flap", "aileron", "rudder", "elev", "airbrake", "canard", "chute", "bomb"))],
        "cp_anim_tokens_interesting": [p for p in cp_at_params if any(k in p for k in ["stick", "throttle", "pedal", "vario", "speed", "alt", "compass", "gear", "flap", "lamp", "blister", "mirror", "radar"])],
        "logic_dm_and_clip_nodes": dm_names,
        "ext_emitter_and_mount_strings": ext_emitters,
    }
    audit_path = WORK_DIR / "shell_audit.json"
    audit_path.write_text(json.dumps(audit, indent=2), encoding="utf-8")
    print(f"Wrote {audit_path}")


def decode_bc1_mip0(raw_bytes: bytes, w: int, h: int):
    import numpy as np

    bw, bh = w // 4, h // 4
    nblocks = bw * bh
    blk_bytes = np.frombuffer(raw_bytes[: nblocks * 8], dtype=np.uint8).reshape(nblocks, 8)
    c0 = blk_bytes[:, 0].astype(np.uint16) | (blk_bytes[:, 1].astype(np.uint16) << 8)
    c1 = blk_bytes[:, 2].astype(np.uint16) | (blk_bytes[:, 3].astype(np.uint16) << 8)
    bits = (
        blk_bytes[:, 4].astype(np.uint32)
        | (blk_bytes[:, 5].astype(np.uint32) << 8)
        | (blk_bytes[:, 6].astype(np.uint32) << 16)
        | (blk_bytes[:, 7].astype(np.uint32) << 24)
    )

    def rgb565_to_888(c):
        r = ((c >> 11) & 0x1F) * 255 // 31
        g = ((c >> 5) & 0x3F) * 255 // 63
        b = (c & 0x1F) * 255 // 31
        return np.stack([r, g, b], axis=-1).astype(np.uint16)

    rgb0 = rgb565_to_888(c0)
    rgb1 = rgb565_to_888(c1)
    pal = np.zeros((nblocks, 4, 4), dtype=np.uint8)
    pal[:, 0, :3] = rgb0
    pal[:, 1, :3] = rgb1
    pal[:, :, 3] = 255

    gt = (c0 > c1)[:, None]
    c2_gt = (2 * rgb0 + rgb1 + 1) // 3
    c3_gt = (rgb0 + 2 * rgb1 + 1) // 3
    c2_le = (rgb0 + rgb1) // 2
    pal[:, 2, :3] = np.where(gt, c2_gt, c2_le)
    pal[:, 3, :3] = np.where(gt, c3_gt, 0)
    pal[:, 3, 3] = np.where(c0 > c1, 255, 0)

    shifts = np.arange(0, 32, 2, dtype=np.uint32)[None, :]
    idx = (bits[:, None] >> shifts) & 0x3  # (nblocks, 16)
    pixels = pal[np.arange(nblocks)[:, None], idx]  # (nblocks, 16, 4)
    img = pixels.reshape(bh, bw, 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(h, w, 4)
    return img


def decode_bc3_mip0(raw_bytes: bytes, w: int, h: int):
    import numpy as np

    bw, bh = w // 4, h // 4
    nblocks = bw * bh
    blk_bytes = np.frombuffer(raw_bytes[: nblocks * 16], dtype=np.uint8).reshape(nblocks, 16)

    # Alpha block: bytes 0..7
    a0 = blk_bytes[:, 0].astype(np.uint16)
    a1 = blk_bytes[:, 1].astype(np.uint16)
    abits = np.zeros(nblocks, dtype=np.uint64)
    for k in range(6):
        abits |= blk_bytes[:, 2 + k].astype(np.uint64) << (8 * k)

    apal = np.zeros((nblocks, 8), dtype=np.uint8)
    apal[:, 0] = a0
    apal[:, 1] = a1
    gt = a0 > a1
    for j in range(1, 7):
        v_gt = ((7 - j) * a0 + j * a1 + 3) // 7
        if j <= 4:
            v_le = ((5 - j) * a0 + j * a1 + 2) // 5
            apal[:, 1 + j] = np.where(gt, v_gt, v_le)
        elif j == 5:
            apal[:, 6] = np.where(gt, v_gt, 0)
        else:
            apal[:, 7] = np.where(gt, v_gt, 255)

    ashifts = np.arange(0, 48, 3, dtype=np.uint64)[None, :]
    aidx = (abits[:, None] >> ashifts) & 0x7
    alpha_px = apal[np.arange(nblocks)[:, None], aidx]

    # Color block: bytes 8..15 (BC1 opaque interpolation)
    c0 = blk_bytes[:, 8].astype(np.uint16) | (blk_bytes[:, 9].astype(np.uint16) << 8)
    c1 = blk_bytes[:, 10].astype(np.uint16) | (blk_bytes[:, 11].astype(np.uint16) << 8)
    bits = (
        blk_bytes[:, 12].astype(np.uint32)
        | (blk_bytes[:, 13].astype(np.uint32) << 8)
        | (blk_bytes[:, 14].astype(np.uint32) << 16)
        | (blk_bytes[:, 15].astype(np.uint32) << 24)
    )

    def rgb565_to_888(c):
        r = ((c >> 11) & 0x1F) * 255 // 31
        g = ((c >> 5) & 0x3F) * 255 // 63
        b = (c & 0x1F) * 255 // 31
        return np.stack([r, g, b], axis=-1).astype(np.uint16)

    rgb0 = rgb565_to_888(c0)
    rgb1 = rgb565_to_888(c1)
    cpal = np.zeros((nblocks, 4, 3), dtype=np.uint8)
    cpal[:, 0] = rgb0
    cpal[:, 1] = rgb1
    cpal[:, 2] = (2 * rgb0 + rgb1 + 1) // 3
    cpal[:, 3] = (rgb0 + 2 * rgb1 + 1) // 3
    shifts = np.arange(0, 32, 2, dtype=np.uint32)[None, :]
    cidx = (bits[:, None] >> shifts) & 0x3
    rgb_px = cpal[np.arange(nblocks)[:, None], cidx]

    rgba = np.concatenate([rgb_px, alpha_px[:, :, None]], axis=-1)
    img = rgba.reshape(bh, bw, 4, 4, 4).transpose(0, 2, 1, 3, 4).reshape(h, w, 4)
    return img


def make_uv_grid_preview(img_pil, out_path: Path, full_w: int, full_h: int):
    from PIL import Image, ImageDraw, ImageFont

    pw, ph = 1024, max(512, int(1024 * full_h / full_w))
    prev = img_pil.convert("RGB").resize((pw, ph), Image.Resampling.LANCZOS)
    draw = ImageDraw.Draw(prev)
    step = 256
    for x_orig in range(0, full_w + 1, step):
        xp = int(x_orig * pw / full_w)
        draw.line([(xp, 0), (xp, ph)], fill=(0, 255, 180), width=1)
        if x_orig < full_w:
            draw.text((xp + 3, 3), str(x_orig), fill=(255, 255, 0))
    for y_orig in range(0, full_h + 1, step):
        yp = int(y_orig * ph / full_h)
        draw.line([(0, yp), (pw, yp)], fill=(0, 255, 180), width=1)
        if y_orig < full_h:
            draw.text((3, yp + 3), str(y_orig), fill=(255, 255, 0))
    prev.save(out_path)


def decode_textures():
    from PIL import Image

    meta = json.loads((RAW_DIR / "tex_meta.json").read_text(encoding="utf-8"))
    for clean, info in meta.items():
        w, h, fmt = info["width"], info["height"], info["format"]
        raw = Path(info["raw_file"]).read_bytes()
        if fmt == "DXT1":
            arr = decode_bc1_mip0(raw, w, h)
        elif fmt == "DXT5":
            arr = decode_bc3_mip0(raw, w, h)
        else:
            raise SystemExit(f"Unsupported format {fmt}")

        img = Image.fromarray(arr, mode="RGBA")
        out_png = OUT_TEX / f"{clean}.png"
        img.save(out_png)
        print(f"Decoded {clean} -> {out_png} ({w}x{h})")

        if clean in ("su_47_gault_a", "su_47_cockpit_body_a"):
            make_uv_grid_preview(img, OUT_TEX / f"uv_grid_{clean}.png", w, h)
        elif clean in ("su_47_cockpit_compass_a", "su_47_cockpit_sight_a"):
            img.save(OUT_TEX / f"preview_{clean}.png")

        if clean in ("su_47_n", "su_47_cockpit_body_n"):
            # Export R, G, B, A grayscale channels downscaled to 1024x1024 to empirically verify RAGB swizzle
            small = img.resize((1024, 1024), Image.Resampling.LANCZOS)
            r, g, b, a = small.split()
            for ch_name, ch_img in [("R", r), ("G", g), ("B", b), ("A", a)]:
                ch_img.save(OUT_TEX / f"{clean}_ch_{ch_name}.png")
            # Stats print
            import numpy as np
            print(f"  {clean} channel means (R,G,B,A):", [round(float(arr[:, :, c].mean()), 2) for c in range(4)])
            print(f"  {clean} channel min/max:", [(int(arr[:, :, c].min()), int(arr[:, :, c].max())) for c in range(4)])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["decompress", "decode"], required=True)
    args = parser.parse_args()
    if args.phase == "decompress":
        parse_dxp2_and_decompress()
        audit_shell()
    else:
        decode_textures()


if __name__ == "__main__":
    main()
