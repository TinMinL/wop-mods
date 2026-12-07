r"""Extract reference geometry, skeletons, and collision/xray meshes for C2 Ariete.

Reads stock War Thunder Offline 0.9.6 (2.61.0.11) GRP packs read-only via dae_wto
into D:\WarThunderOffline\work\ariete-c2\extracted\*.json.
Run with:
  D:\WarThunderOffline\WarThunderOffline_096\runtime\python\python.exe -X utf8 extract_donors.py
"""
from __future__ import annotations

import ctypes
import json
import math
from pathlib import Path
import sys
import types

WORKSPACE = Path(__file__).resolve().parents[4]
GAME_096 = WORKSPACE / "WarThunderOffline_096"
TANKS_DIR = GAME_096 / "client/content/base/res/tanks"
DESC_PATH = GAME_096 / "client/content/base/res/dynModelDesc.bin"
WORK_DIR = WORKSPACE / "work/ariete-c2"
DAE_ROOT = WORK_DIR / "tools/dae_wto"
OUT_DIR = WORK_DIR / "extracted"


def _init_dae():
    sys.path.insert(0, str(GAME_096 / "tools"))
    import extract_resources  # noqa: F401  -- bundled zstandard & codecs

    dae_src = DAE_ROOT / "src/dae"
    dae_lib = DAE_ROOT / "lib"
    sys.path.insert(0, str(dae_src))

    qt = types.ModuleType("PyQt5")
    core = types.ModuleType("PyQt5.QtCore")
    core.QObject = type("QObject", (), {})
    core.QDir = type("QDir", (), {"toNativeSeparators": staticmethod(lambda x: x)})
    core.Qt = type("Qt", (), {})
    sys.modules.update({"PyQt5": qt, "PyQt5.QtCore": core})

    pil = types.ModuleType("PIL")
    pil.__path__ = []
    pil_img = types.ModuleType("PIL.Image")
    pil_ic = types.ModuleType("PIL.ImageChops")
    pil.Image = pil_img
    pil_ic.invert = lambda x: x
    sys.modules.update({"PIL": pil, "PIL.Image": pil_img, "PIL.ImageChops": pil_ic})

    misc = types.ModuleType("util.misc")
    misc.ROOT_FOLDER = str(DAE_ROOT)
    misc.getResPath = lambda name: str(DAE_ROOT / "res" / name)
    misc.loadDLL = lambda name: ctypes.CDLL(str(dae_lib / name)) if (dae_lib / name).is_file() else None
    misc.matrixMul = lambda a, b: [
        [sum(a[i][k] * b[k][j] for k in range(len(b))) for j in range(len(b[0]))]
        for i in range(len(a))
    ]
    misc.vectorTransform = lambda m, v: [sum(m[i][j] * v[j] for j in range(3)) + m[i][3] for i in range(3)]
    misc.matrixToEuler = lambda m: (
        math.atan2(-m[1][2], math.hypot(m[1][0], m[1][1])),
        math.atan2(m[0][2], math.hypot(m[0][0], m[0][1])),
        math.atan2(m[1][0], m[1][1]),
    )
    sys.modules["util.misc"] = misc

    import util.log as log
    log.log = lambda *args, **kwargs: None

    from util.py313 import fixAssetClasses
    fixAssetClasses()

    from parse.gameres import GameResDesc, GameResourcePack
    from util.assetcacher import AssetCacher
    return GameResourcePack, GameResDesc, AssetCacher


def _export_resource(
    pack,
    res_name: str,
    skel_name: str,
    out_path: Path,
    AssetCacher,
    *,
    freeze_skinned: bool = True,
    keep_names: set[str] | None = None,
    has_uv: bool = True,
    is_collision: bool = False,
    desc_textures: tuple[str, ...] = (),
) -> dict:
    skel = pack.getResourceByName(skel_name)
    AssetCacher.cacheAsset(skel)
    nodes = list(skel.getNodes())
    model = pack.getResourceByName(res_name).getModel(0)

    meshes = []
    skipped_skinned = []
    min_xyz = [float("inf")] * 3
    max_xyz = [float("-inf")] * 3

    for obj in model:
        if not obj.faces:
            continue
        if keep_names is not None and obj.name not in keep_names:
            continue
        if obj.skinned and not freeze_skinned:
            skipped_skinned.append(obj.name)
            continue

        node = None if (obj.skinned or is_collision) else skel.getNodeByName(obj.name)
        used = sorted({i for face in obj.faces for i in face})
        remap = {old: new for new, old in enumerate(used)}
        vertices = []
        for idx in used:
            v = model.getVertex(idx, parentBone=node)
            vertices.append(v)
            for k in range(3):
                if v[k] < min_xyz[k]:
                    min_xyz[k] = v[k]
                if v[k] > max_xyz[k]:
                    max_xyz[k] = v[k]

        uv = [list(model.getUV(idx)[:2]) for idx in used] if has_uv else []
        mat_ranges = []
        if hasattr(obj, "materials") and obj.materials:
            for fstart, mat_label in sorted(obj.materials.items()):
                mat_ranges.append([int(fstart), str(mat_label)])

        node_name = skel.getNodeByName(obj.name).name if (not obj.skinned and skel.getNodeByName(obj.name)) else None
        meshes.append({
            "name": obj.name,
            "node": None if obj.skinned else node_name,
            "frozen_skin": bool(obj.skinned),
            "vertices": vertices,
            "faces": [[remap[i] for i in face] for face in obj.faces],
            "uv": uv,
            "mat_ranges": mat_ranges,
        })

    node_rows = []
    for n in nodes:
        node_rows.append({
            "name": n.name,
            "parent": n.parent.name if n.parent else None,
            "world": [[float(c) for c in row] for row in n.wtm],
            "local": [[float(c) for c in row] for row in n.tm],
        })

    payload = {
        "format": "grp-reference-1",
        "coordinates": "dagor-world-y-up",
        "model": res_name,
        "skeleton": skel_name,
        "desc_textures": list(desc_textures),
        "nodes": node_rows,
        "meshes": meshes,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")

    spans = [round(max_xyz[k] - min_xyz[k], 3) if meshes else 0.0 for k in range(3)]
    return {
        "file": out_path.name,
        "nodes": len(node_rows),
        "meshes": len(meshes),
        "verts": sum(len(m["vertices"]) for m in meshes),
        "faces": sum(len(m["faces"]) for m in meshes),
        "dagor_spans_xyz": spans,
        "skipped_skinned": skipped_skinned,
    }


def main():
    GameResourcePack, GameResDesc, AssetCacher = _init_dae()
    desc = GameResDesc(str(DESC_PATH))
    desc.loadDataBlock()

    amv_pack = GameResourcePack(str(TANKS_DIR / "it_ariete_amv_pt1.grp"))
    c1_pack = GameResourcePack(str(TANKS_DIR / "it_c1_ariete.grp"))
    cen2_pack = GameResourcePack(str(TANKS_DIR / "it_centauro_2.grp"))
    ch2bn_pack = GameResourcePack(str(TANKS_DIR / "uk_challenger_2_bn.grp"))
    leo2k_pack = GameResourcePack(str(TANKS_DIR / "germ_leopard_2k.grp"))
    frec_pack = GameResourcePack(str(TANKS_DIR / "it_freccia.grp"))
    t10_pack = GameResourcePack(str(TANKS_DIR / "jp_type_10.grp"))

    war_ext_names = {f"ex_armor_turret_{i:02d}" for i in range(4, 9)} | {"ex_armor_body_l_07", "ex_armor_body_r_07"}
    war_col_names = {f"{n}_dm" for n in war_ext_names}

    pso_ext_names = (
        {f"ex_armor_{s}_{i:02d}" for s in ("l", "r") for i in range(1, 8)}
        | {f"ex_armor_body_{s}_{i:02d}" for s in ("l", "r") for i in range(8, 11)}
        | {f"ex_armor_turret_{s}_{i:02d}" for s in ("l", "r") for i in range(2, 7)}
    )
    pso_col_names = {f"{n}_dm" for n in pso_ext_names}

    cen2_kit_names = {
        "bone_commander_sight_h", "bone_commander_sight_v", "optic_commander",
        "bone_mg_aa_h", "bone_mg_aa_v", "ammo", "mg_aa_mount_v_cable",
    }

    reports = [
        _export_resource(
            amv_pack, "ariete_amv_pt1", "ariete_amv_pt1_skeleton",
            OUT_DIR / "ariete_amv_pt1_ext.json", AssetCacher,
            desc_textures=desc.getModelTextures("ariete_amv_pt1"),
        ),
        _export_resource(
            amv_pack, "ariete_amv_pt1_collision", "ariete_amv_pt1_dm_skeleton",
            OUT_DIR / "ariete_amv_pt1_col.json", AssetCacher,
            has_uv=False, is_collision=True,
        ),
        _export_resource(
            amv_pack, "ariete_amv_pt1_xray", "ariete_amv_pt1_xray_skeleton",
            OUT_DIR / "ariete_amv_pt1_xray.json", AssetCacher,
            has_uv=False,
        ),
        _export_resource(
            c1_pack, "c1_ariete", "c1_ariete_skeleton",
            OUT_DIR / "c1_ariete_war.json", AssetCacher,
            keep_names=war_ext_names,
            desc_textures=desc.getModelTextures("c1_ariete"),
        ),
        _export_resource(
            c1_pack, "c1_ariete_collision", "c1_ariete_dm_skeleton",
            OUT_DIR / "c1_ariete_war_col.json", AssetCacher,
            keep_names=war_col_names, has_uv=False, is_collision=True,
        ),
        _export_resource(
            c1_pack, "c1_ariete_pso", "c1_ariete_pso_skeleton",
            OUT_DIR / "c1_ariete_pso.json", AssetCacher,
            keep_names=pso_ext_names,
            desc_textures=desc.getModelTextures("c1_ariete_pso"),
        ),
        _export_resource(
            c1_pack, "c1_ariete_pso_collision", "c1_ariete_pso_dm_skeleton",
            OUT_DIR / "c1_ariete_pso_col.json", AssetCacher,
            keep_names=pso_col_names, has_uv=False, is_collision=True,
        ),
        _export_resource(
            cen2_pack, "centauro_2", "centauro_2_skeleton",
            OUT_DIR / "centauro_2_kit.json", AssetCacher,
            keep_names=cen2_kit_names,
            desc_textures=desc.getModelTextures("centauro_2"),
        ),
        _export_resource(
            ch2bn_pack, "challenger_2_bn", "challenger_2_bn_skeleton",
            OUT_DIR / "challenger_2_bn_aps.json", AssetCacher,
            keep_names={
                "aps_launcher_01", "aps_launcher_02",
                "countermeasure_01_01", "countermeasure_01_02",
                "countermeasure_02_01", "countermeasure_02_02",
            },
            desc_textures=desc.getModelTextures("challenger_2_bn"),
        ),
        _export_resource(
            ch2bn_pack, "challenger_2_bn_xray", "challenger_2_bn_xray_skeleton",
            OUT_DIR / "challenger_2_bn_aps_xray.json", AssetCacher,
            keep_names={"aps_launcher_01_xray", "aps_launcher_02_xray", "aps_sensor_01_xray", "aps_sensor_02_xray"},
            has_uv=False,
        ),
        _export_resource(
            leo2k_pack, "leopard_2k", "leopard_2k_skeleton",
            OUT_DIR / "leopard_2k_rws20.json", AssetCacher,
            keep_names={"bone_turret_02", "bone_gun_02", "gun_barrel_01"},
            desc_textures=desc.getModelTextures("leopard_2k"),
        ),
        _export_resource(
            leo2k_pack, "leopard_2k_xray", "leopard_2k_xray_skeleton",
            OUT_DIR / "leopard_2k_rws20_xray.json", AssetCacher,
            keep_names={"gun_barrel_02_xray"},
            has_uv=False,
        ),
        _export_resource(
            frec_pack, "freccia", "freccia_skeleton",
            OUT_DIR / "freccia_oerlikon.json", AssetCacher,
            keep_names={"gun_barrel"},
            desc_textures=desc.getModelTextures("freccia"),
        ),
        _export_resource(
            t10_pack, "type_10_xray", "type_10_xray_skeleton",
            OUT_DIR / "type_10_autoloader_xray.json", AssetCacher,
            keep_names={"autoloader_xray"},
            has_uv=False,
        ),
    ]
    print(json.dumps(reports, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
