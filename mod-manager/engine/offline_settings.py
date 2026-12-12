"""Structured edits for the existing AC8 and naval in-game script settings."""
from pathlib import Path

from common import WorkshopError, atomic_write_bytes, atomic_write_json, manager_lock, sha256_bytes
from script_session_runtime import CONFIGS, _enabled, _inside, _json, _read

AIR = "air_wingman_ac8"
NAVAL = "naval_ai_overhaul"


def choice(key, label, default, **options):
    return dict(key=key, label=label, default=default, choices=options)


def toggle(key, label):
    return choice(key, label, True, **{"关闭": False, "开启": True})


def integer(key, label, default, low, high):
    return dict(key=key, label=label, default=default, minimum=low, maximum=high)


PRESETS = dict(简单="easy", 标准="standard", 挑战="challenge", 专家="expert",
               硬核="hardcore", 自定义="custom", 噩梦="nightmare")
TRAINING = dict(gunnery="炮术精度", shooting="射击效率", damageControl="损管反应",
                aggression="进攻与抢点", ammo="弹种智能度")
SCHEMAS = {
    AIR: ("空战编队", {"编队": [
        toggle("enabled", "启用空战编队"),
        choice("squadRoster.matchPlayerAircraft", "僚机机型", "same_unit",
               同机型="same_unit", 同系列="same_family", 关闭="off"),
        choice("defaultFormation", "默认队形", "finger_four",
               指尖四机="finger_four", 楔形="wedge", 梯队="echelon_right", 纵队="trail", 横队="spread"),
        choice("formationSpacing", "编队间距", "standard", 紧凑="tight", 标准="standard", 宽松="wide"),
    ], "敌机仇恨": [
        choice("enemyPlayerAggro.mode", "敌机进攻玩家欲望", "off",
               **{"原版（关闭）": "off", "积极（18km 优先）": "standard", "猎杀（38km 追击）": "aggressive", "王牌围剿（全图）": "hunter"}),
        choice("enemyPlayerAggro.maxChasers", "同时追击玩家上限", 3,
               **{"1 架": 1, "2 架": 2, "3 架": 3, "4 架": 4, "6 架": 6, "不限": 0}),
    ]}),
    NAVAL: ("海战", {"舰队与出生": [
        choice("enabled", "海战模式", True, 原版海战=False, 重置优化海战=True),
        choice("fleetSize.enabled", "每队人数模式", True, 跟随原版=False, 自定义=True),
        integer("fleetSize.perTeam", "每队人数（含玩家）", 24, 2, 28),
        choice("roster", "舰种编成", "all", 原版分房="stock", 同权重混编="band", 全舰种大混战="all"),
        toggle("berthSeparation.enabled", "按舰种分层泊位"),
        toggle("playerSpawnBoost.enabled", "玩家出生前进辅助"),
    ], "海战 AI": [
        toggle("targeting.enabled", "动态目标调度"),
        choice("targeting.sameClassBias", "同舰种优先交战", "standard", 关闭="off", 标准="standard", 强="strong"),
        toggle("targeting.crossClassAggro", "跨级惩罚与受击反击"),
        choice("targeting.playerFocus", "敌方攻击玩家倾向", "auto", 跟随敌军难度="auto",
               低调="low", 标准="standard", 积极="aggressive", 高压集火="focus"),
        toggle("ammoPolicy.enabled", "智能选弹"),
        toggle("enableAutoDamageControl", "智能损管"),
        toggle("navigationSafety.enabled", "智能导航与防搁浅"),
        toggle("useShipBotBehTree", "海战 AI 行为树"),
        toggle("fixRespawnOrders", "重生时补发指令"),
    ], **{
        label: [choice(f"navalAiDifficulty.{side}.preset", "难度", "standard", **PRESETS)] +
        [integer(f"navalAiDifficulty.{side}.{key}", name + "（自定义）", 50, 0, 100)
         for key, name in TRAINING.items()]
        for side, label in (("enemy", "敌军难度"), ("ally", "友军难度"))
    }}),
}


def _get(config, key, default):
    value = config
    for name in key.split("."):
        value = value.get(name) if isinstance(value, dict) else None
    return value if value is not None else default


def _set(config, key, value):
    *parents, leaf = key.split(".")
    for name in parents:
        child = config.get(name)
        if not isinstance(child, dict):
            child = config[name] = {}
        config = child
    config[leaf] = value


def _value(config, field):
    key = field["key"]
    if key == "roster":
        if not _get(config, "mixedRoster.enabled", True):
            return "stock"
        return "all" if _get(config, "mixedRoster.ignoreBattleRatingLimit", True) else "band"
    return _get(config, key, field["default"])


def _valid(value, field):
    if "choices" in field:
        return any(type(value) is type(option) and value == option for option in field["choices"].values())
    return type(value) is int and field["minimum"] <= value <= field["maximum"]


def _entries(root):
    active = set(_enabled(root))
    for mod, (title, groups) in SCHEMAS.items():
        if mod not in active:
            continue
        path = _inside(root, CONFIGS / (mod + ".json"))
        raw = _read(path)
        config = _json(raw)
        if not isinstance(config, dict):
            yield dict(id=mod, title=title, error="配置文件不可读，请在工坊重新应用模组或检查配置。")
            continue
        sections = []
        for label, fields in groups.items():
            entries = []
            for field in fields:
                value = _value(config, field)
                entries.append({**field, "value": value if _valid(value, field) else field["default"]})
            sections.append(dict(title=label, fields=entries))
        yield dict(id=mod, title=title, token=sha256_bytes(raw), sections=sections)


def load(root):
    return {"tabs": list(_entries(Path(root).resolve()))}


def save(root, request):
    root = Path(root).resolve()
    mod = request.get("id")
    if mod not in SCHEMAS:
        raise WorkshopError("该脚本模组没有独立设置窗口。")
    updates = request.get("values")
    if not isinstance(updates, dict):
        raise WorkshopError("设置格式无效。")
    fields = {field["key"]: field for group in SCHEMAS[mod][1].values() for field in group}
    for key, value in updates.items():
        if key not in fields or not _valid(value, fields[key]):
            raise WorkshopError(f"设置值无效：{key}")
    with manager_lock(root):
        if mod not in _enabled(root):
            raise WorkshopError("模组尚未启用。")
        path = _inside(root, CONFIGS / (mod + ".json"))
        raw = _read(path)
        config = _json(raw)
        if not isinstance(config, dict) or sha256_bytes(raw) != request.get("token"):
            raise WorkshopError("配置已被其他窗口修改或已损坏，请关闭设置窗口后重开。")
        for key, value in updates.items():
            if key == "roster":
                _set(config, "mixedRoster.enabled", value != "stock")
                _set(config, "mixedRoster.ignoreBattleRatingLimit", value == "all")
                _set(config, "mixedRoster.matchBattleRatingBand", value == "band")
            else:
                _set(config, key, value)
        if updates:
            atomic_write_bytes(_inside(root, CONFIGS / (mod + ".json.prev")), raw)
            atomic_write_json(path, config)
        return {"tab": next(t for t in _entries(root) if t["id"] == mod)}
