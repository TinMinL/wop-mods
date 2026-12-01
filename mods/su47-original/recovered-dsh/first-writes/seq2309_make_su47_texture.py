"""Generate a simple 256x256 dark-grey TGA body texture for the Su-47 blockout."""
import struct
from pathlib import Path

W = H = 256
OUT = Path(r'D:\WarThunderOffline\work\su47\model\tex\su_47_c.tga')
OUT.parent.mkdir(parents=True, exist_ok=True)

pixels = bytearray()
for y in range(H):
    for x in range(W):
        base = 78
        # subtle horizontal panel lines every 32 px and vertical ones every 64 px
        if y % 32 == 0 or x % 64 == 0:
            base = 62
        if y % 32 == 1:
            base = 92
        # slight gradient so the flat shading still reads as a surface
        base += (y // 8) % 3
        r = base
        g = base + 2
        b = base + 6
        pixels += bytes((b, g, r))  # TGA stores BGR

header = struct.pack('<BBBHHBHHHHBB', 0, 0, 2, 0, 0, 0, 0, 0, W, H, 24, 0)
OUT.write_bytes(header + bytes(pixels))
print('WROTE', OUT, OUT.stat().st_size)
