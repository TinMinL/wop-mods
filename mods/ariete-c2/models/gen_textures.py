"""Generate 2.61-compliant TGA textures for C2 Ariete (Italian Army modern olive green PBR).

Outputs in D:\WarThunderOffline\work\ariete-c2\models\tex\:
  mod_ariete_c2_c.tga   (1024x1024 24-bit albedo, Italian olive green + subtle panel/rubber/gunmetal atlas)
  mod_ariete_c2_n.tga   (1024x1024 32-bit raw NormalX/NormalY/Metallic/Smoothness for daBuild RAGB swizzle)
  mod_ariete_c2_ao.tga  (1024x1024 24-bit ambient occlusion)
"""
from __future__ import annotations

from pathlib import Path
import struct

WORKSPACE = Path(__file__).resolve().parents[4]
TEX_DIR = WORKSPACE / "work/ariete-c2/models/tex"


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
            # BGRA in 32-bit TGA -> daBuild reads R=Nx, G=Ny, B=Metallic, A=Smoothness
            buf[idx] = b
            buf[idx + 1] = g
            buf[idx + 2] = r
            buf[idx + 3] = a
            idx += 4
    path.write_bytes(header + bytes(buf))


def main() -> None:
    size = 512

    def albedo(x: int, y: int, s: int):
        # Subtle micro-grain & panel seam lines so armor plates read crisply
        grain = ((x * 37 + y * 17) % 7) - 3
        seam = (x % 128 < 2) or (y % 128 < 2)
        base_r, base_g, base_b = (78, 88, 62)  # Italian NATO Olive Green
        if seam:
            return (max(0, base_r - 14), max(0, base_g - 14), max(0, base_b - 12))
        return (
            min(255, max(0, base_r + grain)),
            min(255, max(0, base_g + grain)),
            min(255, max(0, base_b + grain)),
        )

    def normal_pbr(x: int, y: int, s: int):
        # Flat normal (128, 128), painted armor metallic=24, satin CARC smoothness=96
        seam = (x % 128 < 2) or (y % 128 < 2)
        smooth = 70 if seam else 96
        return (128, 128, 24, smooth)

    def ao(x: int, y: int, s: int):
        seam = (x % 128 < 2) or (y % 128 < 2)
        v = 205 if seam else 242
        return (v, v, v)

    # Secondary dark gunmetal / optics / rubber tracks variant
    def albedo_dark(x: int, y: int, s: int):
        grain = ((x * 29 + y * 13) % 5) - 2
        return (42 + grain, 44 + grain, 46 + grain)

    def normal_dark(x: int, y: int, s: int):
        return (128, 128, 140, 130)

    def albedo_optic(x: int, y: int, s: int):
        return (28, 62, 54)

    def normal_optic(x: int, y: int, s: int):
        return (128, 128, 180, 235)

    _write_tga_24(TEX_DIR / "mod_ariete_c2_c.tga", size, albedo)
    _write_tga_32(TEX_DIR / "mod_ariete_c2_n.tga", size, normal_pbr)
    _write_tga_24(TEX_DIR / "mod_ariete_c2_ao.tga", size, ao)

    _write_tga_24(TEX_DIR / "mod_ariete_c2_dark_c.tga", 256, albedo_dark)
    _write_tga_32(TEX_DIR / "mod_ariete_c2_dark_n.tga", 256, normal_dark)
    _write_tga_24(TEX_DIR / "mod_ariete_c2_dark_ao.tga", 256, ao)

    _write_tga_24(TEX_DIR / "mod_ariete_c2_optic_c.tga", 128, albedo_optic)
    _write_tga_32(TEX_DIR / "mod_ariete_c2_optic_n.tga", 128, normal_optic)

    print("Generated textures in", TEX_DIR)


if __name__ == "__main__":
    main()
