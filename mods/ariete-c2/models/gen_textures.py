r"""Generate 2.61-compliant TGA textures and stock texture stubs for C2 Ariete (v0.4.0).

Outputs in D:\WarThunderOffline\work\ariete-c2\models\:
  tex/mod_ariete_c2_addon_{c,n,ao}.tga     - Custom CARC armor texture set (Lothar-SD hood, Hitrole/RWS, APS, Hero-120 pod)
  tex/mod_ariete_c2_gunmetal_{c,n,ao}.tga  - Parked gunmetal steel (muffles, optic bezel, APS radome faces, blast caps)
  tex/mod_ariete_c2_optic_{c,n}.tga        - Multicoated FLIR / day optic lens
  stock_stubs/*.tga                        - 16x16 stub TGAs solely so daBuild compiles exact stock texture names
                                             into mod_ariete_c2_model.grp without duplicating stock textures in DxP2.
"""
from __future__ import annotations

from pathlib import Path
import struct

WORKSPACE = Path(__file__).resolve().parents[4]
MODEL_DIR = WORKSPACE / "work/ariete-c2/models"
TEX_DIR = MODEL_DIR / "tex"
STUB_DIR = MODEL_DIR / "stock_stubs"

# Exact stock texture base names referenced by ariete_amv_pt1, c1_ariete (WAR), c1_ariete_pso, centauro_2
STOCK_TEXTURE_BASES = (
    "it_camo_olive_green",
    "ariete_amv_pt1_body_c",
    "ariete_amv_pt1_body_n",
    "ariete_amv_pt1_body_ao",
    "ariete_amv_pt1_body_add_c",
    "ariete_amv_pt1_body_add_n",
    "ariete_amv_pt1_body_add_ao",
    "ariete_amv_pt1_turret_c",
    "ariete_amv_pt1_turret_n",
    "ariete_amv_pt1_turret_ao",
    "ariete_amv_pt1_turret_add_c",
    "ariete_amv_pt1_turret_add_n",
    "ariete_amv_pt1_turret_add_ao",
    "ariete_amv_pt1_gun_c",
    "ariete_amv_pt1_gun_n",
    "ariete_amv_pt1_gun_ao",
    "it_ariete_amv_pt1_phys_track_c",
    "it_ariete_amv_pt1_phys_track_n",
    "it_ariete_amv_pt1_phys_track_ao",
    "it_ariete_amv_pt1_track_c",
    "it_ariete_amv_pt1_track_n",
    "it_ariete_amv_pt1_track_ao",
    "c1_ariete_war_kit_body_add_c",
    "c1_ariete_war_kit_body_add_n",
    "c1_ariete_war_kit_body_add_ao",
    "c1_ariete_war_kit_turret_add_c",
    "c1_ariete_war_kit_turret_add_n",
    "c1_ariete_war_kit_turret_add_ao",
    "c1_ariete_turret_add_c",
    "c1_ariete_turret_add_n",
    "c1_ariete_turret_add_ao",
    "c1_ariete_body_c",
    "c1_ariete_body_n",
    "c1_ariete_body_ao",
    "c1_ariete_pso_body_add_c",
    "c1_ariete_pso_body_add_n",
    "c1_ariete_pso_body_add_ao",
    "c1_ariete_pso_turret_add_c",
    "c1_ariete_pso_turret_add_n",
    "c1_ariete_pso_turret_add_ao",
    "centauro_2_turret_c",
    "centauro_2_turret_n",
    "centauro_2_turret_ao",
    "mg_browning_m2hb_c",
    "mg_browning_m2hb_n",
    "mg_browning_m2hb_ao",
    "mg_browning_m2hb_ammo_c",
    "mg_browning_m2hb_ammo_n",
    "mg_browning_m2hb_ammo_ao",
    "headlight_glass_c",
    "headlight_glass_n",
    "optic_glass_c",
    "net_f_c",
    "net_f_n",
    "net_f_ao",
    "smooth_barrel_a_c",
    "smooth_barrel_a_n",
    "challenger_2_bn_turret_c",
    "challenger_2_bn_turret_n",
    "challenger_2_bn_turret_ao",
    "leopard_2k_gun_01_c",
    "leopard_2k_gun_01_n",
    "leopard_2k_gun_01_ao",
    "freccia_gun_c",
    "freccia_gun_n",
    "freccia_gun_ao",
    "rifled_barrel_a_c",
    "rifled_barrel_a_n",
)


def _write_tga_24(path: Path, size: int, pixel_fn) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, size, size, 24, 0x20)
    buf = bytearray(size * size * 3)
    idx = 0
    for y in range(size):
        for x in range(size):
            r, g, b = pixel_fn(x, y, size)
            buf[idx] = b
            buf[idx + 1] = g
            buf[idx + 2] = r
            idx += 3
    path.write_bytes(header + bytes(buf))


def _write_tga_32(path: Path, size: int, pixel_fn) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, size, size, 32, 0x20)
    buf = bytearray(size * size * 4)
    idx = 0
    for y in range(size):
        for x in range(size):
            r, g, b, a = pixel_fn(x, y, size)
            buf[idx] = b
            buf[idx + 1] = g
            buf[idx + 2] = r
            buf[idx + 3] = a
            idx += 4
    path.write_bytes(header + bytes(buf))


def main() -> None:
    # Clean legacy v0.2.x custom TGAs so DxP2 stays clean
    if TEX_DIR.exists():
        for old in TEX_DIR.glob("*.tga"):
            old.unlink()
    if STUB_DIR.exists():
        for old in STUB_DIR.glob("*.tga"):
            old.unlink()

    # 1. Custom armor texture for dynamic_masked_tank + it_camo_olive_green*:
    #    In dynamic_masked_tank, tex0 alpha near 0 (0..12) applies camo tile tex1 tinted by tex0.rgb (~100-130);
    #    seam lines get slightly higher alpha (grime) & deeper AO for crisp modular housing separation.
    def addon_albedo(x: int, y: int, s: int):
        grain = ((x * 37 + y * 17) % 9) - 4
        seam = (x % 128 < 2) or (y % 128 < 2)
        if seam:
            return (64, 62, 56, 140)
        v = min(255, max(0, 118 + grain))
        return (v, v, max(0, v - 4), 4)

    def addon_normal(x: int, y: int, s: int):
        seam = (x % 128 < 2) or (y % 128 < 2)
        # Matte CARC paint: metallic=16, smoothness=56 (50 on seam)
        return (128, 128, 16, 48 if seam else 58)

    def addon_ao(x: int, y: int, s: int):
        seam = (x % 128 < 2) or (y % 128 < 2)
        v = 195 if seam else 238
        return (v, v, v)

    # 2. Dark parkerized steel / gunmetal (high alpha=235 keeps raw dark steel uncamoed)
    def gunmetal_albedo(x: int, y: int, s: int):
        grain = ((x * 29 + y * 13) % 7) - 3
        return (max(0, 44 + grain), max(0, 46 + grain), max(0, 50 + grain), 235)

    def gunmetal_normal(x: int, y: int, s: int):
        return (128, 128, 165, 118)

    # 3. Multicoated optical lens
    def optic_albedo(x: int, y: int, s: int):
        return (20, 56, 52, 240)

    def optic_normal(x: int, y: int, s: int):
        return (128, 128, 195, 232)

    _write_tga_32(TEX_DIR / "mod_ariete_c2_addon_c.tga", 256, addon_albedo)
    _write_tga_32(TEX_DIR / "mod_ariete_c2_addon_n.tga", 256, addon_normal)
    _write_tga_24(TEX_DIR / "mod_ariete_c2_addon_ao.tga", 256, addon_ao)

    _write_tga_32(TEX_DIR / "mod_ariete_c2_gunmetal_c.tga", 128, gunmetal_albedo)
    _write_tga_32(TEX_DIR / "mod_ariete_c2_gunmetal_n.tga", 128, gunmetal_normal)
    _write_tga_24(TEX_DIR / "mod_ariete_c2_gunmetal_ao.tga", 128, addon_ao)

    _write_tga_32(TEX_DIR / "mod_ariete_c2_optic_c.tga", 64, optic_albedo)
    _write_tga_32(TEX_DIR / "mod_ariete_c2_optic_n.tga", 64, optic_normal)

    # 4. Tiny 16x16 stock stubs so daBuild registers stock tex names in GRP without shipping them
    for name in STOCK_TEXTURE_BASES:
        if name.endswith("_n"):
            _write_tga_32(STUB_DIR / f"{name}.tga", 16, lambda x, y, s: (128, 128, 24, 64))
        elif name.endswith("_c") or name == "it_camo_olive_green":
            _write_tga_32(STUB_DIR / f"{name}.tga", 16, lambda x, y, s: (120, 120, 120, 8))
        else:
            _write_tga_24(STUB_DIR / f"{name}.tga", 16, lambda x, y, s: (230, 230, 230))

    print(f"Generated custom textures in {TEX_DIR} and {len(STOCK_TEXTURE_BASES)} stock stubs in {STUB_DIR}")


if __name__ == "__main__":
    main()
