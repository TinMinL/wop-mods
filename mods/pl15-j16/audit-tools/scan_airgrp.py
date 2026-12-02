from pathlib import Path
import struct

p = Path(r"D:\WarThunderOffline\WarThunderOffline\client\content\base\res\aircrafts\air.grp")
b = p.read_bytes()
n = len(b)


def name_at(start, q):
    a = start + 8 + q
    if not (0 <= a < n - 2):
        return None
    end = b.find(b"\x00", a, a + 96)
    if end < 0 or end == a:
        return None
    raw = b[a:end]
    if not all(32 <= c < 127 for c in raw):
        return None
    return raw.decode("ascii")


candidates = []
for start in range(34_600_000, 35_100_000, 4):
    count = struct.unpack_from("<I", b, start + 4)[0]
    if not 400 <= count <= 2500:
        continue
    ok = 0
    samples = [0, 1, 2, 3, 10] if count > 10 else [0]
    for i in samples:
        q = struct.unpack_from("<I", b, start + 8 + i * 160 + 152)[0]
        if name_at(start, q):
            ok += 1
    if ok >= max(2, len(samples) - 1):
        candidates.append((start, count))

print("candidates", len(candidates))
for start, count in candidates[:20]:
    names = []
    for i in range(min(count, 2000)):
        q = struct.unpack_from("<I", b, start + 8 + i * 160 + 152)[0]
        nm = name_at(start, q)
        names.append(nm)
    has = {k: names.count(k) for k in ("twin_pylon_1", "twin_pylon_8", "pylon_1_pl12_launcher", "pylon_2_pl12_launcher")}
    print(hex(start), "count", count, "has", has, "size-end", start + 8 + count * 160)
