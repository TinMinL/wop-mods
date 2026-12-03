from "dagor.system" import get_arg_value_by_name
from "%sqstd/json.nut" import loadJson, saveJson
from "%globalScripts/logs.nut" import log
from "math" import min, max

let root = get_arg_value_by_name("offlineProjectDir")
let path = root == null ? null : $"{root}/work/mod-runtime/script-mods/naval_ai_overhaul.json"
let presets = ["easy", "standard", "challenge", "expert", "hardcore", "custom", "nightmare"]
let levels = { easy = 15, standard = 50, challenge = 65, expert = 82, hardcore = 100, nightmare = 100 }
let crewTraining = [0.05, 0.45, 0.70, 0.90, 1.0]
let skillPresets = [1, 2, 3, 4, 4]
let trainingLevels = [0.0, 50.0, 65.0, 82.0, 100.0]

function interpolateCrew(level) {
  for (local idx = 1; idx < trainingLevels.len(); idx++) {
    if (level <= trainingLevels[idx]) {
      let fraction = (level - trainingLevels[idx - 1]) / (trainingLevels[idx] - trainingLevels[idx - 1])
      return crewTraining[idx - 1] + fraction * (crewTraining[idx] - crewTraining[idx - 1])
    }
  }
  return 1.0
}

let fleetPresets = [16, 20, 24]
let choices = [
  { key = "mode", label = "海战模式", labels = ["原版海战", "重置优化海战"] }
  { key = "roster", label = "舰种编成模式", labels = ["原版分房", "同权重混编", "全舰种大混战"] }
  { key = "berth", label = "按舰种分层泊位" }
  { key = "target", label = "动态目标调度" }
  { key = "bias", label = "同舰种优先交战", labels = ["关闭", "标准", "强"] }
  { key = "aggro", label = "跨级惩罚与受击反击" }
  { key = "focus", label = "敌方攻击玩家倾向", labels = ["跟随敌军难度", "低调", "标准", "积极", "高压集火"] }
  { key = "ammo", label = "智能选弹" }
  { key = "dc", label = "智能损管" }
  { key = "nav", label = "智能导航与防搁浅" }
  { key = "tree", label = "使用海战 AI 行为树" }
  { key = "respawn", label = "重生时补发指令" }
]
let biases = ["off", "standard", "strong"]
let focuses = ["auto", "low", "standard", "aggressive", "focus"]
function choiceValues(cfg) {
  let mr = cfg?.mixedRoster
  let tg = cfg?.targeting
  return {
    mode = (cfg?.enabled ?? true) ? 1 : 0
    roster = !(mr?.enabled ?? true) ? 0 : (mr?.ignoreBattleRatingLimit ?? true) ? 2 : 1
    berth = (cfg?.berthSeparation.enabled ?? true) ? 1 : 0
    target = (tg?.enabled ?? true) ? 1 : 0
    bias = biases.indexof(tg?.sameClassBias) ?? 1
    aggro = (tg?.crossClassAggro ?? true) ? 1 : 0
    focus = focuses.indexof(tg?.playerFocus) ?? 0
    ammo = (cfg?.ammoPolicy.enabled ?? true) ? 1 : 0
    dc = (cfg?.enableAutoDamageControl ?? true) ? 1 : 0
    nav = (cfg?.navigationSafety.enabled ?? true) ? 1 : 0
    tree = (cfg?.useShipBotBehTree ?? true) ? 1 : 0
    respawn = (cfg?.fixRespawnOrders ?? true) ? 1 : 0
  }
}
let sides = [{key = "enemy", label = "敌军"}, {key = "ally", label = "友军"}]
let fields = [
  {key = "gunnery", label = "炮术精度"}, {key = "shooting", label = "射击效率"},
  {key = "damageControl", label = "损管反应"}, {key = "aggression", label = "进攻与抢点"},
  {key = "ammo", label = "弹种智能度"}
]
let quiet = { logger = @(_msg) null }
let loadFile = @(file) loadJson(file, quiet)

function readConfig() {
  if (path == null)
    return null
  let cfg = loadFile(path)
  return typeof cfg == "table" ? cfg : loadFile($"{path}.prev")
}

function selection(config, side) {
  let stored = config?.navalAiDifficulty?[side]
  let row = { preset = presets.contains(stored?.preset) ? stored.preset : "standard" }
  foreach (field in fields) {
    let value = stored?[field.key]
    row[field.key] <- typeof value == "integer" ? min(100, max(0, value)) : 50
  }
  return row
}

function rules(config, side) {
  let row = selection(config, side)
  let level = @(key) row.preset == "custom" ? row[key] : levels[row.preset]
  let dc = level("damageControl")
  let aggression = level("aggression")
  let gunnery = level("gunnery")
  let training = (gunnery + dc) * 0.5
  let custom = row.preset == "custom"
  let idx = min(4, presets.indexof(row.preset))
  return {
    side, preset = row.preset,
    accuracy = row.preset == "easy" ? 0.10 : 0.05 + 0.0095 * gunnery,
    rate = row.preset == "easy" ? 0.15 : 0.05 + 0.0095 * level("shooting"),
    skill = custom ? min(4, 1 + (training / 25.0).tointeger()) : skillPresets[idx],
    crewSkillK = custom ? interpolateCrew(training) : crewTraining[idx],
    dcFactor = dc < 50 ? 1.0 + (50 - dc) * 0.06 : 1.0 - (dc - 50) * 0.015,
    avoidTriple = dc >= 35,
    speedFactor = 0.75 + 0.005 * aggression,
    windowFactor = 1.4 - 0.008 * aggression,
    aggression, ammo = level("ammo")
  }
}

let id = @(side, key) $"offline_naval_{side}_{key}"
let control = @(handler, side, key) handler.scene.findObject(id(side, key))

function update(handler) {
  let size = handler.scene.findObject("offline_naval_fleet_size")
  let customSize = handler.scene.findObject("offline_naval_fleet_custom")
  if ((size?.isValid() ?? false) && (customSize?.isValid() ?? false)) {
    customSize.show(size.getValue() == fleetPresets.len())
    let count = handler.scene.findObject("offline_naval_fleet_count").getValue()
    handler.scene.findObject("offline_naval_fleet_count_value").setValue($"{count}v{count}")
  }
  foreach (side in sides) {
    let preset = control(handler, side.key, "preset")
    let custom = control(handler, side.key, "custom")
    if (!(preset?.isValid() ?? false) || !(custom?.isValid() ?? false))
      continue
    custom.show(presets?[preset.getValue()] == "custom")
    foreach (field in fields) {
      let slider = control(handler, side.key, field.key)
      let label = control(handler, side.key, $"{field.key}_value")
      if ((slider?.isValid() ?? false) && (label?.isValid() ?? false))
        label.setValue(slider.getValue().tostring())
    }
  }
}

function fill(handler) {
  let teams = sides.map(@(side) {
    side = side.key, label = side.label,
    fields = fields.map(@(field) { label = field.label, id = id(side.key, field.key) })
  })
  let { handyman } = require("%sqStdLibs/helpers/handyman.nut")
  let markup = handyman.renderCached("%gui/offline/mod_naval_settings.tpl", {
    teams, choices = choices.map(@(c) { id = $"offline_naval_{c.key}", label = c.label,
      options = (c?.labels ?? ["关闭", "开启"]).map(@(label) {label}) })
  })
  handler.guiScene.replaceContentFromText(handler.scene.findObject("offline_naval_settings"), markup, markup.len(), handler)
  let config = readConfig()
  foreach (key, index in choiceValues(config))
    handler.scene.findObject($"offline_naval_{key}").setValue(index)
  let requested = config?.fleetSize.perTeam
  let count = typeof requested == "integer" ? min(28, max(2, requested)) : 24
  handler.scene.findObject("offline_naval_fleet_count").setValue(count)
  handler.scene.findObject("offline_naval_fleet_size").setValue((config?.fleetSize.enabled ?? true) ? (fleetPresets.indexof(count) ?? fleetPresets.len()) : fleetPresets.len() + 1)
  handler.scene.findObject("offline_naval_player_boost").setValue((config?.playerSpawnBoost.enabled ?? true) ? 1 : 0)
  foreach (side in sides) {
    let row = selection(config, side.key)
    control(handler, side.key, "preset").setValue(presets.indexof(row.preset))
    foreach (field in fields)
      control(handler, side.key, field.key).setValue(row[field.key])
  }
  update(handler)
}

function writeSettings(rows, count, customFleet, boost, pick) {
  let config = readConfig()
  if (typeof config != "table")
    return false
  // Keep unrelated options and the last valid document. Keep the previous complete JSON recoverable on a short write.
  let current = loadFile(path)
  if (typeof current == "table" && !saveJson($"{path}.prev", current, quiet))
    return false
  let next = config.__merge({
    enabled = pick.mode == 1
    useShipBotBehTree = pick.tree == 1
    fixRespawnOrders = pick.respawn == 1
    enableAutoDamageControl = pick.dc == 1
    navigationSafety = (config?.navigationSafety ?? {}).__merge({enabled = pick.nav == 1})
    ammoPolicy = (config?.ammoPolicy ?? {}).__merge({enabled = pick.ammo == 1})
    berthSeparation = (config?.berthSeparation ?? {}).__merge({enabled = pick.berth == 1})
    mixedRoster = (config?.mixedRoster ?? {}).__merge({enabled = pick.roster != 0,
      ignoreBattleRatingLimit = pick.roster == 2, matchBattleRatingBand = pick.roster == 1})
    targeting = (config?.targeting ?? {}).__merge({enabled = pick.target == 1,
      crossClassAggro = pick.aggro == 1, sameClassBias = biases[pick.bias], playerFocus = focuses[pick.focus]})
    navalAiDifficulty = rows
    fleetSize = (config?.fleetSize ?? {}).__merge({perTeam = count, enabled = customFleet})
    playerSpawnBoost = (config?.playerSpawnBoost ?? {}).__merge({enabled = boost})
  })
  if (!saveJson(path, next, quiet))
    return false
  let check = loadFile(path)
  if (check?.fleetSize.perTeam != count || check?.playerSpawnBoost.enabled != boost)
    return false
  if (check?.fleetSize.enabled != customFleet)
    return false
  let selected = choiceValues(check)
  foreach (key, value in pick)
    if (selected[key] != value)
      return false
  foreach (side in sides) {
    let saved = check?.navalAiDifficulty?[side.key]
    let wanted = rows[side.key]
    if (saved?.preset != wanted.preset)
      return false
    foreach (field in fields)
      if (saved?[field.key] != wanted[field.key])
        return false
  }
  return true
}

function save(handler) {
  let rows = {}
  foreach (side in sides) {
    let row = {preset = presets[control(handler, side.key, "preset").getValue()]}
    foreach (field in fields)
      row[field.key] <- control(handler, side.key, field.key).getValue()
    rows[side.key] <- row
  }
  let fleetChoice = handler.scene.findObject("offline_naval_fleet_size").getValue()
  let count = fleetPresets?[fleetChoice] ?? handler.scene.findObject("offline_naval_fleet_count").getValue()
  let boost = handler.scene.findObject("offline_naval_player_boost").getValue() == 1
  let pick = {}
  foreach (choice in choices)
    pick[choice.key] <- handler.scene.findObject($"offline_naval_{choice.key}").getValue()
  let ok = writeSettings(rows, min(28, max(2, count)), fleetChoice <= fleetPresets.len(), boost, pick)
  handler.scene.findObject("offline_naval_status").setValue(ok
    ? "已保存，下场海战生效" : "保存失败，请检查模组配置文件及写入权限")
  log($"WTOFFLINE naval settings saved={ok} enemy={rows.enemy.preset} ally={rows.ally.preset} perTeam={count} playerSpawnBoost={boost} file={path}")
}

return { readConfig, rules, fill, update, save }
