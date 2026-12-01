"""Shared UV atlas coordinates and mapping functions for Original Su-47 (S-37 Berkut) v3.0.

Elongated, slimmed S-37 / Su-47 proportions matching true airframe:
  - Total length: ~22.6 m (+12.0 m nose tip to -11.0 m port radar boom)
  - Wide open gap between forward canards (X=2.9..5.75 m) and forward-swept wing LE (X=+0.55..+2.85 m)
  - Sleek raked canopy (X=3.70..8.10 m) and swan-neck drooped nose (Z=-0.30 m at tip)
  - Lower-profile 17 deg outward-canted twin vertical fins (Z=0.26..2.92 m)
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


# Elongated v3 world coordinate ranges
FUSE_X_MIN, FUSE_X_MAX = -9.20, 12.10
FUSE_Y_MAX = 2.15
WING_Y_MIN, WING_Y_MAX = 1.45, 8.40
WING_X_MIN, WING_X_MAX = -5.00, 3.10
FIN_X_MIN, FIN_X_MAX = -9.20, -4.50
FIN_Z_MIN, FIN_Z_MAX = 0.25, 3.05
CANARD_Y_MIN, CANARD_Y_MAX = 1.15, 3.60
CANARD_X_MIN, CANARD_X_MAX = 2.90, 5.95
TAIL_Y_MIN, TAIL_Y_MAX = 1.50, 3.55
TAIL_X_MIN, TAIL_X_MAX = -9.20, -6.70
INTAKE_X_MIN, INTAKE_X_MAX = -2.80, 4.60
BOOM_L_X_MIN, BOOM_L_X_MAX = -11.10, -4.50
BOOM_R_X_MIN, BOOM_R_X_MAX = -9.30, -4.50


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
    ty = (z + 1.05) / 1.45
    return map_box("intake_l" if is_left else "intake_r", tx, ty)


def uv_boom(x: float, z: float, is_left: bool) -> tuple[float, float]:
    if is_left:
        tx = (x - BOOM_L_X_MIN) / (BOOM_L_X_MAX - BOOM_L_X_MIN)
    else:
        tx = (x - BOOM_R_X_MIN) / (BOOM_R_X_MAX - BOOM_R_X_MIN)
    ty = (z + 0.70) / 1.40
    return map_box("boom_l" if is_left else "boom_r", tx, ty)
