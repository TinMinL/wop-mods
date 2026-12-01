from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent))
from parse_dag_and_grp import parse_dag_nodes

lod0 = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-original\tooling\cdk\app\develop\assets\gameres\aircrafts\sample_i_185\sample_i_185_m82.lod00.dag")
nodes = [n for n in parse_dag_nodes(lod0) if n["id"] != 0xFFFF]
print("=== sample_i_185 control surfaces & wheels ===")
for n in nodes:
    low = n["name"].lower()
    if any(k in low for k in ("aileron", "flap", "elevator", "rudder", "wheel", "slat", "airbrake", "blister", "pilot", "fuse")):
        tm = n["tm"]
        if tm:
            t_str = f"pos=({tm[9]:.2f},{tm[10]:.2f},{tm[11]:.2f}) c0=({tm[0]:.2f},{tm[1]:.2f},{tm[2]:.2f}) c1=({tm[3]:.2f},{tm[4]:.2f},{tm[5]:.2f}) c2=({tm[6]:.2f},{tm[7]:.2f},{tm[8]:.2f})"
        else:
            t_str = "no-tm"
        print(f"  [d={n['depth']}] {n['name']:20s} {t_str} bbox={n['bbox']}")

print("\n=== su_27sm_unit.txt anim / cockpit / surface / nozzle / pylon lines ===")
txt = Path(r"D:\WarThunderOffline\WarThunderOffline\work\su47-original\stage-b-blockout\stock\su_27sm_unit.txt").read_text(encoding="utf-8", errors="replace")
for i, line in enumerate(txt.splitlines(), 1):
    low = line.lower()
    if any(k in low for k in ("headpos", "cockpit", "aileron", "elevator", "rudder", "flaperon", "slat", "airbrake", "nozzle", "canard", "anim", "pylon", "blister")):
        if "damage" not in low and "hit" not in low and "_dm" not in low:
            print(f"  L{i:4d}: {line[:160]}")
