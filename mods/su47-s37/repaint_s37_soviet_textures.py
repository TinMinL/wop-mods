"""Step 3 (v1.0.2): Build 4K Soviet/Russian S-37 Berkut ('01') PBR TGA sources from decrypted AC7 .ubulk assets."""
import math
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

WORK_DIR = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-soviet")
EXT_DIR = WORK_DIR / "extracted_tex"
TEX_DIR = WORK_DIR / "tex"
PREV_DIR = WORK_DIR / "preview"
AC7_ZIP = Path(r"D:\WarThunderOffline\release\皇牌空战机体模型Su-47补充.zip")


def load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    candidates = (
        [r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\calibrib.ttf", r"C:\Windows\Fonts\seguisb.ttf"]
        if bold
        else [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\segoeui.ttf"]
    )
    for c in candidates:
        if Path(c).exists():
            return ImageFont.truetype(c, size=size)
    return ImageFont.load_default()


def open_ac7_ubulk(zf: zipfile.ZipFile, suffix: str) -> bytes:
    """Read raw .ubulk bytes from the decrypted AC7 Su-47 supplement archive (read-only)."""
    for info in zf.infolist():
        name = info.filename
        if not (info.flag_bits & 0x800):
            try:
                name = name.encode("cp437").decode("gbk")
            except Exception:
                pass
        if name.endswith(suffix):
            return zf.read(info)
    raise FileNotFoundError(f"Asset suffix not found in {AC7_ZIP}: {suffix}")


def decode_bc1_4k(buf: bytes, w: int = 4096, h: int = 4096) -> np.ndarray:
    """Vectorized NumPy BC1 (DXT1) mip0 decoder returning (h, w, 3) uint8 RGB."""
    bw, bh = w // 4, h // 4
    expected = bw * bh * 8
    if len(buf) < expected:
        raise ValueError(f"BC1 buffer too short: {len(buf)} < {expected}")
    raw = np.frombuffer(buf[:expected], dtype=np.uint8).reshape(bh, bw, 8)
    c0 = raw[..., 0].astype(np.uint16) | (raw[..., 1].astype(np.uint16) << 8)
    c1 = raw[..., 2].astype(np.uint16) | (raw[..., 3].astype(np.uint16) << 8)
    bits = (
        raw[..., 4].astype(np.uint32)
        | (raw[..., 5].astype(np.uint32) << 8)
        | (raw[..., 6].astype(np.uint32) << 16)
        | (raw[..., 7].astype(np.uint32) << 24)
    )

    def rgb565_to_u16(c: np.ndarray) -> np.ndarray:
        r = (c >> 11) & 31
        g = (c >> 5) & 63
        b = c & 31
        return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], axis=-1).astype(np.uint16)

    p0 = rgb565_to_u16(c0)
    p1 = rgb565_to_u16(c1)
    gt = (c0 > c1)[..., None]
    p2 = np.where(gt, (2 * p0 + p1 + 1) // 3, (p0 + p1) // 2)
    p3 = np.where(gt, (p0 + 2 * p1 + 1) // 3, 0)
    pal = np.stack([p0, p1, p2, p3], axis=-2).astype(np.uint8)  # (bh, bw, 4, 3)

    shifts = np.arange(0, 32, 2, dtype=np.uint32)
    idx = (bits[..., None] >> shifts) & 3  # (bh, bw, 16)
    by = np.arange(bh)[:, None, None]
    bx = np.arange(bw)[None, :, None]
    px = pal[by, bx, idx]
    return px.reshape(bh, bw, 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(h, w, 3)


def _decode_bc4_plane(blk8: np.ndarray, w: int = 4096, h: int = 4096) -> np.ndarray:
    bw, bh = w // 4, h // 4
    a0 = blk8[..., 0].astype(np.uint16)
    a1 = blk8[..., 1].astype(np.uint16)
    gt = a0 > a1
    pal = np.empty((bh, bw, 8), dtype=np.uint16)
    pal[..., 0] = a0
    pal[..., 1] = a1
    for i in range(1, 7):
        v6 = ((7 - i) * a0 + i * a1 + 3) // 7
        if i <= 4:
            v4 = ((5 - i) * a0 + i * a1 + 2) // 5
        elif i == 5:
            v4 = 0
        else:
            v4 = 255
        pal[..., 1 + i] = np.where(gt, v6, v4)

    idx64 = np.zeros((bh, bw), dtype=np.uint64)
    for k in range(6):
        idx64 |= blk8[..., 2 + k].astype(np.uint64) << (8 * k)
    shifts = np.arange(0, 48, 3, dtype=np.uint64)
    idx = (idx64[..., None] >> shifts) & 7
    by = np.arange(bh)[:, None, None]
    bx = np.arange(bw)[None, :, None]
    px = pal[by, bx, idx].astype(np.uint8)
    return px.reshape(bh, bw, 4, 4).transpose(0, 2, 1, 3).reshape(h, w)


def decode_bc5_4k(buf: bytes, w: int = 4096, h: int = 4096) -> tuple[np.ndarray, np.ndarray]:
    """Vectorized NumPy BC5 mip0 decoder returning (ch0_nx, ch1_ny) uint8 arrays."""
    bw, bh = w // 4, h // 4
    expected = bw * bh * 16
    if len(buf) < expected:
        raise ValueError(f"BC5 buffer too short: {len(buf)} < {expected}")
    blk16 = np.frombuffer(buf[:expected], dtype=np.uint8).reshape(bh, bw, 16)
    return _decode_bc4_plane(blk16[..., 0:8], w, h), _decode_bc4_plane(blk16[..., 8:16], w, h)


def verify_normal_and_mrec(tag: str, albedo: np.ndarray, ch0: np.ndarray, ch1: np.ndarray, mrec: np.ndarray):
    """Self-check normal axis orientation against luminance gradients & PBR channel statistics."""
    sl = (slice(1000, 3000), slice(500, 2500))
    lum = albedo[sl].mean(axis=2).astype(np.float32)
    dx = np.diff(lum, axis=1, prepend=lum[:, :1])
    dy = np.diff(lum, axis=0, prepend=lum[:1, :])
    n0 = ch0[sl].astype(np.float32) - 128.0
    n1 = ch1[sl].astype(np.float32) - 128.0
    corr_0x = float(np.corrcoef(n0.ravel(), dx.ravel())[0, 1])
    corr_0y = float(np.corrcoef(n0.ravel(), dy.ravel())[0, 1])
    corr_1x = float(np.corrcoef(n1.ravel(), dx.ravel())[0, 1])
    corr_1y = float(np.corrcoef(n1.ravel(), dy.ravel())[0, 1])

    metallic = mrec[:, :, 0]
    smooth = 255 - mrec[:, :, 1]
    print(
        f"[{tag}] Normal check: mean=({ch0.mean():.2f}, {ch1.mean():.2f}) | "
        f"ch0~(dx:{corr_0x:+.4f}, dy:{corr_0y:+.4f}) ch1~(dx:{corr_1x:+.4f}, dy:{corr_1y:+.4f}) | "
        f"Metallic std={metallic.std():.2f}, Smoothness std={smooth.std():.2f}"
    )
    assert 115.0 <= ch0.mean() <= 140.0 and 115.0 <= ch1.mean() <= 140.0, f"{tag} normal mean out of range"
    assert metallic.std() > 10.0 and smooth.std() > 10.0, f"{tag} MREC std too low"
    assert abs(corr_0x) >= abs(corr_0y) or abs(corr_1y) >= abs(corr_1x), f"{tag} unexpected axis dominance"


def make_soviet_red_star(diameter: int) -> Image.Image:
    """Create crisp supersampled Soviet VVS Red Star (red + white outline + thin outer red border)."""
    scale = 4
    S = diameter * scale
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx = cy = S / 2.0

    def star_pts(r_outer: float, r_inner: float):
        pts = []
        for k in range(10):
            ang = -math.pi / 2.0 + k * math.pi / 5.0
            r = r_outer if k % 2 == 0 else r_inner
            pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
        return pts

    r_out = S * 0.47
    r_in = r_out * 0.382
    draw.polygon(star_pts(r_out, r_in), fill=(196, 26, 28, 255))
    draw.polygon(star_pts(r_out * 0.89, r_in * 0.89), fill=(240, 240, 240, 255))
    draw.polygon(star_pts(r_out * 0.77, r_in * 0.77), fill=(198, 24, 28, 255))
    return img.resize((diameter, diameter), Image.Resampling.LANCZOS)


def make_bort_01_stamp(w: int = 240, h: int = 110) -> Image.Image:
    """Create bold Soviet military stencil-style white '01' with thin dark outline."""
    scale = 3
    img = Image.new("RGBA", (w * scale, h * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = load_font(int(88 * scale), bold=True)
    text = "01"
    bbox = draw.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (w * scale - tw) / 2 - bbox[0]
    ty = (h * scale - th) / 2 - bbox[1]
    draw.text((tx, ty), text, font=font, fill=(236, 238, 240, 255), stroke_width=4, stroke_fill=(16, 18, 22, 200))
    return img.resize((w, h), Image.Resampling.LANCZOS)


def paste_rotated(base: Image.Image, stamp: Image.Image, center_xy: tuple[int, int], angle_deg_ccw: float):
    rot = stamp.rotate(angle_deg_ccw, resample=Image.Resampling.BICUBIC, expand=True)
    x = int(round(center_xy[0] - rot.width / 2))
    y = int(round(center_xy[1] - rot.height / 2))
    base.paste(rot, (x, y), rot)


def build_exterior_textures(zf: zipfile.ZipFile):
    ac_d00 = decode_bc1_4k(open_ac7_ubulk(zf, "00/su47_00_D.ubulk"))
    ac_nx, ac_ny = decode_bc5_4k(open_ac7_ubulk(zf, "00/su47_00_N.ubulk"))
    ac_mrec = decode_bc1_4k(open_ac7_ubulk(zf, "00/su47_00_MREC.ubulk"))
    verify_normal_and_mrec("EXT", ac_d00, ac_nx, ac_ny, ac_mrec)

    # Auxiliary WT gault PNG ONLY for radome & vertical fin tip geometry masks
    src_gault = np.array(Image.open(EXT_DIR / "su_47_gault_a.png").convert("RGB"), dtype=np.uint8)
    gault_lum = src_gault.mean(axis=2)

    H, W = 4096, 4096
    yy, xx = np.mgrid[0:H, 0:W]
    out_a = ac_d00.astype(np.float32).copy()

    # Exterior mini-cockpit UV island (bottom-right) must remain untouched
    cp_ext_island = (yy >= 2020) & (yy < 3580) & (xx >= 2740) & (xx < 4096)

    # --- 1. Non-destructive Soviet S-37 charcoal RAM tone polish ---
    metallic = ac_mrec[:, :, 0]
    sat = out_a.max(axis=2) - out_a.min(axis=2)
    lum = out_a.mean(axis=2)
    dark_skin = (metallic < 120) & (~cp_ext_island) & (sat < 20.0) & (lum < 95.0)
    polished = out_a * np.array([0.76, 0.78, 0.83], dtype=np.float32)
    out_a = np.where(dark_skin[:, :, None], polished, out_a)

    # High-pass surface micro-detail from 4K AC7 albedo for dielectric radome seam blend
    ac_lum = ac_d00.mean(axis=2).astype(np.float32)
    blur = np.array(
        Image.fromarray(np.clip(ac_lum, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius=4)),
        dtype=np.float32,
    )
    hf = np.clip(ac_lum - blur, -8.0, 8.0)

    # --- 2. Matte White Dielectric Nose Radome ---
    radome_up_box = (yy >= 530) & (yy <= 855) & (xx >= 1030) & (xx <= 1255)
    radome_dn_box = (yy >= 2945) & (yy <= 3322) & (xx >= 2325) & (xx <= 2705)
    radome_mask = (radome_up_box & (gault_lum >= 56) & (gault_lum <= 95)) | (
        radome_dn_box & ((ac_lum > 110) | ((gault_lum >= 68) & (gault_lum <= 105)))
    )
    radome_white = np.stack([228.0 + hf * 0.45, 230.0 + hf * 0.45, 232.0 + hf * 0.45], axis=-1)
    out_a = np.where(radome_mask[:, :, None], radome_white, out_a)

    # Paint the light-grey nose collar directly behind the white radome matte charcoal-black
    collar_mask = (yy >= 2750) & (yy < 2945) & (xx >= 2315) & (xx <= 2715) & (ac_lum > 100.0)
    collar_black = np.stack([34.0 + hf * 0.5, 36.0 + hf * 0.5, 40.0 + hf * 0.5], axis=-1)
    out_a = np.where(collar_mask[:, :, None], collar_black, out_a)

    # --- 3. Refresh Wheel Hubs in Soviet Protective Green (#386840) ---
    for cx, cy, rad in [(3060, 115, 110), (3022, 1340, 68)]:
        in_circle = ((xx - cx) ** 2 + (yy - cy) ** 2) <= rad ** 2
        green_dom = (ac_d00[:, :, 1].astype(np.int16) > ac_d00[:, :, 0].astype(np.int16) + 8) | (
            src_gault[:, :, 1].astype(np.int16) > src_gault[:, :, 0].astype(np.int16) + 10
        )
        hub_mask = in_circle & green_dom
        green_hub = np.stack([52.0 + hf * 0.5, 102.0 + hf * 0.5, 62.0 + hf * 0.5], axis=-1)
        out_a = np.where(hub_mask[:, :, None], green_hub, out_a)

    # --- 4. Authentic Soviet S-37 '01' Stripes, Caps, Red Stars & Bort Number ---
    img_a = Image.fromarray(np.clip(out_a, 0, 255).astype(np.uint8), mode="RGB")
    draw = ImageDraw.Draw(img_a)

    # Upper & Lower Wingtip twin white bands
    draw.rectangle([28, 2075, 48, 2445], fill=(232, 234, 236))
    draw.rectangle([62, 2075, 82, 2445], fill=(232, 234, 236))
    draw.rectangle([2165, 2075, 2185, 2445], fill=(232, 234, 236))
    draw.rectangle([2198, 2075, 2218, 2445], fill=(232, 234, 236))

    draw.rectangle([1445, 1085, 1463, 1425], fill=(232, 234, 236))
    draw.rectangle([1476, 1085, 1494, 1425], fill=(232, 234, 236))
    draw.rectangle([3615, 1085, 3633, 1425], fill=(232, 234, 236))
    draw.rectangle([3646, 1085, 3664, 1425], fill=(232, 234, 236))

    # Note: keep AC7 original clean fin tips & tailboom dielectric cones intact (no custom stripe/triangle overlays)

    # Six Soviet VVS Red Stars (Upper L/R Wings, Lower L/R Wings, Outer L/R Fins)
    wing_star = make_soviet_red_star(192)
    fin_star = make_soviet_red_star(120)
    paste_rotated(img_a, wing_star, (325, 2350), 0)
    paste_rotated(img_a, wing_star, (1925, 2350), 0)
    paste_rotated(img_a, wing_star, (1860, 1215), 180)
    paste_rotated(img_a, wing_star, (3375, 1215), 180)
    paste_rotated(img_a, fin_star, (212, 1150), -90)
    paste_rotated(img_a, fin_star, (244, 1866), 90)

    # Bold White Soviet Bort '01' on Both Forward Cheeks + Ejection Warning Triangles
    bort_01 = make_bort_01_stamp(230, 108)
    paste_rotated(img_a, bort_01, (2362, 2530), 90)
    paste_rotated(img_a, bort_01, (2658, 2530), -90)
    for tx, ty in [(2362, 2915), (2658, 2915)]:
        draw.polygon([(tx, ty - 13), (tx - 12, ty + 10), (tx + 12, ty + 10)], fill=(205, 36, 36), outline=(238, 238, 238))

    # --- 5. Assemble 4K CDK Normal + PBR Map (R=Nx, G=Ny, B=Metallic, A=Smoothness) ---
    n_out = np.empty((H, W, 4), dtype=np.uint8)
    n_out[:, :, 0] = ac_nx
    n_out[:, :, 1] = ac_ny
    n_metal = ac_mrec[:, :, 0].copy()
    n_smooth = (255 - ac_mrec[:, :, 1]).copy()

    # Clamp smoothness on matte RAM black painted skin (preserve full metallic titanium exhausts & cockpit!)
    ram_matte = (n_metal < 60) & (~radome_mask) & (~cp_ext_island)
    n_smooth = np.where(ram_matte, np.minimum(n_smooth, 95), n_smooth)

    # Dielectric white radome
    n_metal = np.where(radome_mask, 10, n_metal)
    n_smooth = np.where(radome_mask, 118, n_smooth)

    # Matte charcoal-black nose collar
    n_metal = np.where(collar_mask, 22, n_metal)
    n_smooth = np.where(collar_mask, 75, n_smooth)

    n_out[:, :, 2] = n_metal
    n_out[:, :, 3] = n_smooth

    TEX_DIR.mkdir(parents=True, exist_ok=True)
    img_a.save(TEX_DIR / "su_47_gault_a.tga", format="TGA")
    Image.fromarray(n_out, mode="RGBA").save(TEX_DIR / "su_47_n.tga", format="TGA")
    print("Saved 4K AC7-derived su_47_gault_a.tga & su_47_n.tga")
    return img_a, n_out


def build_cockpit_textures(zf: zipfile.ZipFile):
    ac_cp_d = decode_bc1_4k(open_ac7_ubulk(zf, "CP/su47_CP_D.ubulk"))
    ac_cp_nx, ac_cp_ny = decode_bc5_4k(open_ac7_ubulk(zf, "CP/su47_CP_N.ubulk"))
    ac_cp_mrec = decode_bc1_4k(open_ac7_ubulk(zf, "CP/su47_CP_MREC.ubulk"))
    verify_normal_and_mrec("CP", ac_cp_d, ac_cp_nx, ac_cp_ny, ac_cp_mrec)

    cp_a = Image.fromarray(ac_cp_d, mode="RGB")

    # Verify MFD border pixel coords on decoded 4K CP_D
    is_green = (ac_cp_d[3580:4090, 0:2000, 1] > 170) & (ac_cp_d[3580:4090, 0:2000, 0] < 90)
    col_hits = np.where(is_green.sum(axis=0) > 150)[0]
    row_hits = np.where(is_green.sum(axis=1) > 150)[0] + 3580
    print(f"Cockpit MFD border cols: {col_hits[:6]}..{col_hits[-6:]}, rows: {row_hits[:4]}..{row_hits[-4:]}")

    draw = ImageDraw.Draw(cp_a)
    f_sm = load_font(16, bold=True)
    f_md = load_font(20, bold=True)

    # 3rd MFD: cols 1006..1463, rows 3609..4066 -> center (1234, 3838)
    c3x, c3y = 1234, 3838
    draw.line([(c3x - 140, c3y), (c3x + 140, c3y)], fill=(20, 220, 75), width=2)
    for dy, lbl in [(-90, "20"), (-45, "10"), (45, "-10"), (90, "-20")]:
        draw.line([(c3x - 50, c3y + dy), (c3x - 18, c3y + dy)], fill=(20, 220, 75), width=2)
        draw.line([(c3x + 18, c3y + dy), (c3x + 50, c3y + dy)], fill=(20, 220, 75), width=2)
        draw.text((c3x + 56, c3y + dy - 9), lbl, font=f_sm, fill=(20, 220, 75))
    draw.arc([c3x - 125, c3y - 125, c3x + 125, c3y + 125], 210, 330, fill=(20, 220, 75), width=2)
    draw.text((1045, 3652), "КПИ  С-37", font=f_md, fill=(20, 235, 85))
    draw.text((1045, 3992), "Т1: 680°  Т2: 682°", font=f_sm, fill=(20, 220, 75))
    draw.text((1330, 3652), "М 1.04", font=f_sm, fill=(0, 220, 230))

    # 4th MFD: cols 1494..1951, rows 3609..4066 -> center (1722, 3838), internal belly bay 4-station schematic
    c4x, c4y = 1722, 3838
    draw.text((1535, 3652), "СУВ  ОТСЕК ВВ", font=f_md, fill=(20, 235, 85))
    wpts = [
        (c4x, c4y - 75), (c4x + 28, c4y - 10), (c4x + 115, c4y - 50), (c4x + 115, c4y - 15),
        (c4x + 38, c4y + 45), (c4x + 38, c4y + 95), (c4x - 38, c4y + 95), (c4x - 38, c4y + 45),
        (c4x - 115, c4y - 15), (c4x - 115, c4y - 50), (c4x - 28, c4y - 10),
    ]
    draw.polygon(wpts, outline=(20, 220, 75), width=2)
    # 4 internal belly bay missile indicators inside fuselage bay outline
    for bx, by0, by1 in [(-18, -2, 34), (18, -2, 34), (-22, 42, 76), (22, 42, 76)]:
        draw.rectangle([c4x + bx - 5, c4y + by0, c4x + bx + 5, c4y + by1], fill=(20, 235, 85))
    draw.text((1535, 3992), "ГШ-301: 150   ЛТЦ: 96", font=f_sm, fill=(20, 235, 85))

    cp_n_out = np.empty((4096, 4096, 4), dtype=np.uint8)
    cp_n_out[:, :, 0] = ac_cp_nx
    cp_n_out[:, :, 1] = ac_cp_ny
    cp_n_out[:, :, 2] = ac_cp_mrec[:, :, 0]
    cp_n_out[:, :, 3] = 255 - ac_cp_mrec[:, :, 1]

    cp_a.save(TEX_DIR / "su_47_cockpit_body_a.tga", format="TGA")
    Image.fromarray(cp_n_out, mode="RGBA").save(TEX_DIR / "su_47_cockpit_body_n.tga", format="TGA")

    # --- Soviet Cyrillic Compass Texture (512x256) ---
    comp = Image.new("RGB", (512, 256), (26, 29, 34))
    cdraw = ImageDraw.Draw(comp)
    f_comp = load_font(16, bold=True)
    for x in range(4, 512, 6):
        h_tick = 11 if (x - 4) % 24 == 0 else 6
        cdraw.line([(x, 145 - h_tick), (x, 145)], fill=(235, 238, 240), width=1)
    labels = [
        (16, "15"), (58, "12"), (100, "В"), (142, "6"), (183, "3"), (224, "С"),
        (267, "33"), (309, "30"), (352, "З"), (395, "24"), (437, "21"), (478, "Ю"),
    ]
    for lx, ltxt in labels:
        col = (240, 90, 50) if ltxt in ("С", "Ю", "В", "З") else (238, 240, 242)
        cdraw.text((lx - 7, 114), ltxt, font=f_comp, fill=col)
    comp.save(TEX_DIR / "su_47_cockpit_compass_a.tga", format="TGA")

    # --- Clean Transparent HUD Combiner Glass (zero static reticle overlap with live ILS-31) ---
    sight_512 = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    sight_512.save(TEX_DIR / "su_47_cockpit_sight_a.tga", format="TGA")
    print("Saved 4K cockpit body_a/n, compass_a, and clean transparent sight_a")
    return cp_a, comp, sight_512


def write_previews(ext_a: Image.Image, ext_n: np.ndarray, cp_a: Image.Image, comp: Image.Image, sight: Image.Image):
    PREV_DIR.mkdir(parents=True, exist_ok=True)
    ext_a.resize((1024, 1024), Image.Resampling.LANCZOS).save(PREV_DIR / "s37_albedo_full.png")
    ext_a.crop((2150, 2150, 2850, 3420)).save(PREV_DIR / "s37_nose_01_crop.png")
    ext_a.crop((0, 350, 560, 2150)).save(PREV_DIR / "s37_fins_stars_crop.png")
    ext_a.crop((2560, 0, 4096, 2048)).resize((768, 1024), Image.Resampling.LANCZOS).save(PREV_DIR / "s37_belly_aft_crop.png")
    ext_a.crop((350, 350, 1200, 1600)).save(PREV_DIR / "s37_intake_crop.png")
    ext_a.crop((0, 1950, 2260, 2750)).resize((1130, 400)).save(PREV_DIR / "s37_upper_wings_stars.png")
    ext_a.crop((1350, 900, 3680, 1600)).resize((1165, 350)).save(PREV_DIR / "s37_lower_wings_stars.png")
    ext_a.crop((550, 1550, 1750, 2100)).save(PREV_DIR / "s37_canards_crop.png")
    ext_a.crop((650, 3050, 1850, 3560)).save(PREV_DIR / "s37_tailerons_crop.png")
    Image.fromarray(ext_n[:, :, 3], mode="L").resize((1024, 1024)).save(PREV_DIR / "s37_n_smoothness.png")
    Image.fromarray(ext_n[:, :, 2], mode="L").resize((1024, 1024)).save(PREV_DIR / "s37_n_metallic.png")
    cp_a.crop((0, 3300, 2200, 4096)).resize((1100, 398)).save(PREV_DIR / "s37_cp_mfd_hud.png")
    comp.save(PREV_DIR / "s37_cp_compass.png")
    bg = Image.new("RGB", (512, 512), (18, 28, 36))
    bg.paste(sight, (0, 0), sight)
    bg.save(PREV_DIR / "s37_cp_sight.png")
    print(f"Previews saved in {PREV_DIR}")


def main():
    if not AC7_ZIP.is_file():
        raise SystemExit(f"Missing AC7 supplement ZIP: {AC7_ZIP}")
    with zipfile.ZipFile(AC7_ZIP, "r") as zf:
        ext_a, ext_n = build_exterior_textures(zf)
        cp_a, comp, sight = build_cockpit_textures(zf)
    write_previews(ext_a, ext_n, cp_a, comp, sight)


if __name__ == "__main__":
    main()
