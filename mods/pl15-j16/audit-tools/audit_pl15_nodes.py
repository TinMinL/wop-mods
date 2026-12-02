from pathlib import Path
import struct

b = Path(r"D:\WarThunderOffline\WarThunderOffline\client\content\base\res\aircrafts\air.grp").read_bytes()
START = 0x2132700
COUNT = 755

nodes = []
by_name = {}
for i in range(COUNT):
    o = START + 8 + i * 160
    q = struct.unpack_from("<I", b, o + 152)[0]
    a = START + 8 + q
    end = b.find(b"\x00", a, a + 96)
    name = b[a:end].decode("ascii") if end > a else f"<{i}>"
    parent = struct.unpack_from("<I", b, o + 144)[0]
    xyz = struct.unpack_from("<3f", b, o + 112)
    nodes.append(dict(index=i, name=name, parent=-1 if i == 0 else parent // 160, xyz=xyz))
    by_name[name] = nodes[-1]


def parent_name(node):
    return nodes[node["parent"]]["name"] if node["parent"] >= 0 else "-"


interesting = [n for n in nodes if "pl15" in n["name"].lower() or "pft15" in n["name"].lower()]
print("pl15-related nodes:", len(interesting))
for n in interesting:
    print(f"  {n['name']}  parent={parent_name(n)}  xyz=({n['xyz'][0]:.2f},{n['xyz'][1]:.2f},{n['xyz'][2]:.2f})")

print("\nper-pylon pl15 child roots:")
for pylon in ("pylon_1", "pylon_2", "pylon_3", "pylon_4", "pylon_5", "pylon_6",
              "pylon_7", "pylon_8", "pylon_9", "pylon_10", "pylon_11", "pylon_12"):
    root = by_name.get(pylon)
    if root is None:
        continue
    kids = [n for n in nodes if n["parent"] == root["index"]]
    hit = [n["name"] for n in kids if "pl15" in n["name"].lower() or "pft15" in n["name"].lower()]
    if hit:
        print(f"  {pylon}: {len(hit)} direct -> {hit[:8]}")
