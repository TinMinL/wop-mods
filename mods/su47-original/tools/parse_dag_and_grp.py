import struct
from pathlib import Path

DAG_ID = 0x1A474144
DAG_END = 0
DAG_NODE = 1
DAG_NODE_TM = 1
DAG_NODE_DATA = 2
DAG_NODE_SCRIPT = 3
DAG_NODE_OBJ = 4
DAG_NODE_MATER = 5
DAG_NODE_ANIM = 6
DAG_NODE_CHILDREN = 7
DAG_OBJ_MESH = 1
DAG_OBJ_BIGMESH = 2

def parse_dag_nodes(path: Path):
    data = path.read_bytes()
    pos = 0
    hdr = struct.unpack_from("<I", data, pos)[0]
    pos += 4
    if hdr != DAG_ID:
        raise ValueError(f"Not a DAG: {path}")
    c_size, c_id = struct.unpack_from("<II", data, pos)
    pos += 8

    nodes = []

    def read_node(start, end, depth=0):
        cur = start
        node_info = {"name": "", "id": None, "flg": None, "tm": None, "script": "", "verts": 0, "bbox": None, "depth": depth}
        while cur < end:
            sz, cid = struct.unpack_from("<II", data, cur)
            chunk_start = cur + 8
            chunk_end = cur + 4 + sz
            if cid == DAG_NODE_DATA:
                nid, cnum, flg = struct.unpack_from("<HHI", data, chunk_start)
                raw_name = data[chunk_start + 8 : chunk_end]
                name = raw_name.split(b"\x00")[0].decode("ascii", errors="replace")
                node_info["id"] = nid
                node_info["flg"] = flg
                node_info["name"] = name
            elif cid == DAG_NODE_TM:
                floats = struct.unpack_from("<12f", data, chunk_start)
                node_info["tm"] = floats
            elif cid == DAG_NODE_SCRIPT:
                node_info["script"] = data[chunk_start:chunk_end].decode("ascii", errors="replace").replace("\r\n", "; ")
            elif cid == DAG_NODE_OBJ:
                ocur = chunk_start
                while ocur < chunk_end:
                    osz, ocid = struct.unpack_from("<II", data, ocur)
                    ostart = ocur + 8
                    oend = ocur + 4 + osz
                    if ocid == DAG_OBJ_MESH:
                        vcount = struct.unpack_from("<H", data, ostart)[0]
                        node_info["verts"] = vcount
                        verts = [struct.unpack_from("<3f", data, ostart + 2 + i * 12) for i in range(vcount)]
                        if verts:
                            xs = [v[0] for v in verts]
                            ys = [v[1] for v in verts]
                            zs = [v[2] for v in verts]
                            node_info["bbox"] = ((round(min(xs), 3), round(min(ys), 3), round(min(zs), 3)),
                                                 (round(max(xs), 3), round(max(ys), 3), round(max(zs), 3)))
                    elif ocid == DAG_OBJ_BIGMESH:
                        vcount = struct.unpack_from("<I", data, ostart)[0]
                        node_info["verts"] = vcount
                        verts = [struct.unpack_from("<3f", data, ostart + 4 + i * 12) for i in range(vcount)]
                        if verts:
                            xs = [v[0] for v in verts]
                            ys = [v[1] for v in verts]
                            zs = [v[2] for v in verts]
                            node_info["bbox"] = ((round(min(xs), 3), round(min(ys), 3), round(min(zs), 3)),
                                                 (round(max(xs), 3), round(max(ys), 3), round(max(zs), 3)))
                    ocur = oend
            elif cid == DAG_NODE_CHILDREN:
                ccur = chunk_start
                while ccur < chunk_end:
                    csz, ccid = struct.unpack_from("<II", data, ccur)
                    cstart = ccur + 8
                    cend = ccur + 4 + csz
                    if ccid == DAG_NODE:
                        read_node(cstart, cend, depth + 1)
                    ccur = cend
            cur = chunk_end
        nodes.append(node_info)

    while pos < len(data):
        sz, cid = struct.unpack_from("<II", data, pos)
        if cid == DAG_END or sz == 0:
            break
        cstart = pos + 8
        cend = pos + 4 + sz
        if cid == DAG_NODE:
            read_node(cstart, cend, 0)
        pos = cend
    return nodes

def fmt_node(n):
    tm = n["tm"]
    if tm:
        t_str = f"pos=({tm[9]:.3f},{tm[10]:.3f},{tm[11]:.3f}) c0=({tm[0]:.2f},{tm[1]:.2f},{tm[2]:.2f}) c1=({tm[3]:.2f},{tm[4]:.2f},{tm[5]:.2f}) c2=({tm[6]:.2f},{tm[7]:.2f},{tm[8]:.2f})"
    else:
        t_str = "no-tm"
    return f"  [d={n['depth']}] {n['name']:22s} flg={n['flg']} v={n['verts']:3d} {t_str} bbox={n['bbox']} script={n['script']!r}"

if __name__ == "__main__":
    ROOT = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-original")
    for rel in [
        "stage-b-blockout/export/su47_orig_dm.dag",
        "stage-a-cube/export/su47orig_cube_dm.dag",
        "tooling/cdk/app/develop/assets/gameres/aircrafts/sample_i_185/sample_i_185_m82_dm.dag",
    ]:
        p = ROOT / rel
        if not p.exists():
            print(f"Missing: {p}")
            continue
        print(f"\n=== DAG: {rel} ({p.stat().st_size} B) ===")
        nodes = [n for n in parse_dag_nodes(p) if n["id"] != 0xFFFF]
        print(f"Total nodes: {len(nodes)}")
        clips = [n for n in nodes if "clip" in n["name"].lower() or "gear" in n["name"].lower()]
        others = [n for n in nodes if n not in clips][:10]
        print("  --- Clip / Gear nodes ---")
        for n in clips:
            print(fmt_node(n))
        print("  --- Sample other nodes ---")
        for n in others:
            print(fmt_node(n))
