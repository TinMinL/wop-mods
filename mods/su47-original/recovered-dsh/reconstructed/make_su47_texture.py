"""Generate a 2048x2048 dark-grey Su-47 body texture with panel lines and stars."""
import math
import struct
from pathlib import Path

W = H = 2048
OUT = Path(r'D:\WarThunderOffline\work\su47\model\tex\su_47_c.tga')
OUT.parent.mkdir(parents=True, exist_ok=True)

BASE = (108, 111, 118)        # RGB body
LINE = (84, 86, 92)        # panel line
LIGHT = (124, 127, 134)       # panel highlight
STAR = (150, 26, 26)
WHITE = (200, 200, 200)


def star_points(cx, cy, outer, inner, points=5, rot=-math.pi / 2):
    pts = []
    for i in range(points * 2):
        r = outer if i % 2 == 0 else inner
        a = rot + i * math.pi / points
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def inside_poly(x, y, poly):
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-9) + xi:
            inside = not inside
        j = i
    return inside


stars = [
    star_points(1126, 82, 190, 78),
    star_points(1126, 1966, 190, 78),
]

rows = []
for y in range(H):
    row = bytearray()
    for x in range(W):
        r, g, b = BASE
        # large panel grid
        if x % 256 == 0 or y % 256 == 0:
            r, g, b = LINE
        elif x % 256 == 2 or y % 256 == 2:
            r, g, b = LIGHT
        # finer rivet/panel lines
        elif x % 64 == 0 or y % 64 == 0:
            r, g, b = (BASE[0] - 8, BASE[1] - 8, BASE[2] - 8)
        # access hatches
        elif (x // 128 + y // 128) % 7 == 0 and (x % 128 < 6 or y % 128 < 6):
            r, g, b = (BASE[0] + 6, BASE[1] + 6, BASE[2] + 6)
        for poly in stars:
            if inside_poly(x, y, poly):
                r, g, b = STAR
                break
        row += bytes((b, g, r))
    rows.append(bytes(row))

header = struct.pack('<BBBHHBHHHHBB', 0, 0, 2, 0, 0, 0, 0, 0, W, H, 24, 0)
OUT.write_bytes(header + b''.join(rows))
print('WROTE', OUT, OUT.stat().st_size)


# Glass/canopy texture: dark blue-grey with a soft gradient.
GLASS = Path(r'D:\WarThunderOffline\work\su47\model\tex\su_47_glass.tga')
rows = []
for y in range(512):
    row = bytearray()
    for x in range(512):
        r = 34 + (y * 26) // 511
        g = 44 + (y * 30) // 511
        b = 58 + (y * 34) // 511
        if (x - 256) ** 2 + (y - 256) ** 2 > 250 ** 2:
            r, g, b = 90, 94, 100
        row += bytes((b, g, r))
    rows.append(bytes(row))
GLASS.write_bytes(struct.pack('<BBBHHBHHHHBB', 0, 0, 2, 0, 0, 0, 0, 0, 512, 512, 24, 0) + b''.join(rows))
print('WROTE', GLASS, GLASS.stat().st_size)
