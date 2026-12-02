from pathlib import Path
import struct

b = Path(r"D:\WarThunderOffline\WarThunderOffline\client\content\base\res\aircrafts\air.grp").read_bytes()
START = 0x2132700
COUNT = 755
nodes = []
for i in range(COUNT):
    o = START + 8 + i * 160
    q = struct.unpack_from("<I", b, o + 152)[0]
    a = START + 8 + q
    end = b.find(b"\x00", a, a + 96)
    name = b[a:end].decode("ascii") if end > a else f"<{i}>"
    parent = struct.unpack_from("<I", b, o + 144)[0]
    nodes.append(dict(index=i, name=name, parent=-1 if i == 0 else parent // 160,
                      xyz=struct.unpack_from("<3f", b, o + 112)))
by_index = {n["index"]: n for n in nodes}


def path(n):
    out = []
    while n["parent"] >= 0:
        n = by_index[n["parent"]]
        out.append(n["name"])
    return " <- ".join(out) if out else "(root)"


for target in ("pylon_3_ch_pft15_launcher", "pylon_3_ch_pl15_missile_real",
               "twin_pylon_1_pft15_launcher_l", "twin_pylon_8_pft15_launcher_1"):
    n = next((x for x in nodes if x["name"] == target), None)
    if not n:
        print(target, "missing")
        continue
    print("==", target, "index", n["index"], "xyz", tuple(round(v, 2) for v in n["xyz"]))
    print("   ancestors:", path(n))
    kids = [x for x in nodes if x["parent"] == n["index"]]
    print("   children:", [(x["name"], tuple(round(v, 2) for v in x["xyz"])) for x in kids])
