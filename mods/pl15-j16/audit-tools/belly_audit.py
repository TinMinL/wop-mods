from pathlib import Path
import hashlib
import struct

p = Path(r"D:\WarThunderOffline\WarThunderOffline\client\content\base\res\aircrafts\air.grp")
b = p.read_bytes()
START = 0x2132700
SIZE = 134800
chunk = b[START:START + SIZE]
print("start", START, "size", len(chunk), "sha256", hashlib.sha256(chunk).hexdigest())
count = struct.unpack_from("<I", chunk, 4)[0]
print("node count", count)
nodes = {}
for i in range(count):
    o = 8 + i * 160
    no = struct.unpack_from("<I", chunk, o + 152)[0] + 8
    end = chunk.find(b"\x00", no)
    name = chunk[no:end].decode("ascii")
    parent = struct.unpack_from("<I", chunk, o + 144)[0]
    nodes[name] = dict(index=i, parent=-1 if i == 0 else parent // 160,
                       xyz=struct.unpack_from("<3f", chunk, o + 112))
for k in ("twin_pylon_1", "twin_pylon_8", "pylon_1_pl12_launcher", "pylon_2_pl12_launcher"):
    v = nodes.get(k)
    print(k, v and (v["index"], v["parent"], tuple(round(x, 3) for x in v["xyz"])))
for rack, kids in (
    ("twin_pylon_1", ["pl_12_missile_001", "pl_12_missile_002", "twin_pylon_1_pl12_launcher_1", "twin_pylon_1_pl12_launcher_2"]),
    ("twin_pylon_8", ["pl_12_missile_015", "pl_12_missile_016", "twin_pylon_8_pl12_launcher_1", "twin_pylon_8_pl12_launcher_2"]),
):
    root = nodes[rack]
    actual = sorted(k2 for k2, v in nodes.items() if v["parent"] == root["index"])
    print(rack, "children", actual, "expected", sorted(kids))
