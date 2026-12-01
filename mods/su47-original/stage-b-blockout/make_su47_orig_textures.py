"""Stage B: Generate 2048x2048 Su-47 original blockout body & 512x512 canopy glass TGA textures.

Recovered from DSH seq=2582+2620+2709+4141 and parameterized for work/su47-original/stage-b-blockout/.
"""
import math
import struct
from pathlib import Path

TEX_DIR = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-original\stage-b-blockout\tex")
TEX_DIR.mkdir(parents=True, exist_ok=True)
BODY_OUT = TEX_DIR / "su47_orig_c.tga"
GLASS_OUT = TEX_DIR / "su47_orig_glass.tga"

W = H = 2048
BASE = (108, 111, 118)
LINE = (84, 86, 92)
LIGHT = (124, 127, 134)
STAR = (150, 26, 26)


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


def main():
    # Place red stars at mid-span of the forward-swept wings:
    # Triplanar UV maps x in [-12,12] -> u = x/24 + 0.5, y in [-9,9] -> v = y/18 + 0.5
    # Mid-wing is around x = 0.4 m (u=0.517 -> px 1058), y = +/- 5.0 m (v=0.222/0.778 -> py 455 / 1593)
    stars = [
        star_points(1058, 455, 130, 52),
        star_points(1058, 1593, 130, 52),
    ]
    # Precompute bounding boxes for fast star check
    star_boxes = []
    for poly in stars:
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        star_boxes.append((min(xs), max(xs), min(ys), max(ys), poly))

    rows = []
    for y in range(H):
        row = bytearray(W * 3)
        y256 = y % 256
        y64 = y % 64
        y128 = y % 128
        yb128 = y // 128
        active_stars = [sb for sb in star_boxes if sb[2] <= y <= sb[3]]
        for x in range(W):
            r, g, b = BASE
            x256 = x % 256
            if x256 == 0 or y256 == 0:
                r, g, b = LINE
            elif x256 == 2 or y256 == 2:
                r, g, b = LIGHT
            elif x % 64 == 0 or y64 == 0:
                r, g, b = (BASE[0] - 8, BASE[1] - 8, BASE[2] - 8)
            elif ((x // 128 + yb128) % 7 == 0) and (x % 128 < 6 or y128 < 6):
                r, g, b = (BASE[0] + 6, BASE[1] + 6, BASE[2] + 6)
            for xmin, xmax, _ymin, _ymax, poly in active_stars:
                if xmin <= x <= xmax and inside_poly(x, y, poly):
                    r, g, b = STAR
                    break
            idx = x * 3
            row[idx] = b
            row[idx + 1] = g
            row[idx + 2] = r
        rows.append(bytes(row))

    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, W, H, 24, 0)
    BODY_OUT.write_bytes(header + b"".join(rows))
    print("WROTE", BODY_OUT, BODY_OUT.stat().st_size)

    # Glass/canopy texture: dark blue-grey with a soft gradient
    grows = []
    for y in range(512):
        row = bytearray(512 * 3)
        r0 = 34 + (y * 26) // 511
        g0 = 44 + (y * 30) // 511
        b0 = 58 + (y * 34) // 511
        dy2 = (y - 256) ** 2
        for x in range(512):
            if (x - 256) ** 2 + dy2 > 250 ** 2:
                r, g, b = 90, 94, 100
            else:
                r, g, b = r0, g0, b0
            idx = x * 3
            row[idx] = b
            row[idx + 1] = g
            row[idx + 2] = r
        grows.append(bytes(row))
    GLASS_OUT.write_bytes(
        struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, 512, 512, 24, 0) + b"".join(grows)
    )
    print("WROTE", GLASS_OUT, GLASS_OUT.stat().st_size)


if __name__ == "__main__":
    main()
