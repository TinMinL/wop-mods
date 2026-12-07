from "dagor.system" import get_arg_value_by_name
from "%sqstd/json.nut" import loadJson, saveJson
from "%globalScripts/logs.nut" import log

let root = get_arg_value_by_name("offlineProjectDir")
let path = root == null ? null : $"{root}/work/mod-runtime/script-mods/air_wingman_ac8.json"
let ROSTER_MODES = ["same_unit", "same_family", "off"]
let FORMATIONS = ["finger_four", "wedge", "echelon_right", "trail", "spread"]
let SPACINGS = ["tight", "standard", "wide"]
let AGGRO_MODES = ["off", "standard", "aggressive", "hunter"]
let MAX_CHASERS = [1, 2, 3, 4, 6, 0]
let quiet = { logger = @(_msg) null }
let loadFile = @(file) loadJson(file, quiet)

function readConfig() {
  if (path == null)
    return null
  let cfg = loadFile(path)
  return typeof cfg == "table" ? cfg : loadFile($"{path}.prev")
}

function fill(handler) {
  let host = handler.scene.findObject("offline_wingman_settings")
  if (!(host?.isValid() ?? false))
    return
  let { handyman } = require("%sqStdLibs/helpers/handyman.nut")
  let markup = handyman.renderCached("%gui/offline/mod_air_wingman_settings.tpl", {})
  handler.guiScene.replaceContentFromText(host, markup, markup.len(), handler)
  let config = readConfig()
  let enabled = (config?.enabled ?? true) == true
  let matchMode = config?.squadRoster?.matchPlayerAircraft ?? "same_unit"
  let formation = config?.defaultFormation ?? "finger_four"
  let spacing = config?.formationSpacing ?? "standard"
  let aggroMode = config?.enemyPlayerAggro?.mode ?? "off"
  let maxChasers = config?.enemyPlayerAggro?.maxChasers ?? 3
  handler.scene.findObject("offline_wingman_enabled").setValue(enabled ? 1 : 0)
  handler.scene.findObject("offline_wingman_roster_match").setValue(ROSTER_MODES.indexof(matchMode) ?? 0)
  handler.scene.findObject("offline_wingman_default_formation").setValue(FORMATIONS.indexof(formation) ?? 0)
  handler.scene.findObject("offline_wingman_spacing").setValue(SPACINGS.indexof(spacing) ?? 1)
  handler.scene.findObject("offline_wingman_enemy_aggro").setValue(AGGRO_MODES.indexof(aggroMode) ?? 0)
  handler.scene.findObject("offline_wingman_enemy_max_chasers").setValue(MAX_CHASERS.indexof(maxChasers) ?? 2)
}

function writeSettings(enabled, matchMode, formation, spacing, aggroMode, maxChasers) {
  if (path == null)
    return false
  let config = readConfig()
  let existing = typeof config == "table" ? config : {}
  let current = loadFile(path)
  if (typeof current == "table" && !saveJson($"{path}.prev", current, quiet))
    return false
  let next = existing.__merge({
    enabled = enabled
    squadRoster = (existing?.squadRoster ?? {}).__merge({ matchPlayerAircraft = matchMode })
    defaultFormation = formation
    formationSpacing = spacing
    enemyPlayerAggro = (existing?.enemyPlayerAggro ?? {}).__merge({ mode = aggroMode, maxChasers = maxChasers })
  })
  if (!saveJson(path, next, quiet))
    return false
  let check = loadFile(path)
  return typeof check == "table"
    && (check?.enabled ?? false) == enabled
    && (check?.squadRoster?.matchPlayerAircraft ?? "") == matchMode
    && (check?.defaultFormation ?? "") == formation
    && (check?.formationSpacing ?? "") == spacing
    && (check?.enemyPlayerAggro?.mode ?? "") == aggroMode
    && (check?.enemyPlayerAggro?.maxChasers ?? -1) == maxChasers
}

function save(handler) {
  let enabled = handler.scene.findObject("offline_wingman_enabled").getValue() == 1
  let matchIdx = handler.scene.findObject("offline_wingman_roster_match").getValue()
  let formIdx = handler.scene.findObject("offline_wingman_default_formation").getValue()
  let spIdx = handler.scene.findObject("offline_wingman_spacing").getValue()
  let aggroIdx = handler.scene.findObject("offline_wingman_enemy_aggro").getValue()
  let maxIdx = handler.scene.findObject("offline_wingman_enemy_max_chasers").getValue()
  let matchMode = ROSTER_MODES?[matchIdx] ?? "same_unit"
  let formation = FORMATIONS?[formIdx] ?? "finger_four"
  let spacing = SPACINGS?[spIdx] ?? "standard"
  let aggroMode = AGGRO_MODES?[aggroIdx] ?? "off"
  let maxChasers = MAX_CHASERS?[maxIdx] ?? 3
  let ok = writeSettings(enabled, matchMode, formation, spacing, aggroMode, maxChasers)
  let statusObj = handler.scene.findObject("offline_wingman_status")
  if (statusObj?.isValid() ?? false)
    statusObj.setValue(ok ? "已保存，下场空战生效" : "保存失败，请检查模组配置文件及写入权限")
  log($"WTOFFLINE wingman settings saved={ok} enabled={enabled} matchPlayerAircraft={matchMode} defaultFormation={formation} formationSpacing={spacing} enemyAggro={aggroMode} maxChasers={maxChasers} file={path}")
}

return { readConfig, fill, save }
