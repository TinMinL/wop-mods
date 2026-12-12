import struct
from pathlib import Path

ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-original")
I185_DIR = ROOT / "tooling/cdk/app/develop/assets/gameres/aircrafts/sample_i_185"
LOD0 = I185_DIR / "sample_i_185_m82.lod00.dag"
NTIF = I185_DIR / "sample_i_185_m_82a_n.tif"

try:
    import bpy
    import numpy as np
    im = bpy.data.images.load(str(NTIF))
    w, h = im.size
    px = np.array(im.pixels[:], dtype=np.float32).reshape((h, w, 4)) * 255.0
    print(f"=== {NTIF.name}: {w}x{h} RGBA ===")
    for c, name in enumerate(["R", "G", "B", "A"]):
        ch = px[:, :, c]
        print(f"  {name}: min={ch.min():.0f}, p10={np.percentile(ch,10):.1f}, median={np.median(ch):.1f}, mean={ch.mean():.1f}, p90={np.percentile(ch,90):.1f}, max={ch.max():.0f}")
except Exception as e:
    print("Skip tif:", e)

data = LOD0.read_bytes()
pos = 12
textures = []
materials = []

def read_dag_str(buf, off):
    ln = buf[off]
    return buf[off + 1 : off + 1 + ln].decode("ascii", errors="replace"), off + 1 + ln

while pos < len(data):
    sz, cid = struct.unpack_from("<II", data, pos)
    if cid == 0 or sz == 0:
        break
    cstart = pos + 8
    cend = pos + 4 + sz
    if cid == 3:
        cnt = struct.unpack_from("<H", data, cstart)[0]
        cur = cstart + 2
        for _ in range(cnt):
            s, cur = read_dag_str(data, cur)
            textures.append(s)
    elif cid == 2:
        mname, cur = read_dag_str(data, cstart)
        cur += 3 * 4 + 4
        flags = struct.unpack_from("<I", data, cur)[0]
        cur += 4
        tex_ids = struct.unpack_from("<16H", data, cur)
        cur += 32 + 16
        shader, cur = read_dag_str(data, cur)
        script = data[cur:cend].decode("ascii", errors="replace").replace("\r\n", "; ")
        tex_map = {i: textures[t] if t < len(textures) else None for i, t in enumerate(tex_ids) if t != 0xFFFF}
        materials.append((mname, shader, tex_map, script))
    pos = cend

print(f"\n=== Textures ({len(textures)}) ===")
for i, t in enumerate(textures):
    print(f"  [{i}] {t}")

print(f"\n=== Materials ({len(materials)}) ===")
for mname, shader, tex_map, script in materials:
    print(f"  mat={mname!r} shader={shader!r} tex={tex_map} script={script!r}")
