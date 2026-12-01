"""Shared UV atlas coordinates and mapping functions for Original Su-47 (S-37 Berkut) v2.0.

Both `build_su47_v2_model.py` (3D geometry & UV assignment) and `make_su47_v2_textures.py`
(4096x4096 albedo `_c` and PBR `_n` normal/metallic/smoothness synthesis) import this module
so every panel line, radome seam, bort number, red star, wingtip stripe, and metallic nozzle
mask aligns to the exact pixel with zero overlap.

UV convention: u in [0, 1] left->right, v in [0, 1] bottom->top (Blender standard).
"""

# (u0, v0, u1, v1) bounding boxes in normalized [0, 1] UV space
UV_BOXES = {
    # Top-left quadrant: Main Fuselage + LERX (split cleanly into upper/side and lower belly)
    "fuse_upper":   (0.01, 0.74, 0.49, 0.99),  # X: -8.6 -> +11.4, Y: -2.4 -> +2.4 (projected top/side)
    "fuse_lower":   (0.01, 0.51, 0.49, 0.73),  # X: -8.6 -> +11.4, Y: -2.4 -> +2.4 (lower hull + bay)

    # Top-right quadrant: Forward-Swept Main Wings (4 clean islands: L/R x Top/Bot)
    "wing_l_top":   (0.51, 0.76, 0.74, 0.99),  # Y: 1.55 -> 8.35, X_rel: -5.2 -> +3.5
    "wing_r_top":   (0.76, 0.76, 0.99, 0.99),
    "wing_l_bot":   (0.51, 0.51, 0.74, 0.74),
    "wing_r_bot":   (0.76, 0.51, 0.99, 0.74),

    # Middle-left quadrant: Outward-Canted Twin Vertical Fins & Rudders
    "fin_l":        (0.01, 0.27, 0.24, 0.49),  # X: -9.5 -> -4.8, Z: +0.3 -> +3.65
    "fin_r":        (0.26, 0.27, 0.49, 0.49),

    # Middle-right quadrant: Tailerons, Semi-Circular Intakes, Asymmetric Tail Booms
    "taileron_l":   (0.51, 0.39, 0.62, 0.49),
    "taileron_r":   (0.63, 0.39, 0.74, 0.49),
    "intake_l":     (0.51, 0.27, 0.62, 0.37),
    "intake_r":     (0.63, 0.27, 0.74, 0.37),
    "boom_l":       (0.76, 0.39, 0.99, 0.49),  # Long port radar sting
    "boom_r":       (0.76, 0.27, 0.99, 0.37),  # Short starboard chute sting

    # Bottom-left quadrant: Canards, Ventral Strakes, Bare-Metal Engine Shrouds & Nozzles
    "canard_l":     (0.01, 0.14, 0.12, 0.24),
    "canard_r":     (0.13, 0.14, 0.24, 0.24),
    "ventral":      (0.01, 0.01, 0.24, 0.12),
    "nozzle":       (0.26, 0.01, 0.49, 0.24),  # High metallic titanium + heat-blued petals

    # Bottom-right quadrant: Landing Gear, Chrome Pistons, Tires, Wheel Hubs, Canopy Frame, Cockpit, Pilot
    "gear_strut":   (0.51, 0.14, 0.63, 0.24),  # Light grey painted struts & bay doors
    "gear_chrome":  (0.64, 0.14, 0.71, 0.24),  # Bare polished chrome oleo pistons
    "canopy_frame": (0.72, 0.14, 0.80, 0.24),  # Dark charcoal canopy frames & OLS housing
    "tire":         (0.51, 0.01, 0.63, 0.12),  # Matte black rubber tires with tread
    "wheel_hub":    (0.64, 0.01, 0.72, 0.12),  # Soviet military wheel hub green
    "pylon":        (0.73, 0.01, 0.80, 0.12),  # Dark grey weapons pylons
    "cockpit":      (0.81, 0.13, 0.99, 0.24),  # Cockpit tub, dark grey/blue-grey panels, MFD, K-36 seat
    "pilot":        (0.81, 0.01, 0.99, 0.12),  # Flight suit, white helmet, dark visor, harness
}


def clamp01(t: float) -> float:
    return 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)


def map_box(box_name: str, tx: float, ty: float) -> tuple[float, float]:
    """Map local normalized (tx, ty) in [0, 1] into the named UV box with tiny margin."""
    u0, v0, u1, v1 = UV_BOXES[box_name]
    pad_u = (u1 - u0) * 0.015
    pad_v = (v1 - v0) * 0.015
    u = (u0 + pad_u) + clamp01(tx) * (u1 - u0 - 2.0 * pad_u)
    v = (v0 + pad_v) + clamp01(ty) * (v1 - v0 - 2.0 * pad_v)
    return (u, v)


# World coordinate ranges matching exact S-37 / Su-47 geometry
FUSE_X_MIN, FUSE_X_MAX = -8.60, 11.40
FUSE_Y_MAX = 2.60
WING_Y_MIN, WING_Y_MAX = 1.50, 8.40
WING_X_MIN, WING_X_MAX = -5.20, 3.60
FIN_X_MIN, FIN_X_MAX = -9.40, -4.70
FIN_Z_MIN, FIN_Z_MAX = 0.25, 3.65
CANARD_Y_MIN, CANARD_Y_MAX = 1.15, 3.75
CANARD_X_MIN, CANARD_X_MAX = 1.60, 4.60
TAIL_Y_MIN, TAIL_Y_MAX = 1.55, 3.65
TAIL_X_MIN, TAIL_X_MAX = -9.40, -6.80
INTAKE_X_MIN, INTAKE_X_MAX = -3.20, 3.50
BOOM_L_X_MIN, BOOM_L_X_MAX = -11.30, -4.80
BOOM_R_X_MIN, BOOM_R_X_MAX = -9.60, -4.80


def uv_fuselage(x: float, y: float, z: float, nz: float) -> tuple[float, float]:
    """Project fuselage/LERX point to upper or lower island based on face normal Z."""
    tx = (x - FUSE_X_MIN) / (FUSE_X_MAX - FUSE_X_MIN)
    # Unfold side height slightly into ty so fuselage flanks have rich vertical texel density
    if nz >= -0.18:
        # Upper + side flanks: map y plus side wrap
        ty = 0.5 + (y / (2.0 * FUSE_Y_MAX))
        return map_box("fuse_upper", tx, ty)
    else:
        ty = 0.5 + (y / (2.0 * FUSE_Y_MAX))
        return map_box("fuse_lower", tx, ty)


def uv_wing(x: float, y: float, nz: float, is_left: bool) -> tuple[float, float]:
    """Map forward-swept wing / aileron / flap / slat point into dedicated wing UV box."""
    ay = abs(y)
    tx = (ay - WING_Y_MIN) / (WING_Y_MAX - WING_Y_MIN)  # spanwise 0=root -> 1=tip
    ty = (x - WING_X_MIN) / (WING_X_MAX - WING_X_MIN)   # chordwise 0=aft -> 1=fwd
    if is_left:
        box = "wing_l_top" if nz >= 0.0 else "wing_l_bot"
    else:
        box = "wing_r_top" if nz >= 0.0 else "wing_r_bot"
    return map_box(box, tx, ty)


def uv_fin(x: float, z: float, is_left: bool) -> tuple[float, float]:
    tx = (x - FIN_X_MIN) / (FIN_X_MAX - FIN_X_MIN)  # 0=trailing -> 1=leading
    ty = (z - FIN_Z_MIN) / (FIN_Z_MAX - FIN_Z_MIN)  # 0=root -> 1=tip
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
