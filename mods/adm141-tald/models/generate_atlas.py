"""Generate clean WT 2.61 PBR textures (adm141_tald_c.tga + adm141_tald_n.tga) with zero checkerboard blocks."""

from pathlib import Path
import struct

TEX_DIR = Path(r"D:\WarThunderOffline\work\adm141-tald-mod\models\tex")
TEX_C_PATH = TEX_DIR / "adm141_tald_c.tga"
TEX_N_PATH = TEX_DIR / "adm141_tald_n.tga"


def _grain(x: int, y: int, amp: int = 2) -> int:
    """Fast deterministic hash micro-grain so painted metal looks natural without block patterns."""
    h = (x * 73856093) ^ (y * 19349663) ^ 0x9E3779B9
    h = ((h >> 16) ^ h) * 0x45D9F3B
    h = ((h >> 16) ^ h) & 0xFF
    return (h % (2 * amp + 1)) - amp


def _clamp8(v: int) -> int:
    return 0 if v < 0 else (255 if v > 255 else v)


def write_pbr_atlases(size: int = 1024):
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    half = size // 2
    bore_x = int(size * 0.87)

    rows_c = []
    rows_n = []

    for y in range(size):
        rc = bytearray()
        rn = bytearray()
        in_top = y < half

        for x in range(size):
            in_left = x < half
            g = _grain(x, y, 2)
            nx, ny = 128, 128

            if in_top and in_left:
                # Q1 (Top-Left): Uniform FS 36440 Light Gull Gray satin naval paint (ZERO checkerboard)
                is_seam = (x in (256,)) or (y in (256,))
                is_sub = (x in (255, 257)) or (y in (255, 257))
                if is_seam:
                    b, gr, r = 172, 168, 164
                    if x == 256:
                        nx = 114
                    if y == 256:
                        ny = 114
                elif is_sub:
                    b, gr, r = 200 + g, 196 + g, 192 + g
                    if x == 257:
                        nx = 140
                    if y == 257:
                        ny = 140
                else:
                    b, gr, r = 205 + g, 200 + g, 196 + g
                metal, smooth = 28, 122

            elif in_top and not in_left:
                # Q2 (Top-Right): International Orange high-vis decoy identification sleeve
                if y < 22 or y >= half - 22:
                    b, gr, r = 26 + g, 26 + g, 30 + g
                    metal, smooth = 16, 110
                elif y < 36 or y >= half - 36:
                    stripe = (((x - half) // 24) + (y // 14)) % 2 == 0
                    if stripe:
                        b, gr, r = 34 + g, 200 + g, 236 + g
                    else:
                        b, gr, r = 26 + g, 26 + g, 30 + g
                    metal, smooth = 16, 136
                else:
                    b, gr, r = 24 + g, 88 + g, 230 + g
                    metal, smooth = 16, 148

            elif not in_top and in_left:
                # Q3 (Bottom-Left): Matte charcoal fiberglass/composite dielectric radome
                b, gr, r = 58 + g, 50 + g, 46 + g
                metal, smooth = 4, 72

            else:
                # Q4 (Bottom-Right): Brushed gunmetal/titanium hardware + deep matte inner bore
                if x >= bore_x:
                    bg = _grain(x, y, 1)
                    b, gr, r = 24 + bg, 20 + bg, 18 + bg
                    metal, smooth = 8, 24
                else:
                    streak = _grain(x // 6, y, 3)
                    b, gr, r = 96 + streak, 88 + streak, 82 + streak
                    metal, smooth = 215, 172

            rc.extend((_clamp8(b), _clamp8(gr), _clamp8(r)))
            # 32-bit TGA pixel layout: (B=Metallic, G=NormalY, R=NormalX, A=Smoothness)
            rn.extend((metal, ny, nx, smooth))

        rows_c.append(bytes(rc))
        rows_n.append(bytes(rn))

    # 24-bit top-left TGA (0x20)
    hdr_c = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, size, size, 24, 0x20)
    TEX_C_PATH.write_bytes(hdr_c + b"".join(rows_c))

    # 32-bit top-left RGBA TGA (0x28 = top-left origin + 8 alpha bits)
    hdr_n = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, size, size, 32, 0x28)
    TEX_N_PATH.write_bytes(hdr_n + b"".join(rows_n))

    print(f"WROTE_TEX_C {TEX_C_PATH} size={TEX_C_PATH.stat().st_size}")
    print(f"WROTE_TEX_N {TEX_N_PATH} size={TEX_N_PATH.stat().st_size}")


if __name__ == "__main__":
    write_pbr_atlases()
