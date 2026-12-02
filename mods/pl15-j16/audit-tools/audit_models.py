from pathlib import Path
import struct

AIR = Path(r"D:\WarThunderOffline\WarThunderOffline\client\content\base\res\aircrafts\air.grp")
b = AIR.read_bytes()
J16_START = 0x2132700
J16_COUNT = 755


def parse_nodes(start, count):
    nodes = {}
    for i in range(count):
        o = start + 8 + i * 160
        if o + 160 > len(b):
            return None
        q = struct.unpack_from("<I", b, o + 152)[0]
        a = start + 8 + q
        end = b.find(b"\x00", a, a + 96)
        if end <= a:
            continue
        raw = b[a:end]
        if not all(32 <= c < 127 for c in raw):
            continue
        nodes[raw.decode("ascii")] = struct.unpack_from("<3f", b, o + 112)
    return nodes


j16 = parse_nodes(J16_START, J16_COUNT)
print("j16 nodes", len(j16))
for name in ("pylon_3", "pylon_3_pl12_launcher", "pylon_3_pl_12",
             "pylon_3_twin_pylon", "pylon_3_pl12_launcher_001", "pylon_3_pl_12_missile_001",
             "twin_pylon_1", "twin_pylon_8"):
    print(" ", name, name in j16, j16.get(name))

needle = b"pylon_3_twin_pylon\x00"
pos = b.find(needle)
print("j15t name offset", pos)
found = []
for start in range(pos - 400000, pos - 1000, 4):
    if start < 0:
        continue
    count = struct.unpack_from("<I", b, start + 4)[0]
    if not 400 <= count <= 3000:
        continue
    nodes = parse_nodes(start, min(count, 3000))
    if nodes and "pylon_3_twin_pylon" in nodes and "pylon_4_twin_pylon" in nodes:
        found.append((start, count, len(nodes)))
print("j15t candidates", [(hex(s), c, n) for s, c, n in found[:5]])
if found:
    start, count, _ = found[0]
    j15t = parse_nodes(start, count)
    for name in ("pylon_3", "pylon_3_pl12_launcher", "pylon_3_twin_pylon",
                 "pylon_3_pl12_launcher_001", "pylon_3_pl_12_missile_001",
                 "pylon_4_twin_pylon", "pylon_4_pl_12_missile_001", "pylon_4_pl_12_missile_002"):
        print(" ", name, name in j15t, j15t.get(name))
