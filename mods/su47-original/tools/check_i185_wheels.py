from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent))
from parse_dag_and_grp import parse_dag_nodes

lod0 = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-original\tooling\cdk\app\develop\assets\gameres\aircrafts\sample_i_185\sample_i_185_m82.lod00.dag")
nodes = [n for n in parse_dag_nodes(lod0) if n["id"] != 0xFFFF]
for n in nodes:
    if any(k in n["name"].lower() for k in ("wheel", "gear")):
        tm = n["tm"]
        pos = (round(tm[9], 3), round(tm[10], 3), round(tm[11], 3)) if tm else None
        print(f"  {n['name']:24s} d={n['depth']} pos={pos} bbox={n['bbox']}")
