import "%sqstd/ecs.nut" as ecs
from "dagor.system" import get_arg_value_by_name
from "dagor.fs" import file_exists
from "%sqstd/json.nut" import loadJson
from "dagor.time" import get_time_msec
from "chat" import CHAT_MODE_TEAM
from "string" import strip
from "%globalScripts/logs.nut" import log

function safeRequire(path) {
  try {
    return require(path)
  }
  catch (err) {
    log($"WTOFFLINE adm141 optional require failed path={path} err={err}")
    return null
  }
}

let DEFAULT_CONFIG = {
  configVersion = 2,
  enabled = true,
  autoSpawnOnRelease = true,
  triggerOnGuidedBombDrop = true,
  triggerOnAtgmLaunch = true,
  restrictToKnownCarriers = true,
  defaultAtgmVariant = 1,
  requireAdm141Loadout = false,
  decoyClassA = "mod_adm141_decoy_a",
  decoyClassC = "mod_adm141_decoy_c",
  cruiseSpeedMpsA = 225.0,
  cruiseSpeedMpsC = 285.0,
  glideDescentRateMpsA = 17.5,
  minCruiseAglM = 180.0,
  cruiseForwardDistM = 35000.0,
  lifeSecA = 150.0,
  lifeSecC = 240.0,
  maxActiveDecoys = 8,
  launchCooldownSec = 0.6,
  spawnForwardOffsetM = 45.0,
  spawnDownOffsetM = 8.0,
  chatCommandsEnabled = true,
  diagEnabled = true
}

local cachedConfig = null
local cachedAtMsec = -100000
local lastSyncMsec = -100000
local currentBattleId = null
local manualReqSeq = 0
local manualVariant = 0
local clearReqSeq = 0
local autoOverride = null
local modeOverride = -1

local playerSyncQuery = null
try {
  playerSyncQuery = ecs.SqQuery("wtoffline_adm141_player_sync", {
    comps_ro = [
      ["unit__missionName", ecs.TYPE_STRING],
      ["unit__className", ecs.TYPE_STRING],
      ["wtoffline_air_ai__phase", ecs.TYPE_INT, 0],
      ["wtoffline_adm141__activeCount", ecs.TYPE_INT, 0],
      ["wtoffline_adm141__spawnSeq", ecs.TYPE_INT, 0],
      ["wtoffline_adm141__loadoutMask", ecs.TYPE_INT, 0]
    ],
    comps_rw = [
      ["wtoffline_adm141__modEnabled", ecs.TYPE_BOOL],
      ["wtoffline_adm141__autoSpawn", ecs.TYPE_BOOL],
      ["wtoffline_adm141__triggerBombs", ecs.TYPE_BOOL],
      ["wtoffline_adm141__triggerAtgm", ecs.TYPE_BOOL],
      ["wtoffline_adm141__restrictCarriers", ecs.TYPE_BOOL],
      ["wtoffline_adm141__defaultAtgmVariant", ecs.TYPE_INT],
      ["wtoffline_adm141__requireLoadout", ecs.TYPE_BOOL],
      ["wtoffline_adm141__modeOverride", ecs.TYPE_INT],
      ["wtoffline_adm141__classA", ecs.TYPE_STRING],
      ["wtoffline_adm141__classC", ecs.TYPE_STRING],
      ["wtoffline_adm141__speedA", ecs.TYPE_FLOAT],
      ["wtoffline_adm141__speedC", ecs.TYPE_FLOAT],
      ["wtoffline_adm141__glideDescentA", ecs.TYPE_FLOAT],
      ["wtoffline_adm141__aglFloorM", ecs.TYPE_FLOAT],
      ["wtoffline_adm141__forwardDistM", ecs.TYPE_FLOAT],
      ["wtoffline_adm141__lifeA", ecs.TYPE_FLOAT],
      ["wtoffline_adm141__lifeC", ecs.TYPE_FLOAT],
      ["wtoffline_adm141__maxActive", ecs.TYPE_INT],
      ["wtoffline_adm141__cooldownSec", ecs.TYPE_FLOAT],
      ["wtoffline_adm141__spawnFwdOffsetM", ecs.TYPE_FLOAT],
      ["wtoffline_adm141__spawnDownOffsetM", ecs.TYPE_FLOAT],
      ["wtoffline_adm141__manualReqSeq", ecs.TYPE_INT],
      ["wtoffline_adm141__manualVariant", ecs.TYPE_INT],
      ["wtoffline_adm141__clearReqSeq", ecs.TYPE_INT],
      ["wtoffline_adm141__diagEnabled", ecs.TYPE_BOOL]
    ]
  })
}
catch (err) {
  log($"WTOFFLINE adm141 SqQuery init skipped: {err}")
  playerSyncQuery = null
}

function reloadConfig(force = false) {
  let nowMsec = get_time_msec()
  if (!force && cachedConfig != null && nowMsec - cachedAtMsec < 2000)
    return cachedConfig
  cachedAtMsec = nowMsec
  let cfg = clone DEFAULT_CONFIG
  let projectDir = get_arg_value_by_name("offlineProjectDir")
  if (projectDir != null) {
    let path = $"{projectDir}/work/mod-runtime/script-mods/adm141_tald_decoy.json"
    if (file_exists(path)) {
      try {
        let loaded = loadJson(path, { logger = null })
        if (type(loaded) == "table") {
          foreach (k, v in loaded)
            cfg[k] <- v
          if ((loaded?.configVersion ?? 1) < 2) {
            if (cfg.decoyClassA == "a_4b")
              cfg.decoyClassA = DEFAULT_CONFIG.decoyClassA
            if (cfg.decoyClassC == "a_4b")
              cfg.decoyClassC = DEFAULT_CONFIG.decoyClassC
          }
        }
      }
      catch (err) {
        log($"WTOFFLINE adm141 loadJson failed path={path} err={err}")
      }
    }
  }
  if (autoOverride != null)
    cfg.autoSpawnOnRelease = autoOverride
  cachedConfig = cfg
  return cfg
}

function showNotice(text) {
  log($"WTOFFLINE adm141 notice: {text}")
  let chatModel = safeRequire("%scripts/chat/mpChatModel.nut")
  chatModel?.onOfflineMessage?("ADM-141", text, CHAT_MODE_TEAM, false, { team = 1 })
}

function formatModeLabel(mode) {
  if (mode == 0)
    return "强制A"
  if (mode == 1)
    return "强制C"
  return "自动"
}

function formatLoadoutLabel(mask) {
  if (mask == 1)
    return "A"
  if (mask == 2)
    return "C"
  if (mask == 3)
    return "A+C"
  return "未检出"
}

function syncToEcs(force = false) {
  let cfg = reloadConfig(force)
  let summary = { found = false, activeCount = 0, spawnSeq = 0, loadoutMask = 0, unitClass = "" }
  if (playerSyncQuery != null) {
    playerSyncQuery(function(_eid, comp) {
      if (comp.unit__missionName.startswith("adm141_decoy_"))
        return
      if (comp.wtoffline_air_ai__phase != 0 && comp.unit__missionName != "player" && comp.unit__missionName != "player_0")
        return
      let isPlayerName = comp.unit__missionName == "player" || comp.unit__missionName == "player_0"
      if (!summary.found || isPlayerName) {
        summary.found = true
        summary.activeCount = comp.wtoffline_adm141__activeCount
        summary.spawnSeq = comp.wtoffline_adm141__spawnSeq
        summary.loadoutMask = comp.wtoffline_adm141__loadoutMask
        summary.unitClass = comp.unit__className
      }

      comp.wtoffline_adm141__modEnabled = cfg.enabled
      comp.wtoffline_adm141__autoSpawn = cfg.autoSpawnOnRelease
      comp.wtoffline_adm141__triggerBombs = cfg.triggerOnGuidedBombDrop
      comp.wtoffline_adm141__triggerAtgm = cfg.triggerOnAtgmLaunch
      comp.wtoffline_adm141__restrictCarriers = cfg.restrictToKnownCarriers
      comp.wtoffline_adm141__defaultAtgmVariant = cfg.defaultAtgmVariant.tointeger()
      comp.wtoffline_adm141__requireLoadout = cfg.requireAdm141Loadout
      comp.wtoffline_adm141__modeOverride = modeOverride
      comp.wtoffline_adm141__classA = cfg.decoyClassA
      comp.wtoffline_adm141__classC = cfg.decoyClassC
      comp.wtoffline_adm141__speedA = cfg.cruiseSpeedMpsA.tofloat()
      comp.wtoffline_adm141__speedC = cfg.cruiseSpeedMpsC.tofloat()
      comp.wtoffline_adm141__glideDescentA = cfg.glideDescentRateMpsA.tofloat()
      comp.wtoffline_adm141__aglFloorM = cfg.minCruiseAglM.tofloat()
      comp.wtoffline_adm141__forwardDistM = cfg.cruiseForwardDistM.tofloat()
      comp.wtoffline_adm141__lifeA = cfg.lifeSecA.tofloat()
      comp.wtoffline_adm141__lifeC = cfg.lifeSecC.tofloat()
      comp.wtoffline_adm141__maxActive = cfg.maxActiveDecoys.tointeger()
      comp.wtoffline_adm141__cooldownSec = cfg.launchCooldownSec.tofloat()
      comp.wtoffline_adm141__spawnFwdOffsetM = cfg.spawnForwardOffsetM.tofloat()
      comp.wtoffline_adm141__spawnDownOffsetM = cfg.spawnDownOffsetM.tofloat()
      comp.wtoffline_adm141__manualVariant = manualVariant
      comp.wtoffline_adm141__manualReqSeq = manualReqSeq
      comp.wtoffline_adm141__clearReqSeq = clearReqSeq
      comp.wtoffline_adm141__diagEnabled = cfg.diagEnabled
    })
  }
  return summary
}

function reset(id = null) {
  if (id != null && id == currentBattleId)
    return
  currentBattleId = id
  manualReqSeq = 0
  clearReqSeq = 0
  autoOverride = null
  modeOverride = -1
  lastSyncMsec = -100000
  reloadConfig(true)
}

function tick() {
  let nowMsec = get_time_msec()
  if (nowMsec - lastSyncMsec < 1000)
    return
  lastSyncMsec = nowMsec
  syncToEcs(false)
}

function tryHandleChatCommand(text) {
  let cfg = reloadConfig(false)
  if (!(cfg?.chatCommandsEnabled ?? true))
    return false
  let cleaned = strip(text ?? "").tolower()
  if (cleaned != "/decoy" && !cleaned.startswith("/decoy "))
    return false
  let arg = cleaned.len() > 6 ? strip(cleaned.slice(6)) : "status"
  if (arg == "a" || arg == "141a" || arg == "tald") {
    manualVariant = 0
    manualReqSeq++
    syncToEcs(true)
    showNotice($"已请求放出 ADM-141A 滑翔诱饵体（{cfg.decoyClassA}，#{manualReqSeq}）")
    return true
  }
  if (arg == "c" || arg == "141c" || arg == "itald") {
    manualVariant = 1
    manualReqSeq++
    syncToEcs(true)
    showNotice($"已请求放出 ADM-141C 巡航诱饵体（{cfg.decoyClassC}，#{manualReqSeq}）")
    return true
  }
  if (arg == "mode a" || arg == "mode 141a") {
    modeOverride = 0
    syncToEcs(true)
    showNotice("ATGM 发射默认诱饵模式已锁定：ADM-141A 滑翔")
    return true
  }
  if (arg == "mode c" || arg == "mode 141c") {
    modeOverride = 1
    syncToEcs(true)
    showNotice("ATGM 发射默认诱饵模式已锁定：ADM-141C 巡航")
    return true
  }
  if (arg == "mode auto") {
    modeOverride = -1
    syncToEcs(true)
    showNotice("ATGM 发射默认诱饵模式已切回：自动识别挂载")
    return true
  }
  if (arg == "clear") {
    clearReqSeq++
    syncToEcs(true)
    showNotice("已下发清除全部活跃诱饵体指令")
    return true
  }
  if (arg == "auto on") {
    autoOverride = true
    syncToEcs(true)
    showNotice("投弹自动释放诱饵体：已开启")
    return true
  }
  if (arg == "auto off") {
    autoOverride = false
    syncToEcs(true)
    showNotice("投弹自动释放诱饵体：已关闭")
    return true
  }
  if (arg == "status" || arg == "") {
    let s = syncToEcs(true)
    let autoTxt = cfg.autoSpawnOnRelease ? "开" : "关"
    let modeTxt = formatModeLabel(modeOverride)
    let loadoutTxt = formatLoadoutLabel(s.loadoutMask)
    showNotice($"状态：活跃={s.activeCount}/{cfg.maxActiveDecoys} 累计={s.spawnSeq} 自动捕获={autoTxt} 模式={modeTxt} 识别挂载={loadoutTxt} 机型={s.unitClass}")
    return true
  }
  showNotice("用法：/decoy a | c | mode a|c|auto | status | clear | auto on|off")
  return true
}

return {
  reset,
  tick,
  tryHandleChatCommand,
  syncToEcs
}
