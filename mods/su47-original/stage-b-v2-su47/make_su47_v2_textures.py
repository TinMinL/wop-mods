"""Generate 4096x4096 PBR textures for Original Su-47 (S-37 Berkut) v2.1 (Studio-Polished).

Outputs:
  - tex/su47_orig_c.tga : 4096x4096 RGBA Albedo (iconic S-37 "01" stealth satin charcoal + white radome/stripes + red stars)
  - tex/su47_orig_n.tga : 4096x4096 RGBA CDK Pre-Swizzle PBR Normal/Material map matching sample_i_185_m_82a_n.tif:
        R = Normal X (neutral 128)
        G = Normal Y (neutral 128)
        B = Metallic (0 = painted/composite, 220..255 = bare titanium/chrome)
        A = Smoothness/Gloss (48 = matte rubber, 114 = satin RAM stealth paint, 175 = gloss markings, 200 = titanium, 245 = chrome)
"""
import math
import struct
import sys
import time
from pathlib import Path
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import uv_layout as uv

STAGE_DIR = Path(__file__).parent
TEX_DIR = STAGE_DIR / "tex"
SIZE = 4096


def write_tga_rgba(path: Path, rgba_u8: np.ndarray):
    h, w, c = rgba_u8.shape
    assert c == 4
    bgra = np.empty((h, w, 4), dtype=np.uint8)
    bgra[:, :, 0] = rgba_u8[:, :, 2]
    bgra[:, :, 1] = rgba_u8[:, :, 1]
    bgra[:, :, 2] = rgba_u8[:, :, 0]
    bgra[:, :, 3] = rgba_u8[:, :, 3]
    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, w, h, 32, 8)
    with open(path, "wb") as f:
        f.write(header)
        f.write(bgra.tobytes())


def box_px(box_name: str):
    u0, v0, u1, v1 = uv.UV_BOXES[box_name]
    return int(round(u0 * SIZE)), int(round(v0 * SIZE)), int(round(u1 * SIZE)), int(round(v1 * SIZE))


def uv_to_px(u: float, v: float):
    return int(round(u * (SIZE - 1))), int(round(v * (SIZE - 1)))


def fill_rect(arr, x0, y0, x1, y1, val):
    x0, x1 = max(0, min(x0, x1)), min(SIZE, max(x0, x1))
    y0, y1 = max(0, min(y0, y1)), min(SIZE, max(y0, y1))
    if x1 > x0 and y1 > y0:
        arr[y0:y1, x0:x1] = val


def draw_aerospace_panels(alb, hgt, x0, y0, x1, y1, x_fracs, y_fracs, rng,
                          tone_var=4, seam_w=2, seam_depth=-0.22, rivets=True):
    """Draw realistic non-uniform aerospace bulkhead panels with subtle seams and fine micro-rivets."""
    xs = [int(round(x0 + f * (x1 - x0))) for f in x_fracs]
    ys = [int(round(y0 + f * (y1 - y0))) for f in y_fracs]
    for ix in range(len(xs) - 1):
        for iy in range(len(ys) - 1):
            delta = int(rng.integers(-tone_var, tone_var + 1))
            if delta != 0:
                sub = alb[ys[iy]:ys[iy + 1], xs[ix]:xs[ix + 1], :3].astype(np.int16)
                alb[ys[iy]:ys[iy + 1], xs[ix]:xs[ix + 1], :3] = np.clip(sub + delta, 0, 255).astype(np.uint8)

    half = max(1, seam_w // 2)
    for x in xs[1:-1]:
        ax0, ax1 = max(x0, x - half), min(x1, x + half)
        alb[y0:y1, ax0:ax1, :3] = (alb[y0:y1, ax0:ax1, :3].astype(np.float32) * 0.80).astype(np.uint8)
        hgt[y0:y1, ax0:ax1] += seam_depth
        if rivets:
            for ry in range(y0 + 16, y1 - 12, 28):
                for ox in (-half - 4, half + 4):
                    rx = x + ox
                    if x0 + 2 <= rx < x1 - 2:
                        hgt[ry:ry + 2, rx:rx + 2] -= 0.08

    for y in ys[1:-1]:
        ay0, ay1 = max(y0, y - half), min(y1, y + half)
        alb[ay0:ay1, x0:x1, :3] = (alb[ay0:ay1, x0:x1, :3].astype(np.float32) * 0.80).astype(np.uint8)
        hgt[ay0:ay1, x0:x1] += seam_depth
        if rivets:
            for rx in range(x0 + 16, x1 - 12, 28):
                for oy in (-half - 4, half + 4):
                    ry = y + oy
                    if y0 + 2 <= ry < y1 - 2:
                        hgt[ry:ry + 2, rx:rx + 2] -= 0.08


def draw_star(alb, smooth, cx, cy, r_outer, angle_deg=0.0):
    pad = int(r_outer * 1.35) + 4
    x0, x1 = max(0, cx - pad), min(SIZE, cx + pad)
    y0, y1 = max(0, cy - pad), min(SIZE, cy + pad)
    if x1 <= x0 or y1 <= y0:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1]
    dx = (xx - cx).astype(np.float32)
    dy = (yy - cy).astype(np.float32)
    ang = np.arctan2(dy, dx) - math.radians(angle_deg)
    rad = np.hypot(dx, dy)

    sector = ((ang % (2.0 * math.pi / 5.0)) - (math.pi / 5.0))
    r_inner_ratio = 0.38196601
    c36, s36 = math.cos(math.pi / 5.0), math.sin(math.pi / 5.0)
    a_sec = np.abs(sector)
    x1p, y1p = 1.0, 0.0
    x2p, y2p = r_inner_ratio * c36, r_inner_ratio * s36
    denom = (y2p - y1p) * np.cos(a_sec) - (x2p - x1p) * np.sin(a_sec)
    r_unit = np.abs((x1p * y2p - y1p * x2p) / np.where(np.abs(denom) < 1e-6, 1e-6, denom))

    m_outer = rad <= (r_outer * 1.17 * r_unit)
    m_white = rad <= (r_outer * 1.09 * r_unit)
    m_red = rad <= (r_outer * 0.92 * r_unit)

    sub = alb[y0:y1, x0:x1]
    sub[m_outer] = (178, 28, 30, 255)
    sub[m_white] = (232, 236, 240, 255)
    sub[m_red] = (196, 32, 36, 255)
    smooth[y0:y1, x0:x1][m_outer] = 158


def draw_digit_01(alb, smooth, cx, cy, h_px=64, flip_x=False, flip_y=False):
    """Draw bold Russian Bort '01' stencil with clean outline and correct left/right orientation."""
    w = int(h_px * 0.54)
    t = max(4, int(h_px * 0.16))
    gap = int(h_px * 0.22)
    rects = [
        # "0"
        (-w - gap // 2, -h_px // 2, -gap // 2, -h_px // 2 + t),
        (-w - gap // 2, h_px // 2 - t, -gap // 2, h_px // 2),
        (-w - gap // 2, -h_px // 2, -w - gap // 2 + t, h_px // 2),
        (-gap // 2 - t, -h_px // 2, -gap // 2, h_px // 2),
        # "1"
        (gap // 2 + w // 2 - t // 2, -h_px // 2, gap // 2 + w // 2 + t // 2 + 1, h_px // 2),
        (gap // 2 + w // 6, h_px // 2 - t, gap // 2 + w // 2 + t // 2 + 1, h_px // 2),
        (gap // 2 + w // 6, -h_px // 2, gap // 2 + w - w // 6, -h_px // 2 + t),
    ]
    def xf(r):
        rx0, ry0, rx1, ry1 = r
        if flip_x:
            rx0, rx1 = -rx1, -rx0
        if flip_y:
            ry0, ry1 = -ry1, -ry0
        return rx0, ry0, rx1, ry1

    for r in rects:
        rx0, ry0, rx1, ry1 = xf(r)
        fill_rect(alb, cx + rx0 - 3, cy + ry0 - 3, cx + rx1 + 3, cy + ry1 + 3, (18, 22, 26, 255))
    for r in rects:
        rx0, ry0, rx1, ry1 = xf(r)
        fill_rect(alb, cx + rx0, cy + ry0, cx + rx1, cy + ry1, (228, 232, 238, 255))
        fill_rect(smooth, cx + rx0, cy + ry0, cx + rx1, cy + ry1, 155)


def build_textures():
    t0 = time.time()
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(47038)

    # Rich satin stealth charcoal-slate base (#20252E)
    alb = np.zeros((SIZE, SIZE, 4), dtype=np.uint8)
    alb[:, :, 0] = 33
    alb[:, :, 1] = 38
    alb[:, :, 2] = 46
    alb[:, :, 3] = 255

    grain = rng.integers(-3, 4, size=(SIZE, SIZE), dtype=np.int16)
    for c in range(3):
        alb[:, :, c] = np.clip(alb[:, :, c].astype(np.int16) + grain, 0, 255).astype(np.uint8)

    hgt = np.zeros((SIZE, SIZE), dtype=np.float32)
    metal = np.full((SIZE, SIZE), 14, dtype=np.uint8)    # satin RAM composite skin
    smooth = np.full((SIZE, SIZE), 116, dtype=np.uint8)  # authentic satin aircraft finish (not plastic tile!)

    # =========================================================================
    # 1. FUSELAGE UPPER + LOWER (non-uniform realistic aircraft fuselage bulkheads!)
    # =========================================================================
    fuse_x_f = [0.0, 0.08, 0.16, 0.25, 0.34, 0.44, 0.55, 0.65, 0.74, 0.81, 0.865, 0.93, 1.0]
    fuse_y_f = [0.0, 0.14, 0.28, 0.40, 0.50, 0.60, 0.72, 0.86, 1.0]

    for bname, base_col in [
        ("fuse_upper", (33, 38, 46)),
        ("fuse_lower", (39, 44, 53)),
    ]:
        x0, y0, x1, y1 = box_px(bname)
        fill_rect(alb, x0, y0, x1, y1, (*base_col, 255))
        draw_aerospace_panels(alb, hgt, x0, y0, x1, y1, fuse_x_f, fuse_y_f, rng, tone_var=4, seam_w=2, seam_depth=-0.20)

        # Crisp white-grey dielectric radome (X >= +8.65 m)
        rad_u, _ = uv.map_box(bname, (8.65 - uv.FUSE_X_MIN) / (uv.FUSE_X_MAX - uv.FUSE_X_MIN), 0.5)
        rx = int(round(rad_u * SIZE))
        fill_rect(alb, rx, y0, x1, y1, (226, 230, 236, 255))
        fill_rect(metal, rx, y0, x1, y1, 5)
        fill_rect(smooth, rx, y0, x1, y1, 168)
        fill_rect(alb, rx - 3, y0, rx + 3, y1, (22, 24, 28, 255))
        hgt[y0:y1, rx - 3:rx + 3] -= 0.55
        # Fine radome lightning-arrester strips
        for fy in (0.30, 0.44, 0.56, 0.70):
            ly = int(y0 + fy * (y1 - y0))
            fill_rect(alb, rx + 14, ly - 1, x1 - 12, ly + 1, (178, 184, 192, 255))
            hgt[ly - 1:ly + 2, rx + 14:x1 - 12] += 0.18

    fx0, fy0, fx1, fy1 = box_px("fuse_upper")
    fmid = (fy0 + fy1) // 2

    # Matte black anti-glare panel forward of windscreen
    ag_x0 = int(round(uv.map_box("fuse_upper", (6.30 - uv.FUSE_X_MIN) / (uv.FUSE_X_MAX - uv.FUSE_X_MIN), 0.5)[0] * SIZE))
    ag_x1 = int(round(uv.map_box("fuse_upper", (8.60 - uv.FUSE_X_MIN) / (uv.FUSE_X_MAX - uv.FUSE_X_MIN), 0.5)[0] * SIZE))
    fill_rect(alb, ag_x0, fmid - 70, ag_x1, fmid + 70, (20, 23, 28, 255))
    fill_rect(smooth, ag_x0, fmid - 70, ag_x1, fmid + 70, 58)

    # Dorsal speedbrake recessed seam line
    ab_x0 = int(round(uv.map_box("fuse_upper", (-1.60 - uv.FUSE_X_MIN) / (uv.FUSE_X_MAX - uv.FUSE_X_MIN), 0.5)[0] * SIZE))
    ab_x1 = int(round(uv.map_box("fuse_upper", (1.40 - uv.FUSE_X_MIN) / (uv.FUSE_X_MAX - uv.FUSE_X_MIN), 0.5)[0] * SIZE))
    for w_off in (-104, 104):
        fill_rect(alb, ab_x0, fmid + w_off - 2, ab_x1, fmid + w_off + 2, (16, 18, 22, 255))
        hgt[fmid + w_off - 2:fmid + w_off + 2, ab_x0:ab_x1] -= 0.45
    for xx in (ab_x0, ab_x1):
        fill_rect(alb, xx - 2, fmid - 104, xx + 2, fmid + 104, (16, 18, 22, 255))
        hgt[fmid - 104:fmid + 104, xx - 2:xx + 2] -= 0.45

    # Starboard GSh-30-1 titanium gun vent plate & gas louvers
    g_x0 = int(round(uv.map_box("fuse_upper", (3.4 - uv.FUSE_X_MIN) / (uv.FUSE_X_MAX - uv.FUSE_X_MIN), 0.34)[0] * SIZE))
    g_x1 = int(round(uv.map_box("fuse_upper", (5.5 - uv.FUSE_X_MIN) / (uv.FUSE_X_MAX - uv.FUSE_X_MIN), 0.34)[0] * SIZE))
    g_y = int(round(uv.map_box("fuse_upper", 0.5, 0.34)[1] * SIZE))
    fill_rect(alb, g_x0, g_y - 22, g_x1, g_y + 22, (88, 94, 102, 255))
    fill_rect(metal, g_x0, g_y - 22, g_x1, g_y + 22, 200)
    fill_rect(smooth, g_x0, g_y - 22, g_x1, g_y + 22, 170)
    for gx in range(g_x0 + 14, g_x1 - 12, 18):
        fill_rect(alb, gx, g_y - 12, gx + 6, g_y + 12, (18, 20, 24, 255))
        hgt[g_y - 12:g_y + 12, gx:gx + 6] -= 0.55

    # Bort "01" on BOTH sides — port side flipped horizontally AND vertically so BOTH flanks read "01" upright!
    bort_u, _ = uv.map_box("fuse_upper", (6.55 - uv.FUSE_X_MIN) / (uv.FUSE_X_MAX - uv.FUSE_X_MIN), 0.5)
    bort_x = int(round(bort_u * SIZE))
    # Starboard flank (-Y, below fmid in UV): viewer looks from -Y -> +X is right, +Y(top) is up -> flip_x=False, flip_y=False
    draw_digit_01(alb, smooth, bort_x, fmid - 142, h_px=62, flip_x=False, flip_y=False)
    # Port flank (+Y, above fmid in UV): viewer looks from +Y -> +X is LEFT, +Z(top) is toward fmid (DOWN in UV!) -> flip_x=True, flip_y=True!
    draw_digit_01(alb, smooth, bort_x, fmid + 142, h_px=62, flip_x=True, flip_y=True)

    # Ventral internal weapons bay doors (fuse_lower)
    lx0, ly0, lx1, ly1 = box_px("fuse_lower")
    lmid = (ly0 + ly1) // 2
    wb_x0 = int(round(uv.map_box("fuse_lower", (-3.8 - uv.FUSE_X_MIN) / (uv.FUSE_X_MAX - uv.FUSE_X_MIN), 0.5)[0] * SIZE))
    wb_x1 = int(round(uv.map_box("fuse_lower", (2.4 - uv.FUSE_X_MIN) / (uv.FUSE_X_MAX - uv.FUSE_X_MIN), 0.5)[0] * SIZE))
    fill_rect(alb, wb_x0, lmid - 115, wb_x1, lmid + 115, (44, 50, 59, 255))
    for wy in (lmid - 115, lmid, lmid + 115):
        fill_rect(alb, wb_x0, wy - 3, wb_x1, wy + 3, (15, 17, 21, 255))
        hgt[wy - 3:wy + 3, wb_x0:wb_x1] -= 0.55
    for wx in (wb_x0, wb_x1):
        fill_rect(alb, wx - 3, lmid - 115, wx + 3, lmid + 115, (15, 17, 21, 255))
        hgt[lmid - 115:lmid + 115, wx - 3:wx + 3] -= 0.55

    # =========================================================================
    # 2. FORWARD-SWEPT MAIN WINGS (subtle composite panels + S-37 white tips + red stars)
    # =========================================================================
    wing_x_f = [0.0, 0.14, 0.30, 0.48, 0.65, 0.80, 0.90, 1.0]
    wing_y_f = [0.0, 0.22, 0.48, 0.72, 0.88, 1.0]
    for bname, is_top in [
        ("wing_l_top", True), ("wing_r_top", True),
        ("wing_l_bot", False), ("wing_r_bot", False),
    ]:
        wx0, wy0, wx1, wy1 = box_px(bname)
        base = (32, 37, 45) if is_top else (42, 48, 57)
        fill_rect(alb, wx0, wy0, wx1, wy1, (*base, 255))
        draw_aerospace_panels(alb, hgt, wx0, wy0, wx1, wy1, wing_x_f, wing_y_f, rng,
                              tone_var=4, seam_w=2, seam_depth=-0.18, rivets=False)

        # Iconic S-37 white wingtip & double stripe trim
        wt_x0 = int(wx0 + 0.85 * (wx1 - wx0))
        fill_rect(alb, wt_x0, wy0, wx1, wy1, (226, 230, 236, 255))
        fill_rect(smooth, wt_x0, wy0, wx1, wy1, 165)
        ws_x0 = int(wx0 + 0.785 * (wx1 - wx0))
        ws_x1 = int(wx0 + 0.815 * (wx1 - wx0))
        fill_rect(alb, ws_x0, wy0, ws_x1, wy1, (222, 226, 232, 255))
        fill_rect(smooth, ws_x0, wy0, ws_x1, wy1, 162)

        # Subtle darker composite root band
        wr_x1 = int(wx0 + 0.16 * (wx1 - wx0))
        fill_rect(alb, wx0, wy0, wr_x1, wy1, (28, 32, 39, 255))

        # Crisp Russian Air Force Red Star at outboard mid-wing (clear of pylon at Y=4.55 m!)
        su, sv = uv.map_box(bname, 0.59, 0.68)
        sx, sy = uv_to_px(su, sv)
        draw_star(alb, smooth, sx, sy, r_outer=88, angle_deg=90.0)

    # =========================================================================
    # 3. OUTWARD-CANTED TWIN VERTICAL FINS & RUDDERS
    # =========================================================================
    fin_x_f = [0.0, 0.22, 0.50, 0.76, 1.0]
    fin_y_f = [0.0, 0.25, 0.55, 0.82, 1.0]
    for bname in ("fin_l", "fin_r"):
        fx0, fy0, fx1, fy1 = box_px(bname)
        fill_rect(alb, fx0, fy0, fx1, fy1, (32, 37, 45, 255))
        draw_aerospace_panels(alb, hgt, fx0, fy0, fx1, fy1, fin_x_f, fin_y_f, rng,
                              tone_var=4, seam_w=2, seam_depth=-0.18, rivets=False)
        cap_y = int(fy0 + ((3.15 - uv.FIN_Z_MIN) / (uv.FIN_Z_MAX - uv.FIN_Z_MIN)) * (fy1 - fy0))
        fill_rect(alb, fx0, cap_y, fx1, fy1, (226, 230, 236, 255))
        fill_rect(smooth, fx0, cap_y, fx1, fy1, 165)
        fill_rect(alb, fx0, cap_y - 30, fx1, cap_y - 14, (222, 226, 232, 255))
        su, sv = uv.map_box(
            bname,
            (-7.75 - uv.FIN_X_MIN) / (uv.FIN_X_MAX - uv.FIN_X_MIN),
            (1.82 - uv.FIN_Z_MIN) / (uv.FIN_Z_MAX - uv.FIN_Z_MIN),
        )
        sx, sy = uv_to_px(su, sv)
        draw_star(alb, smooth, sx, sy, r_outer=84, angle_deg=90.0)

    # =========================================================================
    # 4. CANARDS, TAILERONS, VENTRALS, INTAKES, ASYMMETRIC TAIL BOOMS
    # =========================================================================
    for bname in ("canard_l", "canard_r", "taileron_l", "taileron_r", "ventral", "boom_l", "boom_r"):
        bx0, by0, bx1, by1 = box_px(bname)
        fill_rect(alb, bx0, by0, bx1, by1, (34, 39, 47, 255))
        draw_aerospace_panels(alb, hgt, bx0, by0, bx1, by1,
                              [0.0, 0.25, 0.55, 0.80, 1.0], [0.0, 0.35, 0.70, 1.0],
                              rng, tone_var=4, seam_w=2, seam_depth=-0.18, rivets=False)

    # Port long radar tail sting dielectric tip
    bl0, bly0, bl1, bly1 = box_px("boom_l")
    bl_cap = int(round(uv.map_box("boom_l", (-10.35 - uv.BOOM_L_X_MIN) / (uv.BOOM_L_X_MAX - uv.BOOM_L_X_MIN), 0.5)[0] * SIZE))
    fill_rect(alb, bl0, bly0, bl_cap, bly1, (220, 224, 230, 255))
    fill_rect(smooth, bl0, bly0, bl_cap, bly1, 162)

    # Semi-circular intakes: metallic lip + crisp thin red warning stripe + auxiliary louvers
    for bname in ("intake_l", "intake_r"):
        ix0, iy0, ix1, iy1 = box_px(bname)
        fill_rect(alb, ix0, iy0, ix1, iy1, (31, 36, 44, 255))
        draw_aerospace_panels(alb, hgt, ix0, iy0, ix1, iy1,
                              [0.0, 0.22, 0.48, 0.72, 1.0], [0.0, 0.33, 0.67, 1.0],
                              rng, tone_var=3, seam_w=2, seam_depth=-0.18, rivets=False)
        fill_rect(alb, ix1 - 18, iy0, ix1, iy1, (124, 132, 142, 255))
        fill_rect(metal, ix1 - 18, iy0, ix1, iy1, 195)
        fill_rect(smooth, ix1 - 18, iy0, ix1, iy1, 180)
        # Sleeker red intake danger stripe (subtle & sharp, not thick clown band!)
        fill_rect(alb, ix1 - 58, iy0 + 36, ix1 - 50, iy1 - 36, (192, 34, 34, 255))
        mid_y = (iy0 + iy1) // 2
        for lx in range(ix1 - 140, ix1 - 80, 15):
            fill_rect(alb, lx, mid_y - 30, lx + 6, mid_y + 30, (14, 16, 20, 255))
            hgt[mid_y - 30:mid_y + 30, lx:lx + 6] -= 0.50

    # =========================================================================
    # 5. ENGINE SHROUDS & CONVERGENT-DIVERGENT TITANIUM NOZZLES
    # =========================================================================
    nx0, ny0, nx1, ny1 = box_px("nozzle")
    nw, nh = nx1 - nx0, ny1 - ny0
    xx = np.linspace(0.0, 1.0, nw, dtype=np.float32)
    r_col = np.interp(xx, [0.0, 0.08, 0.22, 0.45, 0.68, 0.85, 1.0], [32, 58, 102, 146, 134, 152, 138])
    g_col = np.interp(xx, [0.0, 0.08, 0.22, 0.45, 0.68, 0.85, 1.0], [30, 56, 108, 134, 130, 156, 144])
    b_col = np.interp(xx, [0.0, 0.08, 0.22, 0.45, 0.68, 0.85, 1.0], [36, 74, 136, 122, 142, 166, 154])
    alb[ny0:ny1, nx0:nx1, 0] = r_col[None, :].astype(np.uint8)
    alb[ny0:ny1, nx0:nx1, 1] = g_col[None, :].astype(np.uint8)
    alb[ny0:ny1, nx0:nx1, 2] = b_col[None, :].astype(np.uint8)
    fill_rect(metal, nx0, ny0, nx1, ny1, 232)
    fill_rect(smooth, nx0, ny0, nx1, ny1, 198)
    petal_ys = np.linspace(ny0, ny1, 17).astype(int)
    for py in petal_ys:
        ay0, ay1 = max(ny0, py - 3), min(ny1, py + 3)
        alb[ay0:ay1, nx0:nx1, :3] = (alb[ay0:ay1, nx0:nx1, :3].astype(np.float32) * 0.52).astype(np.uint8)
        hgt[ay0:ay1, nx0:nx1] -= 0.85
    for fx in (0.12, 0.42, 0.72):
        ax = int(nx0 + fx * nw)
        fill_rect(alb, ax - 3, ny0, ax + 3, ny1, (44, 46, 52, 255))
        hgt[ny0:ny1, ax - 3:ax + 3] -= 0.70

    # =========================================================================
    # 6. GEAR STRUTS, CHROME OLEO, TIRES, WHEEL HUBS, CANOPY FRAME, COCKPIT, PILOT
    # =========================================================================
    # Gear struts & inner bay door surface (Russian aircraft blue-grey, NO heavy grid lines!)
    gx0, gy0, gx1, gy1 = box_px("gear_strut")
    fill_rect(alb, gx0, gy0, gx1, gy1, (132, 146, 158, 255))
    fill_rect(metal, gx0, gy0, gx1, gy1, 45)
    fill_rect(smooth, gx0, gy0, gx1, gy1, 140)
    # Dark outer door skin on top 40% of gear_strut UV box (for outer face of open doors!)
    gmid = int(gy0 + 0.60 * (gy1 - gy0))
    fill_rect(alb, gx0, gmid, gx1, gy1, (36, 41, 49, 255))
    fill_rect(metal, gx0, gmid, gx1, gy1, 16)
    fill_rect(smooth, gx0, gmid, gx1, gy1, 118)

    cx0, cy0, cx1, cy1 = box_px("gear_chrome")
    fill_rect(alb, cx0, cy0, cx1, cy1, (228, 234, 240, 255))
    fill_rect(metal, cx0, cy0, cx1, cy1, 250)
    fill_rect(smooth, cx0, cy0, cx1, cy1, 246)

    kx0, ky0, kx1, ky1 = box_px("canopy_frame")
    fill_rect(alb, kx0, ky0, kx1, ky1, (26, 30, 36, 255))
    fill_rect(metal, kx0, ky0, kx1, ky1, 55)
    fill_rect(smooth, kx0, ky0, kx1, ky1, 155)

    tx0, ty0, tx1, ty1 = box_px("tire")
    fill_rect(alb, tx0, ty0, tx1, ty1, (32, 34, 38, 255))
    fill_rect(metal, tx0, ty0, tx1, ty1, 0)
    fill_rect(smooth, tx0, ty0, tx1, ty1, 46)
    for gy in range(ty0 + 24, ty1 - 24, 34):
        fill_rect(alb, tx0, gy - 3, tx1, gy + 3, (22, 24, 27, 255))
        hgt[gy - 3:gy + 3, tx0:tx1] -= 0.55

    hx0, hy0, hx1, hy1 = box_px("wheel_hub")
    fill_rect(alb, hx0, hy0, hx1, hy1, (50, 98, 60, 255))
    fill_rect(metal, hx0, hy0, hx1, hy1, 35)
    fill_rect(smooth, hx0, hy0, hx1, hy1, 135)

    px0, py0, px1, py1 = box_px("pylon")
    fill_rect(alb, px0, py0, px1, py1, (44, 50, 58, 255))
    fill_rect(metal, px0, py0, px1, py1, 50)
    fill_rect(smooth, px0, py0, px1, py1, 130)

    ix0, iy0, ix1, iy1 = box_px("cockpit")
    fill_rect(alb, ix0, iy0, ix1, iy1, (64, 94, 108, 255))
    fill_rect(metal, ix0, iy0, ix1, iy1, 20)
    fill_rect(smooth, ix0, iy0, ix1, iy1, 95)
    imid = (iy0 + iy1) // 2
    fill_rect(alb, ix0, imid, ix1, iy1, (34, 38, 44, 255))
    for mfx in (ix0 + 40, ix0 + 180):
        fill_rect(alb, mfx, iy0 + 40, mfx + 100, iy0 + 140, (16, 22, 20, 255))
        fill_rect(alb, mfx + 10, iy0 + 50, mfx + 90, iy0 + 130, (24, 112, 58, 255))
        fill_rect(smooth, mfx + 10, iy0 + 50, mfx + 90, iy0 + 130, 220)

    pl0, ply0, pl1, ply1 = box_px("pilot")
    plmid_y = (ply0 + ply1) // 2
    plmid_x = (pl0 + pl1) // 2
    fill_rect(alb, pl0, ply0, pl1, plmid_y, (72, 82, 74, 255))
    fill_rect(smooth, pl0, ply0, pl1, plmid_y, 70)
    fill_rect(alb, pl0, plmid_y, plmid_x, ply1, (228, 232, 238, 255))
    fill_rect(smooth, pl0, plmid_y, plmid_x, ply1, 210)
    fill_rect(alb, plmid_x, plmid_y, pl1, ply1, (18, 22, 30, 255))
    fill_rect(metal, plmid_x, plmid_y, pl1, ply1, 140)
    fill_rect(smooth, plmid_x, plmid_y, pl1, ply1, 240)

    # =========================================================================
    # 7. SOBEL NORMAL MAP (refined crisp strength = 0.28)
    # =========================================================================
    hp = np.pad(hgt, 1, mode="edge")
    gx = (
        (hp[:-2, 2:] + 2.0 * hp[1:-1, 2:] + hp[2:, 2:])
        - (hp[:-2, :-2] + 2.0 * hp[1:-1, :-2] + hp[2:, :-2])
    )
    gy = (
        (hp[2:, :-2] + 2.0 * hp[2:, 1:-1] + hp[2:, 2:])
        - (hp[:-2, :-2] + 2.0 * hp[:-2, 1:-1] + hp[:-2, 2:])
    )
    strength = 0.28
    nx_f = -gx * strength
    ny_f = -gy * strength
    nz_f = np.ones_like(nx_f)
    inv_len = 1.0 / np.sqrt(nx_f * nx_f + ny_f * ny_f + nz_f * nz_f)
    nx_u8 = np.clip((nx_f * inv_len * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)
    ny_u8 = np.clip((ny_f * inv_len * 0.5 + 0.5) * 255.0, 0, 255).astype(np.uint8)

    nmap = np.empty((SIZE, SIZE, 4), dtype=np.uint8)
    nmap[:, :, 0] = nx_u8
    nmap[:, :, 1] = ny_u8
    nmap[:, :, 2] = metal
    nmap[:, :, 3] = smooth

    c_path = TEX_DIR / "su47_orig_c.tga"
    n_path = TEX_DIR / "su47_orig_n.tga"
    write_tga_rgba(c_path, alb)
    write_tga_rgba(n_path, nmap)
    print(f"WROTE v2.1 {c_path.name} & {n_path.name} in {time.time() - t0:.2f}s")


if __name__ == "__main__":
    build_textures()
