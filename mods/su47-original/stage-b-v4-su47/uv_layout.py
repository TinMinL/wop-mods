"""Shared UV atlas coordinates and mapping functions for Original Su-47 (S-37 Berkut) v4.0.

Calibrated directly to real S-37 proportions extracted from su_47 skeleton & collision contours:
  - Total length: ~22.0 m (+15.15 m drooped nose tip to -6.85 m port long tail boom, +16.05 m pitot)
  - Swan-neck nose droop (Z=-0.99 m at tip, lower chin Z=-1.25 m)
  - Flush low-slung canopy (X=11.18..7.68 m, apex Z=+1.11 m)
  - Sweeping LERX -> canards (elevon2 at X=5.11 m) -> wide BWB centerbody (Y=±3.50 m) ->
    cranked outer forward-swept wings (Y=±3.58..±8.32 m, LE +1.83..+3.32 m)
  - Prominent twin engine nacelles (Y=±0.72 m, Z=-0.07 m, nozzles ending at X=-4.72 m)
  - Wide-set asymmetric booms (Y=±2.25 m) & 17-deg canted swept twin fins (Z=+3.34 m)
"""

UV_BOXES = {
    "fuse_upper":   (0.01, 0.74, 0.49, 0.99),
    "fuse_lower":   (0.01, 0.51, 0.49, 0.73),
    "wing_l_top":   (0.51, 0.76, 0.74, 0.99),
    "wing_r_top":   (0.76, 0.76, 0.99, 0.99),
    "wing_l_bot":   (0.51, 0.51, 0.74, 0.74),
    "wing_r_bot":   (0.76, 0.51, 0.99, 0.74),
    "fin_l":        (0.01, 0.27, 0.24, 0.49),
    "fin_r":        (0.26, 0.27, 0.49, 0.49),
    "taileron_l":   (0.51, 0.39, 0.62, 0.49),
    "taileron_r":   (0.63, 0.39, 0.74, 0.49),
    "intake_l":     (0.51, 0.27, 0.62, 0.37),
    "intake_r":     (0.63, 0.27, 0.74, 0.37),
    "boom_l":       (0.76, 0.39, 0.99, 0.49),
    "boom_r":       (0.76, 0.27, 0.99, 0.37),
    "canard_l":     (0.01, 0.14, 0.12, 0.24),
    "canard_r":     (0.13, 0.14, 0.24, 0.24),
    "ventral":      (0.01, 0.01, 0.24, 0.12),
    "nozzle":       (0.26, 0.01, 0.49, 0.24),
    "gear_strut":   (0.51, 0.14, 0.63, 0.24),
    "gear_chrome":  (0.64, 0.14, 0.71, 0.24),
    "canopy_frame": (0.72, 0.14, 0.80, 0.24),
    "tire":         (0.51, 0.01, 0.63, 0.12),
    "wheel_hub":    (0.64, 0.01, 0.72, 0.12),
    "pylon":        (0.73, 0.01, 0.80, 0.12),
    "cockpit":      (0.81, 0.13, 0.99, 0.24),
    "pilot":        (0.81, 0.01, 0.99, 0.12),
}


def clamp01(t: float) -> float:
    return 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)


def map_box(box_name: str, tx: float, ty: float) -> tuple[float, float]:
    u0, v0, u1, v1 = UV_BOXES[box_name]
    pad_u = (u1 - u0) * 0.015
    pad_v = (v1 - v0) * 0.015
    u = (u0 + pad_u) + clamp01(tx) * (u1 - u0 - 2.0 * pad_u)
    v = (v0 + pad_v) + clamp01(ty) * (v1 - v0 - 2.0 * pad_v)
    return (u, v)


# True S-37 coordinate bounds (Dagor / Blender X_fwd)
FUSE_X_MIN, FUSE_X_MAX = -5.80, 15.25
FUSE_Y_MAX = 3.60
WING_Y_MIN, WING_Y_MAX = 3.00, 8.40
WING_X_MIN, WING_X_MAX = -2.20, 3.50
FIN_X_MIN, FIN_X_MAX = -5.45, -1.25
FIN_Z_MIN, FIN_Z_MAX = 0.15, 3.40
CANARD_Y_MIN, CANARD_Y_MAX = 1.75, 3.75
CANARD_X_MIN, CANARD_X_MAX = 3.70, 6.00
TAIL_Y_MIN, TAIL_Y_MAX = 2.45, 4.00
TAIL_X_MIN, TAIL_X_MAX = -6.85, -4.80
INTAKE_X_MIN, INTAKE_X_MAX = -1.50, 7.60
BOOM_L_X_MIN, BOOM_L_X_MAX = -6.95, -1.10
BOOM_R_X_MIN, BOOM_R_X_MAX = -6.30, -1.10


def uv_fuselage(x: float, y: float, z: float, nz: float) -> tuple[float, float]:
    tx = (x - FUSE_X_MIN) / (FUSE_X_MAX - FUSE_X_MIN)
    ty = 0.5 + (y / (2.0 * FUSE_Y_MAX))
    return map_box("fuse_upper" if nz >= -0.18 else "fuse_lower", tx, ty)


def uv_wing(x: float, y: float, nz: float, is_left: bool) -> tuple[float, float]:
    ay = abs(y)
    tx = (ay - WING_Y_MIN) / (WING_Y_MAX - WING_Y_MIN)
    ty = (x - WING_X_MIN) / (WING_X_MAX - WING_X_MIN)
    if is_left:
        box = "wing_l_top" if nz >= 0.0 else "wing_l_bot"
    else:
        box = "wing_r_top" if nz >= 0.0 else "wing_r_bot"
    return map_box(box, tx, ty)


def uv_fin(x: float, z: float, is_left: bool) -> tuple[float, float]:
    tx = (x - FIN_X_MIN) / (FIN_X_MAX - FIN_X_MIN)
    ty = (z - FIN_Z_MIN) / (FIN_Z_MAX - FIN_Z_MIN)
    return map_box("fin_l" if is_left else "fin_r", tx, ty)


def uv_canard(x: float, y: float, is_left: bool) -> tuple[float, float]:
    tx = (abs(y) - CANARD_Y_MIN) / (CANARD_Y_MAX - CANARD_Y_MIN)
    ty = (x - CANARD_X_MIN) / (CANARD_X_MAX - CANARD_X_MIN)
    return map_box("canard_l" if is_left else "canard_r", tx, ty)


def uv_taileron(x: float, y: float, is_left: bool) -> tuple[float, float]:
    tx = (abs(y) - TAIL_Y_MIN) / (TAIL_Y_MAX - TAIL_Y_MIN)
    ty = (x - TAIL_X_MIN) / (TAIL_X_MAX - TAIL_X_MIN)
    return map_box("taileron_l" if is_left else "taileron_r", tx, ty)


def uv_intake(x: float, z: float, is_left: bool) -> tuple[float, float]:
    tx = (x - INTAKE_X_MIN) / (INTAKE_X_MAX - INTAKE_X_MIN)
    ty = (z + 1.15) / 1.55
    return map_box("intake_l" if is_left else "intake_r", tx, ty)


def uv_boom(x: float, z: float, is_left: bool) -> tuple[float, float]:
    if is_left:
        tx = (x - BOOM_L_X_MIN) / (BOOM_L_X_MAX - BOOM_L_X_MIN)
    else:
        tx = (x - BOOM_R_X_MIN) / (BOOM_R_X_MAX - BOOM_R_X_MIN)
    ty = (z + 0.70) / 1.45
    return map_box("boom_l" if is_left else "boom_r", tx, ty)
